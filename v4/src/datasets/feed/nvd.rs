//! A bounded projection of one NVD 2.0 vulnerabilities[] entry. The feed
//! reader bounds each raw row. The original remains the source for fields
//! outside this view, including configurations, translations and URLs.
use super::stream::valid_timestamp;
use crate::kev::catalog::valid_cve;
use anyhow::{Context, Result, ensure};
use serde::{Deserialize, de};
use serde_json::{Map, Value, json};
use std::collections::BTreeSet;

const MAX_OUTPUT: usize = 64 * 1024;

// Value's ordinary deserializer silently keeps the last duplicate key. Check
// decoded names at every depth, including inside arrays and extension data.
struct Unique(Value);

impl<'de> Deserialize<'de> for Unique {
    fn deserialize<D: de::Deserializer<'de>>(d: D) -> Result<Self, D::Error> {
        struct Visitor;
        impl<'de> de::Visitor<'de> for Visitor {
            type Value = Unique;
            fn expecting(&self, f: &mut std::fmt::Formatter) -> std::fmt::Result {
                f.write_str("JSON with unique object fields")
            }
            fn visit_map<A: de::MapAccess<'de>>(self, mut map: A) -> Result<Unique, A::Error> {
                let mut fields = Map::new();
                while let Some(key) = map.next_key::<String>()? {
                    if fields.contains_key(&key) {
                        return Err(de::Error::custom("duplicate NVD field"));
                    }
                    fields.insert(key, map.next_value::<Unique>()?.0);
                }
                Ok(Unique(Value::Object(fields)))
            }
            fn visit_seq<A: de::SeqAccess<'de>>(self, mut seq: A) -> Result<Unique, A::Error> {
                let mut values = Vec::new();
                while let Some(Unique(value)) = seq.next_element()? {
                    values.push(value);
                }
                Ok(Unique(Value::Array(values)))
            }
            fn visit_str<E>(self, s: &str) -> Result<Unique, E> {
                Ok(Unique(s.into()))
            }
            fn visit_bool<E>(self, b: bool) -> Result<Unique, E> {
                Ok(Unique(b.into()))
            }
            fn visit_unit<E>(self) -> Result<Unique, E> {
                Ok(Unique(Value::Null))
            }
            fn visit_i64<E>(self, n: i64) -> Result<Unique, E> {
                Ok(Unique(n.into()))
            }
            fn visit_u64<E>(self, n: u64) -> Result<Unique, E> {
                Ok(Unique(n.into()))
            }
            fn visit_f64<E>(self, n: f64) -> Result<Unique, E> {
                Ok(Unique(n.into()))
            }
        }
        d.deserialize_any(Visitor)
    }
}

fn field<'a>(row: &'a Value, name: &str) -> Result<&'a str> {
    row[name]
        .as_str()
        .filter(|s| !s.trim().is_empty() && s.len() <= 1024)
        .with_context(|| format!("invalid NVD {name}"))
}

fn optional<'a>(row: &'a Value, name: &str) -> Result<Option<&'a str>> {
    row.get(name).map(|_| field(row, name)).transpose()
}

fn array<'a>(row: &'a Value, name: &str, max: usize) -> Result<&'a [Value]> {
    row[name]
        .as_array()
        .filter(|items| items.len() <= max)
        .map(Vec::as_slice)
        .with_context(|| format!("invalid NVD {name}"))
}

fn description(entry: &Value) -> Result<(&str, &str)> {
    let lang = field(entry, "lang")?;
    let text = entry["value"].as_str().context("invalid NVD description")?;
    ensure!(text.len() <= MAX_OUTPUT, "NVD description exceeds 64 KiB");
    Ok((lang, text))
}

