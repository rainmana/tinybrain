#!/usr/bin/env python3
"""Generate reviewable test/tool contracts from the inspected phase-zero data."""
import argparse
import json
from pathlib import Path
import re
import subprocess
from audit_profiles import PROFILES

ROOT = Path(__file__).resolve().parents[1]

GROUPS = {
    'MEM': 'store_memory create_memory get_memory update_memory get_detailed_memory_info',
    'DELETE': 'delete_memory cleanup_low_priority_memories cleanup_old_memories cleanup_unused_memories',
    'BATCH': 'batch_create_memories batch_update_memories batch_delete_memories',
    'GRAPH': 'create_relationship get_related_memories get_related_entries',
    'SESSION': 'create_session get_session list_sessions',
    'TASK': 'create_task_progress get_task_progress update_task_progress list_task_progress',
    'CONTEXT': 'create_context_snapshot get_context_snapshot list_context_snapshots get_context_summary',
    'SEARCH': 'search_memories search_memory',
    'SEMANTIC': 'generate_embedding calculate_similarity semantic_search',
    'FUZZY': 'check_duplicates find_similar_memories check_duplicate_memories',
    'NOTIFY': 'get_notifications mark_notification_read check_high_priority_memories',
    'DATASET': 'download_security_data get_security_data_summary query_nvd query_attack query_owasp',
    'CVEMAP': 'map_to_cve',
    'ANALYSIS': 'analyze_risk_correlation map_to_compliance',
    'TEMPLATE': 'create_memory_from_template get_security_templates',
    'BACKUP': 'export_session_data import_session_data',
    'CLI': 'get_system_diagnostics health_check',
    'AUDIT': 'get_memory_stats get_database_stats',
}
NOTES = {
    'create_memory': 'Discovered alias of store_memory; preserve explicitly.',
    'search_memory': 'Discovered alias of search_memories; preserve explicitly.',
    'get_related_entries': 'Discovered alias of get_related_memories; preserve explicitly.',
    'create_relationship': 'Schema uses source_memory_id/target_memory_id; handler also accepts source_entry_id/target_entry_id. Cross-session link accepted in probe.',
    'store_memory': 'Actual SQLite insertion/restart observed; intelligence fields become namespaced tags. No immutable evidence model.',
    'search_memories': 'Exact is LIKE substring/wildcards; semantic/fuzzy are lexical; requested tags not applied; omitted session leaks across sessions.',
    'update_task_progress': 'Handler accepts task_id OR session_id+task_name; schema requires session_id/task_name/stage/status. Name lookup searches first 100 tasks.',
    'generate_embedding': 'Eight FNV hash values; not a semantic model. Do not preserve fabricated semantics.',
    'calculate_similarity': 'Cosine arithmetic exists; meaningful results require valid embeddings, provenance and dimensions.',
    'semantic_search': 'Delegates to lexical search; no actual semantic retrieval.',
    'map_to_cve': 'Hardcoded mappings; unknown CWE produced CVE-2023-0000 labeled nvd. Must use real source references.',
    'map_to_compliance': 'Preset mapping logic; no proof of control effectiveness or compliance certification.',
    'analyze_risk_correlation': 'Tag chains and constant risk/impact multipliers; not validated causal analysis.',
    'query_owasp': 'Returns not_implemented in successful content; missing query functionality.',
    'query_nvd': 'SQL query handler passes query/limit; advertised component/CWE/severity/min-CVSS filters are ignored.',
    'query_attack': 'Handler passes query/limit, ignoring other advertised filters.',
    'download_security_data': 'Real network fetch paths exist; OWASP parsing/storage incomplete. No live feed integration certified.',
    'export_session_data': 'Each collection capped at 1000; not a lossless backup/migration format.',
    'import_session_data': 'Only memories/tasks imported, new IDs/timestamps, relationships/snapshots dropped; partial failures warn and continue.',
    'get_system_diagnostics': 'Several reported values are hardcoded (Go version/FTS support/build time); replace with observed build/runtime facts.',
    'get_notifications': 'SQL selects requested session OR NULL; no principal scope. Local notifications only.',
    'mark_notification_read': 'Updates by ID without ownership or affected-row check.',
    'check_duplicate_memories': 'Heuristic scan caps candidates at 1000; alert behavior is not exhaustive deduplication.',
    'get_database_stats': 'Actual local SQL statistics, not a global observability/remote monitoring service.',
    'get_memory_stats': 'Actual SQL aggregates lack engagement-bound authorization.',
}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--docs-checkout',type=Path,default=Path('/workspace/references/tinybrain-docs'))
    args=parser.parse_args()
    requirements = json.loads((ROOT/'requirements.json').read_text())
    tests = []
    for key,p in PROFILES.items():
        case, assertion = p['proposed_acceptance_tests'][0].split(': ',1)
        tests.append(dict(id=case, profile=key, assertions=assertion,
                          implementation_state='Missing', execution_status='Not run',
                          required_target='Real v4 application and actual target integration where applicable', receipts=[]))
    for case, assertion in {
        'AT-HELIX': 'Exact distributed engine: persistent graph/index data and defined outcomes under storage, CAS, writer-fencing and migration faults.',
        'AT-MIGRATION': 'Read-only SQLite/PocketBase import, complete records/links/unknowns, source hashes unchanged, interrupted recovery and independent destination comparison.',
        'AT-NET': 'Real local workflows: no outbound attempts with denied/observed network, including hostile telemetry env; source/artifact audit excludes dormant code.',
        'AT-CONTRACT-EVOLUTION': 'Version negotiation, explicit aliases, lossless extensions or clear incompatibility; old supported client and current docs both tested.',
    }.items():
        tests.append(dict(id=case, assertions=assertion, implementation_state='Missing',
                          execution_status='Not run', required_target='Real v4 release candidate', receipts=[]))
    mappings=[]
    for row in requirements:
        ids=[x.split(':',1)[0] for x in row['proposed_acceptance_tests']]
        if row['profile']=='BACKUP': ids.append('AT-MIGRATION')
        if row['profile']=='TELEMETRY': ids.append('AT-NET')
        mappings.append(dict(requirement_id=row['id'],test_ids=ids,state=row['v4_state']))
    (ROOT/'test-contracts.json').write_text(json.dumps(tests,indent=2)+'\n')
    (ROOT/'requirements-to-tests.json').write_text(json.dumps(mappings,indent=2)+'\n')
    md='# Proposed test contracts\n\nGenerated by `tools/build_audit_contracts.py`. Every case below is **Not run** against v4; phase-zero diagnostics are separate. See [ACCEPTANCE_TEST_PLAN.md](ACCEPTANCE_TEST_PLAN.md).\n\n| Test ID | Assertions on the real target | Status |\n|---|---|---|\n'
    for t in tests:md+=f"| {t['id']} | {t['assertions'].replace('|',' / ')} | Not run |\n"
    (ROOT/'TEST_CONTRACTS.md').write_text(md)

    tools=json.loads((ROOT/'evidence/legacy-tools.json').read_text())
    mapping={name: key for key,names in GROUPS.items() for name in names.split()}
    assert set(mapping)=={t['name'] for t in tools}, 'All discovered tools must have an explicit inspected contract'
    sources={}
    docs=args.docs_checkout.resolve()
    assert docs.is_dir(), 'Pinned documentation checkout is required'
    repo=ROOT.parents[1]
    base='baf594fc245f28ed1890d4bc105adfef007d5965'
    indexed=[(p, p.read_text()) for p in docs.rglob('*.md') if '.git' not in p.parts]
    tracked=subprocess.check_output(['git','-C',str(repo),'ls-tree','-r','--name-only',base],text=True).splitlines()
    for rel in tracked:
        if rel=='README.md' or (rel.endswith('.md') and rel.split('/')[0] in ('docs','examples','skills')):
            original=subprocess.check_output(['git','-C',str(repo),'show',f'{base}:{rel}'],text=True)
            indexed.append((repo/rel,original))
    for p,content in sorted(indexed):
        for line,text in enumerate(content.splitlines(),1):
            # Tool headings, namespaced examples and action-like quoted names.
            matches=re.findall(r'mcp_tinybrain-mcp-server_([a-z][a-z0-9_]+)|^#{3,6}\s+([a-z]+_[a-z_]+)\s*$|["`]((?:create|store|get|list|search|update|delete|batch|cleanup|check|find|generate|calculate|query|map|analyze|export|import|download|mark|health)_[a-z_]+)["`]',text)
            for match in matches:
                name=next(x for x in match if x)
                label=str(p.relative_to(docs)) if p.is_relative_to(docs) else str(p.relative_to(ROOT.parents[1]))
                sources.setdefault(name,[]).append(dict(path=label,line=line,kind='published' if p.is_relative_to(docs) else 'repository'))
    rows=[]
    for tool in tools:
        name=tool['name'];key=mapping[name];p=PROFILES[key]
        rows.append(dict(name=name,profile=key,input_schema=tool['inputSchema'],
            legacy_state='Missing' if name=='query_owasp' else 'Partial',
            evidence=p['legacy_evidence'],notes=NOTES.get(name,p['known_limitations']),
            acceptance_tests=[p['proposed_acceptance_tests'][0].split(':',1)[0],'AT-MCP'],
            documented_sources=sources.get(name,[]),v4_state='Missing'))
    non_tools={
        'search_type': 'Search argument, not a tool name.',
        'search_history': 'Database table named in a historical test report.',
        'context_snapshots': 'Example data-structure heading.',
        'task_progress': 'Example data-structure heading.',
        'import_data': 'Argument to import_session_data.',
    }
    excluded={k:dict(reason=non_tools[k],sources=v) for k,v in sources.items() if k in non_tools}
    unknown={k:v for k,v in sources.items() if k not in mapping and k not in excluded}
    (ROOT/'mcp-tool-audit.json').write_text(json.dumps(dict(tools=rows,excluded_non_tools=excluded,unmatched_documented_candidates=unknown),indent=2)+'\n')
    md='''# Legacy MCP tool audit

The actual v3 executable discovers **53 names: 50 original registrations and 3 aliases**. This is discovery, not 53 verified behaviors. All schemas are captured verbatim in [legacy-tools.json](evidence/legacy-tools.json); per-tool evidence, documented occurrences, planned tests and schemas are in [mcp-tool-audit.json](mcp-tool-audit.json).

Published `mcp_tinybrain-mcp-server_` names are accepted by prefix stripping in `internal/mcp/server.go:250`; they are not additional tools. Names `create_memory`, `search_memory`, `get_related_entries` are registered aliases. Arbitrary client prefixes are not established by this check.

Every row is a Partial legacy capability unless explicitly Missing; even working SQL mechanics lack v4 provenance/isolation. v4 states are all Missing. Source inspection supports the described behavior; only calls in the legacy probe and existing test receipts were executed. Required arguments below are the **discovered** schema, not a corrected v4 schema.

| Tool | Required schema arguments | Family / proposed test | Legacy limitation / compatibility correction |
|---|---|---|---|
'''
    for row in rows:
        required=', '.join(row['input_schema'].get('required',[])) or '(none)'
        note=row['notes'].replace('|',' / ')
        md+=f"| `{row['name']}` | {required} | {row['profile']} / {row['acceptance_tests'][0]} | {note} |\n"
    md+='\n## Protocol and schema corrections\n\nDiscovery uses a fixed MCP protocol version (2024-11-05); no tools/list pagination, resources/prompts, structuredContent or annotations. Cancellation notifications are ignored; input schemas are not centrally enforced. Tool failures become generic JSON-RPC errors; unimplemented OWASP instead returns a successful content envelope. Malformed input can be logged verbatim. v4 needs negotiated supported protocol behavior, validated schemas, bounded/redacted errors, truthful unsupported results and shared authorization.\n\nSeveral handler aliases are not represented in schemas. In addition to relationship/task arguments above, search accepts category aliases; batch/tag payloads accept JSON strings as well as arrays in some handlers. Capture compatibility in versioned adapters and validate examples against the executable. Legacy priority/confidence fields become attributed assessments. Capability annotations never authorize destructive operations.\n'
    md+='\n## Documented name coverage\n\nTool headings, action-like quoted names and namespaced examples were extracted from the pinned published and supplemental docs. Parameter names and illustrative client identifiers are not inferred to be MCP tools. '
    md+=f'{len(sources)} distinct candidate names were found; {len(unknown)} require manual adjudication.\n'
    for name,row in excluded.items():md+=f"\n- `{name}` excluded: {row['reason']} Source: {row['sources'][0]['path']}:{row['sources'][0]['line']}.\n"
    for name,refs in unknown.items():md+=f"\n- `{name}`: {refs[0]['path']}:{refs[0]['line']}; unresolved candidate, not automatically a missing tool.\n"
    (ROOT/'MCP_TOOL_AUDIT.md').write_text(md)
    print(json.dumps(dict(test_contracts=len(tests),requirement_mappings=len(mappings),tools=len(rows),unmatched_names=unknown)))

if __name__=='__main__':main()
