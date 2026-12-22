//! A bounded, offline STIX 2.1 projection. Bundle contents are data, including
//! URLs, patterns and schema identifiers. Keep the original for every citation.
mod projection;

use super::{Catalog, Metadata, unique::Unique};
use crate::store;
use anyhow::{Context, Result, ensure};
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::collections::{BTreeMap, BTreeSet};
use time::{OffsetDateTime, format_description::well_known::Rfc3339};

pub(super) const PARSER: &str = "tinybrain.stix.v1";
pub(super) const MAX_BYTES: u64 = 64 * 1024 * 1024;
const MAX_OBJECTS: usize = 50_000;
const MAX_OBJECT_BYTES: usize = 8 * 1024 * 1024;
const MAX_REFERENCES: usize = 300_000;
// Immutable v1 metadata, from attack-stix-data v20.1 LICENSE.txt.
const LICENSE: &str = r#"The MITRE Corporation (MITRE) hereby grants you a non-exclusive, royalty-free license to use ATT&CK® for research, development, and commercial purposes. Any copy you make for such purposes is authorized provided that you reproduce MITRE's copyright designation and this license in any such copy.

"© 2026 The MITRE Corporation. This work is reproduced and distributed with the permission of The MITRE Corporation.""#;

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Envelope {
    id: String,
    #[serde(rename = "type")]
    kind: String,
    #[serde(rename = "objects")]
    _objects: [(); 0],
}

#[derive(Serialize, Default)]
pub(super) struct Details {
    bundle_id: String,
    objects: usize,
    counts: BTreeMap<String, usize>,
    revoked: usize,
    deprecated: usize,
    references: usize,
    unresolved_references: usize,
    #[serde(skip_serializing_if = "Option::is_none")]
    collection: Option<Value>,
}

fn name(s: &str) -> bool {
    (3..=90).contains(&s.len())
        && s.bytes()
            .all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'-')
        && !s.starts_with('-')
        && !s.ends_with('-')
        && !s.contains("--")
}

pub(super) fn identifier(id: &str) -> Result<&str> {
    let (kind, suffix) = id.split_once("--").context("invalid STIX identifier")?;
    ensure!(
        name(kind)
            && suffix.len() == 36
            && uuid::Uuid::try_parse(suffix)
                .is_ok_and(|u| u.get_variant() == uuid::Variant::RFC4122
                    && u.hyphenated().to_string() == suffix),
        "invalid STIX identifier"
    );
    Ok(kind)
}

fn timestamp(value: &Value) -> Result<OffsetDateTime> {
    // Compare instants, not strings. Reject excess precision rather than
    // collapsing two distinct versions onto the same nanosecond.
    let s = value.as_str().context("expected STIX timestamp")?;
    ensure!(
        s.ends_with('Z')
            && s.as_bytes().get(10) == Some(&b'T')
            && (24..=30).contains(&s.len())
            && s.as_bytes()[19] == b'.',
        "invalid STIX UTC timestamp"
    );
    OffsetDateTime::parse(s, &Rfc3339).context("invalid STIX timestamp")
}

fn required<'a>(object: &'a Value, field: &str) -> Result<&'a str> {
    object[field]
        .as_str()
        .filter(|v| !v.trim().is_empty())
        .with_context(|| format!("missing or invalid STIX {field}"))
}

// The only variable-size property of a 2.1 bundle is its objects array.
// Validate the entire envelope with the array emptied. Deserializing each
// original slice separately limits allocation and gives exact byte offsets.
fn envelope(bytes: &[u8]) -> Result<(String, usize, usize)> {
    ensure!(
        bytes.len() as u64 <= MAX_BYTES,
        "STIX bundle exceeds 64 MiB"
    );
    let open = bytes
        .iter()
        .position(|&b| b == b'[')
        .context("missing STIX objects")?;
    let end = bytes
        .iter()
        .rposition(|&b| b == b']')
        .context("missing STIX array end")?;
    ensure!(
        end > open
            && open + bytes.len() - end <= 16 * 1024
            && bytes.trim_ascii_start().starts_with(b"{"),
        "invalid STIX envelope"
    );
    let header = [&bytes[..=open], &bytes[end..]].concat();
    let bundle: Envelope =
        serde_json::from_slice(&header).map_err(|e| super::json_error("STIX envelope", e))?;
    ensure!(
        bundle.kind == "bundle" && identifier(&bundle.id)? == "bundle",
        "expected a STIX bundle"
    );
    Ok((bundle.id, open + 1, end))
}