fn cvss(cve: &Value) -> Result<Vec<Value>> {
    let mut scores = Vec::new();
    let Some(metrics) = cve.get("metrics") else {
        return Ok(scores);
    };
    ensure!(metrics.is_object(), "invalid NVD metrics");
    for (key, version) in [
        ("cvssMetricV2", "2.0"),
        ("cvssMetricV30", "3.0"),
        ("cvssMetricV31", "3.1"),
        ("cvssMetricV40", "4.0"),
    ] {
        if metrics.get(key).is_none() {
            continue;
        }
        for metric in array(metrics, key, 128)? {
            let data = &metric["cvssData"];
            ensure!(
                field(data, "version")? == version,
                "mismatched NVD {key} version"
            );
            let vector = field(data, "vectorString")?;
            // NVD's v2 vectors omit the version prefix. Preserve the supplied
            // vector and score together. Do not recalculate or rank sources.
            let body = if version == "2.0" {
                vector
            } else {
                vector
                    .strip_prefix(&format!("CVSS:{version}/"))
                    .context("mismatched NVD vector version")?
            };
            ensure!(
                body.split('/')
                    .all(|pair| pair.split_once(':').is_some_and(|(k, v)| {
                        !k.is_empty()
                            && !v.is_empty()
                            && k != "CVSS"
                            && k.bytes()
                                .chain(v.bytes())
                                .all(|b| b.is_ascii_alphanumeric())
                    })),
                "invalid NVD CVSS vector"
            );
            let score = &data["baseScore"];
            ensure!(
                score.as_f64().is_some_and(|s| (0.0..=10.0).contains(&s)),
                "invalid NVD baseScore"
            );
            let severity = optional(if version == "2.0" { metric } else { data }, "baseSeverity")?;
            let role = field(metric, "type")?;
            ensure!(
                matches!(role, "Primary" | "Secondary"),
                "invalid NVD CVSS type"
            );
            scores.push(json!({
                "source": field(metric, "source")?, "type": role, "version": version,
                "vector":vector, "base_score": score, "base_severity": severity
            }));
        }
    }
    Ok(scores)
}

fn weaknesses(cve: &Value) -> Result<Vec<Value>> {
    let mut claims = Vec::new();
    if cve.get("weaknesses").is_some() {
        for assertion in array(cve, "weaknesses", 256)? {
            let source = field(assertion, "source")?;
            let role = field(assertion, "type")?;
            for item in array(assertion, "description", 256)? {
                let (_, target) = description(item)?;
                // NVD-CWE-noinfo, NVD-CWE-Other and prose are not identifiers.
                if target
                    .strip_prefix("CWE-")
                    .is_some_and(|n| !n.is_empty() && n.bytes().all(|b| b.is_ascii_digit()))
                {
                    ensure!(
                        target.len() <= 128 && claims.len() < 256,
                        "NVD CWE references exceed limits"
                    );
                    claims.push(json!({"source":source,"type":role,"target":target}));
                }
            }
        }
    }
    Ok(claims)
}

pub(super) fn parse(bytes: &[u8]) -> Result<Value> {
    let Unique(wrapper) =
        serde_json::from_slice(bytes).map_err(|e| super::super::json_error("NVD JSON", e))?;
    ensure!(
        wrapper
            .as_object()
            .is_some_and(|o| o.len() == 1 && o.contains_key("cve")),
        "expected an NVD cve wrapper"
    );
    let cve = &wrapper["cve"];
    let id = field(cve, "id")?;
    ensure!(valid_cve(id), "invalid NVD CVE ID");
    let published = field(cve, "published")?;
    let modified = field(cve, "lastModified")?;
    ensure!(
        valid_timestamp(published) && valid_timestamp(modified),
        "invalid NVD timestamp"
    );
    let descriptions = array(cve, "descriptions", 256)?;
    ensure!(!descriptions.is_empty(), "missing NVD descriptions");
    let mut english = None;
    for entry in descriptions {
        let (lang, text) = description(entry)?;
        if lang.eq_ignore_ascii_case("en") {
            english.get_or_insert(text);
        }
    }
    for item in array(cve, "references", 65536)? {
        ensure!(
            item["url"].as_str().is_some_and(|s| !s.trim().is_empty()),
            "invalid NVD reference"
        );
    }
    let claims = weaknesses(cve)?;
    let targets = claims
        .iter()
        .filter_map(|c| c["target"].as_str())
        .collect::<BTreeSet<_>>();
    let links = targets
        .into_iter()
        .map(|target| json!({"relation":"references_cwe","target":target}))
        .collect::<Vec<_>>();
    let record = json!({
        "id":id, "kind":"cve", "text":english.unwrap_or_default(), "links":links,
        "source_identifier": optional(cve,"sourceIdentifier")?,
        "vuln_status":optional(cve,"vulnStatus")?,
        "published":published, "last_modified":modified,
        "cvss":cvss(cve)?, "weaknesses":claims,
    });
    ensure!(
        serde_json::to_vec(&record)?.len() <= MAX_OUTPUT,
        "NVD projection exceeds 64 KiB"
    );
    Ok(record)
}

#[cfg(test)]
mod tests {
    use super::*;

    const ROW: &str = r#"{"cve":{"id":"CVE-2002-1234","published":"2002-01-02T00:00:00.000","lastModified":"2026-01-01T00:00:00Z","references":[],"descriptions":[{"lang":"es","value":"ejemplo"}]}}"#;

