pub(crate) mod annotations;
pub(crate) mod catalog;
use crate::migration::session_records::{SessionPage, SessionRecords};
use crate::migration::sessions::notebook;
use crate::platform::{self, install_new, lock_engagement, locked_root};
use anyhow::{Context, Result, bail, ensure};
use base64::{Engine, engine::general_purpose::STANDARD};
use helix_db::{Client, HelixDbSource, dsl::prelude::*};
use serde_json::{Value, json};
use sha2::{Digest, Sha256};
use std::{
    path::Path,
    time::{Duration, SystemTime},
};

pub const MAX_INLINE: usize = 1024 * 1024;
const SCHEMA: &str = "1";

pub(crate) fn sha256_hex(bytes: &[u8]) -> String {
    Sha256::digest(bytes)
        .iter()
        .map(|byte| format!("{byte:02x}"))
        .collect()
}

pub enum Action {
    Finding(crate::findings::Command),
    Template(crate::findings::templates::Command),
    Report(crate::findings::reports::Command),
    Timeline(crate::findings::timeline::Command),
    Hypothesis(crate::findings::hypotheses::Command),
    CreateSession(notebook::Create),
    ListSessions(notebook::List),
    ResumeSession {
        id: String,
    },
    CreateSnapshot(crate::migration::snapshots::Create),
    CreateTask(crate::migration::tasks::Create),
    UpdateTask(crate::migration::tasks::Update),
    TaskHistory(crate::migration::tasks::History),
    ListObservations(catalog::List),
    ListSessionRecords {
        records: &'static SessionRecords,
        page: SessionPage,
        status: Option<String>,
    },
    Annotate(annotations::Edit),
    AnnotationHistory(annotations::History),
    ListAnnotations(annotations::List),
    Doctor,
    Session {
        id: String,
    },
    TaskProgress {
        id: String,
    },
    ContextSnapshot {
        id: String,
    },
    Relationship {
        id: String,
    },
    MemoryEntry {
        id: String,
    },
    ReadArtifact {
        id: String,
    },
    Search {
        query: String,
        limit: usize,
    },
    Show {
        id: String,
    },
    Get {
        id: String,
    },
    Put {
        id: String,
        source: String,
        bytes: Vec<u8>,
    },
}

impl Action {
    fn validate(&self) -> Result<()> {
        match self {
            Self::Finding(command) => command.validate(),
            Self::Template(command) => command.validate(),
            Self::Report(command) => command.validate(),
            Self::Timeline(command) => command.validate(),
            Self::Hypothesis(command) => command.validate(),
            Self::Doctor => Ok(()),
            Self::CreateSession(args) => args.validate(),
            Self::ListSessions(args) => args.validate(),
            Self::CreateSnapshot(args) => args.validate(),
            Self::CreateTask(task) => task.validate(),
            Self::UpdateTask(task) => task.validate(),
            Self::TaskHistory(history) => history.validate(),
            Self::Session { id }
            | Self::ResumeSession { id }
            | Self::TaskProgress { id }
            | Self::ContextSnapshot { id }
            | Self::MemoryEntry { id }
            | Self::Relationship { id } => {
                ensure!(
                    !id.is_empty() && id.len() <= MAX_INLINE,
                    "invalid legacy record ID length"
                );
                Ok(())
            }
            Self::ListObservations(page) => page.validate(),
            Self::ListSessionRecords { page, .. } => page.validate(),
            Self::Annotate(edit) => edit.validate(),
            Self::AnnotationHistory(page) => page.validate(),
            Self::ListAnnotations(page) => page.validate(),
            Self::Get { id } | Self::Show { id } | Self::ReadArtifact { id } => validate_id(id),
            Self::Put { id, source, bytes } => {
                validate_id(id)?;
                validate_source(source)?;
                ensure!(
                    bytes.len() <= MAX_INLINE,
                    "artifact exceeds 1 MiB inline limit"
                );
                Ok(())
            }
            Self::Search { query, limit } => {
                ensure!(
                    !query.trim().is_empty() && query.len() <= 2048,
                    "search text must contain 1 to 2048 bytes"
                );
                ensure!((1..=100).contains(limit), "limit must be 1 to 100");
                Ok(())
            }
        }
    }
}

