//! Preserve each legacy relationship, including its identity when either endpoint is absent.
use super::{Layout, Snapshot, columns, entries, inventory, record, sessions};
use crate::{platform, store};
use anyhow::{Context, Result, ensure};
use helix_db::{Client, dsl::prelude::*};
use rusqlite::{Connection, Rows, Statement};
use serde::Serialize;
use serde_json::{Value, json};
use std::path::Path;

const LABEL: &str = "LegacyRelationship";
const OWNER: &str = "HAS_LEGACY_RELATIONSHIP";
const SOURCE: &str = "RELATIONSHIP_SOURCE";
const TARGET: &str = "RELATIONSHIP_TARGET";

#[derive(Serialize)]
struct Endpoint {
    entry_id: String,
    session_id: Option<String>,
}

struct Endpoints {
    source: Endpoint,
    target: Endpoint,
}

struct Relationship {
    id: String,
    fields: String,
    ends: Endpoints,
}

struct Source<'a> {
    db: &'a Connection,
    source_column: &'static str,
    target_column: &'static str,
}

impl<'a> Source<'a> {
    fn new(db: &'a Connection, layout: &Layout) -> Result<Self> {
        ensure!(
            columns(db, "relationships")?
                .iter()
                .all(|(n, c)| c.hidden == 0 && (c.primary_key == 0 || n == "id")),
            "relationship import requires stored columns and a single primary key"
        );
        let (source_column, target_column) = layout.relationship_columns();
        Ok(Self {
            db,
            source_column,
            target_column,
        })
    }

    fn select(&self) -> Result<Statement<'a>> {
        // These two column names come only from the recognized layout. Read the
        // joined session IDs by position so extra legacy columns keep their names.
        Ok(self.db.prepare(&format!(
            "SELECT r.*, s.session_id, t.session_id FROM main.relationships r
             LEFT JOIN main.memory_entries s ON s.id COLLATE BINARY = r.{}
             LEFT JOIN main.memory_entries t ON t.id COLLATE BINARY = r.{}
             WHERE (?1 IS NULL OR r.id COLLATE BINARY > ?1)
             ORDER BY r.id COLLATE BINARY",
            self.source_column, self.target_column
        ))?)
    }

    fn batch(&self, rows: &mut Rows<'_>, names: &[String]) -> Result<Vec<Relationship>> {
        let mut result = Vec::new();
        let mut bytes = 0;
        while result.len() < record::BATCH && bytes < store::MAX_INLINE / 2 {
            let Some(row) = rows.next()? else { break };
            let fields = record::fields(row, names, "relationship")?;
            let id: String = row
                .get("id")
                .context("legacy relationship ID must be UTF-8 text")?;
            ensure!(!id.is_empty(), "missing legacy relationship ID");
            let endpoint = |column: &str, index: usize| -> Result<Endpoint> {
                Ok(Endpoint {
                    entry_id: row
                        .get(column)
                        .context("relationship endpoint ID must be UTF-8 text")?,
                    session_id: row.get(index)?,
                })
            };
            let ends = Endpoints {
                source: endpoint(self.source_column, names.len())?,
                target: endpoint(self.target_column, names.len() + 1)?,
            };
            bytes += fields.len()
                + ends.source.session_id.as_ref().map_or(0, String::len)
                + ends.target.session_id.as_ref().map_or(0, String::len);
            result.push(Relationship { id, fields, ends });
        }
        Ok(result)
    }
}

fn by_id(label: &'static str, id: &str) -> Traversal<OnNodes, ReadOnly> {
    g().n_with_label_where(
        label,
        SourcePredicate::eq("key", store::sha256_hex(id.as_bytes())),
    )
}

