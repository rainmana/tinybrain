pub(crate) mod annotations;
pub(crate) mod catalog;
#[cfg(test)]
mod compaction_tests;
pub(crate) mod ingest;
mod local_io;
mod reader;
mod writer;
use crate::migration::session_records::{SessionPage, SessionRecords};
use crate::migration::sessions::notebook;
use crate::platform::{self, install_new, lock_engagement, locked_root};
use anyhow::{Context, Result, bail, ensure};
use base64::{Engine, engine::general_purpose::STANDARD};
use futures::future::BoxFuture;
use helix_db::{Client, HelixDbSource, dsl::prelude::*};
pub(crate) use reader::open_reader;
use serde_json::{Value, json};
use sha2::{Digest, Sha256};
use std::{path::Path, time::Duration};
pub(crate) use writer::{ObservationCleanup, WriteKind};

pub const MAX_INLINE: usize = 1024 * 1024;
const SCHEMA: &str = "1";

pub(crate) fn sha256_hex(bytes: &[u8]) -> String {
    Sha256::digest(bytes)
        .iter()
        .map(|byte| format!("{byte:02x}"))
        .collect()
}

pub enum Action {
    Datasets(crate::datasets::Read),
    Subscription(crate::datasets::SubscriptionWrite),
    SearchWrite(crate::datasets::SearchWrite),
    PinNvd(crate::datasets::NvdPin),
    Kev(crate::kev::Read),
    Finding(crate::findings::Command),
    Research(crate::findings::research::Command),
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
    RecallHandoff(crate::migration::snapshots::Recall),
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
    ReadArtifacts {
        ids: Vec<String>,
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
    Put(ingest::Request),
}

impl Action {
    // Keep lock selection and deadline guidance tied to the same decision.
    fn write_kind(&self) -> Option<WriteKind> {
        match self {
            Self::Put(_) => Some(WriteKind::Observations),
            Self::UpdateTask(_) => Some(WriteKind::TaskUpdate),
            Self::CreateSnapshot(_) | Self::CreateTask(_) | Self::CreateSession(_) => {
                Some(WriteKind::Create)
            }
            Self::Annotate(_) | Self::PinNvd(_) | Self::SearchWrite(_) | Self::Subscription(_) => {
                Some(WriteKind::Change)
            }
            Self::Research(cmd) => cmd.writes().then_some(WriteKind::Create),
            Self::Finding(cmd) => cmd.writes().then_some(WriteKind::Change),
            Self::Template(cmd) => cmd.writes().then_some(WriteKind::Change),
            Self::Report(cmd) => cmd.writes().then_some(WriteKind::Change),
            Self::Timeline(cmd) => cmd.writes().then_some(WriteKind::Change),
            Self::Hypothesis(cmd) => cmd.writes().then_some(WriteKind::Change),
            Self::Datasets(_)
            | Self::Kev(_)
            | Self::Doctor
            | Self::RecallHandoff(_)
            | Self::TaskHistory(_)
            | Self::ListObservations(_)
            | Self::ListSessions(_)
            | Self::ResumeSession { .. }
            | Self::ListSessionRecords { .. }
            | Self::AnnotationHistory(_)
            | Self::ListAnnotations(_)
            | Self::Session { .. }
            | Self::TaskProgress { .. }
            | Self::ContextSnapshot { .. }
            | Self::Relationship { .. }
            | Self::MemoryEntry { .. }
            | Self::ReadArtifacts { .. }
            | Self::ReadArtifact { .. }
            | Self::Search { .. }
            | Self::Show { .. }
            | Self::Get { .. } => None,
        }
    }

