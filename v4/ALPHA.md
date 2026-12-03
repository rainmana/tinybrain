# Tinybrain 4.0.0-alpha.1.dev.1

This development build following v4.0.0-alpha.1 stores evidence in embedded HelixDB. Use a new engagement directory and keep your v3 installation and original databases. A ZIP contains one native executable. Extract the archive, run `./tinybrain --version` (PowerShell: `.\tinybrain.exe --version`) and follow the examples in the enclosed README.

## Installation requirements

| Platform | Alpha build and runtime |
|---|---|
| Linux x64 and ARM64 | Built and tested on Ubuntu 24.04. The executables import glibc symbols through 2.38 and use the system `libgcc_s.so.1`. |
| macOS Intel and Apple silicon | Tested on macOS 15. The binaries use system frameworks including Security, CoreFoundation and IOKit. |
| Windows x64 and ARM64 | Tested on Windows Server 2025 x64 and Windows 11 Arm. The executable uses `VCRUNTIME140.dll`. If Windows reports it missing, install the current Visual C++ v14 Redistributable for the executable's architecture. [Microsoft downloads](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist) |

## What you can try

- Capture, list, retrieve and search observations. The CLI and MCP stdio server can return the original bytes and verify their digest. Each inline artifact supports up to 1 MiB.
- Keep attributed, revisioned annotations on an observation. MCP reads are available by default. Writes require the explicit write option.
- Back up and restore a closed engagement. The backup is plaintext. Keep a trusted copy on protected storage.
- Inspect a closed Tinybrain v3 SQLite database or supported v2 PocketBase database and import its **sessions** into a fresh engagement. Follow with `migration import-entries` to copy memory entries, their owning session links and referenced local PocketBase files. Use `memory-entry get-file` to export a verified attachment. Run `migration import-relationships` to preserve directed links, including original IDs for missing endpoints. Use `relationship show` to inspect each link and its owning sessions. Legacy assessments still require the legacy installation. Resume an interrupted import with the same source bytes. A hard kill can leave a temporary private snapshot. To roll back, reopen the original legacy database. The README lists the schema, commands and recovery limits.

## What was checked

Each native runner executes the CLI and MCP acceptance suite on the binary extracted from its ZIP, including backup, restore and interrupted session, memory-entry, PocketBase file and relationship imports. Linux also runs under Internet socket denial and a network syscall trace. The native targets are x64 and ARM64 for Linux (glibc), macOS and Windows (MSVC). Use trusted local storage. The release workflow produces a SHA-256 manifest for checking the downloaded ZIPs.

`build.json` identifies the source commit, target and executable digest. `sbom.cdx.json` inventories the packages Cargo compiled, including host build dependencies, the Rust standard library and the identified native libraries. `notices/index.json` maps packages to the enclosed upstream notices. The Rust library copyright document also covers its bundled dependencies. Platform-provided libraries and external build tools are outside this inventory. The macOS bindings retain upstream's Apple SDK licensing note.

`evidence/rustsec.json` records the advisory database revision, whole-lockfile results and dependency paths on Linux. It reports five unmaintained dependencies and one unsoundness warning. Tantivy 0.26.1 uses lru 0.16.4 in its document-store reader with integer cache keys and calls get and put. The reported pop issue involves a panicking key destructor. The warning remains open in the lockfile. Upgrading this dependency through Tantivy requires testing existing search indexes. The scan skips registry yank status.
