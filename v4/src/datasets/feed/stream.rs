//! Seekable NVD 2.0 JSON framing. The content parser validates the fields
//! and JSON syntax of each raw object before it can enter the index.
use super::{MAX_RECORD, MAX_ROWS};
use anyhow::{Context, Result, ensure};
use serde::Deserialize;
use std::io::{BufRead, Read, Seek, SeekFrom};
use time::{OffsetDateTime, format_description::well_known::Rfc3339};

const MAX_HEADER: usize = 64 * 1024;

#[derive(Deserialize)]
#[serde(deny_unknown_fields, rename_all = "camelCase")]
struct Header {
    format: String,
    version: String,
    timestamp: String,
    start_index: usize,
    results_per_page: usize,
    total_results: usize,
    #[serde(rename = "vulnerabilities")]
    _rows: [(); 0],
}

pub(super) fn valid_timestamp(s: &str) -> bool {
    // Some NVD feeds omit the zone. Check the calendar and clock without
    // changing the value stored as the edition.
    s.len() <= 64
        && matches!(s.as_bytes().get(10), Some(b'T' | b't'))
        && (OffsetDateTime::parse(s, &Rfc3339).is_ok()
            || OffsetDateTime::parse(&format!("{s}Z"), &Rfc3339).is_ok())
}

pub(super) struct Nvd<R> {
    pub(super) count: usize,
    pub(super) edition: String,
    input: R,
    start: u64,
    end: u64,
    trailer: Vec<u8>,
    processed: usize,
    finished: bool,
}

impl<R: BufRead + Seek> Nvd<R> {
    pub(super) fn new(mut input: R) -> Result<Self> {
        // The only legal brackets outside the records are the array's own
        // delimiters. All other fields have fixed names and scalar formats.
        // Parse the envelope with that array emptied, even for array-first
        // feeds. During iteration require the exact same closing offset.
        let size = input.seek(SeekFrom::End(0))?;
        let mut window = vec![0; size.min(MAX_HEADER as u64) as usize];
        input.rewind()?;
        input.read_exact(&mut window)?;
        let open = window
            .iter()
            .position(|&b| b == b'[')
            .context("missing NVD array or oversized header")?;
        let mut envelope = window[..=open].to_vec();
        let start = envelope.len() as u64;
        input.seek(SeekFrom::Start(size - window.len() as u64))?;
        input.read_exact(&mut window)?;
        let close = window
            .iter()
            .rposition(|&b| b == b']')
            .context("missing NVD array end or oversized trailer")?;
        let trailer = window.split_off(close);
        let end = size - trailer.len() as u64;
        ensure!(
            start <= end && envelope.len() + trailer.len() <= MAX_HEADER,
            "invalid or oversized NVD envelope"
        );
        envelope.extend_from_slice(&trailer);
        let header: Header = serde_json::from_slice(&envelope)
            .map_err(|e| super::super::json_error("NVD envelope", e))?;
        ensure!(
            header.format == "NVD_CVE" && header.version == "2.0",
            "expected NVD_CVE 2.0"
        );
        ensure!(valid_timestamp(&header.timestamp), "invalid NVD timestamp");
        ensure!(
            header.start_index == 0 && header.results_per_page == header.total_results,
            "expected a complete NVD edition"
        );
        ensure!(header.total_results <= MAX_ROWS, "too many NVD records");
        input.seek(SeekFrom::Start(start))?;
        Ok(Self {
            count: header.total_results,
            edition: header.timestamp,
            input,
            start,
            end,
            trailer,
            processed: 0,
            finished: false,
        })
    }

    /// Resume from a verified index checkpoint for these exact source bytes.
    /// The offset is immediately after the last object, before any separator.
    pub(super) fn resume(&mut self, position: u64, processed: usize) -> Result<()> {
        ensure!(processed <= self.count, "invalid NVD checkpoint count");
        if processed == 0 {
            ensure!(
                position == 0 || position == self.start,
                "invalid initial NVD offset"
            );
            self.input.seek(SeekFrom::Start(self.start))?;
        } else {
            ensure!(
                position > self.start && position <= self.end,
                "invalid NVD checkpoint offset"
            );
            self.input.seek(SeekFrom::Start(position - 1))?;
            let mut last = [0];
            self.input.read_exact(&mut last)?;
            ensure!(last[0] == b'}', "expected an NVD record boundary");
        }
        self.finished = false;
        self.processed = processed;
        Ok(())
    }

    pub(super) fn next_row(&mut self) -> Result<Option<(u64, Vec<u8>)>> {
        if self.finished {
            return Ok(None);
        }
        if self.processed == self.count {
            self.finish()?;
            return Ok(None);
        }
        if self.processed > 0 {
            ensure!(
                token(&mut self.input)? == b',',
                "expected NVD record separator"
            );
            self.input.consume(1);
        }
        ensure!(
            token(&mut self.input)? == b'{',
            "expected an NVD record object"
        );
        let offset = self.input.stream_position()?;
        let raw = object(&mut self.input, MAX_RECORD)?;
        self.processed += 1;
        if self.processed == self.count {
            self.finish()?;
        }
        Ok(Some((offset, raw)))
    }

    fn finish(&mut self) -> Result<()> {
        ensure!(
            token(&mut self.input)? == b']' && self.input.stream_position()? == self.end,
            "NVD array length differs from declared count"
        );
        let mut actual = Vec::new();
        (&mut self.input)
            .take(self.trailer.len() as u64 + 1)
            .read_to_end(&mut actual)?;
        ensure!(actual == self.trailer, "NVD trailer changed");
        self.finished = true;
        Ok(())
    }
}

