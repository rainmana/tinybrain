//! Locate exact object bytes in a previously validated JSON document. The typed
//! readers already checked the entire document, including duplicate fields.
//! Walk decoded object keys with serde so that formatting, escapes, and bracket
//! characters inside strings cannot alter the location of a record.
use crate::store;
use anyhow::{Context, Result, ensure};
use serde::de::{DeserializeOwned, IgnoredAny};
use serde_json::{Value, json};

fn read<T: DeserializeOwned>(input: &mut &[u8]) -> Result<T> {
    let mut stream = serde_json::Deserializer::from_slice(input).into_iter::<T>();
    let value = stream
        .next()
        .context("missing JSON value")?
        .map_err(|e| super::json_error("cited JSON", e))?;
    *input = input[stream.byte_offset()..].trim_ascii_start();
    Ok(value)
}

fn consume(input: &mut &[u8], byte: u8) -> Result<()> {
    *input = input
        .strip_prefix(&[byte])
        .context("unexpected JSON structure")?
        .trim_ascii_start();
    Ok(())
}

pub(super) fn object_slices<'a>(bytes: &'a [u8], path: &[&str]) -> Result<Vec<&'a [u8]>> {
    let mut rest = bytes.trim_ascii_start();
    for key in path {
        consume(&mut rest, b'{')?;
        loop {
            let field: String = read(&mut rest)?;
            consume(&mut rest, b':')?;
            if &field == key {
                break;
            }
            read::<IgnoredAny>(&mut rest)?;
            consume(&mut rest, b',')?;
        }
    }
    consume(&mut rest, b'[')?;
    let mut slices = Vec::new();
    while !rest.starts_with(b"]") {
        if !slices.is_empty() {
            consume(&mut rest, b',')?;
        }
        ensure!(rest.starts_with(b"{"), "expected a JSON object");
        let start = rest;
        read::<IgnoredAny>(&mut rest)?;
        slices.push(start[..start.len() - rest.len()].trim_ascii_end());
    }
    Ok(slices)
}

pub(super) fn citation(bytes: &[u8], raw: &[u8], id: &str) -> Value {
    let offset = raw.as_ptr().addr() - bytes.as_ptr().addr();
    json!({"id":id,"offset":offset,"bytes":raw.len(),"sha256":store::sha256_hex(raw)})
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn nested_path_with_escaped_keys_and_deceptive_strings() -> Result<()> {
        let data = br#" {"x":[{"list":[{}]}],"r\u006fot": {
          "note":"\"] [}, {", "list" : [ {"key": "}"}  , {"key":"}"} ] }}"#;
        let values = object_slices(data, &["root", "list"])?;
        assert_eq!(
            values,
            [br#"{"key": "}"}"#.as_slice(), br#"{"key":"}"}"#.as_slice()]
        );
        for raw in values {
            let offset = citation(data, raw, "a")["offset"].as_u64().unwrap() as usize;
            assert_eq!(&data[offset..offset + raw.len()], raw);
        }
        Ok(())
    }
}