async fn append(client: &Client, source: &Source<'_>, after: &str, mut count: i64) -> Result<()> {
    store::create_index(client, IndexSpec::node_unique_equality(LABEL, "key")).await?;
    let mut stmt = source.select()?;
    let names = record::column_names(&stmt);
    let mut rows = stmt.query([after])?;
    loop {
        let records = source.batch(&mut rows, &names[..names.len() - 2])?;
        let Some(last) = records.last() else {
            return Ok(());
        };
        let mut write = write_batch().var_as("header", g().n_with_label("TinybrainEngagement"));
        for (i, r) in records.iter().enumerate() {
            let node = format!("r{i}");
            let key = store::sha256_hex(r.id.as_bytes());
            let mut properties = vec![
                ("key", key.as_str()),
                ("legacy_fields", r.fields.as_str()),
                ("source_column", source.source_column),
            ];
            if let Some(session) = &r.ends.source.session_id {
                properties.push(("source_session", session));
            }
            if let Some(session) = &r.ends.target.session_id {
                properties.push(("target_session", session));
            }
            write = write.var_as(&node, g().add_n(LABEL, properties)).var_as(
                &format!("own{i}"),
                g().n(NodeRef::var("header"))
                    .add_e(OWNER, NodeRef::var(&node), Vec::<(&str, &str)>::new())
                    .count(),
            );
            if r.ends.source.session_id.is_some() {
                let entry = format!("s{i}");
                write = write
                    .var_as(&entry, by_id("LegacyMemoryEntry", &r.ends.source.entry_id))
                    .var_as(
                        &format!("se{i}"),
                        g().n(NodeRef::var(&entry))
                            .add_e(SOURCE, NodeRef::var(&node), Vec::<(&str, &str)>::new())
                            .count(),
                    );
            }
            if r.ends.target.session_id.is_some() {
                let entry = format!("t{i}");
                write = write
                    .var_as(&entry, by_id("LegacyMemoryEntry", &r.ends.target.entry_id))
                    .var_as(
                        &format!("te{i}"),
                        g().n(NodeRef::var(&node))
                            .add_e(TARGET, NodeRef::var(&entry), Vec::<(&str, &str)>::new())
                            .count(),
                    );
            }
        }
        count += records.len() as i64;
        let result: Value = client
            .query(QueryRequest::write(
                write
                    .var_as(
                        "saved",
                        g().n(NodeRef::var("header"))
                            .set_property("relationship_after", last.id.as_str())
                            .set_property("relationship_count", count.to_string())
                            .count(),
                    )
                    .returning(["saved"]),
            ))
            .send()
            .await?;
        ensure!(result["saved"] == 1, "relationship checkpoint write failed");
        eprintln!("Committed {count} relationships");
    }
}

async fn fetch<'a>(client: &Client, ids: impl Iterator<Item = &'a str>) -> Result<Value> {
    let mut read = read_batch();
    let mut returns = Vec::new();
    for (i, id) in ids.enumerate() {
        let node = format!("r{i}");
        let data = format!("d{i}");
        let owner = format!("h{i}");
        read = read
            .var_as(&node, by_id(LABEL, id))
            .var_as(
                &data,
                g().n(NodeRef::var(&node)).values(vec![
                    "legacy_fields",
                    "source_column",
                    "source_session",
                    "target_session",
                ]),
            )
            .var_as(
                &owner,
                g().n(NodeRef::var(&node))
                    .in_(Some(OWNER))
                    .has_label("TinybrainEngagement")
                    .values(vec!["id", "session_import_v1"]),
            );
        returns.extend([data, owner]);
        let rel = || g().n(NodeRef::var(&node));
        for (role, hop) in [
            ("source", rel().in_(Some(SOURCE))),
            ("target", rel().out(Some(TARGET))),
        ] {
            let entry = format!("{role}{i}");
            let session = format!("{entry}_session");
            let key = format!("{entry}_key");
            let parent = format!("{entry}_parent");
            let engagement = format!("{entry}_engagement");
            read = read
                .var_as(&entry, hop.has_label("LegacyMemoryEntry"))
                .var_as(&key, g().n(NodeRef::var(&entry)).values(vec!["key"]))
                .var_as(
                    &session,
                    g().n(NodeRef::var(&entry))
                        .in_(Some("HAS_MEMORY_ENTRY"))
                        .has_label("Session"),
                )
                .var_as(&parent, g().n(NodeRef::var(&session)).values(vec!["key"]))
                .var_as(
                    &engagement,
                    g().n(NodeRef::var(&session))
                        .in_(Some("HAS_SESSION"))
                        .has_label("TinybrainEngagement")
                        .values(vec!["id"]),
                );
            returns.extend([key, parent, engagement]);
        }
    }
    Ok(client
        .query(QueryRequest::read(read.returning(returns)))
        .send()
        .await?)
}

