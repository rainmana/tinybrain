//! Parse the whole local edition before exposing any record. Additional
//! publisher fields travel with the row. Only the original file is persisted.
use anyhow::{Context, Result, ensure};
use serde::{Deserialize, de};
use serde_json::{Map, Value, json};
use std::collections::BTreeSet;
use time::{
    Date, OffsetDateTime,
    format_description::well_known::{Iso8601, Rfc3339},
};

pub(super) const MAX_BYTES: u64 = 4 * 1024 * 1024;
const MAX_ROWS: usize = 10_000;
const MAX_ROW_BYTES: usize = 8192;
pub(crate) const TEXT: [&str; 5] = [
    "vendorProject",
    "product",
    "vulnerabilityName",
    "shortDescription",
    "requiredAction",
];

#[derive(Deserialize)]
#[serde(rename_all = "camelCase")]
pub(super) struct Catalog {
    pub catalog_version: String,
    pub date_released: String,
    count: usize,
    #[serde(rename = "vulnerabilities")]
    pub rows: Vec<Row>,
}

#[derive(Deserialize)]
#[serde(transparent)]
pub(super) struct Row(#[serde(deserialize_with = "unique_fields")] pub Value);

// serde_json::Value alone silently keeps the last of two cveID keys.
fn unique_fields<'de, D: de::Deserializer<'de>>(d: D) -> Result<Value, D::Error> {
    struct Fields;
    impl<'de> de::Visitor<'de> for Fields {
        type Value = Value;
        fn expecting(&self, f: &mut std::fmt::Formatter) -> std::fmt::Result {
            f.write_str("a KEV record")
        }
        fn visit_map<A: de::MapAccess<'de>>(self, mut fields: A) -> Result<Value, A::Error> {
            let mut row = Map::new();
            while let Some((key, value)) = fields.next_entry::<String, Value>()? {
                if row.insert(key, value).is_some() {
                    return Err(de::Error::custom("duplicate KEV record field"));
                }
            }
            Ok(Value::Object(row))
        }
    }
    d.deserialize_map(Fields)
}

fn digits(text: &str) -> bool {
    !text.is_empty() && text.bytes().all(|b| b.is_ascii_digit())
}

pub(crate) fn valid_cve(id: &str) -> bool {
    id.strip_prefix("CVE-")
        .and_then(|s| s.split_once('-'))
        .is_some_and(|(year, number)| {
            year.len() == 4 && digits(year) && (4..=19).contains(&number.len()) && digits(number)
        })
}

impl Row {
    pub fn id(&self) -> &str {
        self.0["cveID"].as_str().unwrap_or_default()
    }

    pub fn matches(&self, text: &str) -> bool {
        TEXT.iter().any(|key| {
            self.0[key]
                .as_str()
                .is_some_and(|s| s.to_ascii_lowercase().contains(text))
        })
    }

    fn validate(&self) -> Result<()> {
        ensure!(valid_cve(self.id()), "invalid cveID");
        ensure!(
            serde_json::to_vec(&self.0)?.len() <= MAX_ROW_BYTES,
            "record exceeds 8192 bytes"
        );
        for key in TEXT {
            ensure!(self.0[key].is_string(), "missing or invalid {key}");
        }
        for key in ["dateAdded", "dueDate"] {
            let date = self.0[key]
                .as_str()
                .with_context(|| format!("missing {key}"))?;
            ensure!(
                date.len() == 10
                    && Date::parse(date, &Iso8601::DATE).is_ok_and(|day| day.to_string() == date),
                "invalid {key}"
            );
        }
        for key in ["knownRansomwareCampaignUse", "forensicTriage", "notes"] {
            ensure!(
                self.0.get(key).is_none_or(Value::is_string),
                "invalid {key}"
            );
        }
        if let Some(cwes) = self.0.get("cwes") {
            for cwe in cwes.as_array().context("invalid cwes")? {
                ensure!(
                    cwe.as_str()
                        .and_then(|s| s.strip_prefix("CWE-"))
                        .is_some_and(digits),
                    "invalid CWE reference"
                );
            }
        }
        Ok(())
    }
}

impl Catalog {
    pub fn parse(bytes: &[u8]) -> Result<Self> {
        // A derived struct deserializer can also accept positional arrays.
        ensure!(
            bytes.iter().find(|b| !b.is_ascii_whitespace()) == Some(&b'{'),
            "expected a KEV catalog object"
        );
        let edition: Self = serde_json::from_slice(bytes).context("invalid KEV catalog JSON")?;
        ensure!(
            !edition.catalog_version.trim().is_empty() && edition.catalog_version.len() <= 128,
            "invalid KEV catalogVersion"
        );
        ensure!(
            edition.date_released.len() <= 64
                && matches!(edition.date_released.as_bytes().get(10), Some(b'T' | b't')),
            "invalid KEV dateReleased"
        );
        OffsetDateTime::parse(&edition.date_released, &Rfc3339)
            .context("invalid KEV dateReleased")?;
        ensure!(
            edition.count == edition.rows.len() && edition.count <= MAX_ROWS,
            "invalid KEV record count"
        );
        // Keep publisher order for byte citations. Only search needs sorted rows.
        let mut ids = BTreeSet::new();
        for (i, row) in edition.rows.iter().enumerate() {
            row.validate()
                .with_context(|| format!("invalid KEV record {}", i + 1))?;
            ensure!(ids.insert(row.id()), "duplicate KEV ID {}", row.id());
        }
        Ok(edition)
    }

