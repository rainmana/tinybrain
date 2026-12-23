//! Resumable ingestion. Helix owns a pending acquisition, its immutable
//! index blocks, and the single publication marker. A backup can resume
//! from the original without the input path, network or external state.
mod index;
mod nvd;
mod stream;

use super::{Import, Metadata, catalog, metadata, summary};
use crate::{artifacts, migration::copy_and_hash, platform, store};
use anyhow::{Context, Result, bail, ensure};
use helix_db::Client;
use index::{BATCH, Entry, Index};
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::{
    fs::File,
    io::{self, BufRead, BufReader, Read, Seek, SeekFrom},
    path::Path,
};

pub(super) const NVD: &str = "tinybrain.nvd-cve.v1";
const JSONL: &str = "tinybrain.catalog-jsonl.v1";
const MAX_BYTES: u64 = 4 * 1024 * 1024 * 1024;
const MAX_ROWS: usize = 200_000;
const MAX_LINE: usize = 64 * 1024;
const MAX_RECORD: usize = 16 * 1024 * 1024;

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct Plan {
    parser: String,
    meta: Metadata,
}

#[derive(clap::Args)]
pub(crate) struct Input {
    #[command(flatten)]
    input: Import,
    /// Reject a change of notebook during a multi-file import.
    #[arg(long, conflicts_with = "dry_run")]
    expected_engagement: Option<String>,
    /// Pause after this many new 512-record blocks. Omit to finish.
    #[arg(long, value_parser=clap::value_parser!(u32).range(1..), conflicts_with="dry_run")]
    max_batches: Option<u32>,
}

impl Input {
    pub(super) async fn import(self, path: &Path, custom: Option<Metadata>) -> Result<Value> {
        let input = self.input.publication;
        store::validate_id(&input.snapshot_id)?;
        store::validate_source(&input.source)?;
        let mut file = platform::regular(&self.input.file)?;
        ensure!(file.metadata()?.len() <= MAX_BYTES, "feed exceeds 4 GiB");
        let (bytes, digest) = copy_and_hash(file.try_clone()?, io::sink())?;
        ensure!(
            input.sha256.as_ref().is_none_or(|s| s == &digest),
            "feed SHA-256 mismatch"
        );
        file.rewind()?;
        let plan = if let Some(meta) = custom {
            Plan {
                parser: JSONL.into(),
                meta,
            }
        } else {
            let header = stream::Nvd::new(BufReader::new(file.try_clone()?))?;
            file.rewind()?;
            let license = "NIST National Vulnerability Database. Third-party content retains its terms. https://nvd.nist.gov/developers";
            Plan {
                parser: NVD.into(),
                meta: Metadata {
                    namespace: "nvd.cve".into(),
                    kind: Some("cve".into()),
                    edition: header.edition,
                    license: license.into(),
                    count: header.count,
                },
            }
        };
        if input.dry_run {
            let mut index = Index::empty();
            let mut rows = Rows::open(file, &plan, &index)?;
            while !rows.batch(&mut index, bytes)?.is_empty() {}
            let mut meta = plan.meta;
            meta.count = index.rows.len();
            return Ok(
                json!({"dry_run":true,"metadata":meta,"parser":plan.parser,"bytes":bytes,"sha256":digest}),
            );
        }
        ensure!(input.sha256.is_some(), "expected SHA-256 is required");
        let guard = platform::lock_engagement(path, true)?;
        let root = platform::locked_root(&guard)?;
        if let Some(expected) = self.expected_engagement {
            store::inspect(&root, async |_, owner| {
                ensure!(owner == expected, "engagement identity changed");
                Ok(())
            })
            .await?;
        }
        let id = input.snapshot_id;
        let encoded = serde_json::to_string(&plan)?;
        let source = artifacts::Input::Feed {
            file,
            plan: &encoded,
        };
        artifacts::put(&root, &id, &input.source, source, Some(&digest)).await?;
        advance(&root, &id, self.max_batches).await
    }
}

enum Rows {
    Nvd(stream::Nvd<BufReader<File>>),
    JsonLines(BufReader<File>),
}

