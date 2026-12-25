//! Exercise restart with a real worker claim, independent of process timing.
use async_trait::async_trait;
use bytes::Bytes;
use object_store::memory::InMemory;
use slatedb::{
    BlockTransformer, Db, Settings, VersionedManifest,
    admin::{Admin, AdminBuilder},
    compactor::CompactionStatus,
    config::{CompactorOptions, FlushOptions, FlushType},
};
use std::{path::Path, sync::Arc, time::Duration};
use tokio::sync::mpsc;

const NAME: &str = "compaction-test";

// Copy the store while a worker writes its output. The original database can
// close normally. Each copy represents a process stop at the same point.
struct Capture {
    store: Arc<InMemory>,
    snapshot: mpsc::Sender<InMemory>,
}

#[async_trait]
impl BlockTransformer for Capture {
    async fn encode(&self, data: Bytes) -> Result<Bytes, slatedb::Error> {
        if self.snapshot.capacity() > 0 {
            let admin = AdminBuilder::new(NAME, self.store.clone()).build();
            if let Some(state) = admin.read_compactions(None).await?
                && state
                    .recent_compactions()
                    .any(|job| job.status() == CompactionStatus::Running)
            {
                let _ = self.snapshot.try_send(self.store.fork());
            }
        }
        Ok(data)
    }

    async fn decode(&self, data: Bytes) -> Result<Bytes, slatedb::Error> {
        Ok(data)
    }
}

async fn interrupted_store(settings: &Settings) -> anyhow::Result<InMemory> {
    let store = Arc::new(InMemory::new());
    let (snapshot, mut rx) = mpsc::channel(1);
    let db = Db::builder(NAME, store.clone())
        .with_settings(settings.clone())
        .with_block_transformer(Arc::new(Capture { store, snapshot }))
        .build()
        .await?;
    // Four separate level-zero tables trigger the default compaction policy.
    for i in 0..4u8 {
        db.put([i], b"note").await?;
        db.flush_with_options(FlushOptions {
            flush_type: FlushType::MemTable,
        })
        .await?;
    }
    let captured = tokio::time::timeout(Duration::from_secs(30), rx.recv()).await;
    db.close().await?;
    Ok(captured?.expect("capture channel closed before compaction"))
}

#[tokio::test]
async fn only_an_exclusive_local_restart_releases_a_running_job() -> anyhow::Result<()> {
    let config = super::local_writer_config(&super::disk(Path::new(".")));
    let settings = config.slate().to_writer_settings(None);
    let options = settings.compactor_options.as_ref().unwrap();
    assert!(options.exclusive_local_worker);
    assert!(!CompactorOptions::default().exclusive_local_worker);
    assert_eq!(options.worker_heartbeat_timeout, Duration::from_secs(30));
    assert_eq!(
        options.worker.as_ref().unwrap().heartbeat_interval,
        Duration::from_secs(10)
    );
    let interrupted = interrupted_store(&settings).await?;
    for (exclusive, embedded) in [(false, true), (true, false), (true, true)] {
        let store = Arc::new(interrupted.fork());
        let admin = AdminBuilder::new(NAME, store.clone()).build();
        let before = admin.read_compactions(None).await?.unwrap();
        let job = before
            .recent_compactions()
            .find(|job| job.status() == CompactionStatus::Running)
            .unwrap();
        assert!(job.worker().is_some());
        let mut restart = settings.clone();
        let options = restart.compactor_options.as_mut().unwrap();
        options.exclusive_local_worker = exclusive;
        if !embedded {
            options.worker = None;
        }
        let db = Db::builder(NAME, store)
            .with_settings(restart)
            .build()
            .await?;
        // The first version fences the old coordinator. The next version
        // records startup decisions before any worker can claim the job.
        let startup = admin
            .read_compactions(Some(before.id() + 2))
            .await?
            .unwrap();
        assert!(startup.compactor_epoch() > before.compactor_epoch());
        let after = startup
            .recent_compactions()
            .find(|c| c.id() == job.id())
            .unwrap();
        if exclusive && embedded {
            assert_eq!(after.status(), CompactionStatus::Scheduled);
            assert!(after.worker().is_none());
            assert_eq!(after.spec(), job.spec());
            assert_eq!(after.ctx(), job.ctx());
        } else {
            assert_eq!(after, job);
        }
        db.close().await?;
    }
    Ok(())
}

// Bound work by encoded bytes instead of elapsed time. Closing the database
// cancels the paused merge, as it would at the end of a short local write.
#[derive(Default)]
struct PauseMerge {
    encoded: std::sync::atomic::AtomicUsize,
    paused: tokio::sync::Notify,
}

#[async_trait]
impl BlockTransformer for PauseMerge {
    async fn encode(&self, data: Bytes) -> Result<Bytes, slatedb::Error> {
        let prior = self
            .encoded
            .fetch_add(data.len(), std::sync::atomic::Ordering::Relaxed);
        if prior + data.len() > 1024 * 1024 {
            self.paused.notify_one();
            std::future::pending::<()>().await;
        }
        Ok(data)
    }