    fn validate(&self) -> Result<()> {
        match self {
            Self::Research(command) => command.validate(),
            Self::Finding(command) => command.validate(),
            Self::Template(command) => command.validate(),
            Self::Report(command) => command.validate(),
            Self::Timeline(command) => command.validate(),
            Self::Hypothesis(command) => command.validate(),
            Self::Datasets(read) => read.validate(),
            Self::PinNvd(pin) => pin.validate(),
            Self::SearchWrite(input) => input.validate(),
            Self::Subscription(input) => input.validate(),
            Self::Kev(read) => read.validate(),
            Self::Doctor => Ok(()),
            Self::CreateSession(args) => args.validate(),
            Self::ListSessions(args) => args.validate(),
            Self::CreateSnapshot(args) => args.validate(),
            Self::RecallHandoff(args) => args.validate(),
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
            Self::ReadArtifacts { ids } => {
                ensure!(
                    (1..=ingest::MAX_ITEMS).contains(&ids.len()),
                    "expected 1 to 32 observation IDs"
                );
                let mut seen = std::collections::HashSet::new();
                for id in ids {
                    validate_id(id)?;
                    ensure!(seen.insert(id), "duplicate observation ID");
                }
                Ok(())
            }
            Self::Put(request) => request.validate(),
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

const DATABASE: &str = "engagement";

fn disk(root: &Path) -> HelixDbSource {
    HelixDbSource::Disk {
        root: root.into(),
        database: DATABASE.into(),
    }
}

/// Local writers are short-lived. When level zero fills, the final flush can
/// wait for compaction, the worker to pick up the job and a manifest refresh.
/// Keep the normal flush and backpressure rules, but poll on a local timescale.
fn local_writer_config(source: &HelixDbSource, collect: bool) -> helix_db::DbConfig {
    const POLL: Duration = Duration::from_millis(50);
    let config = source.embedded_default_config();
    let mut settings = config.slate().to_writer_settings(None);
    // A local put may publish the name before its directory sync fails.
    // Retrying it in the engine can turn the error into AlreadyExists.
    settings.object_store_max_retries = Some(0);
    if !collect {
        settings.garbage_collector_options = None;
    }
    if let Some(gc) = &mut settings.garbage_collector_options {
        gc.object_store_max_retries = Some(0);
        // Mirror HelixDbSource::Disk. The local filesystem cannot update
        // a boundary file conditionally.
        gc.boundary_files_enabled = false;
        // Each writer starts collection on open. The optional fence dry run
        // scans the log and checkpoint manifests again only to log candidates.
        // Keep every fence and leave the regular log collector in place.
        if gc.wal_fence_options.is_some_and(|options| options.dry_run) {
            gc.wal_fence_options = None;
        }
    }
    settings.manifest_poll_interval = POLL;
    if let Some(compactor) = &mut settings.compactor_options {
        compactor.object_store_max_retries = Some(0);
        compactor.poll_interval = POLL;
        if let Some(worker) = &mut compactor.worker {
            worker.compactions_poll_interval = POLL;
            // Only finished tables survive a short writer session. Roll large
            // ranges at 512 KiB of encoded blocks so the next writer can resume.
            worker.max_sst_size = 512 * 1024;
            // Every writer owns the exclusive engagement lock or a private
            // creation stage. Only a previous worker can own a job at startup.
            compactor.exclusive_local_worker = true;
        }
    }
    config.with_slate_settings(settings)
}

/// Run one write under the caller's exclusive lock or in a private stage.
/// Report success only after the engine and its background work close.
pub(crate) fn with_writer<T>(
    root: &Path,
    kind: WriteKind,
    write: impl AsyncFnOnce(&Client) -> Result<T>,
) -> impl Future<Output = Result<T>> {
    write_once(root, kind, None, write)
}

async fn write_once<T>(
    root: &Path,
    kind: WriteKind,
    cleanup: Option<&mut ObservationCleanup>,
    write: impl AsyncFnOnce(&Client) -> Result<T>,
) -> Result<T> {
    let source = disk(root);
    // Each table carries its own codec, so existing notebooks can mix both.
    // Apply this last because setting Slate options resets the codec.
    const USAGE: &str = "TINYBRAIN_SST_COMPRESSION must be none or zstd";
    let codec = std::env::var_os("TINYBRAIN_SST_COMPRESSION")
        .unwrap_or_else(|| "zstd".into())
        .to_str()
        .context(USAGE)?
        .parse()
        .map_err(|_| anyhow::anyhow!(USAGE))?;
    let mut schedule = cleanup.filter(|_| matches!(kind, WriteKind::Observations));
    let collect = schedule
        .as_deref_mut()
        .is_none_or(|s| s.due(std::time::Instant::now()));
    let config = local_writer_config(&source, collect).with_sst_compression(codec);
    let result = writer::run(root, config, write).await;
    if result.is_err()
        && let Some(schedule) = schedule
    {
        *schedule = ObservationCleanup::default();
    }
    result.map_err(|error| kind.explain_deadline(error))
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
    build_index(client, spec).await.map_err(writer::index_error)
}

async fn build_index(client: &Client, spec: IndexSpec) -> Result<()> {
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
    .await?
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
    with_writer(stage.path(), WriteKind::Init, async |client| {
        let value: Value = client.query(write).send().await?;
        ensure!(
            value == json!({"created":1}),
            "unexpected schema initialization response"
        );
        create_index(
            client,
            IndexSpec::node_unique_equality("Observation", "key"),
        )
        .await?;
        if session_source.is_some() {
            create_index(client, IndexSpec::node_unique_equality("Session", "key")).await?;
        }
        create_index(
            client,
            IndexSpec::NodeText {
                label: "Observation".into(),
                property: "text".into(),
                tenant_property: None,
            },
        )
        .await?;
        Ok(())
    })
    .await?;
    install_new(stage.path(), path)?;
    Ok(json!({"engagement_id":id,"schema":SCHEMA}))
}

pub async fn execute(path: &Path, action: Action) -> Result<Vec<u8>> {
    execute_scoped(path, action, None, None).await
}

pub(crate) async fn execute_scoped(
    path: &Path,
    action: Action,
    expected_id: Option<&str>,
    cleanup: Option<&mut ObservationCleanup>,
) -> Result<Vec<u8>> {
    action.validate()?;
    let writer = action.write_kind();
    let guard = lock_engagement(path, writer.is_some())?;
    let root = locked_root(&guard)?;
    let database = root.join(DATABASE);
    let meta = database
        .symlink_metadata()
        .context("uninitialized engagement")?;
    ensure!(
        meta.is_dir() && !platform::is_link(&meta),
        "engagement database must be a directory"
    );
    let reader = open_reader(&root).await?;
    let header = read_engagement_id(&reader).await.and_then(|id| {
        ensure!(
            expected_id.is_none_or(|expected| expected == id),
            "engagement identity changed"
        );
        if let Action::CreateSnapshot(args) = &action {
            ensure!(
                args.expect_engagement_id
                    .as_ref()
                    .is_none_or(|expected| expected == &id),
                "snapshot engagement mismatch"
            );
        }
        Ok(id)
    });
    if let Some(kind) = writer {
        // An already visible original is immutable. Resolve a retry while
        // holding the exclusive lock, after checking the bound identity. A
        // reader miss is inconclusive and must be rechecked by the writer.
        if let (Ok(owner), Action::Put(request)) = (&header, &action) {
            match request.retry(&reader, owner).await {
                Ok(Some(receipt)) => return close_after(reader, Ok(receipt)).await,
                Err(error) => return close_after(reader, Err(error)).await,
                Ok(None) => {}
            }
        }
        let engagement_id = close_after(reader, header).await?;
        write_once(&root, kind, cleanup, async |client| {
            run_action(&root, client, &engagement_id, action).await
        })
        .await
    } else {
        let result = match header {
            Ok(id) => run_action(&root, &reader, &id, action).await,
            Err(error) => Err(error),
        };
        close_after(reader, result).await
    }
}

/// Validate the engagement and read its metadata through one managed
/// checkpoint. The caller holds the directory lock (or owns a private stage).
/// Always close the reader before copying the engine or opening a writer.
pub(crate) async fn inspect<T>(
    root: &Path,
    read: impl AsyncFnOnce(&Client, &str) -> Result<T>,
) -> Result<(String, T)> {
    let metadata = root.join(DATABASE).symlink_metadata()?;
    ensure!(
        metadata.is_dir() && !platform::is_link(&metadata),
        "invalid engagement database directory"
    );
    let reader = open_reader(root).await?;
    let result = async {
        let id = read_engagement_id(&reader).await?;
        let data = read(&reader, &id).await?;
        Ok((id, data))
    }
    .await;
    close_after(reader, result).await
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

// Select and box just the requested operation before polling it. An async
// match over every action keeps a large dispatch frame on the MCP worker
// stack while polling even unrelated operations in debug builds.
fn run_action<'a>(
    root: &'a Path,
    client: &'a Client,
    engagement_id: &'a str,
    action: Action,
) -> BoxFuture<'a, Result<Vec<u8>>> {
    fn encode<'a, T: serde::Serialize>(
        result: impl Future<Output = Result<T>> + Send + 'a,
    ) -> BoxFuture<'a, Result<Vec<u8>>> {
        Box::pin(async move { Ok(serde_json::to_vec(&result.await?)?) })
    }