impl Rows {
    fn open(file: File, plan: &Plan, index: &Index) -> Result<Self> {
        let mut input = BufReader::with_capacity(65536, file);
        match plan.parser.as_str() {
            NVD => {
                let mut rows = stream::Nvd::new(input)?;
                ensure!(
                    rows.edition == plan.meta.edition && rows.count == plan.meta.count,
                    "feed header changed"
                );
                rows.resume(index.end, index.rows.len())?;
                Ok(Self::Nvd(rows))
            }
            JSONL => {
                input.seek(SeekFrom::Start(index.end))?;
                Ok(Self::JsonLines(input))
            }
            _ => bail!("unsupported feed parser"),
        }
    }

    fn next(&mut self) -> Result<Option<Entry>> {
        let (offset, bytes, value) = match self {
            Self::Nvd(reader) => {
                let Some((offset, bytes)) = reader.next_row()? else {
                    return Ok(None);
                };
                let row = nvd::parse(&bytes)?;
                (offset, bytes, row)
            }
            Self::JsonLines(input) => {
                let offset = input.stream_position()?;
                let mut bytes = Vec::new();
                if input
                    .take(MAX_LINE as u64 + 1)
                    .read_until(b'\n', &mut bytes)?
                    == 0
                {
                    return Ok(None);
                }
                ensure!(bytes.len() <= MAX_LINE, "JSON line exceeds 64 KiB");
                let row = catalog::json_line(&bytes)?;
                (offset, bytes, row)
            }
        };
        let id = value["id"].as_str().context("missing feed ID")?;
        Ok(Some((
            id.to_owned(),
            offset,
            bytes.len(),
            store::sha256_hex(&bytes),
        )))
    }

    fn batch(&mut self, index: &mut Index, size: u64) -> Result<Vec<Entry>> {
        let mut batch = Vec::with_capacity(BATCH);
        while batch.len() < BATCH {
            let Some(entry) = self
                .next()
                .with_context(|| format!("invalid feed record {}", index.rows.len() + 1))?
            else {
                break;
            };
            index.push(entry.clone(), size)?;
            batch.push(entry);
        }
        Ok(batch)
    }
}

fn plan(receipt: &Value) -> Result<Plan> {
    let data = receipt["feed_plan"]
        .as_str()
        .context("not a resumable feed")?;
    let plan: Plan = serde_json::from_str(data)?;
    ensure!(
        matches!(plan.parser.as_str(), NVD | JSONL),
        "unsupported feed parser"
    );
    Ok(plan)
}

fn report(receipt: &Value, processed: usize, created: bool) -> Result<Value> {
    let complete = receipt.get("dataset_parser").is_some();
    let snapshot = if complete {
        Some(summary(receipt)?)
    } else {
        None
    };
    Ok(
        json!({"snapshot_id":receipt["artifact_id"],"sha256":receipt["sha256"],"processed":processed,
        "complete":complete,"created":created,"snapshot":snapshot}),
    )
}

pub(super) async fn status(client: &Client, owner: &str, id: &str) -> Result<Value> {
    let receipt = artifacts::record(client, owner, id)
        .await?
        .context("snapshot not found")?;
    let plan = plan(&receipt)?;
    let index = Index::load(client, &receipt, &plan).await?;
    if receipt.get("dataset_parser").is_some() {
        validate_complete(&receipt, &index, &plan)?;
    }
    report(&receipt, index.rows.len(), false)
}

pub(super) async fn resume(path: &Path, id: &str, max: Option<u32>) -> Result<Value> {
    store::validate_id(id)?;
    let guard = platform::lock_engagement(path, true)?;
    let root = platform::locked_root(&guard)?;
    advance(&root, id, max).await
}

