//! Summarize retained SlateDB compaction records from a closed, verified copy.
//! Decode each record in an isolated in-memory store. No database is opened.
use anyhow::{Context, Result, ensure};
use object_store::{ObjectStoreExt, memory::InMemory, path::Path};
use serde_json::json;
use sha2::{Digest, Sha256};
use slatedb::{
    admin::AdminBuilder,
    compactor::{Compaction, CompactionStatus},
};
use std::{
    cmp::Reverse,
    collections::{BTreeMap, HashSet},
    env, fs,
    sync::Arc,
};

#[derive(Default)]
struct History {
    workers: HashSet<String>,
    first_outputs: HashSet<u128>,
    same_start: usize,
    longest_same_start: usize,
    saved: HashSet<u128>,
    resumed: HashSet<u128>,
    reused: HashSet<u128>,
    last: Option<CompactionStatus>,
}

impl History {
    // Compare only the first Running observation of each distinct worker.
    // Heartbeats can repeat a state or show progress within one worker.
    fn observe_worker(&mut self, worker: &str, tables: impl Iterator<Item = u128>) {
        if !self.workers.insert(worker.to_owned()) {
            return;
        }
        let outputs = tables.collect();
        if self.first_outputs != outputs {
            self.first_outputs = outputs;
            self.same_start = 0;
        }
        self.same_start += 1;
        self.longest_same_start = self.longest_same_start.max(self.same_start);
    }

    fn observe(&mut self, job: &Compaction) {
        self.last = Some(job.status());
        // Follow the same output ID from a released job through a later claim
        // into the worker's finished output. A worker change alone cannot show
        // how much progress survived a restart.
        match job.status() {
            CompactionStatus::Scheduled | CompactionStatus::Running => {
                let running = job.status() == CompactionStatus::Running;
                if running && let Some(worker) = job.worker() {
                    self.observe_worker(
                        &worker.worker_id,
                        job.subcompactions()
                            .iter()
                            .flat_map(|range| range.output_ssts())
                            .map(|table| u128::from(table.id.value())),
                    );
                }
                for range in job.subcompactions() {
                    for table in range.output_ssts() {
                        let id = u128::from(table.id.value());
                        if !running {
                            self.saved.insert(id);
                        } else if self.saved.contains(&id) {
                            self.resumed.insert(id);
                        }
                    }
                }
            }
            CompactionStatus::Compacted => {
                for table in job.output_ssts() {
                    let id = u128::from(table.id.value());
                    if self.resumed.contains(&id) {
                        self.reused.insert(id);
                    }
                }
            }
            _ => {}
        }
    }
}

#[tokio::main(flavor = "current_thread")]
async fn main() -> Result<()> {
    let mut args = env::args_os().skip(1);
    let dir = args.next().context("expected a compactions directory")?;
    ensure!(args.next().is_none(), "expected one directory");
    ensure!(fs::symlink_metadata(&dir)?.is_dir(), "expected a directory");
    let mut records = BTreeMap::new();
    for entry in fs::read_dir(dir)? {
        let entry = entry?;
        ensure!(entry.file_type()?.is_file(), "expected a regular file");
        let path = entry.path();
        let version: u64 = path
            .file_stem()
            .and_then(|s| s.to_str())
            .context("missing record number")?
            .parse()?;
        ensure!(
            entry.file_name() == format!("{version:020}.compactions").as_str(),
            "unexpected record name"
        );
        records.insert(version, path);
    }
    ensure!(!records.is_empty(), "no retained compaction records");

    let mut jobs = BTreeMap::<_, History>::new();
    let mut pending = 0;
    let mut bytes = 0;
    let mut hash = Sha256::new();
    for (&version, path) in &records {
        let data = fs::read(path)?;
        bytes += data.len();
        hash.update(version.to_be_bytes());
        hash.update(Sha256::digest(&data));
        let store = Arc::new(InMemory::new());
        let key = Path::from(format!("snapshot/compactions/{version:020}.compactions"));
        store.put(&key, data.into()).await?;
        let state = AdminBuilder::new("snapshot", store)
            .build()
            .read_compactions(Some(version))
            .await?
            .context("missing in-memory compaction record")?;
        // Only the latest record describes pending work, including output awaiting commit.
        pending = 0;
        for job in state.recent_compactions() {
            jobs.entry(job.id()).or_default().observe(job);
            pending += usize::from(job.active());
        }
    }

    let mut counts = BTreeMap::new();
    for job in jobs.values() {
        *counts.entry(job.workers.len()).or_insert(0usize) += 1;
    }
    let mut ranked = jobs
        .iter()
        .filter(|(_, job)| job.workers.len() > 1)
        .collect::<Vec<_>>();
    ranked.sort_by_key(|(_, job)| Reverse(job.workers.len()));
    let most_workers = ranked
        .iter()
        .take(5)
        .map(|(id, job)| {
            json!({
                "job": id.to_string(), "workers": job.workers.len(), "last_observed": job.last,
                "longest_same_start": job.longest_same_start,
                "saved": job.saved.len(), "resumed": job.resumed.len(), "reused": job.reused.len()
            })
        })
        .collect::<Vec<_>>();
    let digest: String = hash
        .finalize()
        .iter()
        .map(|byte| format!("{byte:02x}"))
        .collect();
    println!(
        "{}",
        json!({
            "records": records.len(), "bytes": bytes, "records_sha256": digest,
            "first_version": records.keys().next(), "last_version": records.keys().next_back(),
            "jobs_seen": jobs.len(), "pending_at_end": pending,
            "observed_completed": jobs.values().filter(|j| j.last == Some(CompactionStatus::Completed)).count(),
            "observed_failed": jobs.values().filter(|j| j.last == Some(CompactionStatus::Failed)).count(),
            "jobs_by_distinct_running_workers": counts, "most_workers": most_workers,
            "outputs_saved": jobs.values().map(|j| j.saved.len()).sum::<usize>(),
            "outputs_resumed": jobs.values().map(|j| j.resumed.len()).sum::<usize>(),
            "outputs_reused": jobs.values().map(|j| j.reused.len()).sum::<usize>(),
            "jobs_with_reused_output": jobs.values().filter(|j| !j.reused.is_empty()).count(),
        })
    );
    Ok(())
}

#[test]
fn first_observed_tables_are_compared_by_id_once_per_worker() {
    let mut job = History::default();
    job.observe_worker("a", [].into_iter());
    job.observe_worker("a", [1].into_iter());
    job.observe_worker("b", [].into_iter());
    assert_eq!(job.longest_same_start, 2);
    job.observe_worker("c", [1, 2].into_iter());
    job.observe_worker("d", [2, 1].into_iter());
    job.observe_worker("e", [1, 2].into_iter());
    job.observe_worker("f", [1, 3].into_iter());
    assert_eq!(job.workers.len(), 6);
    assert_eq!(job.longest_same_start, 3);
    assert_eq!(job.same_start, 1);
}