pub(crate) fn validate_id(id: &str) -> Result<()> {
    ensure!(
        !id.is_empty()
            && id.len() <= 128
            && id
                .bytes()
                .all(|b| b.is_ascii_alphanumeric() || b"-._".contains(&b)),
        "ID must be 1 to 128 ASCII letters, digits, dots, hyphens or underscores"
    );
    Ok(())
}

pub(crate) fn validate_source(source: &str) -> Result<()> {
    ensure!(
        !source.trim().is_empty() && source.len() <= 2048,
        "source must contain 1 to 2048 bytes"
    );
    Ok(())
}

pub(crate) fn disk(root: &Path) -> HelixDbSource {
    HelixDbSource::Disk {
        root: root.into(),
        database: "engagement".into(),
    }
}

/// Local writers are short-lived. When level zero fills, the final flush can
/// wait for compaction, the worker to pick up the job and a manifest refresh.
/// Keep the normal flush and backpressure rules, but poll on a local timescale.
pub(crate) async fn open_writer(root: &Path) -> Result<Client> {
    const POLL: Duration = Duration::from_millis(50);
    let source = disk(root);
    let config = source.embedded_default_config();
    let mut settings = config.slate().to_writer_settings(None);
    settings.manifest_poll_interval = POLL;
    if let Some(compactor) = &mut settings.compactor_options {
        compactor.poll_interval = POLL;
        if let Some(worker) = &mut compactor.worker {
            worker.compactions_poll_interval = POLL;
        }
    }
    Ok(Client::open_with_config(source, config.with_slate_settings(settings)).await?)
}

pub(crate) async fn close_after<T>(client: Client, result: Result<T>) -> Result<T> {
    let closed = client.close().await;
    match (result, closed) {
        (Ok(value), Ok(())) => Ok(value),
        (Ok(_), Err(error)) => {
            Err(error).context("closing engagement; check state before retrying")
        }
        (Err(error), Ok(())) => Err(error),
        (Err(error), Err(close)) => {
            Err(error.context(format!("engagement close also failed: {close}")))
        }
    }
}

pub(crate) async fn create_index(client: &Client, spec: IndexSpec) -> Result<()> {
    let reply: Value = client
        .query(QueryRequest::write(
            write_batch()
                .var_as("operation", g().create_index_if_not_exists(spec))
                .returning(["operation"]),
        ))
        .send()
        .await?;
    if reply["operation"]["kind"] == "already_active" {
        return Ok(());
    }
    let id = reply["operation"]["operation_id"]
        .as_str()
        .context("index creation was not accepted")?;
    tokio::time::timeout(std::time::Duration::from_secs(30), async {
        loop {
            let reply: Value = client
                .query(QueryRequest::read(
                    read_batch()
                        .var_as("operation", g().get_index_operation(id))
                        .returning(["operation"]),
                ))
                .send()
                .await?;
            match reply["operation"]["status"].as_str() {
                Some("succeeded") => return Ok(()),
                Some("blocked" | "aborted") => bail!(
                    "Helix index creation stopped: {}",
                    reply["operation"]["status"]
                ),
                Some("running" | "queued") => {
                    tokio::time::sleep(std::time::Duration::from_millis(50)).await
                }
                _ => bail!("unrecognized Helix index status"),
            }
        }
    })
    .await
    .context("timed out building Helix index")?
}

pub async fn init(path: &Path) -> Result<Value> {
    init_with_source(path, None).await
}