async fn advance(root: &Path, id: &str, max: Option<u32>) -> Result<Value> {
    let (owner, (receipt, plan, mut index, file)) = store::inspect(root, async |client, owner| {
        let (receipt, file) = artifacts::open_verified(root, client, owner, id).await?;
        let plan = plan(&receipt)?;
        let index = Index::load(client, &receipt, &plan).await?;
        Ok((receipt, plan, index, file))
    })
    .await?;
    if receipt.get("dataset_parser").is_some() {
        validate_complete(&receipt, &index, &plan)?;
        return report(&receipt, index.rows.len(), false);
    }
    let size = file.metadata()?.len();
    let mut rows = Rows::open(file, &plan, &index)?;
    store::with_writer(root, store::WriteKind::Artifact, async |client| {
        let mut blocks = 0u32;
        loop {
            let batch = rows.batch(&mut index, size)?;
            if !batch.is_empty() {
                index.append(client, &owner, id, &batch).await?;
                blocks += 1;
            }
            if batch.len() < BATCH
                || index.end == size
                || (plan.parser == NVD && index.rows.len() == plan.meta.count)
            {
                validate_end(&receipt, &index, &plan)?;
                let saved = index.publish(client, &owner, id, &plan).await?;
                return report(&saved, index.rows.len(), true);
            }
            if Some(blocks) == max {
                return report(&receipt, index.rows.len(), false);
            }
        }
    })
    .await
}

fn validate_end(receipt: &Value, index: &Index, plan: &Plan) -> Result<()> {
    let bytes = receipt["bytes"].as_u64().context("missing size")?;
    let complete = match plan.parser.as_str() {
        NVD => index.rows.len() == plan.meta.count,
        JSONL => index.end == bytes,
        _ => false,
    };
    ensure!(complete && bytes <= MAX_BYTES, "incomplete feed index");
    Ok(())
}

fn validate_complete(receipt: &Value, index: &Index, plan: &Plan) -> Result<()> {
    validate_end(receipt, index, plan)?;
    let mut expected = plan.meta.clone();
    if plan.parser == JSONL {
        expected.count = index.rows.len()
    }
    ensure!(
        receipt["dataset_parser"] == plan.parser
            && metadata(receipt)? == expected
            && expected.count == index.rows.len(),
        "inconsistent or incomplete feed"
    );
    Ok(())
}

pub(super) struct Published {
    pub(super) snapshot: Value,
    pub(super) entries: std::collections::BTreeMap<String, (u64, usize, String)>,
    pub(super) reader: Reader,
}

pub(super) struct Reader {
    file: File,
    parser: String,
}

impl Reader {
    pub(super) fn read(
        &mut self,
        id: &str,
        (offset, len, hash): &(u64, usize, String),
    ) -> Result<Value> {
        self.file.seek(SeekFrom::Start(*offset))?;
        let mut bytes = vec![0; *len];
        self.file.read_exact(&mut bytes)?;
        ensure!(
            &store::sha256_hex(&bytes) == hash,
            "feed record integrity mismatch"
        );
        let row = match self.parser.as_str() {
            NVD => nvd::parse(&bytes)?,
            JSONL => catalog::json_line(&bytes)?,
            _ => bail!("unsupported feed parser"),
        };
        ensure!(row["id"] == id, "feed index identity mismatch");
        Ok(row)
    }
}

pub(super) async fn open(
    root: &Path,
    client: &Client,
    receipt: &Value,
    full: bool,
) -> Result<Published> {
    let plan = plan(receipt)?;
    ensure!(
        receipt.get("dataset_parser").is_some(),
        "feed import is incomplete"
    );
    let index = Index::load(client, receipt, &plan).await?;
    validate_complete(receipt, &index, &plan)?;
    let hash = receipt["sha256"].as_str().context("missing digest")?;
    let bytes = receipt["bytes"].as_u64().context("missing size")?;
    let dir = root.join(artifacts::DIR);
    let file = if full {
        artifacts::verified(&dir, hash, bytes)?
    } else {
        let f = platform::child_file(&dir, &[], hash)?;
        ensure!(f.metadata()?.len() == bytes, "feed size mismatch");
        f
    };
    Ok(Published {
        snapshot: summary(receipt)?,
        entries: index.rows,
        reader: Reader {
            file,
            parser: plan.parser,
        },
    })
}
