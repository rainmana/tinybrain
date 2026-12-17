//! A managed SlateDB snapshot with reader-local checkpoint bookkeeping.
//!
//! Only open while holding the TinyBrain engagement lock (or inspecting a
//! private restore stage). The lock excludes writers, including their garbage
//! collectors, for the lifetime of the reader. A standalone engine or GC
//! bypassing that lock would not see these checkpoints.
use super::local_io::read_error;
use async_trait::async_trait;
use bytes::Bytes;
use futures::{
    StreamExt, TryStreamExt, future,
    stream::{self, BoxStream},
};
use helix_db::{Client, HelixDB};
use object_store::{
    CopyOptions, Error, GetOptions, GetResult, ListResult, MultipartUpload, ObjectMeta,
    ObjectStore, ObjectStoreExt, PutMode, PutMultipartOptions, PutOptions, PutPayload, PutResult,
    Result, local::LocalFileSystem, memory::InMemory, path::Path,
};
use std::{
    fmt,
    ops::Range,
    sync::{Arc, OnceLock},
};

pub(crate) async fn open_reader(root: &std::path::Path) -> anyhow::Result<Client> {
    let config = super::disk(root).embedded_default_config();
    // Reader checkpoints live in memory. Give temporary local read errors
    // two retries, then let the caller recover instead of holding the lock.
    let mut settings = config.slate().to_writer_settings(None);
    settings.object_store_max_retries = Some(2);
    let config = config.with_slate_settings(settings);
    let store = ReaderStore::new(root)?;
    let db =
        HelixDB::open_reader_with_object_store_and_config(super::DATABASE, Arc::new(store), config)
            .await?;
    Ok(Client::from_embedded(db))
}

#[derive(Debug)]
struct ReaderStore {
    disk: LocalFileSystem,
    checkpoints: InMemory,
    first_private: OnceLock<u64>,
}

impl fmt::Display for ReaderStore {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str("TinyBrain snapshot reader")
    }
}

// The pinned SlateDB transaction protocol creates consecutive, zero-padded
// manifest versions. Leave discovery, decoding and WAL replay to the engine.
fn manifest_id(path: &Path) -> Option<u64> {
    let number = path
        .as_ref()
        .strip_prefix(super::DATABASE)?
        .strip_prefix("/manifest/")?
        .strip_suffix(".manifest")?;
    if number.len() != 20 || !number.bytes().all(|b| b.is_ascii_digit()) {
        return None;
    }
    number.parse().ok()
}

fn is_private(path: &Path, first: Option<u64>) -> bool {
    first.is_some_and(|start| manifest_id(path).is_some_and(|id| id >= start))
}

fn unsupported() -> Error {
    Error::NotSupported {
        source: "unsupported operation on a TinyBrain reader".into(),
    }
}

impl ReaderStore {
    fn new(root: &std::path::Path) -> Result<Self> {
        Ok(Self {
            disk: LocalFileSystem::new_with_prefix(root)?,
            checkpoints: InMemory::new(),
            first_private: OnceLock::new(),
        })
    }

    fn source(&self, path: &Path) -> &dyn ObjectStore {
        if is_private(path, self.first_private.get().copied()) {
            &self.checkpoints
        } else {
            &self.disk
        }
    }
}

#[async_trait]
impl ObjectStore for ReaderStore {
    async fn put_opts(&self, path: &Path, data: PutPayload, opts: PutOptions) -> Result<PutResult> {
        let id = manifest_id(path).ok_or_else(unsupported)?;
        if opts.mode != PutMode::Create {
            return Err(unsupported());
        }
        // SlateDB creates its first checkpoint during open, before starting
        // the poller. A concurrent older TinyBrain reader may also publish
        // checkpoints. Respect existing objects, then keep our entire branch
        // private, including future versions during lease renewal and close.
        if self.first_private.get().is_none() {
            match self.disk.head(path).await {
                Err(Error::NotFound { .. }) => {}
                Err(err) => return Err(read_error(Some(path), err)),
                Ok(_) => {
                    return Err(Error::AlreadyExists {
                        path: path.to_string(),
                        source: "manifest already exists".into(),
                    });
                }
            }
        }
        if id < *self.first_private.get_or_init(|| id) {
            return Err(unsupported());
        }
        self.checkpoints.put_opts(path, data, opts).await
    }

    async fn get_opts(&self, path: &Path, opts: GetOptions) -> Result<GetResult> {
        self.source(path)
            .get_opts(path, opts)
            .await
            .map_err(|e| read_error(Some(path), e))
    }