pub(crate) async fn init_with_source(path: &Path, session_source: Option<&str>) -> Result<Value> {
    ensure!(
        path.file_name().is_some(),
        "select a new engagement directory"
    );
    ensure!(!path.try_exists()?, "engagement destination already exists");
    let stage = platform::stage(platform::parent(path), ".tinybrain-init-")?;
    let client = open_writer(stage.path()).await?;
    let id = uuid::Uuid::new_v4().to_string();
    let mut fields = vec![("schema", SCHEMA), ("id", id.as_str())];
    if let Some(source) = session_source {
        fields.extend([
            ("session_import_v1", source),
            ("session_after", ""),
            ("session_count", "0"),
        ]);
    }
    let write = QueryRequest::write(
        write_batch()
            .var_as("created", g().add_n("TinybrainEngagement", fields).count())
            .returning(["created"]),
    );
    let result = async {
        let value: Value = client.query(write).send().await?;
        ensure!(
            value == json!({"created":1}),
            "unexpected schema initialization response"
        );
        create_index(
            &client,
            IndexSpec::node_unique_equality("Observation", "key"),
        )
        .await?;
        if session_source.is_some() {
            create_index(&client, IndexSpec::node_unique_equality("Session", "key")).await?;
        }
        create_index(
            &client,
            IndexSpec::NodeText {
                label: "Observation".into(),
                property: "text".into(),
                tenant_property: None,
            },
        )
        .await?;
        Ok(())
    }
    .await;
    close_after(client, result).await?;
    install_new(stage.path(), path)?;
    Ok(json!({"engagement_id":id,"schema":SCHEMA}))
}

pub async fn execute(path: &Path, action: Action) -> Result<Vec<u8>> {
    execute_scoped(path, action, None).await
}

pub(crate) async fn execute_scoped(
    path: &Path,
    action: Action,
    expected_id: Option<&str>,
) -> Result<Vec<u8>> {
    action.validate()?;
    let writer = matches!(&action, Action::Finding(cmd) if cmd.writes())
        || matches!(&action, Action::Template(cmd) if cmd.writes())
        || matches!(&action, Action::Report(cmd) if cmd.writes())
        || matches!(&action, Action::Timeline(cmd) if cmd.writes())
        || matches!(&action, Action::Hypothesis(cmd) if cmd.writes())
        || matches!(
            action,
            Action::Put { .. }
                | Action::Annotate(_)
                | Action::CreateSnapshot(_)
                | Action::CreateTask(_)
                | Action::UpdateTask(_)
                | Action::CreateSession(_)
        );
    let guard = lock_engagement(path, writer)?;
    let root = locked_root(&guard)?;
    let database = root.join("engagement");
    let meta = database
        .symlink_metadata()
        .context("uninitialized engagement")?;
    ensure!(
        meta.is_dir() && !platform::is_link(&meta),
        "engagement database must be a directory"
    );
    let reader = Client::open_reader(disk(&root)).await?;
    let header = read_engagement_id(&reader).await.and_then(|id| {
        ensure!(
            expected_id.is_none_or(|expected| expected == id),
            "engagement identity changed"
        );
        Ok(id)
    });
    if writer {
        // An already visible original is immutable. Resolve a retry while
        // holding the exclusive lock, after checking the bound identity. A
        // reader miss is inconclusive and must be rechecked by the writer.
        if let (Ok(owner), Action::Put { id, source, bytes }) = (&header, &action) {
            match existing_receipt(&reader, owner, id, source, bytes).await {
                Ok(Some(receipt)) => return close_after(reader, Ok(receipt)).await,
                Err(error) => return close_after(reader, Err(error)).await,
                Ok(None) => {}
            }
        }
        let engagement_id = close_after(reader, header).await?;
        let client = open_writer(&root).await?;
        let result = run_action(&root, &client, &engagement_id, action).await;
        close_after(client, result).await
    } else {
        let result = match header {
            Ok(engagement_id) => run_action(&root, &reader, &engagement_id, action).await,
            Err(error) => Err(error),
        };
        close_after(reader, result).await
    }
}

