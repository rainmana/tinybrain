//! Keep a local write failure visible across Helix background work and close.
//! By then the engine may only report a closed handle, or the file's name
//! may already exist even though its directory failed to sync.
use super::local_io::{self, area};
use async_trait::async_trait;
use bytes::Bytes;
use futures::{StreamExt, stream::BoxStream};
use helix_db::{Client, DbConfig, HelixDB, HelixError, QueryErrorCode};
use object_store::{
    CopyOptions, Error, GetOptions, GetResult, ListResult, MultipartUpload, ObjectMeta,
    ObjectStore, PutMultipartOptions, PutOptions, PutPayload, PutResult, RenameOptions, Result,
    UploadPart, local::LocalFileSystem, path::Path,
};
use std::{
    fmt,
    ops::Range,
    sync::{Arc, OnceLock},
    time::{Duration, Instant},
};

/// Each new writer starts a cleanup scan. Limit repeated scans in one MCP
/// session. Never keep a writer, a lock or a read result between requests.
#[derive(Default)]
pub(crate) struct ObservationCleanup {
    last: Option<Instant>,
    deferred: u8,
}

impl ObservationCleanup {
    pub(super) fn due(&mut self, now: Instant) -> bool {
        // Allow at least two passes in eight writes. The second can collect
        // tables that an earlier pass stopped protecting. Slow writers also
        // get a new pass after two seconds, regardless of the request count.
        if let Some(last) = self.last
            && self.deferred < 3
            && now.duration_since(last) < Duration::from_secs(2)
        {
            self.deferred += 1;
            return false;
        }
        self.last = Some(now);
        self.deferred = 0;
        true
    }
}

/// The same engine deadline can have different recovery steps. A timeout
/// waiting for durability can arrive after the transaction has committed.
#[derive(Clone, Copy)]
pub(crate) enum WriteKind {
    Init,
    Import,
    Artifact,
    Observations,
    TaskUpdate,
    Create,
    Change,
}

fn query_deadline(error: &anyhow::Error) -> bool {
    error
        .downcast_ref::<HelixError>()
        .and_then(HelixError::error_code)
        == Some(QueryErrorCode::QueryDeadlineExceeded.as_str())
}

// An index can miss either the engine deadline or our own polling deadline.
// Keep this distinction local to the index operation, including when its
// error crosses a migration checkpoint or the writer close path.
#[derive(Debug)]
struct IndexDeadline;

impl fmt::Display for IndexDeadline {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str("timed out building Helix index")
    }
}

pub(super) fn index_error(error: anyhow::Error) -> anyhow::Error {
    if error.is::<tokio::time::error::Elapsed>() || query_deadline(&error) {
        error.context(IndexDeadline)
    } else {
        error
    }
}

impl WriteKind {
    pub(super) fn explain_deadline(self, error: anyhow::Error) -> anyhow::Error {
        // Keep the original error as the cause for CLI diagnostics. MCP exposes
        // only the outer message, so include the reason and next step there.
        let reason = if error.is::<IndexDeadline>() {
            "Index build timed out"
        } else if query_deadline(&error) {
            "Write outcome unknown after a query deadline"
        } else {
            return error;
        };

        let advice = match self {
            Self::Init => {
                return error
                    .context("Initialization timed out. The new notebook was not published");
            }
            Self::Import => "Check the destination before resuming with the same source and files",
            Self::Artifact => {
                "Check the acquisition ID and digest before retrying with the same source and file"
            }
            Self::Observations => {
                "Check each observation before retrying with the same ID, source and bytes"
            }
            Self::TaskUpdate => {
                "Check get_task_progress_history before retrying. Use base_revision to guard any further update"
            }
            Self::Create => {
                "Check existing records before retrying. Reuse the original request ID if supplied"
            }
            Self::Change => "Check the current record and its history before retrying",
        };
        let state = match self {
            Self::Create if error.is::<IndexDeadline>() => {
                "This request stopped before creating the record"
            }
            Self::Import if error.is::<IndexDeadline>() => {
                "Earlier import steps may already be visible"
            }
            _ => "The change may already be visible",
        };
        error.context(format!("{reason}. {state}. {advice}"))
    }
}

