//! Local evidence storage for Tinybrain v4.
use anyhow::{Context, Result, ensure};
use clap::{Parser, Subcommand};
use std::io::{Read, Write};
use std::path::PathBuf;
use store::annotations;

mod artifacts;
mod backup;
mod datasets;
mod findings;
mod kev;
mod mcp;
mod migration;
mod platform;
mod store;

#[derive(Parser)]
#[command(
    version,
    about = "Store and retrieve original research evidence in a local engagement",
    after_help = "New engine tables and write-ahead logs use Zstandard by default. Set TINYBRAIN_SST_COMPRESSION=none to disable compression for new writes."
)]
struct Cli {
    /// Private engagement directory. Its parent must already exist.
    #[arg(long, global = true)]
    data_dir: Option<PathBuf>,
    #[command(subcommand)]
    command: Command,
}

#[derive(Subcommand)]
enum Command {
    /// Import, list, verify, search and compare local reference datasets.
    Datasets {
        #[command(subcommand)]
        command: datasets::Command,
    },
    /// Import, verify or search a local CISA KEV catalog snapshot.
    Kev {
        #[command(subcommand)]
        command: kev::Command,
    },
    /// Edit, inspect or export a versioned timeline report template.
    Template {
        #[command(subcommand)]
        command: findings::templates::Command,
    },
    /// Preserve and reproduce an analysis of selected timeline revisions.
    Report {
        #[command(subcommand)]
        command: findings::reports::Command,
    },
    /// Reconstruct a chronology or compare events as of an earlier revision sequence.
    Timeline {
        #[command(subcommand)]
        command: findings::timeline::Command,
    },
    /// Propose or review a claim using evidence from specific finding decisions.
    Hypothesis {
        #[command(subcommand)]
        command: findings::hypotheses::Command,
    },
    /// Find and recheck records across one engagement.
    Research {
        #[command(subcommand)]
        command: findings::research::Command,
    },
    /// Record and review an evidence-linked finding.
    Finding {
        #[command(subcommand)]
        command: findings::Command,
    },
    /// Stream, verify and reconcile native original files.
    Artifact {
        #[command(subcommand)]
        command: artifacts::Command,
    },
    /// Inspect or import data from a legacy Tinybrain database.
    Migration {
        #[command(subcommand)]
        command: Migration,
    },
    /// Atomically initialize a new, private engagement.
    Init,
    /// Serve this engagement over MCP stdio.
    Mcp {
        /// Enable MCP writes to this engagement, including finding assessments.
        #[arg(long)]
        allow_write: bool,
        /// Refuse to serve a different notebook, even on the first connection.
        #[arg(long)]
        expect_engagement_id: Option<String>,
    },
    /// Copy a closed engagement into a new backup directory with a SHA-256 manifest.
    Backup {
        #[arg(long)]
        into: PathBuf,
    },
    /// Verify a backup and restore into the new engagement named by --data-dir.
    Restore {
        #[arg(long)]
        from: PathBuf,
    },
    /// Verify the backup format and complete engine file set against its SHA-256 manifest.
    VerifyBackup {
        path: PathBuf,
        /// Include logical bytes by component and remaining backup limits.
        #[arg(long)]
        storage: bool,
    },
    /// Read the persisted engagement identity, schema version and record counts.
    Doctor,
    /// Find observations by text in this engagement using the native Helix index.
    Search {
        query: String,
        #[arg(long, default_value_t = 20, value_parser = clap::value_parser!(u32).range(1..=100))]
        limit: u32,
    },
    /// Read a native or imported task progress record by ID.
    TaskProgress {
        #[command(subcommand)]
        command: LegacyRecord,
    },
    /// Capture or read a session context snapshot.
    ContextSnapshot {
        #[command(subcommand)]
        command: SnapshotCommand,
    },
    /// Create, discover, or resume a session in this engagement.
    Session {
        #[command(subcommand)]
        command: SessionCommand,
    },
    /// Read an imported relationship and its directed endpoints.
    Relationship {
        #[command(subcommand)]
        command: LegacyRecord,
    },
    /// Read a migrated memory entry and verify its content digest.
    MemoryEntry {
        #[command(subcommand)]
        command: EntryCommand,
    },
    /// Record attributed interpretations and read their revision history.
    Annotation {
        #[command(subcommand)]
        command: Annotation,
    },
    /// Add or retrieve an immutable observation.
    Observation {
        #[command(subcommand)]
        command: Observation,
    },
}

