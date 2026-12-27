#!/usr/bin/env python3
"""Check audit traceability and real diagnostic receipt consistency, offline."""
import argparse
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
STATES = {'Uninvestigated','Missing','Partial','Implemented but unverified',
          'Verified','Blocked','Deliberately superseded with documented rationale'}
PRIMARY = ['LEGACY_FEATURE_INVENTORY','FEATURE_PARITY_MATRIX','LEGACY_IMPLEMENTATION_AUDIT',
           'HELIX_CAPABILITY_VALIDATION','ARCHITECTURE','THREAT_MODEL',
           'ACCEPTANCE_TEST_PLAN','IMPLEMENTATION_PLAN','DECISIONS']

def read(name):return json.loads((ROOT/name).read_text())
def unique(rows,key='id'):
    values=[r[key] for r in rows]
    assert len(values)==len(set(values)), f'duplicate {key}'
    return set(values)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--product-status', action='store_true',
                        help='Print current acceptance links without updating the historical audit receipt.')
    args = parser.parse_args()
    if not __debug__:
        parser.error('run without Python optimization to enable validation')
    for name in PRIMARY:assert (ROOT/f'{name}.md').is_file(),name
    sources=read('source-index.json'); source_ids=unique(sources)
    reqs=read('requirements.json'); req_ids=unique(reqs)
    tests=read('test-contracts.json'); test_ids=unique(tests)
    mappings=read('requirements-to-tests.json')
    assert unique(mappings,'requirement_id')==req_ids
    profiles=read('profiles.json')
    live={p['url'] for p in read('evidence/site-manifest.json')['pages'] if p['status']==200}
    assert {s['url'] for s in sources if s['kind']=='published'}==live
    required_fields={'id','sources','intended_user_visible_behavior','legacy_state',
                     'legacy_evidence','required_v4_implementation','dependencies',
                     'proposed_acceptance_tests','compatibility_implications',
                     'known_limitations','v4_state','verification_status'}
    by_id={r['id']:r for r in reqs}
    for r in reqs:
        assert required_fields <= r.keys(),r['id']
        assert r['legacy_state'] in STATES and r['v4_state'] in STATES,r['id']
        assert r['profile'] in profiles and r['sources'],r['id']
        assert all(s['source_id'] in source_ids and s['line']>0 and s['section'] for s in r['sources'])
        assert all(t.split(':',1)[0] in test_ids for t in r['proposed_acceptance_tests']),r['id']
        if r['v4_state']=='Verified':
            assert r.get('real_target_receipts'),f"Verified without receipts: {r['id']}"
        if r['v4_state'].startswith('Deliberately superseded'):
            assert 'Specification' in r['compatibility_implications'] and r['verification_status']
    for m in mappings:
        assert m['state']==by_id[m['requirement_id']]['v4_state']
        assert set(m['test_ids'])<=test_ids and m['test_ids']
    # Current acceptance slices reference the immutable claim inventory.
    supplement = read('product-acceptance.json')
    assert supplement['format'] == 'tinybrain.product-acceptance.v1'
    assert supplement['historical_baseline'] == 'requirements.json'
    cases = supplement['cases']
    unique(cases, 'case')
    for case in cases:
        assert case['requirements'] and set(case['requirements']) <= req_ids
        assert case['contracts'] and set(case['contracts']) <= test_ids
        if case['implementation']:
            assert (ROOT.parent.parent / case['implementation']).is_file() and case['evidence']
        else:
            assert case['implementation'] is None and not case['evidence']
        for path in case['evidence']:
            assert (ROOT.parent.parent / path).is_file()
    sections=read('source-sections.json')
    assert {s['source_id'] for s in sections}==source_ids
    assert {r for s in sections for r in s['requirement_ids']}==req_ids
    for s in sources:
        actual=[sec for sec in sections if sec['source_id']==s['id']]
        assert len(actual)==s['sections'],s['id']
        assert sum(len(sec['requirement_ids']) for sec in actual)==s['claim_occurrences'],s['id']
    tool_audit=read('mcp-tool-audit.json')
    actual_tools=read('evidence/legacy-tools.json')
    assert unique(tool_audit['tools'],'name')==unique(actual_tools,'name')
    assert not tool_audit['unmatched_documented_candidates']
    original={t['name']:t['inputSchema'] for t in actual_tools}
    for t in tool_audit['tools']:
        assert t['input_schema']==original[t['name']],t['name']
        assert set(t['acceptance_tests'])<=test_ids

    helix=read('evidence/helix-probe-runs.json')
    assert hashlib.sha256((ROOT/'probes/helix_phase_zero.rs').read_bytes()).hexdigest()==helix['probe_sha256']
    assert {r['run'] for r in helix['runs']}=={'create','restart','crash','recovery','restore'}
    for r in helix['runs']:
        assert r['exit_code']==r['expected_exit']
        assert not r['internet_socket_or_connect_attempts']
        trace=(ROOT/f"evidence/helix-network-{r['run']}.trace").read_text()
        assert not re.search(r'AF_INET|AF_INET6|AF_PACKET|connect\(',trace),r['run']
        log=(ROOT/f"evidence/helix-{r['run']}.log").read_text()
        if r['run']=='crash':assert 'exiting 17' in log
        else:
            data=json.loads(log)
            assert all(data[k] is True for k in ('disk_graph','filter','text','vector','rollback','read_only'))
    assert read('evidence/helix-copy-hashes.json')
    for name,digest in read('evidence/environment.json')['artifact_hashes'].items():
        assert hashlib.sha256((ROOT/'evidence'/name).read_bytes()).hexdigest()==digest,name
    legacy_test_events=[json.loads(line) for line in (ROOT/'evidence/legacy-tests.jsonl').read_text().splitlines() if line.startswith('{')]
    assert not any(e.get('Action')=='fail' for e in legacy_test_events)
    assert len([e for e in legacy_test_events if e.get('Action')=='pass' and not e.get('Test')])==6

    # Local audit links must resolve; remote sources are pinned/captured separately.
    broken=[]
    for p in ROOT.glob('*.md'):
        if p.name=='SPECIFICATION.md':continue
        for target in re.findall(r'\[[^\]]*\]\(([^)\s]+)\)',p.read_text()):
            if re.match(r'^[a-zA-Z][a-zA-Z0-9+.-]*:',target) or target.startswith('#'):continue
            local=target.split('#',1)[0]
            if not (p.parent/local).exists():broken.append((p.name,target))
    assert not broken,broken
    if args.product_status:
        # A case may exercise only part of a contract. Do not promote the
        # historical claim states or infer a completion rate from these links.
        linked = [case for case in cases if case['implementation']]
        print(json.dumps({
            'scope': 'Acceptance links checked. Tests were not rerun.',
            'cases': len(cases),
            'cases_with_scripts_and_evidence': len(linked),
            'cases_without_evidence': [case['case'] for case in cases if not case['evidence']],
            'contracts_referenced_by_linked_cases': sorted({key for case in linked for key in case['contracts']}),
            'historical_contracts': len(tests),
            'feature_profiles': len(profiles),
        }, indent=2))
        return
    report=dict(status='passed',scope='Audit consistency and retained receipts, not v4 acceptance',
        published_sources=len(live),total_sources=len(sources),sections=len(sections),
        claim_rows=len(reqs),profiles=len(profiles),proposed_test_contracts=len(tests),
        discovered_mcp_names=len(actual_tools),v4_verified=sum(r['v4_state']=='Verified' for r in reqs),
        superseded_claims=sum(r['v4_state'].startswith('Deliberately superseded') for r in reqs),
        helix_diagnostic_runs=len(helix['runs']),broken_local_links=0)
    (ROOT/'evidence/audit-validation.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report))

if __name__=='__main__':main()
