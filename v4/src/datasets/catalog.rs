//! Validate a complete local edition. External IDs and text are inert data.
use crate::store;
use anyhow::{Context, Result, ensure};
use serde::{Deserialize, Serialize, de};
use serde_json::Value;
use std::{
    collections::{BTreeMap, BTreeSet},
    marker::PhantomData,
};

pub(super) const MAX_BYTES: u64 = 4 * 1024 * 1024;
const MAX_RECORDS: usize = 10_000;
const MAX_LINKS: usize = 32;
const MAX_RECORD_BYTES: usize = 8192;

pub(super) struct Catalog {
    pub meta: Metadata,
    pub top10: Option<super::top10::Details>,
    pub csf: Option<super::csf::Details>,
    pub mapping: Option<super::mapping::Details>,
    pub stix: Option<super::stix::Details>,
    pub rss: Option<super::rss::Details>,
    pub cwe: Option<super::cwe::Details>,
    pub records: BTreeMap<String, Value>,
}

#[derive(Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub(super) struct Metadata {
    pub namespace: String,
    pub edition: String,
    pub license: String,
    pub kind: Option<String>,
    pub count: usize,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Edition {
    format: String,
    namespace: String,
    edition: String,
    license: String,
    records: Vec<Object<Record>>,
}

#[derive(Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
struct Record {
    id: String,
    kind: String,
    text: String,
    #[serde(default)]
    links: Vec<Object<Link>>,
}

#[derive(Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
struct Link {
    relation: String,
    target: String,
}

// Derived struct readers reject duplicate fields but also accept positional
// arrays. Require a map at every level, including each individual link.
#[derive(Serialize)]
#[serde(transparent)]
pub(super) struct Object<T>(pub(super) T);

impl<'de, T: Deserialize<'de>> Deserialize<'de> for Object<T> {
    fn deserialize<D: de::Deserializer<'de>>(d: D) -> Result<Self, D::Error> {
        struct Fields<T>(PhantomData<T>);
        impl<'de, T: Deserialize<'de>> de::Visitor<'de> for Fields<T> {
            type Value = Object<T>;

            fn expecting(&self, f: &mut std::fmt::Formatter) -> std::fmt::Result {
                f.write_str("a catalog object with named fields")
            }

            fn visit_map<A: de::MapAccess<'de>>(self, map: A) -> Result<Self::Value, A::Error> {
                T::deserialize(de::value::MapAccessDeserializer::new(map)).map(Object)
            }
        }
        d.deserialize_map(Fields(PhantomData))
    }
}

pub(super) fn valid_id(id: &str) -> bool {
    (1..=128).contains(&id.len())
        && id
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || b"._-:/".contains(&b))
}

impl Record {
    fn validate(&self) -> Result<()> {
        ensure!(valid_id(&self.id), "invalid record ID");
        store::validate_id(&self.kind).context("invalid record kind")?;
        ensure!(self.links.len() <= MAX_LINKS, "more than 32 links");
        let mut seen = BTreeSet::new();
        for Object(link) in &self.links {
            store::validate_id(&link.relation).context("invalid link relation")?;
            ensure!(valid_id(&link.target), "invalid link target");
            ensure!(
                seen.insert((&link.relation, &link.target)),
                "duplicate link"
            );
        }
        ensure!(
            self.text.len() <= MAX_RECORD_BYTES
                && serde_json::to_vec(self)?.len() <= MAX_RECORD_BYTES,
            "record exceeds 8192 bytes"
        );
        Ok(())
    }
}

pub(super) fn json_line(bytes: &[u8]) -> Result<Value> {
    let Object(record): Object<Record> =
        serde_json::from_slice(bytes).map_err(|e| super::json_error("catalog record", e))?;
    record.validate()?;
    Ok(serde_json::to_value(record)?)
}

impl Catalog {
    pub fn json(bytes: &[u8]) -> Result<Self> {
        Self::read_json(bytes, false)
    }

    pub(super) fn read_json(bytes: &[u8], cite: bool) -> Result<Self> {
        ensure!(bytes.len() as u64 <= MAX_BYTES, "catalog exceeds 4 MiB");
        let Object(input): Object<Edition> =
            serde_json::from_slice(bytes).map_err(|e| super::json_error("catalog JSON", e))?;
        ensure!(
            input.format == "tinybrain.catalog.v1",
            "unsupported catalog format"
        );
        let mut result = Self::empty(input.namespace, input.edition, input.license, None)?;
        ensure!(
            input.records.len() <= MAX_RECORDS,
            "more than 10000 records"
        );
        let slices = if cite {
            let raw = super::object_slices(bytes, &["records"])?;
            ensure!(
                raw.len() == input.records.len(),
                "catalog citation count mismatch"
            );
            Some(raw)
        } else {
            None
        };
        for (index, Object(record)) in input.records.into_iter().enumerate() {
            let raw = slices.as_ref().map(|all| all[index]);
            result.insert(record, raw.map(|raw| (bytes, raw)))?;
        }
        Ok(result)
    }