fn one(value: &Value) -> Result<&Value> {
    match value.as_array().map(Vec::as_slice) {
        Some([record]) => Ok(record),
        _ => anyhow::bail!("relationship or owner not found or ambiguous"),
    }
}

fn verify_edges(result: &Value, i: usize, ends: &Endpoints, engagement: &str) -> Result<()> {
    for (role, e) in [("source", &ends.source), ("target", &ends.target)] {
        let entry = &result[format!("{role}{i}_key")];
        let parent = &result[format!("{role}{i}_parent")];
        let header = &result[format!("{role}{i}_engagement")];
        let valid = match &e.session_id {
            Some(id) => {
                entry == &json!([{"key":store::sha256_hex(e.entry_id.as_bytes())}])
                    && parent == &json!([{"key":store::sha256_hex(id.as_bytes())}])
                    && header == &json!([{"id":engagement}])
            }
            None => [entry, parent, header]
                .iter()
                .all(|v| v.as_array().is_some_and(Vec::is_empty)),
        };
        ensure!(
            valid,
            "relationship {role} edge or session ownership mismatch"
        );
    }
    Ok(())
}

#[derive(Default, Serialize)]
struct Counts {
    verified_relationships: i64,
    resolved_relationships: i64,
    relationships_with_missing_endpoints: i64,
    missing_source_endpoints: i64,
    missing_target_endpoints: i64,
    cross_session_relationships: i64,
}

impl Counts {
    fn observe(&mut self, ends: &Endpoints) {
        self.verified_relationships += 1;
        match (&ends.source.session_id, &ends.target.session_id) {
            (Some(s), Some(t)) => {
                self.resolved_relationships += 1;
                self.cross_session_relationships += i64::from(s != t);
            }
            (s, t) => {
                self.relationships_with_missing_endpoints += 1;
                self.missing_source_endpoints += i64::from(s.is_none());
                self.missing_target_endpoints += i64::from(t.is_none());
            }
        }
    }
}

// Validate every source row before opening a writer. On resume, verify the
// committed prefix (including its last original ID) before extending it.
async fn verify_prefix(
    client: &Client,
    source: &Source<'_>,
    engagement: &str,
    digest: &str,
    after: &str,
    expected: i64,
) -> Result<Counts> {
    let mut stmt = source.select()?;
    let names = record::column_names(&stmt);
    let mut rows = stmt.query([None::<&str>])?;
    let mut counts = Counts::default();
    let mut last = String::new();
    loop {
        let records = source.batch(&mut rows, &names[..names.len() - 2])?;
        if records.is_empty() {
            break;
        }
        let n = records.partition_point(|r| r.id.as_str() <= after);
        let prefix = &records[..n];
        if prefix.is_empty() {
            continue;
        }
        let result = fetch(client, prefix.iter().map(|r| r.id.as_str())).await?;
        for (i, r) in prefix.iter().enumerate() {
            let data = one(&result[format!("d{i}")])?;
            ensure!(
                data["legacy_fields"] == r.fields
                    && data["source_column"] == source.source_column
                    && data.get("source_session")
                        == r.ends.source.session_id.as_ref().map(|s| json!(s)).as_ref()
                    && data.get("target_session")
                        == r.ends.target.session_id.as_ref().map(|s| json!(s)).as_ref()
                    && one(&result[format!("h{i}")])?
                        == &json!({"id":engagement,"session_import_v1":digest}),
                "imported relationship differs from source"
            );
            verify_edges(&result, i, &r.ends, engagement)?;
            counts.observe(&r.ends);
            last.clone_from(&r.id);
        }
    }
    ensure!(
        counts.verified_relationships == expected && last == after,
        "relationship source prefix differs from checkpoint"
    );
    Ok(counts)
}

async fn checkpoint(client: &Client) -> Result<(String, i64)> {
    record::checkpoint(client, LABEL, "relationship_after", "relationship_count").await
}