    pub fn lookup(&self, bytes: &[u8], cve: &str) -> Result<Option<(&Value, Value)>> {
        let Some(index) = self.rows.iter().position(|row| row.id() == cve) else {
            return Ok(None);
        };
        let row = &self.rows[index].0;
        let (offset, raw) = original_row(bytes, index)?;
        ensure!(
            serde_json::from_slice::<Row>(raw)?.0 == *row,
            "KEV citation mismatch"
        );
        let citation = json!({
            "id":cve, "offset":offset, "bytes":raw.len(), "sha256":crate::store::sha256_hex(raw)
        });
        Ok(Some((row, citation)))
    }
}

// Walk the validated envelope using Serde's byte offsets. A nested extension
// may itself contain a vulnerabilities array, and keys can use JSON escapes.
fn original_row(bytes: &[u8], index: usize) -> Result<(usize, &[u8])> {
    fn after(input: &[u8], token: u8) -> Result<&[u8]> {
        Ok(input
            .trim_ascii_start()
            .strip_prefix(&[token])
            .context("unexpected KEV delimiter")?
            .trim_ascii_start())
    }

    fn take<T: de::DeserializeOwned>(input: &mut &[u8]) -> Result<T> {
        let mut stream = serde_json::Deserializer::from_slice(input).into_iter::<T>();
        let value = stream.next().context("missing KEV value")??;
        *input = &input[stream.byte_offset()..];
        Ok(value)
    }

    let mut input = after(bytes, b'{')?;
    loop {
        let field = take::<String>(&mut input)?;
        input = after(input, b':')?;
        if field == "vulnerabilities" {
            break;
        }
        take::<de::IgnoredAny>(&mut input)?;
        input = after(input, b',')?;
    }
    input = after(input, b'[')?;
    for _ in 0..index {
        take::<de::IgnoredAny>(&mut input)?;
        input = after(input, b',')?;
    }
    let start = bytes.len() - input.len();
    take::<de::IgnoredAny>(&mut input)?;
    Ok((start, &bytes[start..bytes.len() - input.len()]))
}

#[cfg(test)]
mod tests {
    use super::*;

    const SAMPLE: &str = include_str!("../../tests/kev/sample.json");

    #[test]
    fn citations_use_original_bytes_in_publisher_order() -> Result<()> {
        let source = SAMPLE.replace(
            r#""vulnerabilities": ["#,
            r#""extra":{"vulnerabilities":[{"note":"雪 ] }"}]}, "vulnerabilit\u0069es": ["#,
        );
        let bytes = source.as_bytes();
        let catalog = Catalog::parse(bytes)?;
        let original: Value = serde_json::from_slice(bytes)?;
        let rows = original["vulnerabilities"].as_array().unwrap();
        assert_eq!(rows.len(), 3);
        assert!(rows[0]["cveID"].as_str() > rows[2]["cveID"].as_str());
        for expected in rows {
            let id = expected["cveID"].as_str().unwrap();
            let (record, citation) = catalog.lookup(bytes, id)?.unwrap();
            assert_eq!(record, expected);
            assert_eq!(citation["id"], id);
            let start = citation["offset"].as_u64().unwrap() as usize;
            let len = citation["bytes"].as_u64().unwrap() as usize;
            let raw = &bytes[start..start + len];
            assert_eq!((raw[0], raw[len - 1]), (b'{', b'}'));
            assert_eq!(serde_json::from_slice::<Value>(raw)?, *expected);
            assert_eq!(citation["sha256"], crate::store::sha256_hex(raw));
        }
        assert!(catalog.lookup(bytes, "CVE-2000-0000")?.is_none());
        Ok(())
    }

    #[test]
    fn identifier_and_date_boundaries() {
        assert!(valid_cve("CVE-2000-0000"));
        assert!(valid_cve("CVE-2000-1234567890123456789"));
        for id in [
            "CVE-2000-111",
            "CVE-2000-12345678901234567890",
            "CVE-000-1234",
            "cve-2000-1234",
            "CVE-2000-1234 ",
        ] {
            assert!(!valid_cve(id));
        }
        let mut edition: Value = serde_json::from_str(SAMPLE).unwrap();
        edition["vulnerabilities"][0]["dateAdded"] = json!("2024-02-29");
        assert!(Catalog::parse(&serde_json::to_vec(&edition).unwrap()).is_ok());
        for (field, value) in [
            ("dueDate", json!("2024-01-32")),
            ("dateAdded", json!("20240229")),
            ("dateAdded", json!("2026-W01-1")),
            ("notes", Value::Null),
            ("cwes", json!(["CWE-1", "unknown"])),
            ("vendorProject", json!(1)),
            ("extra", json!("a".repeat(MAX_ROW_BYTES))),
        ] {
            let mut invalid = edition.clone();
            invalid["vulnerabilities"][0][field] = value;
            assert!(
                Catalog::parse(&serde_json::to_vec(&invalid).unwrap()).is_err(),
                "{field}"
            );
        }
    }

    #[test]
    fn reject_ambiguous_editions() {
        for invalid in [
            SAMPLE.replacen("18T19:", "18X19:", 1),
            SAMPLE.replacen("{", r#"{"count":3,"#, 1),
            SAMPLE.replacen(r#""cveID":"#, r#""cveID":"CVE-2000-1111","cveID":"#, 1),
            SAMPLE.replace("CVE-2026-146888", "CVE-2026-152070"),
            r#"["1","2026-12-18T00:00:00Z",0,[]]"#.to_string(),
        ] {
            assert!(Catalog::parse(invalid.as_bytes()).is_err());
        }
    }
}
