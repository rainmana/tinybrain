# Legacy MCP tool audit

The actual v3 executable discovers **53 names: 50 original registrations and 3 aliases**. This is discovery, not 53 verified behaviors. All schemas are captured verbatim in [legacy-tools.json](evidence/legacy-tools.json); per-tool evidence, documented occurrences, planned tests and schemas are in [mcp-tool-audit.json](mcp-tool-audit.json).

Published `mcp_tinybrain-mcp-server_` names are accepted by prefix stripping in `internal/mcp/server.go:250`; they are not additional tools. Names `create_memory`, `search_memory`, `get_related_entries` are registered aliases. Arbitrary client prefixes are not established by this check.

Every row is a Partial legacy capability unless explicitly Missing; even working SQL mechanics lack v4 provenance/isolation. v4 states are all Missing. Source inspection supports the described behavior; only calls in the legacy probe and existing test receipts were executed. Required arguments below are the **discovered** schema, not a corrected v4 schema.

| Tool | Required schema arguments | Family / proposed test | Legacy limitation / compatibility correction |
|---|---|---|---|
| `analyze_risk_correlation` | session_id | ANALYSIS / AT-ANALYSIS | Tag chains and constant risk/impact multipliers; not validated causal analysis. |
| `batch_create_memories` | session_id, memory_requests | BATCH / AT-BATCH | Existing batch behavior does not establish resumable large import semantics. |
| `batch_delete_memories` | memory_ids | BATCH / AT-BATCH | Existing batch behavior does not establish resumable large import semantics. |
| `batch_update_memories` | memory_updates | BATCH / AT-BATCH | Existing batch behavior does not establish resumable large import semantics. |
| `calculate_similarity` | embedding1, embedding2 | SEMANTIC / AT-SEMANTIC | Cosine arithmetic exists; meaningful results require valid embeddings, provenance and dimensions. |
| `check_duplicate_memories` | session_id | FUZZY / AT-FUZZY | Heuristic scan caps candidates at 1000; alert behavior is not exhaustive deduplication. |
| `check_duplicates` | session_id, title, content | FUZZY / AT-FUZZY | Legacy fuzzy search is FTS, and heuristic similarity does not establish duplicate identity. |
| `check_high_priority_memories` | session_id | NOTIFY / AT-NOTIFY | No generic monitoring or remote alert integration follows from this local table; duplicate scans currently cap at 1000 memories. |
| `cleanup_low_priority_memories` | max_priority, max_confidence | DELETE / AT-DELETE | No secure-erasure guarantee on SSDs, journals or backups. |
| `cleanup_old_memories` | max_age_days | DELETE / AT-DELETE | No secure-erasure guarantee on SSDs, journals or backups. |
| `cleanup_unused_memories` | max_unused_days | DELETE / AT-DELETE | No secure-erasure guarantee on SSDs, journals or backups. |
| `create_context_snapshot` | session_id, name | CONTEXT / AT-CONTEXT | Legacy previews/truncation and high-priority selection cannot stand in for complete evidence. |
| `create_memory` | session_id, title, content, category | MEM / AT-MEM | Discovered alias of store_memory; preserve explicitly. |
| `create_memory_from_template` | session_id, template_name | TEMPLATE / AT-TEMPLATE | Documented examples and author-authored patterns are not complete CWE/OWASP databases or executable detection engines. |
| `create_relationship` | source_memory_id, target_memory_id, relationship_type | GRAPH / AT-GRAPH | Schema uses source_memory_id/target_memory_id; handler also accepts source_entry_id/target_entry_id. Cross-session link accepted in probe. |
| `create_session` | name, task_type | SESSION / AT-SESSION | Classification labels in metadata currently do not enforce permissions. |
| `create_task_progress` | session_id, task_name, stage, status | TASK / AT-TASK | Current task CRUD is tested but milestones and transition history are missing. |
| `delete_memory` | memory_id | DELETE / AT-DELETE | No secure-erasure guarantee on SSDs, journals or backups. |
| `download_security_data` | (none) | DATASET / AT-DATASET | Real network fetch paths exist; OWASP parsing/storage incomplete. No live feed integration certified. |
| `export_session_data` | session_id | BACKUP / AT-BACKUP | Each collection capped at 1000; not a lossless backup/migration format. |
| `find_similar_memories` | session_id, content | FUZZY / AT-FUZZY | Legacy fuzzy search is FTS, and heuristic similarity does not establish duplicate identity. |
| `generate_embedding` | text | SEMANTIC / AT-SEMANTIC | Eight FNV hash values; not a semantic model. Do not preserve fabricated semantics. |
| `get_context_snapshot` | snapshot_id | CONTEXT / AT-CONTEXT | Legacy previews/truncation and high-priority selection cannot stand in for complete evidence. |
| `get_context_summary` | session_id | CONTEXT / AT-CONTEXT | Legacy previews/truncation and high-priority selection cannot stand in for complete evidence. |
| `get_database_stats` | (none) | AUDIT / AT-AUDIT | Actual local SQL statistics, not a global observability/remote monitoring service. |
| `get_detailed_memory_info` | memory_id | MEM / AT-MEM | Existing text storage is real; immutable revisions, original byte preservation and attributed judgments are absent. |
| `get_memory` | memory_id | MEM / AT-MEM | Existing text storage is real; immutable revisions, original byte preservation and attributed judgments are absent. |
| `get_memory_stats` | (none) | AUDIT / AT-AUDIT | Actual SQL aggregates lack engagement-bound authorization. |
| `get_notifications` | session_id | NOTIFY / AT-NOTIFY | SQL selects requested session OR NULL; no principal scope. Local notifications only. |
| `get_related_entries` | memory_id | GRAPH / AT-GRAPH | Discovered alias of get_related_memories; preserve explicitly. |
| `get_related_memories` | memory_id | GRAPH / AT-GRAPH | Legacy traversal is SQL-backed and lacks authorization; similar names are not identity evidence. |
| `get_security_data_summary` | (none) | DATASET / AT-DATASET | Current download tests include local fixtures; they do not prove live feed coverage, licenses or correct OWASP ingestion. |
| `get_security_templates` | (none) | TEMPLATE / AT-TEMPLATE | Documented examples and author-authored patterns are not complete CWE/OWASP databases or executable detection engines. |
| `get_session` | session_id | SESSION / AT-SESSION | Classification labels in metadata currently do not enforce permissions. |
| `get_system_diagnostics` | (none) | CLI / AT-CLI | Several reported values are hardcoded (Go version/FTS support/build time); replace with observed build/runtime facts. |
| `get_task_progress` | task_id | TASK / AT-TASK | Current task CRUD is tested but milestones and transition history are missing. |
| `health_check` | (none) | CLI / AT-CLI | Single binary and platform support remain contingent on actual Helix native build and dependency audit. |
| `import_session_data` | import_data | BACKUP / AT-BACKUP | Only memories/tasks imported, new IDs/timestamps, relationships/snapshots dropped; partial failures warn and continue. |
| `list_context_snapshots` | session_id | CONTEXT / AT-CONTEXT | Legacy previews/truncation and high-priority selection cannot stand in for complete evidence. |
| `list_sessions` | (none) | SESSION / AT-SESSION | Classification labels in metadata currently do not enforce permissions. |
| `list_task_progress` | session_id | TASK / AT-TASK | Current task CRUD is tested but milestones and transition history are missing. |
| `map_to_compliance` | session_id, standard | ANALYSIS / AT-ANALYSIS | Preset mapping logic; no proof of control effectiveness or compliance certification. |
| `map_to_cve` | session_id, cwe_id | CVEMAP / AT-CVEMAP | Hardcoded mappings; unknown CWE produced CVE-2023-0000 labeled nvd. Must use real source references. |
| `mark_notification_read` | notification_id | NOTIFY / AT-NOTIFY | Updates by ID without ownership or affected-row check. |
| `query_attack` | (none) | DATASET / AT-DATASET | Handler passes query/limit, ignoring other advertised filters. |
| `query_nvd` | (none) | DATASET / AT-DATASET | SQL query handler passes query/limit; advertised component/CWE/severity/min-CVSS filters are ignored. |
| `query_owasp` | (none) | DATASET / AT-DATASET | Returns not_implemented in successful content; missing query functionality. |
| `search_memories` | query | SEARCH / AT-SEARCH | Exact is LIKE substring/wildcards; semantic/fuzzy are lexical; requested tags not applied; omitted session leaks across sessions. |
| `search_memory` | query | SEARCH / AT-SEARCH | Discovered alias of search_memories; preserve explicitly. |
| `semantic_search` | query, session_id | SEMANTIC / AT-SEMANTIC | Delegates to lexical search; no actual semantic retrieval. |
| `store_memory` | session_id, title, content, category | MEM / AT-MEM | Actual SQLite insertion/restart observed; intelligence fields become namespaced tags. No immutable evidence model. |
| `update_memory` | memory_id | MEM / AT-MEM | Existing text storage is real; immutable revisions, original byte preservation and attributed judgments are absent. |
| `update_task_progress` | session_id, task_name, stage, status | TASK / AT-TASK | Handler accepts task_id OR session_id+task_name; schema requires session_id/task_name/stage/status. Name lookup searches first 100 tasks. |

