//! Measure how many data blocks a short writer must encode again.
//! Each trial starts with a copy of the same four tables in memory.
use anyhow::{Context, Result, ensure};
use async_trait::async_trait;
use bytes::Bytes;
use object_store::memory::InMemory;
use serde::Serialize;
use serde_json::json;
use slatedb::{
    BlockTransformer, Db, Settings, WriteBatch,
    admin::AdminBuilder,
    compactor::CompactionStatus,
    config::{CompactorOptions, FlushOptions, FlushType},
};
use std::{
    collections::HashSet,
    sync::{Arc, Mutex},
    time::Duration,
};
use tokio::{sync::Notify, time::timeout};

const NAME: &str = "replay";
const ROWS: u32 = 1024;
const MARKER: &[u8] = b"tinybrain-replay-row";
const POLL: Duration = Duration::from_millis(50);
const STOPS: usize = 3;

fn value(i: u32) -> Vec<u8> {
    let mut data = vec![0; 2048];
    data[..MARKER.len()].copy_from_slice(MARKER);
    data[MARKER.len()..MARKER.len() + 4].copy_from_slice(&i.to_be_bytes());
    data
}

fn settings() -> Settings {
    Settings {
        manifest_poll_interval: POLL,
        compactor_options: None,
        garbage_collector_options: None,
        compression_codec: None,
        ..Settings::default()
    }
}

async fn inputs() -> Result<InMemory> {
    let store = Arc::new(InMemory::new());
    let db = Db::builder(NAME, store.clone())
        .with_settings(settings())
        .build()
        .await?;
    for group in 0..4 {
        let mut batch = WriteBatch::new();
        for i in (group..ROWS).step_by(4) {
            batch.put(i.to_be_bytes(), value(i));
        }
        db.write(batch).await?;
        db.flush_with_options(FlushOptions {
            flush_type: FlushType::MemTable,
        })
        .await?;
    }
    db.close().await?;
    Ok(store.fork())
}

#[derive(Default)]
struct Capture {
    returned: Vec<Bytes>,
    bytes: usize,
    blocked: Vec<Bytes>,
}

struct Gate {
    budget: usize,
    capture: Mutex<Capture>,
    paused: Notify,
}

#[async_trait]
impl BlockTransformer for Gate {
    async fn encode(&self, data: Bytes) -> Result<Bytes, slatedb::Error> {
        // Only uncompressed data blocks contain the marker. Exclude the
        // index, filters and statistics that also pass through this hook.
        if !data.windows(MARKER.len()).any(|w| w == MARKER) {
            return Ok(data);
        }
        // Let the previous table close while the worker builds the next one.
        tokio::task::yield_now().await;
        {
            let mut capture = self.capture.lock().unwrap();
            if capture.bytes + data.len() <= self.budget {
                capture.bytes += data.len();
                capture.returned.push(data.clone());
                return Ok(data);
            }
            capture.blocked.push(data);
        }
        self.paused.notify_one();
        std::future::pending().await
    }

    async fn decode(&self, data: Bytes) -> Result<Bytes, slatedb::Error> {
        Ok(data)
    }
}

#[derive(Serialize)]
struct Session {
    returned_bytes: usize,
    repeated_bytes: usize,
    blocked_bytes: usize,
    tables_after_close: usize,
}

#[derive(Serialize)]
struct Trial {
    table_kib: usize,
    budget_kib: Option<usize>,
    repeated_bytes: usize,
    output_tables: usize,
    values_verified: u32,
    sessions: Vec<Session>,
}