    match action {
        Action::Subscription(input) => encode(input.apply(root, client, engagement_id)),
        Action::SearchWrite(input) => encode(input.apply(root, client, engagement_id)),
        Action::PinNvd(pin) => encode(pin.apply(root, client, engagement_id)),
        Action::Datasets(read) => Box::pin(read.apply(root, client, engagement_id)),
        Action::Kev(read) => Box::pin(read.apply(root, client, engagement_id)),
        Action::Template(command) => Box::pin(command.apply(client, engagement_id)),
        Action::Report(command) => Box::pin(command.apply(root, client, engagement_id)),
        Action::Timeline(command) => encode(command.apply(root, client, engagement_id)),
        Action::Hypothesis(command) => encode(command.apply(root, client, engagement_id)),
        Action::Research(command) => encode(command.apply(root, client, engagement_id)),
        Action::Finding(command) => {
            encode(crate::findings::apply(root, client, engagement_id, command))
        }
        Action::CreateSnapshot(args) => encode(args.create(root, client, engagement_id)),
        Action::RecallHandoff(args) => encode(args.apply(root, client, engagement_id)),
        Action::CreateSession(args) => encode(args.create(client, engagement_id)),
        Action::ListSessions(args) => encode(args.list(client, engagement_id)),
        Action::ResumeSession { id } => {
            encode(async move { notebook::resume(client, engagement_id, &id).await })
        }
        Action::TaskHistory(page) => encode(page.read(client, engagement_id)),
        Action::UpdateTask(task) => encode(task.apply(client, engagement_id)),
        Action::CreateTask(task) => encode(task.create(client, engagement_id)),
        Action::ListObservations(page) => encode(catalog::list(client, engagement_id, page)),
        Action::Annotate(edit) => encode(annotations::append(client, engagement_id, edit)),
        Action::AnnotationHistory(page) => {
            encode(annotations::history(client, engagement_id, page))
        }
        Action::ListAnnotations(page) => encode(annotations::list(client, engagement_id, page)),
        Action::ListSessionRecords {
            records,
            page,
            status,
        } => encode(async move {
            records
                .list(client, engagement_id, page, status.as_deref())
                .await
        }),
        Action::Session { id } => {
            encode(
                async move { crate::migration::sessions::show(client, engagement_id, &id).await },
            )
        }
        Action::TaskProgress { id } => Box::pin(async move {
            crate::migration::session_records::TASK_PROGRESS
                .show(client, engagement_id, &id)
                .await
        }),
        Action::ContextSnapshot { id } => Box::pin(async move {
            crate::migration::session_records::CONTEXT_SNAPSHOTS
                .show(client, engagement_id, &id)
                .await
        }),
        Action::Relationship { id } => Box::pin(async move {
            crate::migration::relationships::show(client, engagement_id, &id).await
        }),
        Action::MemoryEntry { id } => {
            Box::pin(
                async move { crate::migration::entries::show(client, engagement_id, &id).await },
            )
        }
        Action::Doctor => Box::pin(async move {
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
        }),
        Action::Search { query, limit } => Box::pin(async move {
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
        }),
        Action::Get { id } => Box::pin(async move {
            let record = retrieve(client, &id)
                .await?
                .context("observation not found")?;
            Ok(record.bytes)
        }),
        Action::ReadArtifact { id } => Box::pin(async move {
            let record = retrieve(client, &id)
                .await?
                .context("observation not found")?;
            Ok(serde_json::to_vec(&record.artifact(engagement_id, &id))?)
        }),
        Action::ReadArtifacts { ids } => Box::pin(async move {
            // Fetch one original at a time to bound decoded data. Publish
            // nothing unless every lookup and integrity check succeeds.
            let mut remaining = MAX_INLINE;
            let mut observations = Vec::with_capacity(ids.len());
            for id in ids {
                let record = retrieve(client, &id)
                    .await?
                    .context("observation not found")?;
                remaining = remaining
                    .checked_sub(record.bytes.len())
                    .context("batch exceeds 1 MiB of original bytes")?;
                observations.push(record.artifact(engagement_id, &id));
            }
            Ok(serde_json::to_vec(&json!({
                "engagement_id": engagement_id, "observations": observations
            }))?)
        }),
        Action::Show { id } => Box::pin(async move {
            let record = retrieve(client, &id)
                .await?
                .context("observation not found")?;
            Ok(serde_json::to_vec(
                &json!({"engagement_id":engagement_id,"observation_id":id,
                "source":record.source,"sha256":record.sha256,"bytes":record.bytes.len(),"ingested_unix_ms":record.ingested_unix_ms}),
            )?)
        }),
        Action::Put(request) => Box::pin(async move { request.write(client, engagement_id).await }),
    }
}

pub(crate) async fn observation_digest(client: &Client, id: &str) -> Result<String> {
    Ok(retrieve(client, id)
        .await?
        .context("linked observation not found")?
        .sha256)
}

pub(crate) struct Original {
    pub(crate) bytes: Vec<u8>,
    pub(crate) source: String,
    pub(crate) sha256: String,
    pub(crate) ingested_unix_ms: u64,
}

impl Original {
    fn artifact(&self, engagement_id: &str, id: &str) -> Value {
        json!({
            "engagement_id": engagement_id, "observation_id": id,
            "source": self.source, "sha256": self.sha256, "bytes": self.bytes.len(),
            "content_base64": STANDARD.encode(&self.bytes), "ingested_unix_ms": self.ingested_unix_ms
        })
    }
}

pub(crate) async fn retrieve(client: &Client, id: &str) -> Result<Option<Original>> {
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