pub(crate) async fn import(path: &Path, into: &Path) -> Result<Value> {
    let snapshot = Snapshot::open(path)?;
    let report = inventory(&snapshot)?;
    let source = Source::new(&snapshot.db, &report.layout)?;
    let total = report.layout.rows("relationships");
    let digest = &report.source_sha256;
    let guard = platform::lock_engagement(into, true)?;
    let root = platform::locked_root(&guard)?;
    let id = store::inspect_closed(&root).await?;
    let reader = Client::open_reader(store::disk(&root)).await?;
    let checked = async {
        let (_, sessions) = sessions::checkpoint(&reader, digest).await?;
        ensure!(
            sessions == report.layout.rows("sessions"),
            "complete the session import first"
        );
        let (_, entries) = entries::checkpoint(&reader).await?;
        ensure!(
            entries == report.layout.rows("memory_entries"),
            "complete the memory entry import first"
        );
        let (after, count) = checkpoint(&reader).await?;
        let verified = verify_prefix(&reader, &source, &id, digest, &after, count).await?;
        Ok((after, count, verified))
    }
    .await;
    let (after, existing, mut counts) = store::close_after(reader, checked).await?;
    snapshot.verify_source(path)?;
    if existing < total {
        let writer = Client::open(store::disk(&root)).await?;
        let result = append(&writer, &source, &after, existing).await;
        store::close_after(writer, result).await?;
        let reader = Client::open_reader(store::disk(&root)).await?;
        let result = async {
            let (after, count) = checkpoint(&reader).await?;
            ensure!(count == total, "incomplete relationship import");
            verify_prefix(&reader, &source, &id, digest, &after, total).await
        }
        .await;
        counts = store::close_after(reader, result).await?;
        snapshot.verify_source(path)?;
    }
    let missing = |column: &str| {
        report
            .missing_parents
            .iter()
            .find(|m| {
                m.table == "relationships"
                    && m.column == column
                    && m.parent_table == "memory_entries"
                    && m.parent_column == "id"
            })
            .map_or(0, |m| m.rows)
    };
    ensure!(
        counts.missing_source_endpoints == missing(source.source_column)
            && counts.missing_target_endpoints == missing(source.target_column)
            && counts.verified_relationships == total
            && counts.cross_session_relationships == report.cross_session_relationships,
        "relationship totals differ from source inventory"
    );
    let mut receipt = serde_json::to_value(counts)?;
    receipt["format"] = json!("tinybrain.relationship-import.v1");
    receipt["engagement_id"] = json!(id);
    receipt["source_sha256"] = json!(digest);
    receipt["already_committed"] = json!(existing);
    receipt["new_relationships"] = json!(total - existing);
    Ok(receipt)
}

pub(crate) async fn show(client: &Client, engagement: &str, id: &str) -> Result<Vec<u8>> {
    let result = fetch(client, std::iter::once(id)).await?;
    let data = one(&result["d0"])?;
    let owner = one(&result["h0"])?;
    let fields: Value = serde_json::from_str(
        data["legacy_fields"]
            .as_str()
            .context("missing legacy fields")?,
    )?;
    ensure!(
        fields["id"] == id && owner["id"] == engagement,
        "relationship identity or ownership mismatch"
    );
    let (source_column, target_column) = match data["source_column"].as_str() {
        Some("source_entry_id") => ("source_entry_id", "target_entry_id"),
        Some("source_id") => ("source_id", "target_id"),
        _ => anyhow::bail!("unrecognized relationship endpoint columns"),
    };
    let endpoint = |column: &str, session: &str| -> Result<Endpoint> {
        Ok(Endpoint {
            entry_id: fields[column]
                .as_str()
                .context("invalid stored endpoint ID")?
                .to_owned(),
            session_id: data
                .get(session)
                .map(|v| {
                    v.as_str()
                        .map(str::to_owned)
                        .context("invalid stored endpoint session")
                })
                .transpose()?,
        })
    };
    let ends = Endpoints {
        source: endpoint(source_column, "source_session")?,
        target: endpoint(target_column, "target_session")?,
    };
    verify_edges(&result, 0, &ends, engagement)?;
    let mut missing = Vec::new();
    if ends.source.session_id.is_none() {
        missing.push("source");
    }
    if ends.target.session_id.is_none() {
        missing.push("target");
    }
    let assessments = record::source_assessments(
        &fields,
        &owner["session_import_v1"],
        "relationships",
        &["strength"],
    )?;
    Ok(serde_json::to_vec(
        &json!({"engagement_id":engagement,"relationship_id":id,"source_sha256":owner["session_import_v1"],
        "source_assessments":assessments,
        "source":ends.source,"target":ends.target,"missing_endpoints":missing,"legacy_fields":fields}),
    )?)
}
