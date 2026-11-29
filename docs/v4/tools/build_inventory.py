#!/usr/bin/env python3
"""Build the source-indexed audit ledger, not a product capability declaration.

Requires the pinned local documentation checkout and captured site manifest.
Run from the repository root; generation performs no network operations.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import quote
from audit_profiles import PROFILES, classify

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / 'docs/v4'
DOC_SHA = '3c697329479f22e6700ceab8f75c0ffe20f3595f'
V3_SHA = 'baf594fc245f28ed1890d4bc105adfef007d5965'


def clean(s):
    s = re.sub(r'\{#[^}]+\}', '', s)
    return re.sub(r'\s+', ' ', s.replace('**', '').replace('`', '')).strip()


def esc(s):
    # Source claims may contain relative links whose base is the published
    # page, not this generated file. Preserve their text/target without
    # manufacturing a broken local hyperlink; JSON retains the original.
    s = re.sub(r'\[([^\]]*)\]\(([^)]*)\)', r'\1 (\2)', str(s))
    return s.replace('|', '\\|').replace('\n', ' ')


def sections(text):
    lines = text.splitlines()
    stack, block, start, fence = [], [], 1, None
    front = bool(lines and lines[0] == '---')
    for i, line in enumerate(lines, 1):
        if front:
            if i > 1 and line == '---': front = False
            continue
        fm = re.match(r'^\s*(`{3,}|~{3,})', line)
        if fm:
            if fence is None: fence = fm[1][0]
            elif fence == fm[1][0]: fence = None
            block.append((i, line, True))
            continue
        hm = re.match(r'^(#{1,6})\s+(.*)', line) if fence is None else None
        if hm:
            if stack: yield stack[:], start, block
            level = len(hm[1])
            stack = [x for x in stack if x[0] < level] + [(level, clean(hm[2]))]
            block, start = [], i
        else:
            block.append((i, line, fence is not None))
    if stack: yield stack, start, block


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--docs-checkout', type=Path, default=Path('/workspace/references/tinybrain-docs'))
    args = ap.parse_args()
    manifest = json.loads((OUT/'evidence/site-manifest.json').read_text())
    live = {x['url']: x for x in manifest['pages'] if x['status'] == 200}
    sources = []
    docs_revision = subprocess.check_output(['git','-C',str(args.docs_checkout),'rev-parse','HEAD'],text=True).strip()
    assert docs_revision == DOC_SHA, 'Documentation checkout is not at the audited revision'
    for p in sorted(args.docs_checkout.rglob('*.md')):
        rel = str(p.relative_to(args.docs_checkout))
        if '.git' in p.parts: continue
        content = p.read_text()
        match = re.search(r'^permalink:\s*(\S+)', content, re.M)
        route = match[1].lstrip('/') if match else ('./' if rel == 'index.md' else rel[:-3] + '.html')
        url = 'https://rainmana.github.io/tinybrain/' + ('' if route == './' else route)
        if url in live:
            sources.append((p, rel, url, DOC_SHA, 'published'))
    # The development branch evolves after the audit. Read cited legacy files
    # from the audited commit, including files later removed from the worktree.
    tracked = subprocess.check_output(['git','-C',str(ROOT),'ls-tree','-r','--name-only',V3_SHA],text=True).splitlines()
    for rel in tracked:
        if rel not in ('README.md','OFFICIAL_DATA_SOURCES.md') and not (
                rel.endswith('.md') and rel.split('/')[0] in ('docs','examples','skills','test_scenarios')):
            continue
        sources.append((ROOT/rel, rel, f'https://github.com/rainmana/tinybrain/blob/{V3_SHA}/{quote(rel)}', V3_SHA, 'repository'))
    spec = OUT/'SPECIFICATION.md'
    if spec.exists(): sources.append((spec, 'docs/v4/SPECIFICATION.md', 'SPECIFICATION.md', 'user-supplied', 'specification'))

    requirements, source_rows, section_rows = {}, [], []
    for p, rel, url, sha, kind in sources:
        if kind == 'repository':
            text = subprocess.check_output(['git','-C',str(ROOT),'show',f'{V3_SHA}:{rel}'],text=True)
        else:
            text = p.read_text()
        source_id = 'SRC-' + hashlib.sha256((kind + ':' + rel).encode()).hexdigest()[:10].upper()
        count, sec_count = 0, 0
        for stack, line, body in sections(text):
            names = [s[1] for s in stack]
            heading = ' / '.join(names)
            sec_count += 1
            items = []
            for n, raw, code in body:
                if code: continue
                m = re.match(r'^\s*(?:[-*+] |\d+[.)] )(.*)', raw)
                if m:
                    value = clean(m[1])
                    if value and not (value.startswith('[') and '](' in value): items.append((n, value))
            # Capture feature rows in Markdown tables, preserving column labels.
            # Header/separator rows are structural, not independent features.
            headers = None
            table_rows = [(n, raw) for n, raw, code in body if not code and raw.lstrip().startswith('|')]
            for n, raw in table_rows:
                cells = [clean(c) for c in raw.strip().strip('|').split('|')]
                if all(re.fullmatch(r':?-+:?', c.replace(' ', '')) for c in cells):
                    continue
                if headers is None:
                    headers = cells
                    continue
                items.append((n, '; '.join(f'{h}: {c}' for h, c in zip(headers, cells))))
            # A section with code examples, schema definitions or prose is also
            # indexed even when it has no bullet claims. Navigation-only headings
            # remain in source coverage but do not become requirements.
            meaningful = any(clean(raw) and not code and not raw.startswith('|') for _, raw, code in body)
            has_code = any(code for _, _, code in body)
            if not items and (meaningful or has_code):
                items = [(line, names[-1])]
            row_ids = []
            for n, claim in items:
                family = classify(rel, names, claim)
                # IDs are keyed to the original claim + profile, so duplicate
                # claims from different pages retain all citations in one row.
                key = family + ':' + claim
                rid = 'TB4-' + family + '-' + hashlib.sha256(key.encode()).hexdigest()[:10].upper()
                ref = dict(source_id=source_id, source=url, repository_path=rel,
                           section=heading, line=n, revision=sha, kind=kind)
                if rid not in requirements:
                    requirements[rid] = dict(id=rid, intended_user_visible_behavior=claim,
                        profile=family, sources=[], **PROFILES[family])
                    if claim == 'Exploit generation':
                        requirements[rid].update(
                            v4_state='Deliberately superseded with documented rationale',
                            required_v4_implementation='Preserve authorized researcher-provided proof-of-concept artifacts as inert evidence, with provenance; do not implement automatic exploit generation.',
                            compatibility_implications='Specification §10 explicitly excludes a general-purpose autonomous exploitation engine. This legacy active capability is superseded by artifact management; no full active-tool parity claim.',
                            verification_status='User-specified scope boundary, not an executed capability. Replacement artifact-management behavior remains Missing and requires AT-REVERSE.',
                            proposed_acceptance_tests=[PROFILES['REVERSE']['proposed_acceptance_tests'][0]])
                requirements[rid]['sources'].append(ref)
                row_ids.append(rid)
                count += 1
            section_rows.append(dict(source_id=source_id, section=heading, line=line, requirement_ids=row_ids))
        source_rows.append(dict(id=source_id, path=rel, url=url, revision=sha, kind=kind,
            sha256=hashlib.sha256(text.encode()).hexdigest(), sections=sec_count, claim_occurrences=count))
    published_urls = {r['url'] for r in source_rows if r['kind'] == 'published'}
    assert published_urls == set(live), f'Unmapped live pages: {set(live)-published_urls}'
    rows = sorted(requirements.values(), key=lambda x: (x['profile'], x['id']))
    for filename, data in [('requirements.json', rows), ('source-index.json', source_rows),
                           ('source-sections.json', section_rows), ('profiles.json', PROFILES)]:
        (OUT/filename).write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')

    intro = '''# Legacy feature inventory

Audit date: 2026-11-28 (America/Boise). This is a phase-zero record, not a v4 release claim.

The published site is the feature contract. All 35 sitemap pages were fetched successfully, including technical references and historical test reports. Following in-scope HTML links exhausted a 62-URL frontier: 35 successes and 27 HTTP failures. The failures and hashes are in [site-manifest.json](evidence/site-manifest.json). Broken pretty links were recovered through the sitemap's actual `_docs/*.html` routes. This bounds coverage to the published sitemap/link frontier and the supplemental repository material listed below; it does not assert that undiscoverable pages cannot exist.

[requirements.json](requirements.json) records every indexed bullet claim, table feature row and prose/code-only source section with a stable ID, source/section/line, intended behavior, inspected legacy state/evidence, required v4 work, dependencies, proposed acceptance test, compatibility, limitations and verification state. Identical claim text in the same audit profile shares an ID and retains every source citation. Rows include workflow substeps and schema-example sections; their count is **not** a count of independently implemented capabilities. Detailed code arguments are additionally preserved in [legacy-tools.json](evidence/legacy-tools.json) and [MCP_TOOL_AUDIT.md](MCP_TOOL_AUDIT.md).

Profiles group related claims conservatively: Partial means some underlying storage/workflow exists, not that the specific named collector, detector or integration works. Read the profile's evidence and limitation together. Historical success reports, model definitions and sample JSON are claims to audit, never verification receipts. [LEGACY_IMPLEMENTATION_AUDIT.md](LEGACY_IMPLEMENTATION_AUDIT.md) contains the independent findings. [source-sections.json](source-sections.json) also records sections that contain only navigation or headings, so source coverage is inspectable. Unsupported code examples do not become executed capabilities.

The original request is retained in [SPECIFICATION.md](SPECIFICATION.md). Its constraints override legacy promises, particularly telemetry, automatic exploitation, invented intelligence, destructive summarization and authorization-by-prompt. PocketBase is only a historical migration input; HelixDB replaces it.

## Source coverage

| Source ID | Document | Revision | Sections | Claim occurrences | Kind |
|---|---|---|---:|---:|---|
'''
    for s in source_rows:
        intro += f"| {s['id']} | [{esc(s['path'])}]({s['url']}) | {s['revision'][:12]} | {s['sections']} | {s['claim_occurrences']} | {s['kind']} |\n"
    intro += '\n## Reproduction\n\nCapture the site with `python3 docs/v4/tools/capture_site.py --output /workspace/references/tinybrain-site`; copy its manifest to `docs/v4/evidence/site-manifest.json`. Check out the pinned documentation revision above, then run `python3 docs/v4/tools/build_inventory.py --docs-checkout /workspace/references/tinybrain-docs` and `python3 docs/v4/tools/validate_audit.py`. Capture is an explicitly invoked research operation; no audit utility is part of the product runtime. Review profile assignment when adding or changing a claim.\n'
    (OUT/'LEGACY_FEATURE_INVENTORY.md').write_text(intro)

    matrix = '''# Feature parity matrix

Phase-zero snapshot. Current implementation results are in [IMPLEMENTATION_LEDGER.md](IMPLEMENTATION_LEDGER.md). At the time of this snapshot no v4 capability had been verified. The complete per-claim record is [requirements.json](requirements.json); the inventory and source-sections index provide all source sections and exact line references. Each row below inherits the explicit implementation/dependency/compatibility/limitation/acceptance contract of its profile, reproduced first. Those are proposed tests, **not executed v4 tests**. Source inspection and the narrower v3 receipts cannot verify a Helix rewrite.

Allowed states: Uninvestigated; Missing; Partial; Implemented but unverified; Verified; Blocked; Deliberately superseded with documented rationale. A future Verified transition requires a passing real-target receipt and an exact requirement mapping. Release blockers are tracked separately from missing application functionality.

## Reviewed contracts by feature family
'''
    for key, p in PROFILES.items():
        matrix += f"\n### {key}: {p['title']}\n\n"
        for label, field in [('Legacy state','legacy_state'),('Evidence','legacy_evidence'),('Required v4 implementation','required_v4_implementation'),('Dependencies','dependencies'),('Acceptance','proposed_acceptance_tests'),('Compatibility','compatibility_implications'),('Known limitations','known_limitations'),('v4 state','v4_state'),('Verification','verification_status')]:
            value=p[field]
            if isinstance(value,list):value='; '.join(value)
            matrix += f"- **{label}:** {value}\n"
    matrix += '\n## Claim-to-contract matrix\n\n| Requirement | Intended behavior / source claim | Profile | Legacy state | v4 state | First source (all citations in JSON) |\n|---|---|---|---|---|---|\n'
    for r in rows:
        src=r['sources'][0]
        matrix += f"| {r['id']} | {esc(r['intended_user_visible_behavior'])} | {r['profile']} | {r['legacy_state']} | {r['v4_state']} | [{esc(src['repository_path'])}:{src['line']}]({src['source']}) |\n"
    (OUT/'FEATURE_PARITY_MATRIX.md').write_text(matrix)
    print(json.dumps(dict(sources=len(source_rows), published=len(published_urls),
                         sections=len(section_rows), claim_rows=len(rows), profiles=len(PROFILES),
                         legacy_states=dict(Counter(r['legacy_state'] for r in rows)))))


if __name__ == '__main__': main()