    pub fn lines(
        bytes: &[u8],
        namespace: &str,
        edition: &str,
        license: &str,
        kind: &str,
    ) -> Result<Self> {
        Self::read_lines(bytes, namespace, edition, license, kind, false)
    }

    pub(super) fn read_lines(
        bytes: &[u8],
        namespace: &str,
        edition: &str,
        license: &str,
        kind: &str,
        cite: bool,
    ) -> Result<Self> {
        ensure!(bytes.len() as u64 <= MAX_BYTES, "catalog exceeds 4 MiB");
        let input = std::str::from_utf8(bytes).context("expected UTF-8 lines")?;
        store::validate_id(kind).context("invalid line kind")?;
        let mut result = Self::empty(
            namespace.into(),
            edition.into(),
            license.into(),
            Some(kind.into()),
        )?;
        // Count identical literals separately so inserting an unrelated line
        // does not change the IDs of all later records.
        let mut occurrences = BTreeMap::new();
        for text in input.lines() {
            ensure!(result.meta.count < MAX_RECORDS, "more than 10000 records");
            let n = occurrences.entry(text).or_insert(0usize);
            *n += 1;
            result.insert(
                Record {
                    id: format!("{}.{n}", store::sha256_hex(text.as_bytes())),
                    kind: kind.into(),
                    text: text.into(),
                    links: Vec::new(),
                },
                cite.then_some((bytes, text.as_bytes())),
            )?;
        }
        Ok(result)
    }

    pub(super) fn empty(
        namespace: String,
        edition: String,
        license: String,
        kind: Option<String>,
    ) -> Result<Self> {
        store::validate_id(&namespace).context("invalid catalog namespace")?;
        ensure!(
            !edition.trim().is_empty() && edition.len() <= 128,
            "invalid catalog edition"
        );
        ensure!(
            !license.trim().is_empty() && license.len() <= 512,
            "invalid catalog license"
        );
        Ok(Self {
            meta: Metadata {
                namespace,
                edition,
                license,
                kind,
                count: 0,
            },
            mapping: None,
            top10: None,
            csf: None,
            stix: None,
            rss: None,
            cwe: None,
            records: BTreeMap::new(),
        })
    }

    fn insert(&mut self, record: Record, origin: Option<(&[u8], &[u8])>) -> Result<()> {
        let index = self.meta.count + 1;
        record
            .validate()
            .with_context(|| format!("invalid catalog record {index}"))?;
        let mut value = serde_json::to_value(&record)?;
        if let Some((bytes, raw)) = origin {
            value["citation"] = super::citation(bytes, raw, &record.id);
        }
        ensure!(
            self.records.insert(record.id, value).is_none(),
            "duplicate ID at record {index}"
        );
        self.meta.count = index;
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const JSON: &str = r#"{"format":"tinybrain.catalog.v1","namespace":"local","edition":"1","license":"Internal","records":[{"id":"A.1","kind":"control","text":"Review","links":[{"relation":"maps_to","target":"core:PR.AA-01"}]}]}"#;

    #[test]
    fn strict_named_records_and_links() {
        let edition = Catalog::json(JSON.as_bytes()).unwrap();
        assert_eq!(edition.meta.count, 1);
        assert_eq!(
            edition.records["A.1"]["links"][0]["target"],
            "core:PR.AA-01"
        );
        for invalid in [
            JSON.replace("v1", "v2"),
            JSON.replace(r#""id":"#, r#""extra":true,"id":"#),
            JSON.replace(r#""id":"#, r#""id":"B","id":"#),
            JSON.replace(r#""target":"#, r#""target":"B","target":"#),
            JSON.replace(
                r#"{"relation":"maps_to","target":"core:PR.AA-01"}"#,
                r#"["maps_to","core:PR.AA-01"]"#,
            ),
            JSON.replace(
                r#""records":["#,
                r#""records":[{"id":"A.1","text":"x","kind":"control"},"#,
            ),
            JSON.replace(
                r#""links":["#,
                r#""links":[{"target":"core:PR.AA-01","relation":"maps_to"},"#,
            ),
            JSON.replace("Review", &"a".repeat(MAX_RECORD_BYTES)),
        ] {
            assert!(Catalog::json(invalid.as_bytes()).is_err());
        }
    }

    #[test]
    fn literal_lines_keep_empty_and_repeated_values_across_reordering() {
        let read = |bytes: &[u8]| Catalog::lines(bytes, "local", "2", "Internal", "label");
        let left = read(b"# tag\r\n A \n\n A \r\n").unwrap();
        let right = read(b" A \n\n A \n# tag").unwrap();
        assert_eq!(left.meta.count, 4);
        assert_eq!(left.records, right.records);
        assert_eq!(
            left.records[&format!("{}.2", store::sha256_hex(b" A "))]["text"],
            " A "
        );
        assert_eq!(
            left.records[&format!("{}.1", store::sha256_hex(b""))]["text"],
            ""
        );
        assert!(read(&[0xff]).is_err());
        assert!(read(&vec![b'\n'; MAX_RECORDS + 1]).is_err());
    }
}