#[derive(Subcommand)]
enum Migration {
    /// Read a closed legacy Tinybrain database and print its inventory as JSON.
    Inspect { source: PathBuf },
    /// Add task progress records to a completed session import. Rerun to resume.
    ImportTaskProgress {
        source: PathBuf,
        #[arg(long)]
        into: PathBuf,
    },
    /// Add context snapshots to a completed session import. Rerun to resume.
    ImportContextSnapshots {
        source: PathBuf,
        #[arg(long)]
        into: PathBuf,
    },
    /// Add directed relationships from the original database after importing its entries.
    ImportRelationships {
        source: PathBuf,
        #[arg(long)]
        into: PathBuf,
    },
    /// Add legacy memory entries to a completed session import. Rerun to resume.
    ImportEntries {
        source: PathBuf,
        /// PocketBase local storage directory (defaults to storage beside the database).
        #[arg(long)]
        storage: Option<PathBuf>,
        #[arg(long)]
        into: PathBuf,
    },
    /// Import session records into a new engagement or resume the same import.
    ImportSessions {
        source: PathBuf,
        #[arg(long)]
        into: PathBuf,
        #[arg(long)]
        resume: bool,
    },
}

#[derive(Subcommand)]
enum SessionCommand {
    /// Verify a saved handoff receipt and check for changes since capture.
    Recall(migration::snapshots::Recall),
    /// Start an active session and print its stable ID.
    Create(migration::sessions::notebook::Create),
    /// Discover native and imported sessions.
    List(migration::sessions::notebook::List),
    /// Read session fields. Omit the ID to read its exact UTF-8 bytes from stdin.
    Show {
        #[arg(allow_hyphen_values = true)]
        id: Option<String>,
    },
    /// Reopen a session with the first page of saved tasks and context snapshots.
    Resume {
        #[arg(allow_hyphen_values = true)]
        id: Option<String>,
    },
}

#[derive(Subcommand)]
enum SnapshotCommand {
    /// Freeze notes, selected task revisions, evidence digests and omissions.
    Create(Box<migration::snapshots::Create>),
    /// Read a native or imported snapshot. Omit the ID to read it from stdin.
    Show {
        #[arg(allow_hyphen_values = true)]
        id: Option<String>,
    },
}

#[derive(Subcommand)]
enum LegacyRecord {
    /// Print the original fields and source digest. Omit ID to read its exact UTF-8 bytes from stdin.
    Show {
        #[arg(allow_hyphen_values = true)]
        id: Option<String>,
    },
}

#[derive(Subcommand)]
enum EntryCommand {
    /// Print fields, content digest, and any imported file references.
    Show {
        #[arg(allow_hyphen_values = true)]
        id: Option<String>,
    },
    /// Verify an imported original against its entry manifest and print a JSON receipt.
    VerifyFile {
        id: String,
        field: String,
        name: String,
    },
    /// Write one verified original attachment to stdout.
    GetFile {
        id: String,
        field: String,
        name: String,
    },
}

#[derive(Subcommand)]
enum Annotation {
    /// Append a revision from UTF-8 stdin. Use base zero for a new annotation.
    Put {
        observation_id: String,
        annotation_id: String,
        #[arg(long)]
        base: u32,
        #[arg(long)]
        author: String,
        #[arg(long, value_enum)]
        kind: annotations::Kind,
    },
    /// Read an annotation's revisions in ascending order.
    History(annotations::History),
    /// List the named annotations attached to an observation.
    List(annotations::List),
}

#[derive(Subcommand)]
enum Observation {
    /// List observations by ID, optionally matching their source and original SHA-256.
    List(store::catalog::List),
    /// Read original bytes from stdin. The same ID, source and bytes can be retried.
    Put {
        id: String,
        #[arg(long)]
        source: String,
    },
    /// Read a JSON object with 1 to 32 observations from stdin (1 MiB total decoded).
    PutBatch,
    /// Read 1 to 32 distinct observations in order as verified base64 JSON (1 MiB total).
    GetBatch {
        #[arg(required = true, num_args = 1..=32)]
        ids: Vec<String>,
    },
    /// Read the acquisition metadata and verified evidence digest.
    Show { id: String },
    /// Write the original artifact bytes to stdout after verifying their hash.
    Get { id: String },
}

