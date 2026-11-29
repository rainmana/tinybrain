use anyhow::{Context, Result, bail, ensure};
use base64::{Engine, engine::general_purpose::STANDARD};
use helix_db::{Client, HelixDbSource, dsl::prelude::*};
use serde_json::{Value, json};
use sha2::{Digest, Sha256};
use std::{
    ffi::CString,
    fs::{File, OpenOptions},
    os::fd::AsRawFd,
    os::unix::{
        ffi::OsStrExt,
        fs::{MetadataExt, OpenOptionsExt},
    },
    path::{Path, PathBuf},
    time::SystemTime,
};

pub const MAX_INLINE: usize = 1024 * 1024;
const SCHEMA: &str = "1";

fn sha256_hex(bytes: &[u8]) -> String {
    Sha256::digest(bytes)
        .iter()
        .map(|byte| format!("{byte:02x}"))
        .collect()
}

pub enum Action {
    Doctor,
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
            Self::Doctor => Ok(()),
            Self::Get { id } | Self::Show { id } | Self::ReadArtifact { id } => validate_id(id),
            Self::Put { id, source, bytes } => {
                validate_id(id)?;
                ensure!(
                    !source.trim().is_empty() && source.len() <= 2048,
                    "source must contain 1 to 2048 bytes"
                );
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

fn validate_id(id: &str) -> Result<()> {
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

fn disk(root: &Path) -> HelixDbSource {
    HelixDbSource::Disk {
        root: root.into(),
        database: "engagement".into(),
    }
}

async fn close_after<T>(client: Client, result: Result<T>) -> Result<T> {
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

pub(crate) fn install_new(from: &Path, to: &Path) -> Result<()> {
    let from = CString::new(from.as_os_str().as_bytes())?;
    let to = CString::new(to.as_os_str().as_bytes())?;
    // RENAME_NOREPLACE also protects an existing empty directory during a race.
    let status = unsafe {
        libc::renameat2(
            libc::AT_FDCWD,
            from.as_ptr(),
            libc::AT_FDCWD,
            to.as_ptr(),
            libc::RENAME_NOREPLACE,
        )
    };
    if status == -1 {
        return Err(std::io::Error::last_os_error()).context("publishing new engagement directory");
    }
    Ok(())
}

async fn create_index(client: &Client, spec: IndexSpec) -> Result<()> {
    let reply: Value = client
        .query(QueryRequest::write(
            write_batch()
                .var_as("operation", g().create_index_if_not_exists(spec))
                .returning(["operation"]),
        ))
        .send()
        .await?;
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
    ensure!(
        path.file_name().is_some(),
        "select a new engagement directory"
    );
    ensure!(!path.try_exists()?, "engagement destination already exists");
    let parent = path
        .parent()
        .filter(|p| !p.as_os_str().is_empty())
        .unwrap_or(Path::new("."));
    let stage = tempfile::Builder::new()
        .prefix(".tinybrain-init-")
        .tempdir_in(parent)?;
    let client = Client::open(disk(stage.path())).await?;
    let id = uuid::Uuid::new_v4().to_string();
    let write = QueryRequest::write(
        write_batch()
            .var_as(
                "created",
                g().add_n(
                    "TinybrainEngagement",
                    vec![("schema", SCHEMA), ("id", id.as_str())],
                )
                .count(),
            )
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
    File::open(parent)?
        .sync_all()
        .context("engagement published but parent directory sync failed")?;
    Ok(json!({"engagement_id":id,"schema":SCHEMA}))
}

pub(crate) fn lock_engagement(path: &Path, writer: bool) -> Result<File> {
    let dir = OpenOptions::new()
        .read(true)
        .custom_flags(libc::O_DIRECTORY | libc::O_NOFOLLOW)
        .open(path)?;
    let meta = dir.metadata()?;
    ensure!(
        meta.uid() == unsafe { libc::geteuid() } && meta.mode() & 0o077 == 0,
        "engagement directory must be private and owned by the current user"
    );
    if writer {
        dir.try_lock()
    } else {
        dir.try_lock_shared()
    }
    .context("engagement is busy; retry after the current operation completes")?;
    Ok(dir)
}

/// Address the checked directory inode even if its original path is renamed.
pub(crate) fn locked_root(directory: &File) -> PathBuf {
    PathBuf::from(format!("/proc/self/fd/{}", directory.as_raw_fd()))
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
    let writer = matches!(action, Action::Put { .. });
    let guard = lock_engagement(path, writer)?;
    let root = locked_root(&guard);
    let database = root.join("engagement");
    ensure!(
        database
            .symlink_metadata()
            .context("uninitialized engagement")?
            .file_type()
            .is_dir(),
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
        let engagement_id = close_after(reader, header).await?;
        let client = Client::open(disk(&root)).await?;
        let result = run_action(&client, &engagement_id, action).await;
        close_after(client, result).await
    } else {
        let result = match header {
            Ok(engagement_id) => run_action(&reader, &engagement_id, action).await,
            Err(error) => Err(error),
        };
        close_after(reader, result).await
    }
}

/// Read and close an engine handle while the caller holds the directory lock.
pub(crate) async fn inspect_closed(root: &Path) -> Result<String> {
    let metadata = root.join("engagement").symlink_metadata()?;
    ensure!(
        metadata.file_type().is_dir(),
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
        headers.len() == 1 && headers[0]["schema"] == SCHEMA,
        "unsupported or missing engagement schema"
    );
    let engagement_id = headers[0]["id"]
        .as_str()
        .context("missing engagement identity")?;
    uuid::Uuid::parse_str(engagement_id).context("invalid engagement identity")?;
    Ok(engagement_id.to_owned())
}

async fn run_action(client: &Client, engagement_id: &str, action: Action) -> Result<Vec<u8>> {
    match action {
        Action::Doctor => {
            let counts: Value = client
                .query(QueryRequest::read(
                    read_batch()
                        .var_as("observations", g().n_with_label("Observation").count())
                        .var_as("artifacts", g().n_with_label("Artifact").count())
                        .returning(["observations", "artifacts"]),
                ))
                .send()
                .await?;
            Ok(serde_json::to_vec(
                &json!({"engagement_id":engagement_id,"schema":SCHEMA,"counts":counts}),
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
            let digest = sha256_hex(&bytes);
            let created = if let Some(original) = retrieve(client, &id).await? {
                ensure!(
                    original.bytes == bytes && original.source == source,
                    "observation ID already refers to different evidence or source"
                );
                false
            } else {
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
                true
            };
            Ok(serde_json::to_vec(
                &json!({"engagement_id":engagement_id,"observation_id":id,"source":source,"sha256":digest,"bytes":bytes.len(),"created":created}),
            )?)
        }
    }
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