    async fn get_ranges(&self, path: &Path, ranges: &[Range<u64>]) -> Result<Vec<Bytes>> {
        self.source(path)
            .get_ranges(path, ranges)
            .await
            .map_err(|e| read_error(Some(path), e))
    }

    fn list(&self, prefix: Option<&Path>) -> BoxStream<'static, Result<ObjectMeta>> {
        let first = self.first_private.get().copied();
        self.disk
            .list(prefix)
            .map_err(|e| read_error(None, e))
            .try_filter(move |m| future::ready(!is_private(&m.location, first)))
            .chain(self.checkpoints.list(prefix))
            .boxed()
    }

    async fn list_with_delimiter(&self, _: Option<&Path>) -> Result<ListResult> {
        Err(unsupported())
    }

    async fn copy_opts(&self, _: &Path, _: &Path, _: CopyOptions) -> Result<()> {
        Err(unsupported())
    }

    async fn put_multipart_opts(
        &self,
        _: &Path,
        _: PutMultipartOptions,
    ) -> Result<Box<dyn MultipartUpload>> {
        Err(unsupported())
    }

    fn delete_stream(
        &self,
        _: BoxStream<'static, Result<Path>>,
    ) -> BoxStream<'static, Result<Path>> {
        stream::once(future::ready(Err(unsupported()))).boxed()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn manifest(id: u64) -> Path {
        Path::from(format!("engagement/manifest/{id:020}.manifest"))
    }

    async fn create(store: &ReaderStore, path: &Path) -> Result<PutResult> {
        store
            .put_opts(path, "private".into(), PutMode::Create.into())
            .await
    }

    #[tokio::test]
    async fn older_reader_cannot_replace_a_private_checkpoint() -> anyhow::Result<()> {
        let root = tempfile::tempdir()?;
        let reader = ReaderStore::new(root.path())?;
        let disk = &reader.disk;
        disk.put(&manifest(1), "base".into()).await?;
        assert!(matches!(
            create(&reader, &manifest(1)).await,
            Err(Error::AlreadyExists { .. })
        ));
        create(&reader, &manifest(2)).await?;

        // A legacy reader opens and closes against the shared backing files.
        disk.put(&manifest(2), "open".into()).await?;
        disk.put(&manifest(3), "close".into()).await?;
        assert_eq!(reader.get(&manifest(1)).await?.bytes().await?, "base");
        assert_eq!(reader.get(&manifest(2)).await?.bytes().await?, "private");
        assert!(matches!(
            reader.head(&manifest(3)).await,
            Err(Error::NotFound { .. })
        ));
        let mut paths: Vec<_> = reader
            .list(None)
            .map_ok(|m| m.location)
            .try_collect()
            .await?;
        paths.sort();
        assert_eq!(paths, [manifest(1), manifest(2)]);

        create(&reader, &manifest(3)).await?;
        assert!(matches!(
            create(&reader, &manifest(3)).await,
            Err(Error::AlreadyExists { .. })
        ));
        assert_eq!(reader.get(&manifest(3)).await?.bytes().await?, "private");
        let next = ReaderStore::new(root.path())?;
        assert_eq!(next.get(&manifest(3)).await?.bytes().await?, "close");
        Ok(())
    }

    #[tokio::test]
    async fn only_new_checkpoint_manifests_are_writable() -> anyhow::Result<()> {
        let root = tempfile::tempdir()?;
        let reader = ReaderStore::new(root.path())?;
        let table = Path::from("engagement/wal/00000000000000000001.sst");
        reader.disk.put(&table, "wal".into()).await?;
        for invalid in [
            &table,
            &Path::from("engagement/manifest/1.manifest"),
            &Path::from("other/manifest/00000000000000000001.manifest"),
        ] {
            assert!(matches!(
                create(&reader, invalid).await,
                Err(Error::NotSupported { .. })
            ));
        }
        create(&reader, &manifest(2)).await?;
        assert!(create(&reader, &manifest(1)).await.is_err());
        assert!(reader.put(&manifest(2), "replace".into()).await.is_err());
        assert!(reader.copy(&table, &manifest(2)).await.is_err());
        assert!(reader.put_multipart(&table).await.is_err());
        assert!(reader.delete(&table).await.is_err());
        assert_eq!(reader.disk.get(&table).await?.bytes().await?, "wal");
        assert_eq!(
            reader.disk.list(None).try_collect::<Vec<_>>().await?.len(),
            1
        );
        Ok(())
    }
}