    fn project(row: &Value) -> Result<Value> {
        parse(&serde_json::to_vec(row)?)
    }

    #[test]
    fn keeps_rejected_records_and_only_explicit_attributed_links() {
        let mut row: Value = serde_json::from_str(ROW).unwrap();
        let plain = project(&row).unwrap();
        assert_eq!(plain["text"], "");
        assert_eq!(plain["cvss"], json!([]));
        assert!(plain["source_identifier"].is_null());
        row["cve"]["vulnStatus"] = json!("Rejected");
        row["cve"]["sourceIdentifier"] = json!("example.org");
        row["cve"]["descriptions"] = json!([{"lang":"en","value":"Previously cited CWE-88"}]);
        row["cve"]["weaknesses"] = json!([
            {"source":"one","type":"Primary","description":[{"lang":"en","value":"CWE-20"},{"lang":"en","value":"NVD-CWE-Other"}]},
            {"source":"two","type":"Secondary","description":[{"lang":"en","value":"CWE-20"},{"lang":"en","value":"CWE-21 and CWE-22"}]}
        ]);
        let record = project(&row).unwrap();
        assert_eq!(record["vuln_status"], "Rejected");
        assert_eq!(record["source_identifier"], "example.org");
        assert_eq!(record["text"], "Previously cited CWE-88");
        assert_eq!(
            record["links"],
            json!([{"relation":"references_cwe","target":"CWE-20"}])
        );
        assert_eq!(record["weaknesses"][0]["source"], "one");
        assert_eq!(record["weaknesses"][1]["source"], "two");
    }

    #[test]
    fn preserves_versions_and_separate_cvss_sources() {
        let mut row: Value = serde_json::from_str(ROW).unwrap();
        for (key, version, vector) in [
            ("cvssMetricV2", "2.0", "AV:N/AC:L/Au:N/C:N/I:N/A:N"),
            (
                "cvssMetricV30",
                "3.0",
                "CVSS:3.0/AV:N/AC:L/PR:N/UI:N/S:U/C:N/I:N/A:N",
            ),
            (
                "cvssMetricV31",
                "3.1",
                "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:N/I:N/A:N",
            ),
            (
                "cvssMetricV40",
                "4.0",
                "CVSS:4.0/AV:N/AC:L/AT:N/PR:N/UI:N/VC:N/VI:N/VA:N/SC:N/SI:N/SA:N",
            ),
        ] {
            let mut metric = json!({"source":"one","type":"Primary","cvssData":{
                "version":version,"vectorString":vector,"baseScore":0.0
            }});
            if version == "2.0" {
                metric["baseSeverity"] = json!("LOW");
            } else {
                metric["cvssData"]["baseSeverity"] = json!("NONE");
            }
            let mut second = metric.clone();
            second["source"] = json!("two");
            second["type"] = json!("Secondary");
            row["cve"]["metrics"] = json!({(key): [metric,second]});
            let record = project(&row).unwrap();
            let scores = &record["cvss"];
            assert_eq!(scores[0]["version"], version);
            assert_eq!(scores[0]["vector"], vector);
            assert_eq!(
                scores[0]["base_severity"],
                if version == "2.0" { "LOW" } else { "NONE" }
            );
            assert_eq!(scores[1]["source"], "two");
            assert_eq!(scores[1]["type"], "Secondary");
            for (field, value) in [
                ("version", json!("5.0")),
                ("baseScore", json!(11)),
                ("vectorString", json!("CVSS:5.0/AV:N")),
            ] {
                let mut invalid = row.clone();
                invalid["cve"]["metrics"][key][0]["cvssData"][field] = value;
                assert!(project(&invalid).is_err());
            }
        }
    }

    #[test]
    fn rejects_duplicate_fields_invalid_dates_and_unbounded_projections() {
        for invalid in [
            ROW.replace(r#""cve":"#, r#""cve":{},"cve":"#),
            ROW.replace(r#""id":"#, r#""\u0069d":"CVE-2002-1235","id":"#),
            ROW.replace(r#""lang":"#, r#""lang":"en","lang":"#),
            ROW.replace("2002-01-02", "2002-02-30"),
            ROW.replace("1234", "123"),
            ROW.replace("[]", "[{}]"),
            ROW.replace("ejemplo", &"a".repeat(MAX_OUTPUT + 1)),
            ROW.replace(
                r#""es","value":"ejemplo""#,
                &format!(r#""en","value":"{}""#, "é".repeat(MAX_OUTPUT / 2)),
            ),
        ] {
            assert!(parse(invalid.as_bytes()).is_err());
        }
    }
}