/// Read and close an engine handle while the caller holds the directory lock.
pub(crate) async fn inspect_closed(root: &Path) -> Result<String> {
    let metadata = root.join("engagement").symlink_metadata()?;
    ensure!(
        metadata.is_dir() && !platform::is_link(&metadata),
        "invalid engagement database directory"
    );
    let reader = Client::open_reader(disk(root)).await?;
    let id = read_engagement_id(&reader).await;
    close_after(reader, id).await
}

async fn read_engagement_id(client: &Client) -> Result<String> {
    let header: Value = client
        .query(QueryRequest::read(
            read_batch()
                .var_as(
                    "headers",
                    g().n_with_label("TinybrainEngagement")
                        .values(vec!["schema", "id"]),
                )
                .returning(["headers"]),
        ))
        .send()
        .await?;
    let headers = header["headers"]
        .as_array()
        .context("invalid engagement header")?;
    ensure!(
        headers.len() == 1
            && matches!(
                headers[0]["schema"].as_str(),
                Some(SCHEMA | crate::artifacts::SCHEMA)
            ),
        "unsupported or missing engagement schema"
    );
    let engagement_id = headers[0]["id"]
        .as_str()
        .context("missing engagement identity")?;
    uuid::Uuid::parse_str(engagement_id).context("invalid engagement identity")?;
    Ok(engagement_id.to_owned())
}