## Protocol and schema corrections

Discovery uses a fixed MCP protocol version (2024-11-05); no tools/list pagination, resources/prompts, structuredContent or annotations. Cancellation notifications are ignored; input schemas are not centrally enforced. Tool failures become generic JSON-RPC errors; unimplemented OWASP instead returns a successful content envelope. Malformed input can be logged verbatim. v4 needs negotiated supported protocol behavior, validated schemas, bounded/redacted errors, truthful unsupported results and shared authorization.

Several handler aliases are not represented in schemas. In addition to relationship/task arguments above, search accepts category aliases; batch/tag payloads accept JSON strings as well as arrays in some handlers. Capture compatibility in versioned adapters and validate examples against the executable. Legacy priority/confidence fields become attributed assessments. Capability annotations never authorize destructive operations.

## Documented name coverage

Tool headings, action-like quoted names and namespaced examples were extracted from the pinned published and supplemental docs. Parameter names and illustrative client identifiers are not inferred to be MCP tools. 57 distinct candidate names were found; 0 require manual adjudication.

- `search_type` excluded: Search argument, not a tool name. Source: MITRE_ATTACK_INTEGRATION.md:258.

- `search_history` excluded: Database table named in a historical test report. Source: TEST_RESULTS.md:132.

- `context_snapshots` excluded: Example data-structure heading. Source: _docs/ADVANCED_FEATURES.md:89.

- `task_progress` excluded: Example data-structure heading. Source: _docs/ADVANCED_FEATURES.md:98.

- `import_data` excluded: Argument to import_session_data. Source: skills/using-tinybrain/references/tool-reference.md:100.