fn skip_space(bytes: &[u8], pos: &mut usize) {
    while matches!(bytes.get(*pos), Some(b' ' | b'\r' | b'\n' | b'\t')) {
        *pos += 1;
    }
}

type Versions = BTreeMap<Option<OffsetDateTime>, Value>;
type Index = BTreeMap<String, Versions>;

struct Collection {
    id: String,
    domain: &'static str,
    edition: String,
    members: BTreeMap<String, OffsetDateTime>,
}

impl Collection {
    fn read(object: &Value) -> Result<Self> {
        let id = required(object, "id")?;
        let domain = match id {
            "x-mitre-collection--1f5f1533-f617-4ca8-9ab4-6a02367fa019" => "enterprise",
            "x-mitre-collection--90c00720-636b-4485-b342-8751d232bf09" => "ics",
            "x-mitre-collection--dac0d2d7-8653-445c-9bff-82f934c1e858" => "mobile",
            _ => anyhow::bail!("unknown ATT&CK collection, use explicit STIX metadata"),
        };
        let edition = required(object, "x_mitre_version")?;
        ensure!(
            edition.contains('.')
                && edition
                    .split('.')
                    .all(|v| !v.is_empty() && v.bytes().all(|b| b.is_ascii_digit())),
            "invalid ATT&CK edition"
        );
        let entries = object["x_mitre_contents"]
            .as_array()
            .filter(|v| !v.is_empty() && v.len() <= MAX_OBJECTS)
            .context("missing or oversized ATT&CK membership")?;
        let mut members = BTreeMap::new();
        for item in entries {
            let member = required(item, "object_ref")?;
            ensure!(member != id, "ATT&CK collection contains itself");
            let modified = timestamp(&item["object_modified"])?;
            ensure!(
                members.insert(member.to_owned(), modified).is_none(),
                "duplicate ATT&CK member"
            );
        }
        Ok(Self {
            id: id.into(),
            domain,
            edition: edition.into(),
            members,
        })
    }

    fn check(self, index: &Index, details: &mut Details) -> Result<Catalog> {
        // A published domain is one version of each member. Markings and
        // the collection itself are outside the versioned membership list.
        ensure!(
            index.len() == details.objects,
            "multiple versions in ATT&CK edition"
        );
        for (id, version) in &self.members {
            ensure!(
                index
                    .get(id)
                    .is_some_and(|vs| vs.contains_key(&Some(*version))),
                "missing or mismatched ATT&CK member version"
            );
        }
        ensure!(
            index.keys().all(|id| id == &self.id
                || id.starts_with("marking-definition--")
                || self.members.contains_key(id)),
            "object outside ATT&CK collection"
        );
        details.references += self.members.len();
        details.collection =
            Some(json!({"id":self.id,"domain":self.domain,"members":self.members.len()}));
        Catalog::empty(
            format!("mitre.attack.{}", self.domain),
            self.edition,
            LICENSE.into(),
            Some("attack".into()),
        )
    }
}

fn resolve(row: &mut Value, ids: &BTreeSet<String>, details: &mut Details) -> Result<()> {
    for link in row["links"].as_array_mut().context("missing STIX links")? {
        for key in ["source", "target"] {
            if let Some(id) = link[key].as_str() {
                let present = ids.contains(id);
                details.references += 1;
                details.unresolved_references += usize::from(!present);
                link[format!("{key}_present")] = json!(present);
            }
        }
    }
    Ok(())
}

