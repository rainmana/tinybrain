//! PocketBase 0.22 memory-entry file references and engagement-local immutable bytes.
use super::{copy_and_hash, pocketbase::Collection};
use crate::{platform, store};
use anyhow::{Context, Result, ensure};
use base64::{Engine, engine::general_purpose::STANDARD};
use helix_db::{Client, dsl::prelude::*};
use rusqlite::{Connection, Row, params, types::ValueRef};
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use sha2::{Digest, Sha256};
use std::{
    fs::{self, File},
    io::{self, Read, Seek, Write},
    path::{Path, PathBuf},
};

pub(crate) const ARTIFACTS: &str = "artifacts";
const PART: &str = ".import-part";

#[derive(Debug, Deserialize, Serialize)]
pub(super) struct Attachment {
    pub field: String,
    pub name: String,
    pub bytes: u64,
    pub sha256: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub storage_attrs_base64: Option<String>,
}

fn finish(hash: Sha256) -> String {
    hash.finalize().iter().map(|b| format!("{b:02x}")).collect()
}

fn component(s: &str) -> Result<()> {
    let stem = s
        .split('.')
        .next()
        .unwrap_or("")
        .trim_end()
        .to_ascii_uppercase();
    let reserved = matches!(
        stem.as_str(),
        "CON" | "PRN" | "AUX" | "NUL" | "CONIN$" | "CONOUT$"
    ) || ["COM", "LPT"].iter().any(|p| {
        stem.strip_prefix(p).is_some_and(|n| {
            [
                "0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "¹", "²", "³",
            ]
            .contains(&n)
        })
    });
    ensure!(
        !s.is_empty()
            && !s.ends_with(['.', ' '])
            && !reserved
            && !s
                .chars()
                .any(|c| c.is_control() || "/\\:\"<>|?*".contains(c)),
        "unsafe PocketBase storage path component"
    );
    Ok(())
}

pub(crate) fn is_digest(s: &str) -> bool {
    s.len() == 64
        && s.bytes()
            .all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
}

/// Hash sorted distinct lowercase SHA-256 names (each exactly 64 ASCII bytes).
pub(crate) fn set_digest<'a>(names: impl Iterator<Item = &'a str>) -> String {
    let mut hash = Sha256::new();
    for name in names {
        hash.update(name.as_bytes());
    }
    finish(hash)
}

pub(super) struct Files<'a> {
    collection: &'a Collection,
    storage: PathBuf,
    catalog: Connection,
    pub count: u64,
    hash: Sha256,
}

impl<'a> Files<'a> {
    pub fn new(collection: &'a Collection, storage: PathBuf, scratch: &Path) -> Result<Self> {
        ensure!(
            collection.file_fields.values().all(|n| *n > 0),
            "invalid PocketBase file maxSelect"
        );
        let catalog = Connection::open(scratch.join("file-inventory.db"))?;
        catalog.execute_batch("CREATE TABLE files(entry TEXT, field TEXT, pos INTEGER, name TEXT, bytes INTEGER, sha TEXT, attrs TEXT,
            PRIMARY KEY(entry,field,pos)) WITHOUT ROWID; CREATE INDEX by_digest ON files(sha); BEGIN")?;
        Ok(Self {
            collection,
            storage,
            catalog,
            count: 0,
            hash: Sha256::new(),
        })
    }

    pub fn check_destination(&self, source: &Path, into: &Path) -> Result<()> {
        let storage = self.storage.canonicalize()?;
        let dest = into.canonicalize()?;
        ensure!(
            !source.canonicalize()?.starts_with(&dest),
            "legacy database must be outside the engagement"
        );
        ensure!(
            !dest.starts_with(&storage) && !storage.starts_with(&dest),
            "storage and engagement must be separate"
        );
        Ok(())
    }

    fn source(&self, entry: &str, name: &str) -> Result<File> {
        component(&self.collection.id)?;
        component(entry)?;
        component(name)?;
        platform::child_file(&self.storage, &[&self.collection.id, entry], name)
            .with_context(|| format!("opening PocketBase attachment {entry:?}/{name:?}"))
    }

    fn attributes(&self, entry: &str, name: &str) -> Result<Option<String>> {
        let file = match self.source(entry, &format!("{name}.attrs")) {
            Ok(f) => f,
            Err(error)
                if error
                    .downcast_ref::<io::Error>()
                    .is_some_and(|e| e.kind() == io::ErrorKind::NotFound) =>
            {
                return Ok(None);
            }
            Err(error) => return Err(error),
        };
        let mut raw = Vec::new();
        file.take(65537).read_to_end(&mut raw)?;
        ensure!(
            raw.len() <= 65536,
            "PocketBase file metadata exceeds 64 KiB"
        );
        Ok(Some(STANDARD.encode(raw)))
    }