async fn run_action(
    root: &Path,
    client: &Client,
    engagement_id: &str,
    action: Action,
) -> Result<Vec<u8>> {
    match action {
        Action::Template(command) => command.apply(client, engagement_id).await,
        Action::Report(command) => command.apply(root, client, engagement_id).await,
        Action::Timeline(command) => Ok(serde_json::to_vec(
            &command.apply(root, client, engagement_id).await?,
        )?),
        Action::Hypothesis(command) => Ok(serde_json::to_vec(
            &command.apply(root, client, engagement_id).await?,
        )?),
        Action::Finding(command) => Ok(serde_json::to_vec(
            &crate::findings::apply(root, client, engagement_id, command).await?,
        )?),
        Action::CreateSnapshot(args) => Ok(serde_json::to_vec(
            &args.create(client, engagement_id).await?,
        )?),
        Action::CreateSession(args) => Ok(serde_json::to_vec(
            &args.create(client, engagement_id).await?,
        )?),
        Action::ListSessions(args) => Ok(serde_json::to_vec(
            &args.list(client, engagement_id).await?,
        )?),
        Action::ResumeSession { id } => Ok(serde_json::to_vec(
            &notebook::resume(client, engagement_id, &id).await?,
        )?),
        Action::TaskHistory(page) => Ok(serde_json::to_vec(
            &page.read(client, engagement_id).await?,
        )?),
        Action::UpdateTask(task) => Ok(serde_json::to_vec(
            &task.apply(client, engagement_id).await?,
        )?),
        Action::CreateTask(task) => Ok(serde_json::to_vec(
            &task.create(client, engagement_id).await?,
        )?),
        Action::ListObservations(page) => Ok(serde_json::to_vec(
            &catalog::list(client, engagement_id, page).await?,
        )?),
        Action::Annotate(edit) => Ok(serde_json::to_vec(
            &annotations::append(client, engagement_id, edit).await?,
        )?),
        Action::AnnotationHistory(page) => Ok(serde_json::to_vec(
            &annotations::history(client, engagement_id, page).await?,
        )?),
        Action::ListAnnotations(page) => Ok(serde_json::to_vec(
            &annotations::list(client, engagement_id, page).await?,
        )?),
        Action::ListSessionRecords {
            records,
            page,
            status,
        } => Ok(serde_json::to_vec(
            &records
                .list(client, engagement_id, page, status.as_deref())
                .await?,
        )?),
        Action::Session { id } => Ok(serde_json::to_vec(
            &crate::migration::sessions::show(client, engagement_id, &id).await?,
        )?),
        Action::TaskProgress { id } => {
            crate::migration::session_records::TASK_PROGRESS
                .show(client, engagement_id, &id)
                .await
        }
        Action::ContextSnapshot { id } => {
            crate::migration::session_records::CONTEXT_SNAPSHOTS
                .show(client, engagement_id, &id)
                .await
        }
        Action::Relationship { id } => {
            crate::migration::relationships::show(client, engagement_id, &id).await
        }
        Action::MemoryEntry { id } => {
            crate::migration::entries::show(client, engagement_id, &id).await
        }
        Action::Doctor => {
            let counts: Value = client
                .query(QueryRequest::read(
                    read_batch()
                        .var_as("observations", g().n_with_label("Observation").count())
                        .var_as("artifacts", g().n_with_label("Artifact").count())
                        .var_as(
                            "header",
                            g().n_with_label("TinybrainEngagement")
                                .values(vec!["schema"]),
                        )
                        .var_as("native", g().n_with_label("NativeArtifactV1").count())
                        .returning(["observations", "artifacts", "header", "native"]),
                ))
                .send()
                .await?;
            let schema = &counts["header"][0]["schema"];
            let mut totals =
                json!({"observations":counts["observations"], "artifacts":counts["artifacts"]});
            if schema == crate::artifacts::SCHEMA {
                totals["native_artifacts"] = counts["native"].clone();
            }
            Ok(serde_json::to_vec(
                &json!({"engagement_id":engagement_id,"schema":schema,"counts":totals}),
            )?)
        }
        Action::Search { query, limit } => {
            let reply: Value = client
                .query(QueryRequest::read(
                    read_batch()
                        .var_as(
                            "hits",
                            g().text_search_nodes("Observation", "text", query, limit, None)
                                .values(vec!["key", "source", "ingested_unix_ms"]),
                        )
                        .returning(["hits"]),
                ))
                .send()
                .await?;
            Ok(serde_json::to_vec(&reply)?)
        }
        Action::Get { id } => {
            let record = retrieve(client, &id)
                .await?
                .context("observation not found")?;
            Ok(record.bytes)
        }
        Action::ReadArtifact { id } => {
            let record = retrieve(client, &id)
                .await?
                .context("observation not found")?;
            Ok(serde_json::to_vec(
                &json!({"engagement_id":engagement_id,"observation_id":id,
                "source":record.source,"sha256":record.sha256,"bytes":record.bytes.len(),
                "content_base64": STANDARD.encode(&record.bytes), "ingested_unix_ms":record.ingested_unix_ms}),
            )?)
        }
        Action::Show { id } => {
            let record = retrieve(client, &id)
                .await?
                .context("observation not found")?;
            Ok(serde_json::to_vec(
                &json!({"engagement_id":engagement_id,"observation_id":id,
                "source":record.source,"sha256":record.sha256,"bytes":record.bytes.len(),"ingested_unix_ms":record.ingested_unix_ms}),
            )?)
        }
        Action::Put { id, source, bytes } => {
            if let Some(receipt) =
                existing_receipt(client, engagement_id, &id, &source, &bytes).await?
            {
                return Ok(receipt);
            }
            let digest = sha256_hex(&bytes);
            let encoded = STANDARD.encode(&bytes);
            let time = SystemTime::now()
                .duration_since(SystemTime::UNIX_EPOCH)?
                .as_millis()
                .to_string();
            let size = bytes.len().to_string();
            let mut fields = vec![
                ("key", id.as_str()),
                ("source", source.as_str()),
                ("ingested_unix_ms", time.as_str()),
            ];
            if let Ok(text) = std::str::from_utf8(&bytes) {
                fields.push(("text", text));
            }
            let write = QueryRequest::write(
                write_batch()
                    .var_as("obs", g().add_n("Observation", fields))
                    .var_as(
                        "artifact",
                        g().add_n(
                            "Artifact",
                            vec![
                                ("sha256", digest.as_str()),
                                ("size", size.as_str()),
                                ("base64", encoded.as_str()),
                            ],
                        ),
                    )
                    .var_as(
                        "links",
                        g().n(NodeRef::var("obs"))
                            .add_e(
                                "CAPTURED_AS",
                                NodeRef::var("artifact"),
                                Vec::<(&str, &str)>::new(),
                            )
                            .count(),
                    )
                    .returning(["links"]),
            );
            let result: Value = client.query(write).send().await?;
            ensure!(
                result == json!({"links":1}),
                "unexpected evidence write result; verify observation before retrying"
            );
            receipt(engagement_id, &id, &source, &digest, bytes.len(), true)
        }
    }
}