pub(super) async fn run<T>(
    root: &std::path::Path,
    config: DbConfig,
    write: impl AsyncFnOnce(&Client) -> anyhow::Result<T>,
) -> anyhow::Result<T> {
    let store = WriterStore::new(root)?;
    let failure = store.failure.clone();
    let db =
        match HelixDB::open_with_object_store_and_config(super::DATABASE, Arc::new(store), config)
            .await
        {
            Ok(db) => db,
            Err(error) => return failure.finish(Err(error.into())),
        };
    let client = Client::from_embedded(db);
    let result = match failure.check() {
        Ok(()) => write(&client).await,
        Err(error) => Err(error.into()),
    };
    // Always await close under the caller's lock, even after a failed put.
    failure.finish(super::close_after(client, result).await)
}

#[derive(Clone, Debug, Default)]
struct Failure(Arc<OnceLock<String>>);

impl Failure {
    fn finish<T>(&self, result: anyhow::Result<T>) -> anyhow::Result<T> {
        match self.0.get() {
            Some(message) => anyhow::bail!("{message}"),
            None => result,
        }
    }

    fn check(&self) -> Result<()> {
        if let Some(message) = self.0.get() {
            return Err(Error::Generic {
                store: "TinyBrain local writer",
                source: message.clone().into(),
            });
        }
        Ok(())
    }

    fn record(&self, area: &'static str, error: &Error) {
        // LocalFileSystem wraps disk errors as Generic. In particular, leave
        // AlreadyExists and the engine's unsupported attribute probe alone.
        let Error::Generic { source, .. } = error else {
            return;
        };
        self.0.get_or_init(|| {
            let detail = local_io::os_detail(source.as_ref());
            format!("local storage error writing {area}{detail}. The change may already be visible. Check storage and verify the notebook before retrying.")
        });
    }
}

#[derive(Debug)]
struct WriterStore {
    disk: LocalFileSystem,
    failure: Failure,
}

impl WriterStore {
    fn new(root: &std::path::Path) -> Result<Self> {
        Ok(Self {
            // Match HelixDbSource::Disk, including file and directory sync.
            disk: LocalFileSystem::new_with_prefix(root)?.with_fsync(true),
            failure: Failure::default(),
        })
    }
}

impl fmt::Display for WriterStore {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str("TinyBrain local writer")
    }
}

#[async_trait]
impl ObjectStore for WriterStore {
    async fn put_opts(&self, path: &Path, data: PutPayload, opts: PutOptions) -> Result<PutResult> {
        self.failure.check()?;
        self.disk
            .put_opts(path, data, opts)
            .await
            .inspect_err(|e| self.failure.record(area(path), e))
    }

    async fn put_multipart_opts(
        &self,
        path: &Path,
        opts: PutMultipartOptions,
    ) -> Result<Box<dyn MultipartUpload>> {
        self.failure.check()?;
        let area = area(path);
        let inner = self
            .disk
            .put_multipart_opts(path, opts)
            .await
            .inspect_err(|e| self.failure.record(area, e))?;
        Ok(Box::new(Upload {
            inner,
            area,
            failure: self.failure.clone(),
        }))
    }

    async fn get_opts(&self, path: &Path, opts: GetOptions) -> Result<GetResult> {
        self.disk
            .get_opts(path, opts)
            .await
            .map_err(|e| local_io::read_error(Some(path), e))
    }

    async fn get_ranges(&self, path: &Path, ranges: &[Range<u64>]) -> Result<Vec<Bytes>> {
        self.disk
            .get_ranges(path, ranges)
            .await
            .map_err(|e| local_io::read_error(Some(path), e))
    }

    fn list(&self, prefix: Option<&Path>) -> BoxStream<'static, Result<ObjectMeta>> {
        self.disk.list(prefix)
    }

    fn list_with_offset(
        &self,
        prefix: Option<&Path>,
        offset: &Path,
    ) -> BoxStream<'static, Result<ObjectMeta>> {
        self.disk.list_with_offset(prefix, offset)
    }

    async fn list_with_delimiter(&self, prefix: Option<&Path>) -> Result<ListResult> {
        self.disk.list_with_delimiter(prefix).await
    }

    async fn copy_opts(&self, from: &Path, to: &Path, opts: CopyOptions) -> Result<()> {
        self.failure.check()?;
        self.disk
            .copy_opts(from, to, opts)
            .await
            .inspect_err(|e| self.failure.record(area(to), e))
    }

    async fn rename_opts(&self, from: &Path, to: &Path, opts: RenameOptions) -> Result<()> {
        self.failure.check()?;
        self.disk
            .rename_opts(from, to, opts)
            .await
            .inspect_err(|e| self.failure.record(area(to), e))
    }

    fn delete_stream(
        &self,
        paths: BoxStream<'static, Result<Path>>,
    ) -> BoxStream<'static, Result<Path>> {
        let gate = self.failure.clone();
        let failure = self.failure.clone();
        self.disk
            .delete_stream(paths.map(move |p| gate.check().and(p)).boxed())
            .map(move |result| result.inspect_err(|e| failure.record("notebook cleanup", e)))
            .boxed()
    }
}