    pub fn inspect_row(&mut self, row: &Row<'_>, entry: &str) -> Result<()> {
        let mut encoded = 0;
        for (field, max) in &self.collection.file_fields {
            let value = match row.get_ref(field.as_str())? {
                ValueRef::Text(b) | ValueRef::Blob(b) => std::str::from_utf8(b)?,
                _ => anyhow::bail!("invalid PocketBase file field {field}"),
            };
            let names: Vec<String> = if *max > 1 {
                serde_json::from_str(value).context("invalid PocketBase file list")?
            } else if value.is_empty() {
                Vec::new()
            } else {
                vec![value.into()]
            };
            ensure!(
                names.len() <= *max,
                "PocketBase file list exceeds maxSelect"
            );
            let mut seen = std::collections::BTreeSet::new();
            for (pos, name) in names.iter().enumerate() {
                ensure!(
                    seen.insert(name),
                    "duplicate filename in PocketBase file field"
                );
                let (bytes, sha256) = copy_and_hash(self.source(entry, name)?, io::sink())?;
                let file = Attachment {
                    field: field.clone(),
                    name: name.clone(),
                    bytes,
                    sha256,
                    storage_attrs_base64: self.attributes(entry, name)?,
                };
                let record = serde_json::to_vec(&(entry, &file))?;
                encoded += record.len() + 1;
                ensure!(
                    encoded <= store::MAX_INLINE,
                    "attachment manifest exceeds 1 MiB"
                );
                self.hash.update(&record);
                self.hash.update(b"\n");
                self.catalog.execute(
                    "INSERT INTO files VALUES (?1,?2,?3,?4,?5,?6,?7)",
                    params![
                        entry,
                        field,
                        pos as i64,
                        name,
                        i64::try_from(bytes)?,
                        file.sha256,
                        file.storage_attrs_base64
                    ],
                )?;
                self.count += 1;
            }
        }
        Ok(())
    }

    pub fn manifest(&self, entry: &str) -> Result<Option<String>> {
        let mut stmt = self.catalog.prepare(
            "SELECT field,name,bytes,sha,attrs FROM files WHERE entry=? ORDER BY field,pos",
        )?;
        let items = stmt
            .query_map([entry], |r| {
                Ok(Attachment {
                    field: r.get(0)?,
                    name: r.get(1)?,
                    bytes: r.get::<_, i64>(2)? as u64,
                    sha256: r.get(3)?,
                    storage_attrs_base64: r.get(4)?,
                })
            })?
            .collect::<rusqlite::Result<Vec<_>>>()?;
        Ok(if items.is_empty() {
            None
        } else {
            Some(serde_json::to_string(&items)?)
        })
    }

    pub fn binding(&self) -> Result<String> {
        let mut stmt = self
            .catalog
            .prepare("SELECT DISTINCT sha FROM files ORDER BY sha")?;
        let mut rows = stmt.query([])?;
        let mut hash = Sha256::new();
        while let Some(row) = rows.next()? {
            hash.update(row.get_ref(0)?.as_str()?.as_bytes());
        }
        Ok(serde_json::to_string(
            &json!({"manifest":finish(self.hash.clone()),
            "blobs":finish(hash)}),
        )?)
    }

    pub fn verify_sources(&self) -> Result<()> {
        let mut stmt = self
            .catalog
            .prepare("SELECT entry,name,bytes,sha,attrs FROM files")?;
        let mut rows = stmt.query([])?;
        while let Some(r) = rows.next()? {
            let entry = r.get_ref(0)?.as_str()?;
            let name = r.get_ref(1)?.as_str()?;
            ensure!(
                self.attributes(entry, name)? == r.get::<_, Option<String>>(4)?,
                "source attachment metadata changed"
            );
            let file = self.source(entry, name)?;
            ensure!(
                copy_and_hash(file, io::sink())? == (r.get::<_, i64>(2)?.try_into()?, r.get(3)?),
                "source attachment changed"
            );
        }
        Ok(())
    }