async fn trial(
    seed: &InMemory,
    table_kib: usize,
    budget_kib: Option<usize>,
) -> Result<(Trial, HashSet<Bytes>)> {
    let store = Arc::new(seed.fork());
    let admin = AdminBuilder::new(NAME, store.clone()).build();
    let mut options = CompactorOptions {
        exclusive_local_worker: true,
        poll_interval: POLL,
        commit_compacted_interval: POLL,
        ..CompactorOptions::default()
    };
    let worker = options.worker.as_mut().unwrap();
    worker.max_sst_size = table_kib * 1024;
    worker.max_subcompactions = 1;
    worker.compactions_poll_interval = POLL;
    worker.heartbeat_interval = Duration::MAX;
    let mut config = settings();
    config.compactor_options = Some(options);

    let mut blocks = HashSet::new();
    let mut blocked = Vec::new();
    let mut saved = Vec::new();
    let mut sessions = Vec::new();
    let stops = if budget_kib.is_some() { STOPS } else { 0 };
    for index in 0..=stops {
        let interrupt = index < stops;
        let gate = Arc::new(Gate {
            budget: if interrupt {
                budget_kib.unwrap() * 1024
            } else {
                usize::MAX
            },
            capture: Mutex::default(),
            paused: Notify::new(),
        });
        let db = Db::builder(NAME, store.clone())
            .with_settings(config.clone())
            .with_block_transformer(gate.clone())
            .build()
            .await?;
        if interrupt {
            gate.paused.notified().await;
        } else {
            while !admin.read_manifest(None).await?.unwrap().l0().is_empty() {
                tokio::time::sleep(POLL).await;
            }
        }
        db.close().await?;

        let outputs = if interrupt {
            let state = admin.read_compactions(None).await?.unwrap();
            let job = state
                .recent_compactions()
                .find(|j| j.status() == CompactionStatus::Scheduled)
                .context("missing scheduled merge after close")?;
            // SlateDB can omit the resume range until a table closes.
            ensure!(job.subcompactions().len() <= 1);
            job.subcompactions()
                .first()
                .map(|range| range.output_ssts().to_vec())
                .unwrap_or_default()
        } else {
            let manifest = admin.read_manifest(None).await?.unwrap();
            ensure!(manifest.compacted().len() == 1 && manifest.l0().is_empty());
            manifest.compacted()[0]
                .sst_views()
                .iter()
                .map(|v| v.sst.clone())
                .collect()
        };
        ensure!(outputs.starts_with(&saved), "lost a saved table");
        saved = outputs;

        let capture = std::mem::take(&mut *gate.capture.lock().unwrap());
        ensure!(capture.blocked.len() == usize::from(interrupt));
        // Count a block again only if a previous worker also returned it.
        ensure!(capture.returned.iter().collect::<HashSet<_>>().len() == capture.returned.len());
        let mut replayed = 0;
        for data in capture.returned {
            let size = data.len();
            if !blocks.insert(data) {
                replayed += size;
            }
        }
        sessions.push(Session {
            returned_bytes: capture.bytes,
            repeated_bytes: replayed,
            blocked_bytes: capture.blocked.first().map_or(0, Bytes::len),
            tables_after_close: saved.len(),
        });
        blocked.extend(capture.blocked);
    }
    // A 4 KiB block fits only one of these values. Each row is unique.
    ensure!(blocks.len() == ROWS as usize);
    ensure!(blocked.iter().all(|data| blocks.contains(data)));
    // The filter starts immediately after the data and one four-byte
    // checksum per block. The hook receives bytes before checksums.
    let encoded = blocks.iter().map(|data| data.len() + 4).sum::<usize>();
    ensure!(encoded as u64 == saved.iter().map(|s| s.info.filter_offset).sum::<u64>());
    let db = Db::builder(NAME, store)
        .with_settings(settings())
        .build()
        .await?;
    for i in 0..ROWS {
        ensure!(db.get(i.to_be_bytes()).await?.unwrap() == value(i));
    }
    db.close().await?;
    Ok((
        Trial {
            table_kib,
            budget_kib,
            repeated_bytes: sessions.iter().map(|s| s.repeated_bytes).sum(),
            output_tables: saved.len(),
            values_verified: ROWS,
            sessions,
        },
        blocks,
    ))
}

async fn measure(tables: &[usize], budgets: &[usize]) -> Result<Vec<Trial>> {
    let seed = inputs().await?;
    let mut trials = Vec::new();
    for &table in tables {
        let (control, expected) = trial(&seed, table, None).await?;
        ensure!(control.repeated_bytes == 0);
        trials.push(control);
        for &budget in budgets {
            let (report, actual) = trial(&seed, table, Some(budget)).await?;
            ensure!(actual == expected, "different blocks after restart");
            trials.push(report);
        }
    }
    Ok(trials)
}

#[tokio::main(flavor = "current_thread")]
async fn main() -> Result<()> {
    let trials = timeout(
        Duration::from_secs(180),
        measure(&[512, 256, 128], &[192, 384, 640]),
    )
    .await??;
    let report = json!({
        "format": "tinybrain.compaction-replay.v1", "compression": "none",
        "rows": ROWS, "value_bytes": value(0).len(), "trials": trials,
    });
    println!("{}", serde_json::to_string_pretty(&report)?);
    Ok(())
}

#[tokio::test]
async fn smaller_tables_save_work_when_a_writer_stops_at_384_kib() -> Result<()> {
    let trials = timeout(Duration::from_secs(180), measure(&[512, 256], &[384])).await??;
    let (large, small) = (&trials[1], &trials[3]);
    for i in 0..STOPS {
        assert_eq!(large.sessions[i].tables_after_close, 0);
        assert_eq!(small.sessions[i].tables_after_close, i + 1);
        assert_eq!(
            large.sessions[i].returned_bytes,
            small.sessions[i].returned_bytes
        );
    }
    assert!(small.repeated_bytes > 0 && small.repeated_bytes < large.repeated_bytes);
    assert!(small.output_tables > large.output_tables);
    Ok(())
}
