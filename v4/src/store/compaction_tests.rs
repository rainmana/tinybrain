//! Exercise restart with a real worker claim, independent of process timing.
use async_trait::async_trait;
use bytes::Bytes;
use object_store::memory::InMemory;
use slatedb::{
    BlockTransformer, Db, Settings,
    admin::AdminBuilder,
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
