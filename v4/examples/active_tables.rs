//! Read one verified backup's SlateDB manifest from stdin. Decode in
//! memory so the measurement cannot open or modify a notebook on disk.
use anyhow::Context;
use object_store::{ObjectStoreExt, memory::InMemory, path::Path};
use slatedb::admin::AdminBuilder;
use std::{collections::BTreeSet, io::Read, sync::Arc};

#[tokio::main(flavor = "current_thread")]
async fn main() -> anyhow::Result<()> {
    let mut bytes = Vec::new();
    std::io::stdin().read_to_end(&mut bytes)?;
    let store = Arc::new(InMemory::new());
    let path = Path::from("sample/manifest/00000000000000000001.manifest");
    store.put(&path, bytes.into()).await?;
    let manifest = AdminBuilder::new("sample", store)
        .build()
        .read_manifest(Some(1))
        .await?
        .context("missing in-memory manifest")?;
    // Several views can refer to the same physical table.
    let tables: BTreeSet<_> = manifest
        .all_sst_views()
        .map(|view| format!("{}.sst", view.sst.id.value()))
        .collect();
    let checkpoints: Vec<_> = manifest
        .checkpoints()
        .iter()
        .map(|checkpoint| checkpoint.manifest_id)
        .collect();
    println!(
        "{}",
        serde_json::json!({"tables": tables, "checkpoints": checkpoints})
    );
    Ok(())
}