pub(super) fn parse(bytes: &[u8], custom: Option<Metadata>) -> Result<Catalog> {
    let (bundle_id, mut pos, end) = envelope(bytes)?;
    let mut details = Details {
        bundle_id,
        ..Details::default()
    };
    let mut index = Index::new();
    let mut collection = None;
    let mut projected = 0usize;
    let mut links = 0usize;
    loop {
        skip_space(bytes, &mut pos);
        ensure!(details.objects < MAX_OBJECTS, "too many STIX objects");
        let i = details.objects + 1;
        ensure!(pos < end && bytes[pos] == b'{', "expected STIX object {i}");
        let mut stream =
            serde_json::Deserializer::from_slice(&bytes[pos..end.min(pos + MAX_OBJECT_BYTES)])
                .into_iter::<Unique>();
        let Unique(object) = stream
            .next()
            .context("missing STIX object")?
            .map_err(|e| super::json_error("STIX object (8 MiB limit)", e))
            .with_context(|| format!("object {i} at offset {pos}"))?;
        let size = stream.byte_offset();
        let is_collection = custom.is_none() && object["type"] == "x-mitre-collection";
        if is_collection {
            ensure!(collection.is_none(), "multiple ATT&CK collections");
            collection = Some(Collection::read(&object)?);
        }
        let (version, mut row) = projection::project(&object, is_collection)
            .with_context(|| format!("invalid STIX object {i} at offset {pos}"))?;
        let id = required(&object, "id")?;
        row["citation"] = json!({"id":id,"offset":pos,"bytes":size,"sha256":store::sha256_hex(&bytes[pos..pos+size])});
        let len = serde_json::to_vec(&row)?.len();
        projected += len;
        links += row["links"].as_array().context("missing STIX links")?.len();
        ensure!(
            len <= 64 * 1024 && projected <= 128 * 1024 * 1024 && links <= MAX_REFERENCES,
            "STIX projection limit exceeded at object {i}"
        );
        *details
            .counts
            .entry(required(&object, "type")?.to_owned())
            .or_default() += 1;
        details.objects += 1;
        details.revoked += usize::from(row["revoked"] == true);
        details.deprecated += usize::from(row["x_mitre_deprecated"] == true);
        let versions = index.entry(id.to_owned()).or_default();
        ensure!(
            versions.len() < 64 && versions.insert(version, row).is_none(),
            "duplicate or excessive STIX versions at object {i}"
        );
        pos += size;
        skip_space(bytes, &mut pos);
        if pos == end {
            break;
        }
        ensure!(
            pos < end && bytes[pos] == b',',
            "expected separator after STIX object {i}"
        );
        pos += 1;
    }
    let mut catalog = match custom {
        Some(meta) => Catalog::empty(meta.namespace, meta.edition, meta.license, None)?,
        None => collection
            .context("expected one ATT&CK collection")?
            .check(&index, &mut details)?,
    };
    let ids: BTreeSet<_> = index.keys().cloned().collect();
    for (id, versions) in index {
        let unversioned = versions.contains_key(&None);
        let mut ordered = versions.into_values().collect::<Vec<_>>();
        let mut latest = ordered.pop().context("missing STIX version")?;
        resolve(&mut latest, &ids, &mut details)?;
        for prior in &mut ordered {
            ensure!(
                !unversioned
                    && timestamp(&prior["created"])? == timestamp(&latest["created"])?
                    && prior["revoked"] == false,
                "conflicting STIX history or change after revocation"
            );
            resolve(prior, &ids, &mut details)?;
        }
        if !ordered.is_empty() {
            latest["previous_versions"] = Value::Array(ordered);
            ensure!(
                serde_json::to_vec(&latest)?.len() <= 128 * 1024,
                "STIX history exceeds 128 KiB"
            );
        }
        catalog.records.insert(id, latest);
    }
    ensure!(
        details.references <= MAX_REFERENCES,
        "too many STIX references"
    );
    catalog.meta.count = catalog.records.len();
    catalog.stix = Some(details);
    Ok(catalog)
}

#[cfg(test)]
mod tests;
