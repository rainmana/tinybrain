//! Run the same CLI and stdio contract checks as the network-denied verifier.
#[test]
fn local_engagement_contracts() {
    let status = std::process::Command::new(if cfg!(windows) { "python" } else { "python3" })
        .arg(concat!(
            env!("CARGO_MANIFEST_DIR"),
            "/scripts/test-local.py"
        ))
        .arg(env!("CARGO_BIN_EXE_tinybrain"))
        .status()
        .expect("run the native acceptance fixture with Python 3");
    assert!(
        status.success(),
        "local acceptance fixture failed: {status}"
    );
}