    pub fn install(&self, root: &Path) -> Result<()> {
        let dir = root.join(ARTIFACTS);
        match fs::create_dir(&dir) {
            Ok(()) => {
                #[cfg(unix)]
                File::open(root)?.sync_all()?;
            }
            Err(e) if e.kind() == io::ErrorKind::AlreadyExists => (),
            Err(e) => return Err(e.into()),
        }
        let meta = dir.symlink_metadata()?;
        ensure!(
            meta.is_dir() && !platform::is_link(&meta),
            "invalid artifact directory"
        );
        for entry in fs::read_dir(&dir)? {
            let name = entry?.file_name();
            if name == PART {
                continue;
            }
            let name = name.to_str().context("unexpected artifact filename")?;
            let known: bool = self.catalog.query_row(
                "SELECT EXISTS(SELECT 1 FROM files WHERE sha=?)",
                [name],
                |r| r.get(0),
            )?;
            ensure!(
                known,
                "unexpected file in the engagement artifact directory"
            );
        }
        let part = dir.join(PART);
        // An interrupted copy is private and has never been published as evidence.
        if part.try_exists()? {
            drop(platform::regular(&part)?);
            fs::remove_file(&part)?;
        }
        let mut stmt = self
            .catalog
            .prepare("SELECT entry,name,bytes,sha FROM files GROUP BY sha")?;
        let mut rows = stmt.query([])?;
        while let Some(r) = rows.next()? {
            let digest = r.get_ref(3)?.as_str()?;
            let target = dir.join(digest);
            let expected = (r.get::<_, i64>(2)?.try_into()?, digest.to_owned());
            if !target.try_exists()? {
                let mut output = File::create_new(&part)?;
                let source = self.source(r.get_ref(0)?.as_str()?, r.get_ref(1)?.as_str()?)?;
                ensure!(
                    copy_and_hash(source, &mut output)? == expected,
                    "source attachment changed"
                );
                output.sync_all()?;
                drop(output);
                platform::install_new(&part, &target)?;
            }
            ensure!(
                copy_and_hash(platform::regular(&target)?, io::sink())? == expected,
                "stored attachment digest mismatch"
            );
        }
        Ok(())
    }
}

pub(crate) async fn recorded_binding(client: &Client) -> Result<Option<String>> {
    let result: Value = client
        .query(QueryRequest::read(
            read_batch()
                .var_as(
                    "header",
                    g().n_with_label("TinybrainEngagement")
                        .values(vec!["id", "entry_files_v1"]),
                )
                .returning(["header"]),
        ))
        .send()
        .await?;
    let [header]: [Value; 1] = serde_json::from_value(result["header"].clone())?;
    header
        .get("entry_files_v1")
        .map(|v| {
            v.as_str()
                .map(str::to_owned)
                .context("invalid attachment checkpoint")
        })
        .transpose()
}

pub(super) async fn bind(client: &Client, binding: &str) -> Result<()> {
    let result: Value = client
        .query(QueryRequest::write(
            write_batch()
                .var_as(
                    "saved",
                    g().n_with_label("TinybrainEngagement")
                        .set_property("entry_files_v1", binding)
                        .count(),
                )
                .returning(["saved"]),
        ))
        .send()
        .await?;
    ensure!(result["saved"] == 1, "attachment checkpoint write failed");
    Ok(())
}

pub(crate) async fn read_attachment(
    path: &Path,
    id: &str,
    field: &str,
    name: &str,
    out: Option<&mut dyn Write>,
) -> Result<Value> {
    let guard = platform::lock_engagement(path, false)?;
    let root = platform::locked_root(&guard)?;
    let engagement = store::inspect_closed(&root).await?;
    let reader = Client::open_reader(store::disk(&root)).await?;
    let result = super::entries::show(&reader, &engagement, id).await;
    let entry: Value = serde_json::from_slice(&store::close_after(reader, result).await?)?;
    let files: Vec<Attachment> =
        serde_json::from_value(entry["attachments"].clone()).context("entry has no attachments")?;
    let file = files
        .iter()
        .find(|f| f.field == field && f.name == name)
        .context("attachment not found")?;
    ensure!(is_digest(&file.sha256), "invalid stored attachment digest");
    let mut input = platform::child_file(&root.join(ARTIFACTS), &[], &file.sha256)?;
    let (bytes, sha256) = copy_and_hash(input.try_clone()?, io::sink())?;
    ensure!(
        bytes == file.bytes && sha256 == file.sha256,
        "stored attachment digest mismatch"
    );
    if let Some(out) = out {
        input.rewind()?;
        io::copy(&mut input, out)?;
        out.flush()?;
    }
    Ok(json!({
        "format":"tinybrain.attachment-verification.v1", "engagement_id":engagement,
        "memory_entry_id":id, "source_sha256":entry["source_sha256"],
        "field":field, "name":name, "bytes":bytes, "sha256":sha256
    }))
}