/// Consume JSON whitespace and leave the next byte in the reader.
fn token(input: &mut impl BufRead) -> Result<u8> {
    loop {
        let chunk = input.fill_buf()?;
        ensure!(!chunk.is_empty(), "unexpected end of NVD file");
        if let Some(i) = chunk
            .iter()
            .position(|b| !matches!(b, b' ' | b'\t' | b'\r' | b'\n'))
        {
            let byte = chunk[i];
            input.consume(i);
            return Ok(byte);
        }
        let len = chunk.len();
        input.consume(len);
    }
}

// Copy complete spans out of the buffer, retaining string and nesting state
// across reads. The first byte has already been checked to be an opening brace.
fn object(input: &mut impl BufRead, limit: usize) -> Result<Vec<u8>> {
    let mut raw = Vec::new();
    let mut stack = Vec::new();
    let mut quoted = false;
    let mut escaped = false;
    loop {
        let chunk = input.fill_buf()?;
        ensure!(!chunk.is_empty(), "truncated NVD record");
        ensure!(raw.len() < limit, "NVD record exceeds byte limit");
        let mut used = chunk.len().min(limit - raw.len());
        for (i, &b) in chunk[..used].iter().enumerate() {
            if quoted {
                if escaped {
                    escaped = false;
                } else if b == b'\\' {
                    escaped = true;
                } else if b == b'"' {
                    quoted = false;
                }
                continue;
            }
            match b {
                b'"' => quoted = true,
                b'{' | b'[' => {
                    ensure!(stack.len() < 128, "NVD nesting limit exceeded");
                    stack.push(if b == b'{' { b'}' } else { b']' });
                }
                b'}' | b']' => {
                    ensure!(stack.pop() == Some(b), "mismatched NVD delimiters");
                    if stack.is_empty() {
                        used = i + 1;
                        break;
                    }
                }
                _ => {}
            }
        }
        raw.extend_from_slice(&chunk[..used]);
        input.consume(used);
        if stack.is_empty() {
            return Ok(raw);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::{BufReader, Cursor};

    const ROW: &str = r#"{"cve":{"note":"one \\ \" } , ] { \" two","data":[{},[]]}}"#;

    fn feed(rows: &str, count: usize) -> String {
        format!(
            r#"{{"vulnerabilities":[{rows}], "startIndex":0, "format":"NVD_CVE",
            "version":"2.0", "resultsPerPage":{count}, "totalResults":{count},
            "timestamp":"2026-11-12T03:02:58.8381505"}}"#
        )
    }

    fn check(body: &str) -> Result<()> {
        let mut reader = Nvd::new(Cursor::new(body.as_bytes()))?;
        while reader.next_row()?.is_some() {}
        Ok(())
    }

    #[test]
    fn raw_offsets_and_resume_across_tiny_buffers() -> Result<()> {
        let body = feed(&format!("\r\n {ROW}\t,\n {ROW} "), 2);
        let mut reader = Nvd::new(BufReader::with_capacity(1, Cursor::new(body.as_bytes())))?;
        assert_eq!(reader.edition, "2026-11-12T03:02:58.8381505");
        let first = reader.next_row()?.unwrap();
        let second = reader.next_row()?.unwrap();
        for (offset, raw) in [&first, &second] {
            assert_eq!(raw, ROW.as_bytes());
            assert!(body[*offset as usize..].starts_with(ROW));
        }
        assert!(reader.next_row()?.is_none());
        reader.resume(first.0 + first.1.len() as u64, 1)?;
        assert_eq!(reader.next_row()?.unwrap(), second);
        reader.resume(second.0 + second.1.len() as u64, 2)?;
        assert!(reader.next_row()?.is_none());
        reader.resume(0, 0)?;
        assert_eq!(reader.next_row()?.unwrap(), first);
        assert!(reader.resume(first.0 + 1, 1).is_err());
        assert!(reader.resume(u64::MAX, 1).is_err());
        assert!(reader.resume(0, 3).is_err());
        Ok(())
    }

    #[test]
    fn strict_envelope_and_final_delimiters() {
        assert!(check(&feed(" \t", 0)).is_ok());
        assert!(valid_timestamp("2024-02-29T00:00:00Z"));
        assert!(valid_timestamp("2024-02-29T00:00:00+05:30"));
        assert!(!valid_timestamp("2023-02-29T00:00:00"));
        let empty = feed("", 0);
        for body in [
            empty.replace(r#""startIndex":0"#, r#""startIndex":1"#),
            empty.replace("NVD_CVE", "other"),
            empty.replace("2.0", "1.0"),
            empty.replace(r#""format":"#, r#""format":"NVD_CVE","format":"#),
            empty.replace("[]", r#"[],"vulnerabilities":[]"#),
            empty.replace(r#""totalResults":0"#, r#""totalResults":1"#),
            format!("{empty} garbage"),
            format!("{empty}{}", " ".repeat(MAX_HEADER)),
            feed("{}", 0),
            feed("", 1),
            feed("{} {}", 2),
            feed("{},", 1),
            feed(",{}", 1),
            feed(r#"{"x":[}]"#, 1),
            feed(r#"{"x":"unfinished}"#, 1),
        ] {
            assert!(check(&body).is_err());
        }
        assert!(object(&mut Cursor::new(b"{}"), 2).is_ok());
        assert!(object(&mut Cursor::new(b"{}"), 1).is_err());
    }
}