#[derive(Debug)]
struct Upload {
    inner: Box<dyn MultipartUpload>,
    area: &'static str,
    failure: Failure,
}

#[async_trait]
impl MultipartUpload for Upload {
    fn put_part(&mut self, data: PutPayload) -> UploadPart {
        if let Err(error) = self.failure.check() {
            return Box::pin(async { Err(error) });
        }
        let part = self.inner.put_part(data);
        let failure = self.failure.clone();
        let area = self.area;
        Box::pin(async move { part.await.inspect_err(|e| failure.record(area, e)) })
    }

    async fn complete(&mut self) -> Result<PutResult> {
        self.failure.check()?;
        self.inner
            .complete()
            .await
            .inspect_err(|e| self.failure.record(self.area, e))
    }

    async fn abort(&mut self) -> Result<()> {
        self.inner.abort().await
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use object_store::{ObjectStoreExt, PutMode};

    fn deadline() -> anyhow::Error {
        anyhow::Error::new(HelixError::EmbeddedError {
            code: QueryErrorCode::QueryDeadlineExceeded.to_string(),
            details: "engine deadline detail".into(),
        })
        .context("while saving")
    }

    #[test]
    fn only_typed_deadlines_get_operation_specific_guidance() {
        for (kind, expected) in [
            (WriteKind::Init, "not published"),
            (WriteKind::Import, "same source and files"),
            (WriteKind::Artifact, "acquisition ID"),
            (WriteKind::Observations, "same ID, source and bytes"),
            (WriteKind::TaskUpdate, "get_task_progress_history"),
            (WriteKind::Create, "request ID"),
            (WriteKind::Change, "history"),
        ] {
            let error = kind.explain_deadline(deadline());
            assert!(error.to_string().contains(expected));
            assert!(format!("{error:#}").contains("engine deadline detail"));
            assert!(error.is::<HelixError>());
        }

        let unrelated = HelixError::EmbeddedError {
            code: QueryErrorCode::TransactionConflict.to_string(),
            details: "Query execution deadline exceeded".into(),
        };
        let original = unrelated.to_string();
        assert_eq!(
            WriteKind::Change
                .explain_deadline(unrelated.into())
                .to_string(),
            original
        );
        let text = anyhow::anyhow!("query_deadline_exceeded");
        assert_eq!(
            WriteKind::Change.explain_deadline(text).to_string(),
            "query_deadline_exceeded"
        );
    }

    #[tokio::test]
    async fn index_deadlines_identify_the_stage_that_stopped() {
        let elapsed = tokio::time::timeout(std::time::Duration::ZERO, std::future::pending::<()>())
            .await
            .unwrap_err();
        for error in [elapsed.into(), deadline()] {
            let error = WriteKind::Create.explain_deadline(index_error(error));
            assert!(error.to_string().contains("before creating the record"));
            assert!(format!("{error:#}").contains("timed out building Helix index"));
        }
        let partial = WriteKind::Import.explain_deadline(index_error(deadline()));
        assert!(partial.to_string().contains("Earlier import steps"));
        let error =
            WriteKind::Create.explain_deadline(index_error(anyhow::anyhow!("index blocked")));
        assert_eq!(error.to_string(), "index blocked");
    }

    #[tokio::test]
    async fn lost_write_result_leaves_the_original_available_for_exact_retry() -> anyhow::Result<()>
    {
        use crate::store::{self, Action, ingest::Request};

        let temp = tempfile::tempdir()?;
        let path = temp.path().join("live");
        let header = store::init(&path).await?;
        let owner = header["engagement_id"].as_str().unwrap();
        let make = || Request::single("item".into(), "fixture".into(), b"original".to_vec());

        // Model a deadline after the query applied. No test-only timing
        // controls in the engine are needed on non-Linux platforms.
        {
            let guard = store::lock_engagement(&path, true)?;
            let root = store::locked_root(&guard)?;
            let mut schedule = ObservationCleanup::default();
            assert!(schedule.due(Instant::now()));
            let error = store::write_once(
                &root,
                WriteKind::Observations,
                Some(&mut schedule),
                async |client| {
                    make().write(client, owner).await?;
                    Err::<(), _>(deadline())
                },
            )
            .await
            .unwrap_err();
            assert!(schedule.last.is_none());
            assert!(error.to_string().contains("may already be visible"));
        }
        let get = Action::Get { id: "item".into() };
        assert!(get.write_kind().is_none());
        assert_eq!(store::execute(&path, get).await?, b"original");
        let retry = Action::Put(make());
        assert!(matches!(retry.write_kind(), Some(WriteKind::Observations)));
        let receipt: serde_json::Value =
            serde_json::from_slice(&store::execute(&path, retry).await?)?;
        assert_eq!(receipt["created"], false);
        assert_eq!(receipt["engagement_id"], owner);
        Ok(())
    }

    #[test]
    fn cleanup_deferral_is_bounded_by_count_time_and_session() {
        let mut burst = ObservationCleanup::default();
        let now = Instant::now();
        let due: Vec<_> = (0..8).map(|_| burst.due(now)).collect();
        assert_eq!(due, [true, false, false, false, true, false, false, false]);
        assert!(burst.due(now));
        assert!(!burst.due(now + Duration::from_millis(1999)));
        assert!(burst.due(now + Duration::from_secs(2)));
        assert!(ObservationCleanup::default().due(now));

        let source = super::super::disk(std::path::Path::new("."));
        let deferred = super::super::local_writer_config(&source, false)
            .slate()
            .to_writer_settings(None);
        assert!(deferred.garbage_collector_options.is_none());
        assert_eq!(deferred.object_store_max_retries, Some(0));
        assert!(deferred.compactor_options.unwrap().exclusive_local_worker);
    }

    #[test]
    fn local_components_have_no_automatic_write_retries() {
        let source = super::super::disk(std::path::Path::new("."));
        let settings = super::super::local_writer_config(&source, true)
            .slate()
            .to_writer_settings(None);
        assert_eq!(settings.object_store_max_retries, Some(0));
        assert_eq!(
            settings.compactor_options.unwrap().object_store_max_retries,
            Some(0)
        );
        let gc = settings.garbage_collector_options.unwrap();
        assert_eq!(gc.object_store_max_retries, Some(0));
        assert!(!gc.boundary_files_enabled);
        assert!(gc.wal_fence_options.is_none());
        assert!(gc.wal_options.is_some_and(|options| !options.dry_run));
        assert!(gc.manifest_options.is_some_and(|options| !options.dry_run));
        assert!(gc.compacted_options.is_some_and(|options| !options.dry_run));
        assert!(
            gc.compactions_options
                .is_some_and(|options| !options.dry_run)
        );
    }

    #[tokio::test]
    async fn failure_is_private_to_one_writer_and_survives_close_errors() -> anyhow::Result<()> {
        let root = tempfile::tempdir()?;
        let store = WriterStore::new(root.path())?;
        let path = Path::from("engagement/wal/first");
        let other = Path::from("engagement/wal/second");
        store.put(&path, "saved".into()).await?;
        let duplicate = store
            .put_opts(&path, "changed".into(), PutMode::Create.into())
            .await;
        assert!(matches!(duplicate, Err(Error::AlreadyExists { .. })));
        let mut upload = store.put_multipart(&other).await?;
        upload.put_part("part".into()).await?;

        // Model the directory-sync failure after the filename was published.
        let fault = Error::Generic {
            store: "LocalFileSystem",
            source: std::io::Error::other("private filename").into(),
        };
        let worker = store.failure.clone();
        worker.record(area(&path), &fault);
        store.failure.record("a later operation", &fault);
        let message = store.failure.finish(Ok(())).unwrap_err().to_string();
        assert!(message.contains("write-ahead log"));
        assert!(!message.contains("private filename"));
        assert_eq!(
            message,
            store
                .failure
                .finish::<()>(Err(anyhow::anyhow!("closed")))
                .unwrap_err()
                .to_string()
        );

        assert!(upload.complete().await.is_err());
        upload.abort().await?;
        assert!(store.put(&other, "late".into()).await.is_err());
        assert!(store.copy(&path, &other).await.is_err());
        assert!(store.rename(&path, &other).await.is_err());
        assert!(store.delete(&path).await.is_err());
        assert_eq!(store.get(&path).await?.bytes().await?, "saved");
        assert!(matches!(
            store.head(&other).await,
            Err(Error::NotFound { .. })
        ));
        let next = WriterStore::new(root.path())?;
        next.put(&other, "retry".into()).await?;
        assert_eq!(next.get(&other).await?.bytes().await?, "retry");
        Ok(())
    }
}