    async fn decode(&self, data: Bytes) -> Result<Bytes, slatedb::Error> {
        Ok(data)
    }
}

const KEYS_PER_INPUT: u16 = 256;

// Create four interleaved inputs before attaching the gate. Only compaction
// output should count toward each writer's budget.
async fn merge_inputs(mut settings: Settings) -> anyhow::Result<InMemory> {
    settings.compactor_options = None;
    let store = Arc::new(InMemory::new());
    let db = Db::builder(NAME, store.clone())
        .with_settings(settings)
        .build()
        .await?;
    for group in 0..4u8 {
        let mut batch = slatedb::WriteBatch::new();
        for key in 0..KEYS_PER_INPUT {
            let [hi, lo] = key.to_be_bytes();
            batch.put([hi, lo, group], vec![lo ^ group; 2048]);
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

async fn wait_for_merge(
    admin: &Admin,
    gate: &PauseMerge,
) -> Result<Option<VersionedManifest>, slatedb::Error> {
    loop {
        let latest = admin.read_manifest(None).await?.unwrap();
        if !latest.compacted().is_empty() {
            return Ok(Some(latest));
        }
        tokio::select! {
            _ = gate.paused.notified() => return Ok(None),
            _ = tokio::time::sleep(Duration::from_millis(20)) => {}
        }
    }
}

async fn verify_merged_values(db: &Db) -> anyhow::Result<()> {
    for group in 0..4u8 {
        for key in 0..KEYS_PER_INPUT {
            let [hi, lo] = key.to_be_bytes();
            assert_eq!(
                db.get([hi, lo, group]).await?.unwrap(),
                vec![lo ^ group; 2048]
            );
        }
    }
    Ok(())
}

#[tokio::test]
async fn exclusive_writers_resume_a_large_range_before_the_first_heartbeat() -> anyhow::Result<()> {
    let config = super::local_writer_config(&super::disk(Path::new(".")));
    let settings = config.slate().to_writer_settings(None);
    let inputs = merge_inputs(settings.clone()).await?;
    for exclusive in [false, true] {
        run_short_writers(inputs.fork(), settings.clone(), exclusive).await?;
    }
    Ok(())
}

async fn run_short_writers(
    inputs: InMemory,
    mut settings: Settings,
    exclusive: bool,
) -> anyhow::Result<()> {
    // Force one large range, keeping the production output size. A whole
    // range cannot fit in any of the four sessions.
    let options = settings.compactor_options.as_mut().unwrap();
    options.exclusive_local_worker = exclusive;
    let worker = options.worker.as_mut().unwrap();
    worker.max_subcompactions = 1;
    // SlateDB measures the first tick from MIN_UTC. A normal interval can
    // publish progress at startup before this test observes the paused job.
    // Disable that tick so only closing the writer can save its progress.
    worker.heartbeat_interval = Duration::MAX;
    let timeout = Duration::from_secs(30);
    let store = Arc::new(inputs);
    let admin = AdminBuilder::new(NAME, store.clone()).build();
    let mut finished = Vec::new();
    for attempt in 1..=4 {
        let gate = Arc::new(PauseMerge::default());
        let db = Db::builder(NAME, store.clone())
            .with_settings(settings.clone())
            .with_block_transformer(gate.clone())
            .build()
            .await?;
        let manifest = tokio::time::timeout(timeout, wait_for_merge(&admin, &gate)).await??;
        if let Some(manifest) = manifest {
            assert!(exclusive && !finished.is_empty());
            for output in &finished {
                assert!(
                    manifest.all_sst_views().any(|view| &view.sst == output),
                    "restarted compaction replaced a finished table"
                );
            }
            verify_merged_values(&db).await?;
            db.close().await?;
            return Ok(());
        }

        let state = admin.read_compactions(None).await?.unwrap();
        let active = state
            .recent_compactions()
            .find(|c| c.status() == CompactionStatus::Running)
            .unwrap();
        if attempt == 1 {
            assert!(active.ctx().is_none());
        }
        tokio::time::timeout(timeout, db.close()).await??;
        let closed = admin.read_compactions(None).await?.unwrap();
        let job = closed
            .recent_compactions()
            .find(|c| c.id() == active.id())
            .unwrap();
        assert_eq!(job.status(), CompactionStatus::Scheduled);
        assert!(job.worker().is_none());
        if !exclusive {
            assert!(job.ctx().is_none());
            return Ok(());
        }
        assert_eq!(
            job.subcompactions().len(),
            1,
            "no saved range after closing writer {attempt}"
        );
        let outputs = job.subcompactions()[0].output_ssts();
        assert!(outputs.starts_with(&finished) && outputs.len() > finished.len());
        finished = outputs.to_vec();
    }
    anyhow::bail!("merge did not finish within four writers")
}
