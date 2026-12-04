//! Lossless encoding for ordinary stored SQLite columns in imported records.
use crate::store;
use anyhow::{Context, Result, ensure};
use base64::{Engine, engine::general_purpose::STANDARD};
use helix_db::{Client, dsl::prelude::*};
use rusqlite::{Row, types::ValueRef};
use serde_json::{Map, Value, json};

pub(super) const BATCH: usize = 16;

/// Present evaluative columns from the stored row, including imports created by earlier builds.
pub(super) fn source_assessments(
    fields: &Value,
    digest: &Value,
    table: &str,
    columns: &[&str],
) -> Result<Value> {
    let digest = digest.as_str().context("missing import source digest")?;
    let mut values = Map::new();
    for &column in columns {
        let raw = &fields[column];
        if raw.is_null() {
            continue;
        }
        // Keep the original tagged encoding for values without a finite JSON number.
        let value = match raw.get("sqlite_real_bits").and_then(Value::as_str) {
            Some(bits) => {
                let number = f64::from_bits(u64::from_str_radix(bits, 16)?);
                serde_json::Number::from_f64(number)
                    .map(Value::Number)
                    .unwrap_or_else(|| raw.clone())
            }
            None => raw.clone(),
        };
        values.insert(column.to_owned(), value);
    }
    Ok(
        json!({"attribution": {"kind": "source_record", "source_sha256": digest,
        "table": table, "record_id": fields["id"]}, "values": values}),
    )
}

pub(super) fn column_names(stmt: &rusqlite::Statement<'_>) -> Vec<String> {
    stmt.column_names().map(str::to_owned).collect()
}

pub(super) fn fields(row: &Row<'_>, names: &[String], kind: &str) -> Result<String> {
    let mut record = Map::new();
    let mut bytes = 0;
    for (i, name) in names.iter().enumerate() {
        let raw = row.get_ref(i)?;
        bytes += name.len()
            + match raw {
                ValueRef::Text(s) | ValueRef::Blob(s) => s.len(),
                _ => 8,
            };
        ensure!(
            bytes <= store::MAX_INLINE,
            "legacy {kind} exceeds the 1 MiB record limit"
        );
        let value = match raw {
            ValueRef::Null => Value::Null,
            ValueRef::Integer(n) => json!(n),
            ValueRef::Real(n) => json!({"sqlite_real_bits": format!("{:016x}", n.to_bits())}),
            ValueRef::Blob(b) => json!({"sqlite_blob_base64": STANDARD.encode(b)}),
            ValueRef::Text(b) => match std::str::from_utf8(b) {
                Ok(text) => json!(text),
                Err(_) => json!({"sqlite_text_base64": STANDARD.encode(b)}),
            },
        };
        record.insert(name.clone(), value);
    }
    let fields = serde_json::to_string(&record)?;
    ensure!(
        fields.len() <= store::MAX_INLINE,
        "legacy {kind} exceeds the 1 MiB record limit"
    );
    Ok(fields)
}

pub(super) async fn checkpoint(
    client: &Client,
    label: &'static str,
    after_key: &'static str,
    count_key: &'static str,
) -> Result<(String, i64)> {
    let result: Value = client
        .query(QueryRequest::read(
            read_batch()
                .var_as(
                    "header",
                    g().n_with_label("TinybrainEngagement")
                        .values(vec!["id", after_key, count_key]),
                )
                .var_as("total", g().n_with_label(label).count())
                .returning(["header", "total"]),
        ))
        .send()
        .await?;
    let [header]: [Value; 1] = serde_json::from_value(result["header"].clone())
        .context("missing or ambiguous engagement header")?;
    let total = result["total"].as_i64().context("invalid import count")?;
    match (header[after_key].as_str(), header[count_key].as_str()) {
        (None, None) if total == 0 => Ok((String::new(), 0)),
        (Some(after), Some(count))
            if !after.is_empty() && total > 0 && count.parse::<i64>()? == total =>
        {
            Ok((after.to_owned(), total))
        }
        _ => anyhow::bail!("{label} count differs from checkpoint"),
    }
}