fn main() -> std::process::ExitCode {
    // Set the private creation mask before constructing Tokio's worker threads.
    #[cfg(unix)]
    unsafe {
        libc::umask(0o077)
    };
    let cli = Cli::parse();
    let result = tokio::runtime::Builder::new_multi_thread()
        .enable_all()
        .build()
        .map_err(anyhow::Error::from)
        .and_then(|runtime| runtime.block_on(run(cli)));
    match result {
        Ok(()) => std::process::ExitCode::SUCCESS,
        Err(error) => {
            eprintln!("tinybrain: {error:#}");
            std::process::ExitCode::FAILURE
        }
    }
}

async fn run(cli: Cli) -> Result<()> {
    if let Command::Migration { command } = &cli.command {
        if cli.data_dir.is_some() {
            match command {
                Migration::Inspect { .. } => {
                    anyhow::bail!("migration inspect uses the source path only")
                }
                _ => anyhow::bail!("select the import destination with --into"),
            }
        }
        let result = match command {
            Migration::Inspect { source } => serde_json::to_string(&migration::inspect(source)?)?,
            Migration::ImportContextSnapshots { source, into } => {
                migration::session_records::CONTEXT_SNAPSHOTS
                    .import(source, into)
                    .await?
                    .to_string()
            }
            Migration::ImportTaskProgress { source, into } => {
                migration::session_records::TASK_PROGRESS
                    .import(source, into)
                    .await?
                    .to_string()
            }
            Migration::ImportRelationships { source, into } => {
                migration::relationships::import(source, into)
                    .await?
                    .to_string()
            }
            Migration::ImportEntries {
                source,
                into,
                storage,
            } => migration::entries::import(source, into, storage.as_deref())
                .await?
                .to_string(),
            Migration::ImportSessions {
                source,
                into,
                resume,
            } => migration::sessions::import(source, into, *resume)
                .await?
                .to_string(),
        };
        println!("{result}");
        return Ok(());
    }
    if let Command::VerifyBackup { path, storage } = &cli.command {
        ensure!(
            cli.data_dir.is_none(),
            "verify-backup uses the backup path only"
        );
        println!("{}", backup::verify(path, *storage)?);
        return Ok(());
    }
    let path = cli.data_dir.context("--data-dir is required")?;
    let compare_markdown = matches!(&cli.command,
        Command::Research { command: findings::research::Command::Compare(input) } if input.markdown
    );
    let raw_bytes = matches!(
        &cli.command,
        Command::Observation {
            command: Observation::Get { .. }
        } | Command::Report {
            command: findings::reports::Command::Export { .. }
                | findings::reports::Command::Render { .. }
        } | Command::Template {
            command: findings::templates::Command::Export(_)
        }
    );
    let output = match cli.command {
        Command::Datasets { command } => command.execute(&path).await?,
        Command::Kev { command } => command.execute(&path).await?,
        Command::Artifact { command } => return artifacts::execute(&path, command).await,
        Command::MemoryEntry {
            command: EntryCommand::GetFile { id, field, name },
        } => {
            return migration::files::read_attachment(
                &path,
                &id,
                &field,
                &name,
                Some(&mut std::io::stdout().lock()),
            )
            .await
            .map(|_| ());
        }
        Command::MemoryEntry {
            command: EntryCommand::VerifyFile { id, field, name },
        } => serde_json::to_vec(
            &migration::files::read_attachment(&path, &id, &field, &name, None).await?,
        )?,
        Command::Mcp {
            allow_write,
            expect_engagement_id,
        } => return mcp::serve(path, allow_write, expect_engagement_id).await,
        Command::Backup { into } => serde_json::to_vec(&backup::create(&path, &into).await?)?,
        Command::Restore { from } => serde_json::to_vec(&backup::restore(&from, &path).await?)?,
        Command::VerifyBackup { .. } => unreachable!(),
        Command::Init => serde_json::to_vec(&store::init(&path).await?)?,
        command => {
            // Read bounded input before taking a writer lock. A stalled pipe
            // should not prevent another client from opening the engagement.
            let action = match command {
                Command::Template { mut command } => {
                    command.read_input()?;
                    store::Action::Template(command)
                }
                Command::Report { mut command } => {
                    command.read_input()?;
                    store::Action::Report(command)
                }
                Command::Timeline { command } => store::Action::Timeline(command),
                Command::Hypothesis { command } => store::Action::Hypothesis(command),
                Command::Research { command } => store::Action::Research(command),
                Command::Finding { command } => store::Action::Finding(command),
                Command::Doctor => store::Action::Doctor,
                Command::TaskProgress {
                    command: LegacyRecord::Show { id },
                } => store::Action::TaskProgress { id: legacy_id(id)? },
                Command::ContextSnapshot {
                    command: SnapshotCommand::Create(args),
                } => store::Action::CreateSnapshot(*args),
                Command::ContextSnapshot {
                    command: SnapshotCommand::Show { id },
                } => store::Action::ContextSnapshot { id: legacy_id(id)? },
                Command::Relationship {
                    command: LegacyRecord::Show { id },
                } => store::Action::Relationship { id: legacy_id(id)? },
                Command::Session { command } => match command {
                    SessionCommand::Recall(args) => store::Action::RecallHandoff(args),
                    SessionCommand::Create(args) => store::Action::CreateSession(args),
                    SessionCommand::List(args) => store::Action::ListSessions(args),
                    SessionCommand::Show { id } => store::Action::Session { id: legacy_id(id)? },
                    SessionCommand::Resume { id } => {
                        store::Action::ResumeSession { id: legacy_id(id)? }
                    }
                },
                Command::MemoryEntry {
                    command: EntryCommand::Show { id },
                } => store::Action::MemoryEntry { id: legacy_id(id)? },
                Command::Annotation { command } => match command {
                    Annotation::History(page) => store::Action::AnnotationHistory(page),
                    Annotation::List(page) => store::Action::ListAnnotations(page),
                    Annotation::Put {
                        observation_id,
                        annotation_id,
                        base,
                        author,
                        kind,
                    } => {
                        let mut text = String::new();
                        std::io::stdin()
                            .take(annotations::MAX_TEXT as u64 + 1)
                            .read_to_string(&mut text)
                            .context("annotation requires UTF-8 input")?;
                        store::Action::Annotate(annotations::Edit {
                            observation_id,
                            annotation_id,
                            base,
                            author,
                            kind,
                            text,
                        })
                    }
                },
                Command::Search { query, limit } => store::Action::Search {
                    query,
                    limit: limit as usize,
                },
                Command::Observation {
                    command: Observation::List(page),
                } => store::Action::ListObservations(page),
                Command::Observation {
                    command: Observation::Show { id },
                } => store::Action::Show { id },
                Command::Observation {
                    command: Observation::Get { id },
                } => store::Action::Get { id },
                Command::Observation {
                    command: Observation::GetBatch { ids },
                } => store::Action::ReadArtifacts { ids },
                Command::Observation {
                    command: Observation::Put { id, source },
                } => {
                    let mut bytes = Vec::new();
                    std::io::stdin()
                        .take(store::MAX_INLINE as u64 + 1)
                        .read_to_end(&mut bytes)?;
                    store::Action::Put(store::ingest::Request::single(id, source, bytes))
                }
                Command::Observation {
                    command: Observation::PutBatch,
                } => {
                    let mut body = Vec::new();
                    std::io::stdin()
                        .take(store::ingest::MAX_REQUEST as u64 + 1)
                        .read_to_end(&mut body)?;
                    anyhow::ensure!(
                        body.len() <= store::ingest::MAX_REQUEST,
                        "batch JSON exceeds 2 MiB"
                    );
                    let input: store::ingest::Batch = serde_json::from_slice(&body)?;
                    store::Action::Put(input.decode()?)
                }
                Command::Datasets { .. }
                | Command::Kev { .. }
                | Command::Artifact { .. }
                | Command::Mcp { .. }
                | Command::MemoryEntry {
                    command: EntryCommand::GetFile { .. } | EntryCommand::VerifyFile { .. },
                }
                | Command::Migration { .. }
                | Command::Init
                | Command::Backup { .. }
                | Command::Restore { .. }
                | Command::VerifyBackup { .. } => unreachable!(),
            };
            store::execute(&path, action).await?
        }
    };
    let mut stdout = std::io::stdout().lock();
    if compare_markdown {
        let comparison = serde_json::from_slice(&output)?;
        stdout.write_all(findings::research::compare::markdown(&comparison).as_bytes())?;
        return Ok(());
    }
    stdout.write_all(&output)?;
    if !raw_bytes {
        writeln!(stdout)?;
    }
    Ok(())
}

fn legacy_id(id: Option<String>) -> Result<String> {
    if let Some(id) = id {
        return Ok(id);
    }
    let mut input = String::new();
    std::io::stdin()
        .take(store::MAX_INLINE as u64 + 1)
        .read_to_string(&mut input)
        .context("legacy ID must be UTF-8")?;
    Ok(input)
}
