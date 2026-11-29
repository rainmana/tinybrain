# Legacy feature inventory

Audit date: 2026-11-28 (America/Boise). This is a phase-zero record, not a v4 release claim.

The published site is the feature contract. All 35 sitemap pages were fetched successfully, including technical references and historical test reports. Following in-scope HTML links exhausted a 62-URL frontier: 35 successes and 27 HTTP failures. The failures and hashes are in [site-manifest.json](evidence/site-manifest.json). Broken pretty links were recovered through the sitemap's actual `_docs/*.html` routes. This bounds coverage to the published sitemap/link frontier and the supplemental repository material listed below; it does not assert that undiscoverable pages cannot exist.

[requirements.json](requirements.json) records every indexed bullet claim, table feature row and prose/code-only source section with a stable ID, source/section/line, intended behavior, inspected legacy state/evidence, required v4 work, dependencies, proposed acceptance test, compatibility, limitations and verification state. Identical claim text in the same audit profile shares an ID and retains every source citation. Rows include workflow substeps and schema-example sections; their count is **not** a count of independently implemented capabilities. Detailed code arguments are additionally preserved in [legacy-tools.json](evidence/legacy-tools.json) and [MCP_TOOL_AUDIT.md](MCP_TOOL_AUDIT.md).

Profiles group related claims conservatively: Partial means some underlying storage/workflow exists, not that the specific named collector, detector or integration works. Read the profile's evidence and limitation together. Historical success reports, model definitions and sample JSON are claims to audit, never verification receipts. [LEGACY_IMPLEMENTATION_AUDIT.md](LEGACY_IMPLEMENTATION_AUDIT.md) contains the independent findings. [source-sections.json](source-sections.json) also records sections that contain only navigation or headings, so source coverage is inspectable. Unsupported code examples do not become executed capabilities.

The original request is retained in [SPECIFICATION.md](SPECIFICATION.md). Its constraints override legacy promises, particularly telemetry, automatic exploitation, invented intelligence, destructive summarization and authorization-by-prompt. PocketBase is only a historical migration input; HelixDB replaces it.

## Source coverage

