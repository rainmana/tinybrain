//! NIST CSF 2.0 Reference Tool's csf-export.json, with no external documents.
//! A withdrawal reference is only a pointer. The same ID can also appear as
//! a full outcome. Keep both citations without treating the pointer as text.
use super::{
    Catalog,
    catalog::{MAX_BYTES, Object},
    citation, object_slices,
};
use anyhow::{Context, Result, ensure};
use serde::{Deserialize, Deserializer, Serialize};
use serde_json::{Value, json};
use std::collections::{BTreeMap, BTreeSet, VecDeque};

pub(super) const PARSER: &str = "tinybrain.csf.v1";
const DOC: &str = "CSF_2_0_0";
const LICENSE: &str = "NIST CSF 2.0, https://doi.org/10.6028/NIST.CSWP.29. Reprinted courtesy of the National Institute of Standards and Technology, U.S. Department of Commerce. Check applicable rights before sharing. https://www.nist.gov/copyrights-disclaimers";
// CSWP 29 Appendix A, identifiers only. A filtered export may omit a withdrawal
// reason. Its absence cannot establish that a legacy identifier is active.
const CORE: &str = include_str!("csf-2.0-ids.txt");

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Export {
    response: Object<Response>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Response {
    #[serde(rename = "requestType")]
    request_type: u8,
    elements: Object<Payload>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Payload {
    documents: Vec<Object<Document>>,
    elements: Vec<Object<Element>>,
    relationship_types: Vec<Object<RelationType>>,
    relationships: Vec<Object<Projection>>,
}

#[derive(Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
struct Document {
    doc_identifier: String,
    name: String,
    version: String,
    website: String,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct RelationType {
    relationship_identifier: String,
    description: String,
}

// The publisher omits text for reference-only occurrences. JSON null is not a string.
fn present<'de, D: Deserializer<'de>>(d: D) -> Result<Option<String>, D::Error> {
    String::deserialize(d).map(Some)
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Element {
    doc_identifier: String,
    element_identifier: String,
    element_type: String,
    title: String,
    #[serde(default, deserialize_with = "present")]
    text: Option<String>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Projection {
    source_doc_identifier: String,
    dest_doc_identifier: String,
    provenance_doc_identifier: String,
    relationship_identifier: String,
    source_element_identifier: String,
    dest_element_identifier: String,
}

#[derive(Serialize, Default)]
pub(super) struct Details {
    document: Value,
    functions: usize,
    categories: usize,
    subcategories: usize,
    implementation_examples: usize,
    withdrawn: usize,
    projections: usize,
    party_links: usize,
    withdrawal_references: usize,
    missing_references: usize,
}

fn category(id: &str) -> bool {
    id.len() == 5
        && id.split_once('.').is_some_and(|(f, c)| {
            matches!(f, "GV" | "ID" | "PR" | "DE" | "RS" | "RC")
                && c.len() == 2
                && c.bytes().all(|b| b.is_ascii_uppercase())
        })
}

fn subcategory(id: &str) -> bool {
    id.split_once('-').is_some_and(|(head, n)| {
        category(head) && n.len() == 2 && n != "00" && n.bytes().all(|b| b.is_ascii_digit())
    })
}

fn parent<'a>(id: &'a str, kind: &str) -> Result<Option<&'a str>> {
    let p = match kind {
        "function" if matches!(id, "GV" | "ID" | "PR" | "DE" | "RS" | "RC") => return Ok(None),
        "category" if category(id) => id.split_once('.').map(|v| v.0),
        "subcategory" if subcategory(id) => id.split_once('-').map(|v| v.0),
        "implementation_example" => id.rsplit_once('.').and_then(|(s, n)| {
            (subcategory(s) && n.len() == 3 && n != "000" && n.bytes().all(|b| b.is_ascii_digit()))
                .then_some(s)
        }),
        _ => None,
    };
    Ok(Some(p.context("invalid CSF element ID or type")?))
}

#[derive(Default)]
struct Index {
    rows: BTreeMap<String, Value>,
    parents: BTreeMap<String, String>,
    reasons: BTreeMap<String, Value>,
    // Duplicate markers and pointers have distinct locations in the source.
    markers: BTreeMap<String, VecDeque<Value>>,
    references: BTreeMap<String, VecDeque<Value>>,
    details: Details,
}

// A projection identifies only the destination ID, never an occurrence.
// Accept repeated pointers only when any assignment to their edges preserves
// the cited bytes. Otherwise a reorder could look like a content change.
fn repeat(queue: &mut VecDeque<Value>, citation: Value) -> Result<()> {
    ensure!(
        queue
            .front()
            .is_none_or(|first| first["sha256"] == citation["sha256"]),
        "ambiguous repeated CSF marker or withdrawal reference"
    );
    queue.push_back(citation);
    Ok(())
}

impl Index {
    fn element(&mut self, item: Element, bytes: &[u8], raw: &[u8]) -> Result<()> {
        let Element {
            doc_identifier,
            element_identifier: id,
            element_type: kind,
            title,
            text,
        } = item;
        ensure!(
            doc_identifier == DOC
                && raw.len() <= 16 * 1024
                && title.len() <= 512
                && text.as_ref().is_none_or(|v| v.len() <= 8192),
            "invalid CSF element or size"
        );
        let cite = citation(bytes, raw, &id);
        if kind == "party" {
            ensure!(
                matches!(
                    (id.as_str(), title.as_str(), text.as_deref()),
                    ("first", "1st", Some("1st Party Risk"))
                        | ("third", "3rd", Some("3rd Party Risk"))
                ),
                "invalid CSF party marker"
            );
            return repeat(self.markers.entry(id).or_default(), cite);
        }
        if kind == "withdraw_reason" {
            let target = id.strip_prefix("WR-").context("invalid withdrawal ID")?;
            ensure!(
                category(target) || subcategory(target),
                "invalid withdrawal subject"
            );
            let text = text
                .filter(|s| !s.trim().is_empty())
                .context("missing withdrawal reason")?;
            let reason = json!({"id":id,"text":text,"citation":cite});
            ensure!(
                self.reasons.insert(target.into(), reason).is_none(),
                "duplicate CSF withdrawal reason"
            );
            return Ok(());
        }
        let expected = parent(&id, &kind)?;
        let Some(text) = text else {
            ensure!(
                matches!(kind.as_str(), "category" | "subcategory"),
                "invalid CSF reference"
            );
            return repeat(self.references.entry(id).or_default(), cite);
        };
        ensure!(
            kind == "subcategory" || !title.trim().is_empty(),
            "empty CSF title"
        );
        ensure!(
            kind == "category" || !text.trim().is_empty(),
            "empty CSF description"
        );
        if let Some(p) = expected {
            self.parents.insert(id.clone(), p.to_owned());
        }
        match kind.as_str() {
            "function" => self.details.functions += 1,
            "category" => self.details.categories += 1,
            "subcategory" => self.details.subcategories += 1,
            "implementation_example" => self.details.implementation_examples += 1,
            _ => unreachable!(),
        }
        let row = json!({"id":id,"kind":kind,"title":title,"text":text,"links":[],"citation":cite});
        ensure!(
            self.rows.insert(id, row).is_none(),
            "duplicate CSF definition"
        );
        Ok(())
    }

    fn statuses(&mut self) -> Result<()> {
        let active: BTreeSet<_> = CORE.lines().collect();
        for (id, row) in &mut self.rows {
            let current = active.contains(id.as_str()) || row["kind"] == "implementation_example";
            if self.reasons.contains_key(id) {
                ensure!(!current, "active Core ID has a withdrawal reason");
                row["status"] = json!("withdrawn");
                self.details.withdrawn += 1;
            } else {
                ensure!(
                    current && row["text"].as_str().is_some_and(|s| !s.trim().is_empty()),
                    "unknown CSF definition or missing withdrawal reason"
                );
                row["status"] = json!("active");
            }
        }
        Ok(())
    }

    fn project(&mut self, edge: Projection, bytes: &[u8], raw: &[u8]) -> Result<()> {
        ensure!(
            edge.source_doc_identifier == DOC
                && edge.dest_doc_identifier == DOC
                && edge.provenance_doc_identifier == DOC
                && edge.relationship_identifier == "projection",
            "expected a Core projection without external references"
        );
        let src = &edge.source_element_identifier;
        let dst = &edge.dest_element_identifier;
        let cite = citation(bytes, raw, dst);
        let (subject, link) = if let Some(owner) = src.strip_prefix("WR-") {
            let pointer = self
                .references
                .get_mut(dst)
                .and_then(VecDeque::pop_front)
                .context("missing withdrawal reference")?;
            ensure!(
                self.rows
                    .get(owner)
                    .is_some_and(|r| r["status"] == "withdrawn"),
                "unknown withdrawal subject"
            );
            let present = self.rows.contains_key(dst);
            self.details.withdrawal_references += 1;
            self.details.missing_references += usize::from(!present);
            (
                owner,
                json!({"relation":"withdrawal_reference","target":dst,"target_present":present,"citation":cite,"element_citation":pointer}),
            )
        } else if let Some(owner) = dst.strip_prefix("WR-") {
            ensure!(src == owner, "mismatched withdrawal subject");
            let mut reason = self
                .reasons
                .remove(owner)
                .context("missing or repeated withdrawal reason")?;
            reason["projection"] = cite;
            self.rows
                .get_mut(owner)
                .context("missing withdrawn record")?["withdrawal"] = reason;
            return Ok(());
        } else if matches!(dst.as_str(), "first" | "third") {
            let marker = self
                .markers
                .get_mut(dst)
                .and_then(VecDeque::pop_front)
                .context("missing party marker")?;
            ensure!(
                self.rows
                    .get(src)
                    .is_some_and(|r| r["kind"] == "subcategory" && r["status"] == "active"),
                "invalid party subject"
            );
            self.details.party_links += 1;
            (
                src.as_str(),
                json!({"relation":"party","target":dst,"citation":cite,"element_citation":marker}),
            )
        } else {
            ensure!(
                self.parents.remove(dst).as_ref() == Some(src),
                "missing, duplicate or inconsistent CSF hierarchy"
            );
            let parent = self.rows.get(src).context("missing CSF parent")?;
            ensure!(
                parent["status"] == "active" || self.rows[dst]["status"] == "withdrawn",
                "active element under withdrawn parent"
            );
            (
                dst.as_str(),
                json!({"relation":"parent","target":src,"citation":cite}),
            )
        };
        let row = self
            .rows
            .get_mut(subject)
            .context("unknown projection subject")?;
        let links = row["links"].as_array_mut().context("missing CSF links")?;
        ensure!(
            links.len() < 32
                && !links
                    .iter()
                    .any(|l| l["target"] == link["target"] && l["relation"] == link["relation"]),
            "duplicate or excessive CSF links"
        );
        links.push(link);
        Ok(())
    }

    fn finish(mut self, filters: String) -> Result<Catalog> {
        ensure!(
            self.details.functions > 0
                && self.parents.is_empty()
                && self.reasons.is_empty()
                && self
                    .markers
                    .values()
                    .chain(self.references.values())
                    .all(VecDeque::is_empty),
            "missing or incomplete CSF projections"
        );
        for row in self.rows.values_mut() {
            row["links"]
                .as_array_mut()
                .context("missing links")?
                .sort_unstable_by(|a, b| a["target"].as_str().cmp(&b["target"].as_str()));
            ensure!(
                serde_json::to_vec(&row)?.len() <= 32 * 1024,
                "CSF record exceeds 32 KiB"
            );
        }
        // Keep the declared selection in the existing optional metadata slot
        // so older builds can still list acquisitions and recover the original.
        let mut catalog = Catalog::empty(
            "nist.csf".into(),
            "2.0".into(),
            LICENSE.into(),
            Some(filters),
        )?;
        catalog.meta.count = self.rows.len();
        catalog.records = self.rows;
        catalog.csf = Some(self.details);
        Ok(catalog)
    }
}

pub(super) fn parse(bytes: &[u8], filters: String) -> Result<Catalog> {
    ensure!(bytes.len() as u64 <= MAX_BYTES, "CSF export exceeds 4 MiB");
    ensure!(
        !filters.trim().is_empty() && filters.len() <= 512,
        "describe the CSF filters in 1 to 512 bytes"
    );
    let Object(export): Object<Export> =
        serde_json::from_slice(bytes).map_err(|e| super::json_error("CSF export", e))?;
    let response = export.response.0;
    let data = response.elements.0;
    ensure!(
        response.request_type == 4 && data.documents.len() == 1,
        "expected one CSF Core document without informative references"
    );
    let doc = &data.documents[0].0;
    ensure!(
        doc.doc_identifier == DOC
            && doc.version == "2.0"
            && !doc.name.trim().is_empty()
            && doc.name.len() <= 256
            && doc.website.len() <= 2048,
        "expected NIST CSF 2.0"
    );
    let types: BTreeSet<_> = data
        .relationship_types
        .iter()
        .map(|r| r.0.relationship_identifier.as_str())
        .collect();
    ensure!(
        data.relationship_types.len() == 2
            && types == BTreeSet::from(["projection", "external_reference"])
            && data
                .relationship_types
                .iter()
                .all(|r| r.0.description.len() <= 1024),
        "unexpected CSF relationship types"
    );
    ensure!(
        data.elements.len() <= 10000 && data.relationships.len() <= 10000,
        "too many CSF elements or projections"
    );
    let mut index = Index::default();
    index.details.document = json!(doc);
    index.details.projections = data.relationships.len();
    let elements = object_slices(bytes, &["response", "elements", "elements"])?;
    let edges = object_slices(bytes, &["response", "elements", "relationships"])?;
    ensure!(
        data.elements.len() == elements.len() && data.relationships.len() == edges.len(),
        "CSF citation count mismatch"
    );
    for (i, (Object(item), raw)) in data.elements.into_iter().zip(elements).enumerate() {
        index
            .element(item, bytes, raw)
            .with_context(|| format!("invalid CSF element {}", i + 1))?;
    }
    index.statuses()?;
    for (i, (Object(edge), raw)) in data.relationships.into_iter().zip(edges).enumerate() {
        index
            .project(edge, bytes, raw)
            .with_context(|| format!("invalid CSF projection {}", i + 1))?;
    }
    index.finish(filters)
}

// A projection can change without touching the element. Compare the bytes
// behind each claim, ignoring moves within the file and local resolution.
pub(super) fn changed(a: &Value, b: &Value) -> bool {
    fn hashes(row: &Value) -> impl Iterator<Item = &Value> {
        let withdrawal = &row["withdrawal"];
        [
            &row["citation"]["sha256"],
            &withdrawal["citation"]["sha256"],
            &withdrawal["projection"]["sha256"],
        ]
        .into_iter()
        .chain(
            row["links"]
                .as_array()
                .into_iter()
                .flatten()
                .flat_map(|link| {
                    [
                        &link["citation"]["sha256"],
                        &link["element_citation"]["sha256"],
                    ]
                }),
        )
    }
    hashes(a).ne(hashes(b))
}

#[cfg(test)]
mod tests {
    use super::*;
    const FIXTURE: &str = include_str!("../../tests/csf/core-1.json");

    fn read(value: &Value) -> Result<Catalog> {
        parse(&serde_json::to_vec(value)?, "unit test selection".into())
    }

    #[test]
    fn active_identifiers_match_appendix_a() {
        let ids: BTreeSet<_> = CORE.lines().collect();
        assert_eq!(ids.len(), 134);
        let normalized = ids.into_iter().collect::<Vec<_>>().join("\n") + "\n";
        assert_eq!(
            crate::store::sha256_hex(normalized.as_bytes()),
            "6f9a4fadbba7a732935e56f9b610909f41e66ac11e7350f78e857b0e73bbed5c"
        );
    }

    #[test]
    fn invalid_core_exports_fail_before_publication() -> Result<()> {
        for invalid in [
            FIXTURE.replace("CSF_2_0_0", "CSF_1_1_0"),
            FIXTURE.replace(
                "\"requestType\": 4",
                r#""requestType": 4, "requestType": 4"#,
            ),
            FIXTURE.replace("PR.AA-02", "PR.AA-01"),
            FIXTURE.replace("PR.AA-01", "PR.AA-00"),
            FIXTURE.replace("PR.AA-02", "PR.AA-99"),
            FIXTURE.replace("PR.AA-01.001", "PR.AA-03.001"),
            FIXTURE.replace(
                "\"relationship_identifier\":\"projection\"",
                "\"relationship_identifier\":\"external_reference\"",
            ),
            FIXTURE.replace("1st Party Risk", "Other"),
            FIXTURE.replacen(r#""title":"1st""#, r#""title": "1st""#, 1),
            FIXTURE.replace(r#""title":"Ex1""#, r#""title":"Ex1","title":"Duplicate""#),
            FIXTURE.replace(r#""title":"Ex1""#, r#""title":"Ex1","extra":true"#),
        ] {
            assert!(parse(invalid.as_bytes(), "All".into()).is_err());
        }
        let mut input: Value = serde_json::from_str(FIXTURE)?;
        input["response"]["elements"]["relationships"]
            .as_array_mut()
            .unwrap()
            .pop();
        assert!(read(&input).is_err());
        assert!(parse(FIXTURE.as_bytes(), " ".into()).is_err());
        Ok(())
    }

    #[test]
    fn party_change_is_visible_while_offsets_and_projection_order_are_ignored() -> Result<()> {
        let mut input: Value = serde_json::from_str(FIXTURE)?;
        let first = read(&input)?;
        let payload = &mut input["response"]["elements"];
        payload["elements"].as_array_mut().unwrap().reverse();
        payload["relationships"].as_array_mut().unwrap().reverse();
        let reordered = read(&input)?;
        for (id, row) in &first.records {
            assert!(!changed(row, &reordered.records[id]));
        }
        let other = serde_json::to_string(&input)?
            .replace("first", "third")
            .replace("1st", "3rd");
        let revised = parse(other.as_bytes(), "All".into())?;
        assert!(changed(
            &first.records["PR.AA-01"],
            &revised.records["PR.AA-01"]
        ));
        assert!(!changed(&first.records["PR.AA"], &revised.records["PR.AA"]));
        Ok(())
    }

    #[test]
    fn withdrawal_targets_are_cited_pointers_and_never_new_definitions() -> Result<()> {
        let mut input: Value = serde_json::from_str(FIXTURE)?;
        let payload = &mut input["response"]["elements"];
        for item in [
            json!({"doc_identifier":DOC,"element_identifier":"PR.AC","element_type":"category","title":"Historical","text":""}),
            json!({"doc_identifier":DOC,"element_identifier":"WR-PR.AC","element_type":"withdraw_reason","title":"","text":"See two other categories"}),
            json!({"doc_identifier":DOC,"element_identifier":"PR.AA","element_type":"category","title":"Kiosk access"}),
            json!({"doc_identifier":DOC,"element_identifier":"PR.AT","element_type":"category","title":"Training"}),
        ] {
            payload["elements"].as_array_mut().unwrap().push(item);
        }
        for (from, to) in [
            ("PR", "PR.AC"),
            ("PR.AC", "WR-PR.AC"),
            ("WR-PR.AC", "PR.AA"),
            ("WR-PR.AC", "PR.AT"),
        ] {
            payload["relationships"].as_array_mut().unwrap().push(json!({
                "source_doc_identifier":DOC,"dest_doc_identifier":DOC,"provenance_doc_identifier":DOC,
                "relationship_identifier":"projection","source_element_identifier":from,"dest_element_identifier":to
            }));
        }
        let parsed = read(&input)?;
        assert_eq!(parsed.meta.count, 6);
        assert_eq!(parsed.csf.unwrap().missing_references, 1);
        assert!(!parsed.records.contains_key("PR.AT"));
        let row = &parsed.records["PR.AC"];
        assert_eq!(row["status"], "withdrawn");
        assert_eq!(row["withdrawal"]["id"], "WR-PR.AC");
        assert_eq!(row["links"][1]["target_present"], true);
        assert_eq!(row["links"][2]["target_present"], false);
        input["response"]["elements"]["elements"][9]["text"] = Value::Null;
        assert!(read(&input).is_err());
        Ok(())
    }
}