fn receipt(
    owner: &str,
    id: &str,
    source: &str,
    digest: &str,
    size: usize,
    created: bool,
) -> Result<Vec<u8>> {
    Ok(serde_json::to_vec(&json!({
        "engagement_id":owner, "observation_id":id, "source":source,
        "sha256":digest, "bytes":size, "created":created
    }))?)
}

async fn existing_receipt(
    client: &Client,
    owner: &str,
    id: &str,
    source: &str,
    bytes: &[u8],
) -> Result<Option<Vec<u8>>> {
    let Some(original) = retrieve(client, id).await? else {
        return Ok(None);
    };
    ensure!(
        original.bytes == bytes && original.source == source,
        "observation ID already refers to different evidence or source"
    );
    receipt(owner, id, source, &original.sha256, bytes.len(), false).map(Some)
}

pub(crate) async fn observation_digest(client: &Client, id: &str) -> Result<String> {
    Ok(retrieve(client, id)
        .await?
        .context("linked observation not found")?
        .sha256)
}

struct Original {
    bytes: Vec<u8>,
    source: String,
    sha256: String,
    ingested_unix_ms: u64,
}

async fn retrieve(client: &Client, id: &str) -> Result<Option<Original>> {
    let query = QueryRequest::read(
        read_batch()
            .var_as(
                "obs",
                g().n_with_label_where("Observation", SourcePredicate::eq("key", id)),
            )
            .var_as(
                "sources",
                g().n(NodeRef::var("obs"))
                    .values(vec!["source", "ingested_unix_ms"]),
            )
            .var_as(
                "artifacts",
                g().n(NodeRef::var("obs"))
                    .out(Some("CAPTURED_AS"))
                    .values(vec!["sha256", "size", "base64"]),
            )
            .returning(["sources", "artifacts"]),
    );
    let result: Value = client.query(query).send().await?;
    let sources = result["sources"]
        .as_array()
        .context("invalid observation response")?;
    let artifacts = result["artifacts"]
        .as_array()
        .context("invalid artifact response")?;
    if sources.is_empty() && artifacts.is_empty() {
        return Ok(None);
    }
    let ([obs], [artifact]) = (sources.as_slice(), artifacts.as_slice()) else {
        bail!("evidence graph integrity check failed");
    };
    let source = obs["source"].as_str().context("missing source")?;
    let encoded = artifact["base64"]
        .as_str()
        .context("missing original bytes")?;
    ensure!(
        encoded.len() <= MAX_INLINE.div_ceil(3) * 4,
        "oversized stored artifact"
    );
    let bytes = STANDARD.decode(encoded)?;
    ensure!(bytes.len() <= MAX_INLINE, "oversized stored artifact");
    let size: usize = artifact["size"]
        .as_str()
        .context("missing artifact size")?
        .parse()
        .context("invalid stored artifact size")?;
    let digest = sha256_hex(&bytes);
    ensure!(
        artifact["sha256"] == digest && size == bytes.len(),
        "artifact integrity check failed"
    );
    let ingested_unix_ms = obs["ingested_unix_ms"]
        .as_str()
        .context("missing ingestion timestamp")?
        .parse()?;
    Ok(Some(Original {
        bytes,
        source: source.to_owned(),
        sha256: digest,
        ingested_unix_ms,
    }))
}