| Source ID | Document | Revision | Sections | Claim occurrences | Kind |
|---|---|---|---:|---:|---|
| SRC-0521EB0CA9 | [ENHANCED_MEMORY_CATEGORIES.md](https://rainmana.github.io/tinybrain/ENHANCED_MEMORY_CATEGORIES.html) | 3c697329479f | 49 | 211 | published |
| SRC-17D4484267 | [INSIGHT_MAPPING_FRAMEWORK.md](https://rainmana.github.io/tinybrain/INSIGHT_MAPPING_FRAMEWORK.html) | 3c697329479f | 51 | 187 | published |
| SRC-57AE6DF5B1 | [INTEGRATION_TEST_RESULTS.md](https://rainmana.github.io/tinybrain/INTEGRATION_TEST_RESULTS.html) | 3c697329479f | 30 | 110 | published |
| SRC-FEAC9353F9 | [INTELLIGENCE_RECON_FRAMEWORK.md](https://rainmana.github.io/tinybrain/INTELLIGENCE_RECON_FRAMEWORK.html) | 3c697329479f | 40 | 307 | published |
| SRC-613E125356 | [INTELLIGENCE_SECURITY_TEMPLATES.md](https://rainmana.github.io/tinybrain/INTELLIGENCE_SECURITY_TEMPLATES.html) | 3c697329479f | 29 | 33 | published |
| SRC-171A73BE8F | [MITRE_ATTACK_INTEGRATION.md](https://rainmana.github.io/tinybrain/MITRE_ATTACK_INTEGRATION.html) | 3c697329479f | 48 | 148 | published |
| SRC-1C3D614117 | [REVERSE_ENGINEERING_FRAMEWORK.md](https://rainmana.github.io/tinybrain/REVERSE_ENGINEERING_FRAMEWORK.html) | 3c697329479f | 42 | 131 | published |
| SRC-FCBD43411A | [TEST_RESULTS.md](https://rainmana.github.io/tinybrain/TEST_RESULTS.html) | 3c697329479f | 31 | 121 | published |
| SRC-6E9EF8543F | [TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.md](https://rainmana.github.io/tinybrain/TEST_RESULTS_INTELLIGENCE_ENHANCEMENTS.html) | 3c697329479f | 43 | 158 | published |
| SRC-E956D66C06 | [_docs/ADVANCED_FEATURES.md](https://rainmana.github.io/tinybrain/_docs/ADVANCED_FEATURES.html) | 3c697329479f | 24 | 74 | published |
| SRC-01602F6FCE | [_docs/ai-integration/AI_ASSISTANT_INTEGRATION.md](https://rainmana.github.io/tinybrain/_docs/ai-integration/AI_ASSISTANT_INTEGRATION.html) | 3c697329479f | 51 | 124 | published |
| SRC-9F891B5C03 | [_docs/ai-integration/CURSOR_SETUP.md](https://rainmana.github.io/tinybrain/_docs/ai-integration/CURSOR_SETUP.html) | 3c697329479f | 27 | 59 | published |
| SRC-8C33399752 | [_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.md](https://rainmana.github.io/tinybrain/_docs/authorization/ENHANCED_AUTHORIZATION_TEMPLATES.html) | 3c697329479f | 23 | 44 | published |
| SRC-7F3C4E3EBD | [_docs/security-patterns/CWE_SECURITY_PATTERNS.md](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_SECURITY_PATTERNS.html) | 3c697329479f | 40 | 34 | published |
| SRC-E71FBBC306 | [_docs/security-patterns/CWE_TINYBRAIN_INTEGRATION.md](https://rainmana.github.io/tinybrain/_docs/security-patterns/CWE_TINYBRAIN_INTEGRATION.html) | 3c697329479f | 27 | 26 | published |
| SRC-5EDEBB3090 | [_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.md](https://rainmana.github.io/tinybrain/_docs/security-patterns/ENHANCED_LANGUAGE_LIBRARY_PATTERNS.html) | 3c697329479f | 46 | 32 | published |
| SRC-8FE902248C | [_docs/security-patterns/MULTI_LANGUAGE_SECURITY_PATTERNS.md](https://rainmana.github.io/tinybrain/_docs/security-patterns/MULTI_LANGUAGE_SECURITY_PATTERNS.html) | 3c697329479f | 39 | 26 | published |
| SRC-6300CB0779 | [_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.md](https://rainmana.github.io/tinybrain/_docs/security-patterns/SECURITY_CODE_REVIEW_DATASET.html) | 3c697329479f | 62 | 85 | published |
| SRC-8478DF4E29 | [_docs/security-patterns/TINYBRAIN_SECURITY_TEMPLATES.md](https://rainmana.github.io/tinybrain/_docs/security-patterns/TINYBRAIN_SECURITY_TEMPLATES.html) | 3c697329479f | 29 | 20 | published |
| SRC-4DDB4D752D | [_pages/advanced-features.md](https://rainmana.github.io/tinybrain/advanced-features/) | 3c697329479f | 20 | 70 | published |
| SRC-98C849C8AA | [_pages/ai-integration.md](https://rainmana.github.io/tinybrain/ai-integration/) | 3c697329479f | 39 | 85 | published |
| SRC-3B182DF873 | [_pages/api-reference.md](https://rainmana.github.io/tinybrain/api-reference/) | 3c697329479f | 49 | 91 | published |
| SRC-512D66C321 | [_pages/authorization.md](https://rainmana.github.io/tinybrain/authorization/) | 3c697329479f | 33 | 109 | published |
| SRC-FA822EE376 | [_pages/claude-plugin.md](https://rainmana.github.io/tinybrain/claude-plugin/) | 3c697329479f | 5 | 9 | published |
| SRC-D526E42491 | [_pages/contributing.md](https://rainmana.github.io/tinybrain/contributing/) | 3c697329479f | 46 | 133 | published |
| SRC-0A53304B4C | [_pages/core-features.md](https://rainmana.github.io/tinybrain/core-features/) | 3c697329479f | 20 | 70 | published |
| SRC-DD35499330 | [_pages/documentation.md](https://rainmana.github.io/tinybrain/documentation/) | 3c697329479f | 20 | 18 | published |
| SRC-3AB853662D | [_pages/getting-started.md](https://rainmana.github.io/tinybrain/getting-started/) | 3c697329479f | 19 | 25 | published |
| SRC-DACAFDDFCE | [_pages/integration.md](https://rainmana.github.io/tinybrain/integration/) | 3c697329479f | 39 | 85 | published |
| SRC-800D72BB80 | [_pages/intelligence.md](https://rainmana.github.io/tinybrain/intelligence/) | 3c697329479f | 28 | 113 | published |
| SRC-19FF72AEC2 | [_pages/release-log.md](https://rainmana.github.io/tinybrain/_pages/release-log.html) | 3c697329479f | 38 | 142 | published |
| SRC-134B95FC84 | [_pages/reverse-engineering.md](https://rainmana.github.io/tinybrain/reverse-engineering/) | 3c697329479f | 34 | 125 | published |
| SRC-3B7E34222E | [_pages/security-patterns.md](https://rainmana.github.io/tinybrain/security-patterns/) | 3c697329479f | 36 | 136 | published |
| SRC-5718CAB6B9 | [index.md](https://rainmana.github.io/tinybrain/) | 3c697329479f | 20 | 44 | published |
| SRC-0E0E2F3E43 | [test-layout.md](https://rainmana.github.io/tinybrain/test-layout.html) | 3c697329479f | 3 | 9 | published |
| SRC-E4D946A330 | [OFFICIAL_DATA_SOURCES.md](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/OFFICIAL_DATA_SOURCES.md) | baf594fc245f | 23 | 68 | repository |
| SRC-61ACAD07FC | [README.md](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/README.md) | baf594fc245f | 74 | 212 | repository |
| SRC-3298944AE0 | [docs/IMPLEMENTATION_PARITY.md](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/docs/IMPLEMENTATION_PARITY.md) | baf594fc245f | 6 | 27 | repository |
| SRC-CD06D1B9F7 | [docs/TESTING.md](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/docs/TESTING.md) | baf594fc245f | 4 | 17 | repository |
| SRC-F058D816FB | [examples/basic_usage.md](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/examples/basic_usage.md) | baf594fc245f | 31 | 41 | repository |
| SRC-BB4CD582F9 | [skills/tinybrain-code-review/SKILL.md](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/tinybrain-code-review/SKILL.md) | baf594fc245f | 5 | 17 | repository |
| SRC-9CBC5F1EB3 | [skills/tinybrain-ctf/SKILL.md](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/tinybrain-ctf/SKILL.md) | baf594fc245f | 6 | 11 | repository |
| SRC-A534CC3969 | [skills/tinybrain-threat-intel/SKILL.md](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/tinybrain-threat-intel/SKILL.md) | baf594fc245f | 4 | 18 | repository |
| SRC-BAC401F2F7 | [skills/using-tinybrain/SKILL.md](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/SKILL.md) | baf594fc245f | 8 | 27 | repository |
| SRC-43276B9FE3 | [skills/using-tinybrain/references/memory-hygiene.md](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/memory-hygiene.md) | baf594fc245f | 7 | 42 | repository |
| SRC-CBF9FE3380 | [skills/using-tinybrain/references/tool-reference.md](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/skills/using-tinybrain/references/tool-reference.md) | baf594fc245f | 12 | 48 | repository |
| SRC-46B24F06B4 | [test_scenarios/code_review_test.md](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/code_review_test.md) | baf594fc245f | 18 | 31 | repository |
| SRC-D036308417 | [test_scenarios/prompt_templates.md](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/prompt_templates.md) | baf594fc245f | 19 | 19 | repository |
| SRC-D0F74A4401 | [test_scenarios/quick_test_guide.md](https://github.com/rainmana/tinybrain/blob/baf594fc245f28ed1890d4bc105adfef007d5965/test_scenarios/quick_test_guide.md) | baf594fc245f | 15 | 40 | repository |
| SRC-ACABE796F2 | [docs/v4/SPECIFICATION.md](SPECIFICATION.md) | user-supplie | 38 | 395 | specification |

## Reproduction

Capture the site with `python3 docs/v4/tools/capture_site.py --output /workspace/references/tinybrain-site`; copy its manifest to `docs/v4/evidence/site-manifest.json`. Check out the pinned documentation revision above, then run `python3 docs/v4/tools/build_inventory.py --docs-checkout /workspace/references/tinybrain-docs` and `python3 docs/v4/tools/validate_audit.py`. Capture is an explicitly invoked research operation; no audit utility is part of the product runtime. Review profile assignment when adding or changing a claim.
