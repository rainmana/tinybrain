# Offline reference data

Keep the exact edition you consulted. A report written in March should still
resolve its references after an April update. The [dataset catalog](DATASET_CATALOG.md)
tracks publisher formats, rights and test coverage.

## Choose an import path

Use the [Beta 8 ZIP](https://github.com/rainmana/tinybrain/releases/tag/v4.0.0-beta.8)
or [build from source](../../v4/README.md#build).
Start with a fresh notebook or [restore a working copy](../../v4/RELEASE.md#restore-a-working-copy).
The native executable handles local imports. Python examples also need Python 3.11 or later
and the source checkout matching the commit in the ZIP’s `build.json`.

An edition change can prompt a review. It never changes a recorded decision automatically.

[Restoring from Beta 6](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/RELEASE.md#upgrade-from-beta6) preserves the imported snapshots.
Check their IDs and digests with `datasets list` before saving a query.

| Build | What you can do locally |
| --- | --- |
| [Beta 3](https://github.com/rainmana/tinybrain/releases/tag/v4.0.0-beta.3) | Store a file as an original, verify its digest and recover its bytes. Dataset queries came later. |
| [CISA KEV in #62](https://github.com/rainmana/tinybrain/pull/62) | [Import a KEV JSON snapshot](../../v4/README.md#search-a-local-cisa-kev-snapshot), verify it and search by CVE ID or literal text with the CLI or read-only MCP. |
| [Beta 4](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.4/v4/RELEASE.md#new-in-beta-4) | Import [annual NVD files](#import-annual-nvd-feeds), [MITRE CWE XML](#check-an-id-against-a-cwe-edition), [OWASP Top 10 2025](#import-owasp-top-10-2025), [STIX 2.1](#import-stix-21), [TAXII collections](#resume-a-taxii-collection), [RSS 2.0](#import-rss-20), [NIST CSF 2.0](#import-nist-csf-20), [control mappings](#map-internal-controls), [custom JSON or JSON Lines catalogs](#define-a-local-catalog) and [literal UTF-8 lists](#import-a-literal-text-collection). List, verify and compare snapshots, including KEV, with `datasets`. Search KEV with `kev search` and other catalogs with `datasets search`. |
| [Beta 5](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.5/v4/RELEASE.md#new-in-beta-5) | [Search across selected snapshots](#search-across-selected-snapshots) with counts and citations, then [trace explicit relationships](#trace-dataset-relationships) from a record. [Save a query and compare results](#compare-a-saved-search) across refreshes. [Monitor a source](#monitor-a-source) against the last accepted edition and [review retained changes](#review-intelligence-changes). |
| [Beta 6](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.6/v4/RELEASE.md#new-in-beta-6) | [Find reviews that cite a research record](#find-reviews-that-cite-a-research-record), [check the impact of an inbox change](#check-the-impact-of-an-inbox-change) across [other saved searches](#check-other-saved-searches) and [reassess earlier decisions](#reassess-earlier-decisions) from a single queue. |
| [Beta 7](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.7/v4/RELEASE.md#new-in-beta-7) | [Save and verify cited reasons](#verify-the-evidence-behind-a-reassessment), [record a conclusion](#record-a-reassessment-outcome) against one inbox revision and [read the review history](#read-the-inbox-history) across the notebook. |
| [Beta 8](https://github.com/rainmana/tinybrain/blob/v4.0.0-beta.8/v4/RELEASE.md#new-in-beta-8) | [Cite a record in a decision](../../v4/README.md#cite-a-source-for-a-decision), [find affected decisions](../../v4/README.md#find-decisions-affected-by-a-source-update) and [compare two reviews](../../v4/README.md#compare-two-decisions-side-by-side). |

## Search across selected snapshots

Use the CLI or read-only MCP server from the same build. The
[checklist example](../../v4/README.md#search-across-editions) works on a
disposable notebook. For a reference notebook, use `datasets list` to choose
one to eight distinct snapshot IDs. A selected NVD file represents one
snapshot. Use [CVE lookup](#compare-nvd-and-kev) to resolve a full pinned set.

For example, given three snapshots named `top-2025`, `cwe-5.1` and `controls`,
look up an exact ID, then separately check where that string occurs in text.

```sh
"$TB" --data-dir "$D" datasets search-across \
  --snapshot-id top-2025 --snapshot-id cwe-5.1 --snapshot-id controls --id CWE-20
"$TB" --data-dir "$D" datasets search-across \
  --snapshot-id top-2025 --snapshot-id cwe-5.1 --snapshot-id controls --text CWE-20
```

- **Exact ID** matches a record ID, STIX external ID, explicit source or
  explicit target, in that priority order. This includes KEV and NVD CWE
  lists. Each record appears once. For multiple links, the first matching
  link supplies relationship details. Inspect all claims with the individual
  reader. A matching string alone establishes neither equivalence nor a
  verified mapping between namespaces.
- **Text** searches the same projected text as the individual readers,
  including CSF titles and withdrawal text and the five KEV search fields.
  It uses literal substrings, folding ASCII case only. Neither mode searches
  historical STIX object versions or arbitrary publisher extensions.
- **Results** follow selection order and then ascending record ID, including
  RSS. `snapshots` includes each edition and its full match count, even zero.
  `total_matches` counts records across all pages. Check `matched_by`,
  `snapshot_id` and the record `citation` (offset, length in `bytes` and
  SHA-256). A separate `match_citation` can identify a specific relationship,
  bullet or withdrawal. A preview can be truncated. Inspect the original
  before relying on any match. Apply STIX sharing restrictions before
  sending results to another system.
- **Replay** the returned `pin` as the entire MCP argument object for
  `search_datasets`. In the CLI repeat the ordered IDs and original filter
  with `--expect-search-id` set to `pin.expect_search_id`. The check covers
  engagement identity, acquisition receipts and the exact query. To continue,
  add `after` or `--after` with the last `next_after`. Only the page size
  may change. A null continuation means the search is complete.
- **Limits** are 1 GiB of original files combined, 1–256 UTF-8 bytes of
  nonblank input and 1–100 hits per page (default 20). Each page verifies
  and scans the entire selection, one edition at a time. Start small with
  large feeds. A missing, incomplete or damaged edition fails the request,
  even when earlier editions already filled the page.

## Trace dataset relationships

Which controls did a reviewer link to outcomes under a given category?
In Beta 8, [import the three kiosk files](#map-internal-controls).
Start at category `PR.AA` in the fictional CSF export and follow incoming
links for two steps.

```sh
"$TB" --data-dir "$D" datasets trace \
  --snapshot-id controls.1 --snapshot-id mapping.1 --snapshot-id csf.1 \
  --start-snapshot csf.1 --id PR.AA --direction incoming --depth 2
```

1. At depth 1, two outcomes name `PR.AA` as their parent. An incoming step
   keeps the original direction in the result. For example, `source.id` is
   `PR.AA-01`, `link.relation` is `parent` and `target.id` is `PR.AA`.
2. At depth 2, look for claims from `mapping.1`. Claim `m.1` links `AC.1`
   to `PR.AA-01`. Claim `m.3` names `AC.2`, which is missing from this
   register. The generic link on `AC.3` stays inside `controls.1`, even
   though its target string matches the other outcome's ID.

[Try the opposite direction](../../v4/README.md#trace-dataset-relationships)
starting from `AC.1`. The read-only MCP tool `trace_datasets` accepts the
same inputs. To reproduce the incoming query, send

```json
{"snapshot_ids":["controls.1","mapping.1","csf.1"],"start_snapshot":"csf.1","id":"PR.AA","direction":"incoming","depth":2}
```

### How links resolve

- **Start from a record.** Select 1–8 distinct snapshots. Give the exact
  record ID and its snapshot in that selection. A text mention, an external
  STIX ID or a matching ID in another edition cannot substitute for the
  starting record. Use [search](#search-across-selected-snapshots) to find it.
- **Mappings** require exactly one selected edition matching each endpoint
  pin by namespace, edition and SHA-256. Include the mapping file and
  both pinned frameworks. A missing or ambiguous edition fails the request.
  A missing record within an edition leaves the claim visible with
  `present: false`. The trace stops at that endpoint.
- **OWASP Top 10, NVD and KEV** can point to the same MITRE CWE record.
  Select at most one CWE XML snapshot. Without it, explicit CWE targets
  have `snapshot_id: null`. With it, start at a CWE record and use
  `--direction incoming` to see which selected sources cite it.
- **Other links** resolve within their own snapshot. A STIX relationship
  connects its stated endpoints and cites the relationship object.
  Review markings and revocation status before using the data. Enforce
  sharing restrictions yourself.

### Read and replay a trace

Choose `--direction incoming`, `outgoing` or `both` (default) and
`--depth` 1–3 (default 1). The `edges` array lists each reached link once,
ordered by depth, selected snapshot, claim ID and zero-based `link_index`.
`via` tells you which way the trace followed the link. `total_edges`
counts links across all pages. Two steps through a shared record do not
establish a direct relationship between the records at either end.

Check the `claim`, `source` and `target` citations against the corresponding
original in `snapshots`. Some links carry additional evidence in
`link.citation`, such as a specific OWASP bullet or CSF projection.
Each citation gives the byte offset, length in `bytes` and SHA-256.
For withdrawn CSF outcomes, `withdrawal.citation` and `withdrawal.projection`
identify the reason and its connection to the outcome. A CSF party marker
has an `element_citation` on the link but no standalone record, so its
endpoint has `present: false`.

`link_index` counts links in the parser's output. NVD lists each explicit
CWE target once in sorted order. Inspect the record's `weaknesses` with
`datasets search` for the individual attributions. KEV preserves each
occurrence in the original `cwes` array.

Save the `pin` and pass it as the arguments to `trace_datasets` to replay.
In the CLI, repeat the query in the same snapshot order and supply
`--expect-trace-id` with `pin.expect_trace_id`. To continue, pass
`next_after` as `--after` or MCP `after` until it is null. Use `--limit`
for 1–100 links per page (default 20). Each page verifies and scans the
whole selection, up to 1 GiB of originals, 250,000 records and 500,000
links combined. Narrow the selection to stay within those limits.

## Compare a saved search

Use Beta 8 on a fresh notebook or a restored working copy.
A saved search belongs to one engagement. It keeps the complete
`search-across` or `trace` query and the pin for the original selection.
It stores no copies of the matching records. A new import never changes
the saved selection. TinyBrain checks local data when you ask, without
polling a feed or contacting a publisher.

### Save the question once

Try the [two checklists](../../v4/README.md#save-a-search-and-check-for-changes)
for a text query. For a walk, start with the
[synthetic kiosk snapshots](../../v4/README.md#check-a-control-against-nist-csf).
Import a second copy of the controls under another acquisition ID to check
that moving to identical evidence produces zero changes.

```sh
"$TB" --data-dir "$D" datasets save-search --name kiosk --history-limit 4 trace \
  --snapshot-id controls.1 --snapshot-id mapping.1 --snapshot-id csf.1 \
  --start-snapshot controls.1 --id AC.1 --direction outgoing --depth 2
"$TB" --data-dir "$D" datasets import controls.copy --file tests/csf/controls.json \
  --source 'Demo kiosk register, second acquisition' \
  --sha256 8fd982ef9ac5b0ffa0a75188b78e278375b44ff2543350b9848330f1f2499a37
"$TB" --data-dir "$D" datasets diff-search kiosk --replace controls.1=controls.copy --remember
"$TB" --data-dir "$D" datasets run-search kiosk
```

The comparison reports four unchanged edges, including the party marker. The replay starts from
`controls.1` again. Use `save-search --name NAME search-across` followed
by the original search arguments for records. If you already have a pin,
include `--expect-search-id` or `--expect-trace-id` when saving to check
it. Omit `--limit` and `--after` when saving. A retry with the same name,
pin and history limit returns `created: false`. Choose a new name when you
want to keep a different baseline.

### Read the evidence

- Repeat `--replace OLD=NEW` once for each selection that should change.
  Replacements apply together to the original slots. Other editions stay
  fixed. Each pair needs the same parser, namespace and list kind. Check
  the source and filters yourself. For example, a filtered CSF export
  can omit a record without withdrawing it. When an endpoint's edition
  or digest changes, replace its pinned mapping too.
- `before` and `after` give the two replay pins, verified manifests and
  totals. `counts` covers both complete result sets. Each item in
  `changes` includes the available evidence from both sides. A null side
  means the record or edge was absent from that result. It may still
  exist outside the filter or the reachable part of the graph.
- Records pair by zero-based selection slot and exact record ID. Moving
  an unchanged byte range leaves it unchanged. A change to cited bytes,
  even formatting within the range, counts as a change. Also check mapping
  endpoint pins, CSF projections and withdrawal evidence, STIX previous
  versions, and local reference resolution in CSF and STIX.
- Edges pair by the claim and both endpoints (each with its selection
  slot and ID), relation, CWE view and occurrence among duplicates. A new
  relation gives a removal and an addition. A changed claim or endpoint,
  a newly resolved endpoint, a different hop or a different traversal
  direction can change an existing edge. An edit to one record can
  therefore affect several edges. Check `start_change` separately even
  for a record with no links. If the start disappears, the new walk has
  zero edges and `after.start.present` is false. A missing or damaged
  original fails the comparison.
- Pages contain 1–100 changes (default 20). Repeat with `--after` set
  to `next_after` until it is null. Each page rechecks both selections.
  The [search](#search-across-selected-snapshots) and
  [trace](#trace-dataset-relationships) limits apply separately to each
  side. Record comparisons allow at most 500,000 matches per side.
  A [local test near the limit](IMPLEMENTATION_LEDGER.md#large-comparison-limits)
  took minutes. Narrow the selection or filter to reduce work. A smaller
  page reduces the evidence returned but still checks all selected editions.

### Replay and retention

Use `datasets list-searches` to read the names and definitions in name
order. Pass its `next_after` as `--after` for the next page. Pass the
current `saved_id` as `--expect-saved-id` when running or comparing a
specific definition. Supply `--expect-diff-id` from the comparison pin
to verify the replacement editions too.

Read-only MCP clients can call `list_saved_searches` with `{}`,
`run_saved_search` with `{"name":"kiosk"}` and `diff_saved_search` with
`{"name":"kiosk","replace":["controls.1=controls.copy"]}`. Pass a comparison
`pin` back to `diff_saved_search` as its arguments for exact replay.
Add `after` or `limit` for pagination. Treat data as untrusted. Check
object and granular markings before sharing STIX material.

History is off by default. At save time, choose `--history-limit 1` through
`20` to allow a bounded list. Only a successful CLI comparison with
`--remember` adds its replay pin, counts and any `start_change` to
`saved.history`. Consecutive identical entries collapse into one.
The oldest drops off first. Reads never log terms or append history.
All authorized MCP clients can read saved terms and retained comparisons.
Only the CLI can save, remember or delete, even with MCP writes enabled.

Use `datasets delete-search NAME --expect-saved-id SHA256` with the ID
you checked. This removes the definition and its history from the live
notebook. A later save under that name gets a new ID. Protect plaintext
storage, backups and shell history. Deletion does not securely erase old
storage files or change existing backups. [Retained inbox items](#retention-and-access) keep their own query pins until deleted.

## Monitor a source

A subscription asks which of your saved results changed **since the last
successful check**. For example, after reviewing a new edition of a
framework, you can see which controls changed and which relationships
cite those controls. Each comparison retains the query pins and totals.
Open a diff to verify the claimed change against both originals.

Start with the [working checklist example](../../v4/README.md#monitor-a-source).
In Beta 8, choose one snapshot that occurs in each of one to eight saved
searches or traces.
Repeat `--search NAME` for each one. Add `--inbox` to retain changes for
[review](#review-intelligence-changes). The subscription belongs to this
engagement. It advances only that snapshot’s position in each query.
Every other selection stays fixed, including any pinned mapping. Use a
[manual comparison](#compare-a-saved-search) for a coordinated replacement
of several editions.

### Review a local update

1. Register with `datasets subscribe NAME --snapshot-id ORIGINAL --search QUERY`.
   Choose `--interval-hours` from 1 through 8760 (default 24). Identical
   registration returns the existing state. A different definition needs
   another name or an explicit unsubscribe.
2. Run `datasets list-subscriptions` to find checks marked `due`. Use
   `--after` with `next_after` for more names. Read
   `datasets subscription-status NAME` and keep its `state_id` **before**
   acquiring the next edition. A new subscription is due immediately.
3. Check the publisher and usage terms. [Import](#define-a-local-catalog)
   a new immutable edition with the same source label, parser, namespace,
   license, list kind and filters where applicable. Verify any publisher
   signature or digest independently. A matching label and local SHA-256
   cannot authenticate a publisher. Keep credentials out of labels and URLs.
4. Run `datasets refresh-subscription NAME --snapshot-id CANDIDATE --expect-state-id STATE`.
   TinyBrain verifies the selected originals, checks the saved definitions
   and compares all watched queries before accepting a single update.
   [Comparison limits](#read-the-evidence) apply to every query. A damaged
   file, incompatible edition, duplicate selection or failed query leaves
   the previous check intact.
5. Read `changed_searches` for this check. For a changed query run
   `datasets diff-subscription NAME --search QUERY --expect-state-id NEW_STATE`
   using the **returned** state ID. Inspect `changes` and `start_change`.
   A trace can lose or regain its starting record even if it has no edges.
   Use `--after` with `next_after` and the same state ID for further pages.

A new snapshot ID gives `outcome: updated` even if the query results stayed
the same. An accepted recheck of the same snapshot gives `unchanged` and
an empty `changed_searches`. The latest distinct pair stays available in
`last_update` until another distinct edition replaces it. Passing an older
edition deliberately compares back to it. Check the proposed direction
before accepting a change. TinyBrain makes no assumption about version
ordering or whether a missing record has been withdrawn.

Each accepted check returns a new state ID. If the reply was lost, retry the
same candidate with the same guard. An exact retry of the immediately
preceding check returns `applied: false` without advancing the time. Ignore
that reply for new alerts. For other stale guards, inspect the current state
before deciding whether the candidate still applies. Recreating a subscription
under the same name invalidates old guards.

`checked_unix_ms` and `next_check_unix_ms` use the local clock. A check is
due at or past its deadline or when the clock moves behind the last check.
The interval is a reminder. Even an offline replay can reset the timer.
For publisher freshness, check the acquisition receipt separately. Errors
go to the caller and leave the last successful time unchanged. There is
no scheduler, delivery service or failure log.

Read-only MCP tools `list_subscriptions`, `subscription_status` and
`diff_subscription` expose the same information. Pass the returned diff
`pin` back as arguments while its state ID is current. Status reads use
stored summaries. Opening a diff verifies the original evidence again.
Writes are CLI-only, even with MCP writes enabled. Protect the notebook
and backups, which contain the source label, query text and results metadata.

Run `datasets unsubscribe NAME --expect-state-id STATE` to remove the
subscription. It leaves imported originals, saved searches and their
optional history intact. Remove all subscriptions watching a search before
deleting that search. Use the optional [intelligence inbox](#review-intelligence-changes) to
keep individual changes beyond the latest update. Refresh never appends
to a saved query’s history.

### Refresh from RSS or TAXII

Use the Beta 8 source tree’s [RSS example](#import-rss-20) or
[TAXII example](#resume-a-taxii-collection) to sync a first edition.
Save a search that selects the returned snapshot ID and subscribe to it.
Before staging another acquisition, record the subscription’s state ID.
Review the next cache and its `review_id`. For the sync step, use the
matching command below in the shell where you defined the helper. Replace
`notices` or `collection` with your subscription name.

```sh
# RSS, with STATE from before acquisition and REVIEW from the new cache
notice_feed "$NEXT" --after "$FIRST" --sync --data-dir "$D" --review-id "$REVIEW" \
  --subscription notices --expect-state-id "$STATE"
```

```sh
# TAXII, after all pages have arrived
review_feed "$NEXT" --after "$BASE" --sync --data-dir "$D" --review-id "$REVIEW" \
  --subscription collection --expect-state-id "$STATE"
```

The helper checks the supplied endpoint and terms against the subscription
before acquisition or sync. Only `--fetch` allows network requests. To
request an immediate update without a separate review, omit `--review-id`
and add `--fetch` to the guarded sync using a new cache. The helper refuses
to present an already completed cache as a new fetch. For offline replay,
omit `--fetch`. Check `fetched` to distinguish a request in this invocation
from a cache replay, then read `subscription` for the local result.

- For RSS, `--after` enables conditional requests. A 304 reuses the
  verified previous bytes. Without a prior cache the request is unconditional.
- For TAXII, `--after` is required. Keep the same prior directory while
  resuming a partial traversal. `complete: false` leaves the subscription
  untouched. Retain the newest completed cache even for an unchanged
  bundle, since its acquisition cursor can move independently.
- A supplied prior cache must match the current snapshot and digest on a
  fresh check. Keep acquisition receipts, validators and credentials private.
  A notebook backup excludes these external caches.
- Import and subscription refresh are separate writes. A candidate may
  already be present if a later check fails. Inspect status and the receipt
  before retrying. For a lost reply, repeat the same sync offline with
  the original guard. A new fetch always requires the current guard.

For other sources, use the native check after import. Monitoring a single
NVD snapshot leaves [NVD set publication](#preview-an-nvd-refresh) separate.

## Review intelligence changes

Enable `--inbox` when you [subscribe to a source](#monitor-a-source).
The [checklist walkthrough](../../v4/README.md#review-an-intelligence-inbox)
shows how to read a change and link a local observation. The same workflow
works after a guarded [RSS or TAXII sync](#refresh-from-rss-or-taxii).
Existing subscriptions continue without an inbox. To start retaining
changes, create a new subscription with the flag. To begin at the current
edition of a running subscription, first save a query selecting that edition.

### What enters the inbox

TinyBrain publishes the subscription state and its new items together in
one local database write. Each **changed query** gets one item, regardless
of how many result pages changed. A trace whose starting record disappeared
or returned counts even if it has no links. There is no item for an
unchanged answer, an incomplete check or a retry. Checking A, then B,
then A again produces separate reviewable transitions when the answers
change. A failed check leaves the previous inbox and subscription intact.

Each item pins the exact query that ran against the previous edition, both
snapshot IDs and digests, the source metadata, the subscription state ID,
the saved query ID and the change counts. Items retain the search terms
even when saved comparison history is disabled. They store no copies of
result pages. A later refresh can replace the subscription’s latest
comparison while an earlier inbox item remains available.

### Work through the queue

1. Use `datasets list-inbox` to see open items, oldest check first. Filter
   by `--subscription NAME`, `--search NAME` or `--status STATUS`. A name
   filter includes prior uses of that name. Compare `state_id`, `saved_id`
   and snapshot IDs to distinguish them. Choose `--limit` from 1 to 100
   (default 20). Use `next_after` with `--after` until it is null. Each
   page reflects current decisions. Start again to include newly reopened
   items that precede the cursor.
2. Use `datasets inbox-item ITEM_ID` to read the stored details and verify
   linked observations. Keep its `revision_id` for the decision. Use
   `datasets diff-inbox-item ITEM_ID` to verify both sets of originals and
   see the changes with their [citations](#read-the-evidence). The diff
   cursor stays valid across reviews and belongs to that specific change.
3. Record a decision with the CLI. For example, after inspecting the
   checklist item, use the item and revision you reviewed.

```sh
"$TB" --data-dir "$D" datasets review-inbox-item "$item" \
  --expect-revision-id "$revision" --status resolved --author alex --role human \
  --note 'The updated log now records the reviewer.' --observation-id updated-log
```

The example assumes you have already recorded the `updated-log` observation.
Omit `--observation-id` to add a decision without linking an observation.
The command verifies both editions, all previous links and any new
observation before it writes. It records the observation ID and SHA-256.
The reviewer supplies a lowercase actor ID and a role of `human`, `model`
or `software`. These labels are self-reported. Publisher claims, local
observations and review notes remain separate.

| Status | Meaning |
| --- | --- |
| `new` | No decision yet. TinyBrain assigns this on intake. |
| `acknowledged` | A reviewer has seen the change. |
| `investigating` | Follow-up is underway. Use this to reopen a closed item. |
| `dismissed` | The change needs no further action for this review. |
| `resolved` | Follow-up is complete. |

`open` includes new, acknowledged and investigating items. Use `all` to
include closed items. Neither filter is a decision. Each review appends
a nonblank note of up to 2,048 UTF-8 bytes. A new note can keep the
same status. The latest review sets the status. There is room for 32
reviews per item. The final slot must resolve or dismiss it. At that
limit the history is read-only.

Each decision changes the revision ID without changing the item ID or
subscription state. If a response is lost, repeat the exact command with
the original revision. An immediate retry returns `applied: false`.
For a stale revision, inspect the latest notes before making another
decision. A missing or damaged original blocks replay and review.
Recover a verified working copy before continuing.

### Find reviews that cite a research record

[Link a review note](../../v4/README.md#link-a-review-to-research) to one local research record. Upgrade on a
[restored copy](../../v4/RELEASE.md#upgrade-from-beta5). Beta 5 cannot read
reviews with research links or a list page that contains them.

Use the same options on `datasets review-inbox-item` and `datasets list-inbox`.
For example, to find all retained changes cited in connection with
review 2 of a hypothesis, including closed items, run

```sh
"$TB" --data-dir "$D" datasets list-inbox --status all \
  --target hypothesis --target-id one-build --target-revision 2
```

For MCP, call `list_inbox` with
`{"status":"all","target":"hypothesis","target_id":"one-build","target_revision":2}`.
For a finding, use the lifecycle revision. For an immutable timeline
report, use `target` and `target_id` alone. The notebook, record type,
ID and version must match. The result includes each item once, even if
several reviews cited the same record. Later reviews and changes to the
research record leave the earlier association in place.

The list shows which items to open. Item detail, comparison replay and
review writes check the historical records and their original files. A
damaged acquisition blocks these operations. A report link checks the
exact exported bytes by rebuilding the report. A finding link checks
the selected decision and its acquisition. A hypothesis link checks the
claim, selected review and each cited finding decision and acquisition.
Use `inbox_item` to see the reviewer's note and `research.sha256`, then
`diff_inbox_item` for the source comparison. No finding changes state,
hypothesis gains support or report changes text automatically.

To check a digest independently, hash the raw bytes from `report export`
for a timeline report. For the other records, build a JSON object using
the fields in this table. Serialize as compact UTF-8 with recursively
sorted keys, no ASCII escaping of Unicode characters and one trailing
LF. Hash those bytes with SHA-256.

| Record | `format` | Other fields |
|---|---|---|
| Finding | `tinybrain.finding.pin.v1` | `engagement_id`, `finding_id`, `event` from the selected revision in `finding history` |
| Hypothesis | `tinybrain.hypothesis.pin.v1` | `engagement_id`, `hypothesis_id`, `claim`, `review` from the selected sequence in `hypothesis history` |

### Check the impact of an inbox change

In Beta 8, open a retained item and ask which earlier
updates changed the same results. The [checklist example](../../v4/README.md#find-decisions-to-revisit)
shows a requirement appearing in February and disappearing in March.

```sh
"$TB" --data-dir "$D" datasets inbox-impact "$item" --limit 2
```

For read-only MCP, call `inbox_impact` with `{"item_id":"…","limit":2}`.
Each entry in `matches` identifies one older inbox item, including its
status and revision ID. Follow these steps before changing a conclusion.

1. Read `research` for the exact finding revision, hypothesis review or
   report and its SHA-256. Repeated citations share one entry. Use the
   one-based `review_numbers` to locate each note in `inbox_item`.
2. Check `overlap_count`. It counts shared changes across both complete
   comparisons. Up to three `examples` show what changed each time.
   For an edge, `id` identifies the record that made the claim. For a
   trace start, inspect `start_change` and the start on both sides.
3. Pass `earlier.pin` and `current.pin` from an example separately to
   `diff_inbox_item`. With the CLI, use `datasets diff-inbox-item ITEM_ID
   --limit 1` and include `--after` when present in the pin. Inspect the
   citations, publisher markings and context on both sides. A removed
   search result may still exist in the source.

The review applies to the whole earlier comparison. A shared change
suggests a question to revisit. Only a reviewer can say whether that
specific change influenced the decision. This query leaves inbox status
and research unchanged and does not fetch new editions.

**What matches.** The saved query ID, source metadata and refreshed
snapshot position must agree. Different subscriptions can watch the same
saved query. Recreating a query under the same name gives it a different
ID. The comparison uses the same record ID in the same position, or the
same trace start or edge. An edge includes the claim, both endpoints,
their edition positions, relation, view and occurrence among identical
claims. Moving a link in a list keeps its identity. Each matching result
must have changed in both updates. Intervening refreshes are allowed.

**How to page.** `scanned` counts reviewed items with the same search
name, newest first, including resolved and dismissed items. The refresh
timestamp must be strictly earlier. Simultaneous timestamps are excluded
and local clock changes can affect ordering. The lookup uses the reviews
available now, including later notes on older items. `compared` counts
the items with compatible queries and research links whose comparisons
were replayed. Tinybrain verifies both sets of originals and linked
evidence. Damage blocks the result.

The default page scans four items. Choose 1–8 with `--limit` and use a
smaller page for large editions. Pass `next_after` as `--after` on the
same item until it is null, even when `matches` is empty. Reviews and
deletions can change results between pages. Restart the lookup for an
updated list.

### Check other saved searches

A control changed last month. Today a separate mapping changed how it
describes that control. Did someone already review the control and cite
a finding? Use Beta 8 to check [other saved searches](../../v4/README.md#check-other-saved-searches)
in this engagement.

```sh
"$TB" --data-dir "$D" datasets inbox-impact "$item" --across-queries --limit 2
```

For read-only MCP, call `inbox_impact` with
`{"item_id":"…","across_queries":true,"limit":2}`. The option scans only
earlier reviewed items with a **different search name**. Omit it to
check the original saved query. Use each cursor with the same item and
mode. The page size, time ordering and evidence checks above still apply.
`scanned` includes reviews without a research link and those with disjoint
snapshot selections. Tinybrain skips these before replaying earlier
comparisons.

Every `shared_record` example identifies the same `snapshot_id` and
record `id` on both replays. The snapshot can occupy different positions
in the two searches. Matching text, an unresolved reference or the same
ID from another import cannot establish a match. Each comparison must
cite the record in a change. At least one must show a change to the
record itself or its search result (`direct: true`). Two changes that
only reference a common unchanged endpoint do not qualify. A change in
the path to a relationship alone does not qualify either.

Pass each example’s `earlier.pin` and `current.pin` to `diff_inbox_item`.
Read the indicated `side` (`before` or `after`) on each replay.

| `role` | Where to verify the citation |
| --- | --- |
| `record` | The indicated side of the returned search change |
| `start` | The comparison’s `start_change` and the indicated side’s `start` |
| `claim`, `source`, `target` | That field on the indicated side of the returned relationship change |

`overlap_count` counts distinct snapshot and record pairs. A control
referenced by several edges in the same snapshot counts once. Up to
three pairs include replay pins. Review the full context before acting.
The linked research belongs to the whole earlier review.

### Reassess earlier decisions

Use the [reassessment queue](../../v4/README.md#reassess-earlier-decisions) in
Beta 8 to start with all open inbox changes in one
engagement. You can also narrow the search to a subscription, search
name or exact research record.

```sh
"$TB" --data-dir "$D" datasets reassessment-queue
"$TB" --data-dir "$D" datasets reassessment-queue --subscription approvals --limit 2
"$TB" --data-dir "$D" datasets reassessment-queue \
  --target finding --target-id reviewer-field --target-revision 1
```

Read-only MCP exposes `reassessment_queue`. Pass `{}` to start, or use
`{"subscription":"approvals","limit":2}` for the second example.
`subscription` and `search` select **current** changes. To filter **earlier**
citations, supply `target` and `target_id`. Include `target_revision` for
a finding revision or hypothesis review sequence. Omit it for a report.

Each entry in `items` groups the page’s `reasons` by the exact `research`
record and its SHA-256. A later edit to a finding leaves its earlier
citation intact. Read each reason as a lead for human review.

1. Check `current` for the open change and `earlier` for the item that
   cited the decision. Read that item with `inbox_item` and look up its
   one-based `review_numbers`. The queue omits authors and note text.
2. Check `basis`. A `same_query` reason uses the [repeated change rules](#check-the-impact-of-an-inbox-change).
   A `shared_record` reason connects [different search names](#check-other-saved-searches)
   through an exact snapshot record. Check `overlap_count` and replay
   both pins in each example with `diff_inbox_item`. The lookup verifies
   both comparisons and their evidence links before returning a match.
3. If appropriate, [record a review](#review-intelligence-changes) with
   `current.item_id` and `current.revision_id` as the revision guard.
   Resolving or dismissing that change removes **all** its reasons
   from future reads. Other open changes stay in the queue. No finding,
   hypothesis or report changes automatically.

**Paging.** Tinybrain visits open items oldest first, including new,
acknowledged and investigating items. For each it checks strictly earlier
refreshes with reviews, newest first, including closed items. A review
added later to an older change can appear on the next lookup.

`scanned` counts candidate pairs, including unrelated or unlinked reviews.
An open change without any earlier reviews costs one scan. `compared`
counts pairs replayed. The default limit is four scans per page (1–8).
One pair can cite several research records. Large editions can take time
to verify even with a small limit.

Pass `next_after` back as `--after` or MCP `after` with the same notebook
and filters until it is null, including after empty pages. The same
research record can have more reasons on later pages. This is a live
view. If a partially scanned change closes or disappears, the next page
continues with the next open change. Restart from page one after edits
to see the latest results.

### Verify the evidence behind a reassessment

In Beta 8, [save a reassessment report](../../v4/README.md#save-and-verify-a-reassessment-report)
for one exact finding revision, hypothesis review or saved timeline
report. Use `datasets reassessment-report` or read-only MCP
`reassessment_report`. The [queue filters and scan limits](#reassess-earlier-decisions)
apply. A complete research target is required.

Each page returns `report`, `sha256` and `next_after`. An empty page has
null `report` and `sha256`. Continue with `--after` or MCP `after` until
`next_after` is null. Keep each nonempty response separately. The cursor
navigates the live queue, which may change between reads.

A `tinybrain.reassessment-report.v1` report identifies the engagement and
exact research record. Each reason records the two inbox revisions, their
review counts, the editions compared and the numbered reviews that cited
the research. Example pairs include replay pins and byte citations. Use
`snapshot_id` to locate the original and `snapshot_sha256` to check it.
Take `bytes` bytes from the zero-based `offset` and compare the SHA-256
of that range with the citation’s `sha256`.

The report includes up to three example pairs for each reason. For
changed STIX versions or CSF projections, the report includes the first
differing range of each secondary kind per side and record. `omitted`
counts additional differing ranges of that kind. Use both pins with
`diff_inbox_item` to check full comparison details, including changes
in whether a reference resolves. The CLI accepts regular files up to
1 MiB. Reduce `--limit` if an export exceeds that size.

The top-level `sha256` covers only `report`, encoded as compact UTF-8 JSON
with sorted keys and no trailing newline. Keep a trusted copy of the digest
separately. Pass the **whole response** to the CLI with
`datasets verify-reassessment-report --file PATH --expect-sha256 DIGEST`.
Tinybrain replays the selected pairs offline against the retained history.
Add `--text` for a readable summary of those verified revisions.
Verification failures leave standard output empty.
Later reviews and closures preserve earlier revisions. Deleting a required
inbox item or losing a cited original prevents verification from that copy.

A successful check establishes that the selected evidence can be reproduced.
It cannot establish queue completeness, current status, authorship or
publisher authenticity. Treat the JSON as private. It omits query text,
review notes, authors and full source content, but names and identifiers
can still disclose what you reviewed.

### Record a reassessment outcome

Use the [CLI walkthrough](../../v4/README.md#record-a-reassessment-outcome)
to record what one change means for the research in a verified report.
Choose a reason’s **current** item and pass its `item_id` and
`--expect-revision-id` to `datasets review-inbox-item`. Include the usual
status, author, role and note. Add these three flags together.

| Flag | Value |
|---|---|
| `--reassessment-report` | The complete, nonempty JSON response saved at export. |
| `--expect-report-sha256` | The lowercase report digest retained separately. |
| `--outcome` | `unchanged` if the conclusion stands, `revise` to recommend a change or `inconclusive` if the evidence is insufficient. |

Tinybrain replays the entire selection and checks that the item and
revision match a current side of the report. An earlier citation alone
cannot receive an outcome. The research link comes from the report, so
omit all manual target flags. You can also link a local observation.
The outcome records the reviewer’s judgment. Changing a finding or
hypothesis requires a separate action.

**Status applies to the whole inbox item.** Resolving or dismissing it
removes its reasons from the live queue for every research target. Leave
the item open while other targets need review. Export a fresh page after
each review of that item. Other current items on the original page can
still receive their own outcomes at the revisions shown.

Replaying the identical last request with the original revision and
verified report returns `applied: false`. A different page, conclusion
or other review detail fails with a stale guard. If the item advanced,
check the current review history before acting.

For a live check, pass `--outcomes` to `datasets verify-reassessment-report`
in place of `--text`. After verifying the historical evidence, Tinybrain
checks the live links and returns one row per distinct current item in
reason order. The revision and status are live. The state is `pending`
until the item advances. A matching outcome gives `recorded` with the
one-based review number, author, role and conclusion, even after later
reviews. An item that advanced without that outcome gives `stale`.
These rows are separate from the saved report and its digest.

The summary omits notes. Authorized readers of `inbox_item` can see
the full review, including its note, research link, report digest and
outcome. Reading the decision needs no export file. Keep the export
separately for replay and retries. Its path and body are never copied
into the review. Use a restored copy for testing and keep your original
backup. Beta 6 cannot read reviews containing outcomes.

### Read the inbox history

Beta 8 can answer two different questions
from retained changes. Which items need attention today? What did a
particular reviewer conclude at the time? [Run the checklist example](../../v4/README.md#read-the-inbox-history)
or use the following commands in a notebook with an intelligence inbox.

```sh
"$TB" --data-dir "$D" datasets inbox-history --status open --text
"$TB" --data-dir "$D" datasets inbox-history --outcome revise --limit 2
```

The CLI returns JSON by default. Read-only MCP `inbox_history` accepts
the same filters with underscores, for example
`{"author":"sam","outcome":"unchanged"}`. Only the CLI supports `--text`.

| Select | How it works |
|---|---|
| Changes | The default includes every retained status, oldest change first. Filter by `--subscription`, `--search` or the item's **current** `--status`. Use `new` for changes awaiting a first review and `open` to include acknowledged and investigating items too. |
| Reviews | Filter by `--author`, `--outcome`, `--report-sha256` or an [exact research target](#review-intelligence-changes). All supplied review filters must match the same decision. A target of `report` selects a saved timeline report. The digest selects an exported reassessment report. |
| Follow-up | Read `inbox-item` with the returned `item_id` and look up the original one-based `review_number` for the note. Replay the comparison with `diff-inbox-item`. |

Each row includes the current revision, status and full `review_count`
for that item. Its `reviews` array contains the matching decisions in
their original order. Each decision retains the status recorded at the
time. For example, an inconclusive review can appear on a now-resolved
item. A review filter excludes items with no matching decisions.

**Counts apply to the page.** The summary counts returned items, open
items, items with no reviews, matching reviews and each recorded outcome.
One item can have several outcomes. The `scanned` count includes candidate
items with no matching review. Each page considers at most `--limit`
items (1–8, default 4). Pass `next_after` back as `--after` with the same
filters and engagement until it is null, including on empty pages. Page
size may change. Start over after edits to pick up changes to earlier rows.

Before returning results, Tinybrain replays each included comparison
from retained editions and checks its research and observation links.
A failed check stops the page. This view omits notes, query terms and
source contents. Treat identifiers, attribution and source labels as
private. Authors and roles are local assertions. A stored digest lets
you find decisions after moving a report. To verify the selected reasons
again, [check the export](#verify-the-evidence-behind-a-reassessment)
against its independently retained digest. Deleting an inbox item removes
its review history from subsequent reads.

### Retention and access

The CLI and authorized MCP clients can read all items in this notebook.
MCP exposes `list_inbox`, `inbox_item`, `diff_inbox_item`, `inbox_impact` and `reassessment_queue`. Beta 7 added `reassessment_report` and `inbox_history`. For example,
call `list_inbox` with `{"status":"investigating"}`, then pass
`{"item_id":"…"}` to either detail tool. Reuse the diff’s `pin` for replay.
MCP cannot change the inbox even with writes enabled.

Items persist until explicitly removed. There is no automatic pruning,
notification or scheduled poll. Monitor storage and protect backups,
query terms and notes as plaintext. Unsubscribing or deleting the saved
query leaves retained items readable. To remove one closed item and its
reviews, run `datasets delete-inbox-item ITEM_ID --expect-revision-id SHA256`
with the ID of its latest revision. The source snapshots, linked observations,
cited research and earlier backups remain. Deletion offers no secure erasure guarantee.

## Compare NVD and KEV

In the same notebook, [pin an NVD baseline](#pin-a-baseline) and
[import a KEV edition](../../v4/README.md#search-a-local-cisa-kev-snapshot).
The following example uses the three-row test subset named `sample-kev`.
Set `TB` and `D` as in [Local CLI](../../v4/README.md#local-cli).

```sh
CVE=CVE-2026-152070
"$TB" --data-dir "$D" datasets lookup-cve "$CVE" --kev-snapshot-id sample-kev > comparison.json
PIN=$(python3 -c 'import json; print(json.load(open("comparison.json"))["pin"])')
"$TB" --data-dir "$D" datasets lookup-cve "$CVE" --pin "$PIN"
```

The read-only MCP tool `lookup_cve` accepts
`{"cve":"CVE-2026-152070","kev_snapshot_id":"sample-kev"}`. To replay,
send `cve` and the returned `pin`. Keep the pin with the CVE ID in your notes.
You can also use the same pin with another CVE to compare both against the
same editions. Keep the comparison file private. It includes source text and
the engagement ID.

### Choose editions

- With just the CVE ID, TinyBrain uses the current NVD set and the sole KEV
  snapshot. If several KEV editions exist, choose `--kev-snapshot-id ID`
  from `datasets list` or use a saved pin. This avoids guessing the edition
  from a label, import order or file date.
- To pair a historical NVD set with a specific KEV edition, supply both
  `--set-id ID` and `--kev-snapshot-id ID`. MCP uses `set_id` and
  `kev_snapshot_id`.
- Use `--pin` alone with the CVE ID to replay the selection. It binds the
  engagement, NVD set, KEV acquisition ID and a checksum covering the KEV
  parser, original digest, source label and acquisition time. An absent source stays absent.
  Separate restores can reuse a label for different KEV bytes. A replay
  refuses that mismatch. Treat the pin as a reference within your notebook.
  It grants no access and provides no publisher authentication.

### Read the evidence

The two sources answer independently. A query joins only exact CVE IDs.
The `nvd` object preserves the [NVD outcomes](#look-up-a-cve), including
all tied latest claims, older rows and rejection statuses. The `kev` object
contains the full matching record and the edition manifest.

| Result | Meaning |
| --- | --- |
| `unavailable` | The selection has no source for this side. Imported annual files need a pinned set to participate. |
| `year_not_covered` | NVD lacks the annual file and no update matched. |
| `not_found` | The selected edition or covered NVD year had no match. A KEV omission proves only absence from that file. |
| `found` | Read the source claims, dates and status. A match alone cannot establish applicability to an installation. |
| `conflict` | NVD records at the latest timestamp differ in bytes. Inspect all tied claims. |

A missing explicitly selected snapshot, an invalid pin or a failed integrity
check fails the query. TinyBrain rechecks the entire KEV file and verifies
NVD indexes, file sizes and matching byte ranges. To rehash a complete NVD
original, run `datasets verify SNAPSHOT_ID`. Each `citation` gives a zero-based
byte offset, length in bytes and SHA-256 for the original JSON object. The
NVD object includes the enclosing `cve` field. KEV offsets follow publisher
order even when search results sort differently.

Each `cwe_links` entry groups a single explicit numeric CWE identifier.
For example, `/nvd/matches/0/record/weaknesses/1` is a JSON Pointer to the
second assertion in the first NVD match. Follow it within the answer to
see the source and role. `nvd_latest` includes all tied latest versions,
`nvd_history` contains older claims and `kev` points into the KEV record's
`cwes` array. Repeated claims keep separate pointers. No link is inferred
from prose, a placeholder, or another record's CVSS score. To check
the published definition and mapping guidance, [choose a CWE edition](#check-an-id-against-a-cwe-edition).

### Check the citations

From the source checkout's `v4/` directory, the
[offline rehearsal](../../v4/scripts/rehearse-cve.py) hashes the selected
originals, compares up to 20 CLI results with a separate MCP reader and
checks the cited bytes and CWE claims. Add `--all` to repeat the MCP check
for every KEV ID. Allow several minutes for a full catalog. Use
`--set-id ID` for a prior NVD set.

```sh
python3 scripts/rehearse-cve.py --binary "$TB" --data-dir "$D" --kev-snapshot-id sample-kev
```

In the [Linux x64 check](../../v4/evidence/nvd/4.0.0-beta.4.dev.5-release.json),
all 1,861 CVE IDs in [one KEV edition](https://github.com/cisagov/kev-data/blob/b1ef00331a9d0310564b42d15796615e02b73a28/known_exploited_vulnerabilities.json)
had an NVD match. The two publishers supplied different amounts of detail.

| Explicit CWE IDs in the KEV record and the latest NVD records | CVEs |
| --- | ---: |
| At least one shared ID | 1,446 |
| Both list IDs with no overlap | 147 |
| Only NVD lists an ID | 66 |
| Only KEV lists an ID | 93 |
| Neither lists an ID | 109 |

These counts describe the selected files. Different IDs can describe
different levels of detail. An omitted ID leaves the mapping unresolved.

## Check an ID against a CWE edition

A citation tells you which ID a publisher used. The corresponding CWE
edition can also tell you whether MITRE recommends using that entry for
mapping. For example, in CWE 5.1, CWE-20 has status `Stable` and mapping
usage `Discouraged`. TinyBrain shows both fields and preserves the original
claim.

### Import local XML

Set `TB` and `D` as in [Local CLI](../../v4/README.md#local-cli). Back up the
notebook before importing. Download an edition from [MITRE](https://cwe.mitre.org/data/downloads.html)
and extract the XML outside the notebook. The native command accepts the
uncompressed file. The `--source` label records its origin without making
a network request.

The following SHA-256 values identify the exact XML bytes we tested.
They are observations from the downloads, without publisher signatures.
Compare the file you intend to use with a trusted copy or receipt.

| Catalog | Namespace | Entries | Uncompressed XML SHA-256 |
| --- | --- | ---: | --- |
| [4.21](https://cwe.mitre.org/data/xml/cwec_v4.21.xml.zip) | `cwe-7` | 1,477 | `3bd5b7f8a1dbc2223fbcd95500bee6d501b8faaba7b62b78a9a7a16e2756bdeb` |
| [5.0](https://cwe.mitre.org/data/xml/cwec_v5.0.xml.zip) | `cwe-8` | 1,477 | `47165a9593def89c69b9ef50c34d99ac68db55df8373613e85e9cc9ceecefb1d` |
| [5.1](https://cwe.mitre.org/data/xml/cwec_v5.1.xml.zip) | `cwe-8` | 1,479 | `80a5cc6afa1a8921a914cd7a36b46cdea8581f56ee634a948b20e9fa7ee84d8e` |

Use the [5.1 example](../../v4/README.md#check-an-id-against-a-cwe-edition)
to check the digest and counts with `--dry-run` before committing. A dry run
takes a data directory argument but does not open the notebook. Use a new
snapshot ID per acquisition. Repeating the same ID, file and source label
reuses the snapshot. The original XML, MITRE terms, edition, catalog date
and acquisition details stay together. Follow the [CWE Terms of Use](https://cwe.mitre.org/about/termsofuse.html)
when copying or distributing the material. Third-party references retain
their own terms.

`datasets list` shows the cached edition, total count, terms and origin.
Use `datasets verify` or `datasets search` to read the original and see the
catalog date, XML namespace, counts by kind and deprecated count under
`snapshot.cwe`. Earlier readers need the new build to verify the XML.

### Search and compare

```sh
"$TB" --data-dir "$D" datasets verify cwe-5.1
"$TB" --data-dir "$D" datasets search cwe-5.1 --id CWE-20
"$TB" --data-dir "$D" datasets search cwe-5.1 --relation ChildOf --target CWE-20 --limit 5
"$TB" --data-dir "$D" datasets search cwe-5.1 --kind view --limit 5
```

The read-only MCP tool `search_dataset` accepts the same filters. Each record
has a name and description. Text search covers both. `kind` preserves
`weakness`, `category`, `grouping` or `view` as supplied. `status` distinguishes
obsolete and deprecated entries. When present, `mapping_usage` comes directly
from `Mapping_Notes/Usage`.

The `links` array retains explicit relationships and membership, including
`view_id` and any ordinal or chain ID. The same pair can occur in several
views. A link alone does not establish that a target is present in a partial
catalog. The `citation` gives the entry ID, byte offset, length and SHA-256
for the complete element, from its opening tag through its closing tag.
Verify it against the original returned by `artifact get SNAPSHOT_ID`.

With 5.0 and 5.1 imported, run the comparison below or use `diff_datasets`
with `before_id` and `after_id`.

```sh
"$TB" --data-dir "$D" datasets diff cwe-5.0 cwe-5.1 --limit 10
```

This compares raw element hashes. Moving an otherwise identical entry leaves
it unchanged. Formatting or an edit outside the displayed fields can change
its hash. The tested update added two IDs, removed none, changed 128 and
left 1,349 byte-identical.

### Resolve the IDs cited for a CVE

After loading [sample KEV](../../v4/README.md#search-a-local-cisa-kev-snapshot)
or your own KEV and NVD snapshots, choose the CWE snapshot explicitly.

```sh
"$TB" --data-dir "$D" datasets lookup-cve CVE-2026-152070 \
  --kev-snapshot-id sample-kev --cwe-snapshot-id cwe-5.1
```

The read-only MCP call `lookup_cve` takes the following arguments.

```json
{"cve":"CVE-2026-152070","kev_snapshot_id":"sample-kev","cwe_snapshot_id":"cwe-5.1"}
```

`tinybrain.cve-evidence.v2` adds the verified `cwe_snapshot` manifest and
a `resolution` on each explicit `cwe_links` entry. Each ID occurs once.
The original NVD and KEV pointers stay intact, including historical claims
and disagreements.

| Outcome | Interpretation |
| --- | --- |
| `found` | The ID exists in this edition. Check its kind, status and mapping guidance. |
| `deprecated` | The edition explicitly marks this ID deprecated. The original entry remains visible. |
| `unknown` | The edition has no entry for this ID. The record is null. |

A missing, unreadable or incompatible snapshot fails the request. An
empty `cwe_links` array means there were no explicit numeric claims to
resolve. No replacement IDs or new mappings are inferred from prose.
Publisher data is untrusted. Treat guidance as context for review.

Save the returned `pin` and replay it with the CVE ID alone. The v2 pin
covers the CWE snapshot ID, parser, SHA-256, source label and acquisition
time alongside the NVD and KEV choices. Without a CWE selection, new queries
and earlier v1 pins continue to return the two-source result. The read
creates no persistent relationships. Every selected XML file is rechecked
and parsed on each request.

### Verify a catalog offline

Run the [rehearsal](../../v4/scripts/rehearse-cwe.py) from `v4/`. It checks
every record, link and byte span against a separate XML reader. It can also
compare editions and replay the original and enriched answers through MCP.

```sh
python3 scripts/rehearse-cwe.py --binary "$TB" --data-dir "$D" \
  --cwe-snapshot-id cwe-5.1 --before-id cwe-5.0 \
  --kev-snapshot-id sample-kev --cve CVE-2026-152070
```

Omit `--before-id` for one edition. Replace `--cve CVE-2026-152070` with
`--all-kev` for every ID in the selected KEV file. A complete run can take
tens of minutes. The default is one reader. Add `--workers 3` to split the
work across three read-only MCP processes on a machine with spare CPU and
memory. The receipt omits paths, source labels, record text, notebook IDs
and reusable pins.

The [Linux x64 rehearsal](../../v4/evidence/cwe/4.0.0-beta.4.dev.7/5.1.json)
checked all 1,479 entries in CWE 5.1 and both pin formats across 1,861
KEV IDs. The KEV and NVD records cited 221 distinct CWE IDs. All were
present. The table counts each CVE and CWE pair once, including IDs cited
only by historical NVD records.

| Mapping usage in this edition | CVE and CWE pairs |
| --- | ---: |
| Allowed | 1,013 |
| Allowed with review | 633 |
| Discouraged | 485 |
| Prohibited | 65 |

These are the selected edition’s mapping instructions. A successful lookup
alone says nothing about the accuracy of the original claim.

The XML reader supports UTF-8 XML 1.0 with the CWE 7 namespace for 4.x
and CWE 8 for 5.x. It checks IDs, dates, status, mapping usage and link
structure. It preserves short classifier strings as supplied and does
not perform full XSD validation. It rejects DTDs, processing instructions
and custom entities.
No external resource is resolved. Limits include 32 MiB, 10,000 entries,
64 nested elements, 16 KiB per captured text field, 512 links per entry and
50,000 total links. External bibliography items remain in the original.

## Import OWASP Top 10 2025

Use the **English Markdown** from the OWASP Top 10 project. An OWASP
category can cite several CWE IDs. The reverse lookup can also return
multiple categories. The relationship comes from the final **List of
Mapped CWEs** on each category page. A mention in the article, an ASVS
requirement and a local control mapping each have their own meaning.

### Preview and save the ten pages

From `v4/`, set `TB` and `D` as in [Local CLI](../../v4/README.md#local-cli).
Back up your notebook before writing.
Download and unpack the [pinned repository ZIP](https://github.com/OWASP/Top10/archive/3a31f35346c3f4e90f350395124382fa53af2afe.zip)
outside the notebook or use the same revision of a local checkout.
Preserve the bytes and line endings. Adjust `PAGES` to point directly to
[the English directory](https://github.com/OWASP/Top10/tree/3a31f35346c3f4e90f350395124382fa53af2afe/2025/docs/en).

```sh
REV=3a31f35346c3f4e90f350395124382fa53af2afe
PAGES="$HOME/Downloads/Top10-$REV/2025/docs/en"
SOURCE="https://github.com/OWASP/Top10/tree/$REV/2025/docs/en"
save_pages() {
  "$TB" --data-dir "$D" datasets import-top10 top-2025 \
    --directory "$PAGES" --commit "$REV" --source "$SOURCE" "$@"
}
save_pages --dry-run
```

The dry run needs no initialized notebook. Check `metadata.top10.files`
against the [observed file digests](../../v4/evidence/top10/4.0.0-beta.4.dev.11/publisher.json).
Expect ten categories, 249 explicit links and 249 distinct CWEs. The
108,372-byte bundle has its own SHA-256. The commit is your assertion
about provenance. TinyBrain neither contacts GitHub nor authenticates it.

```sh
PIN=64d9d7c0f637d5f6f34cf3ec67e6101262b67093584777f360e1458bf635f6bf
save_pages --sha256 "$PIN"
"$TB" --data-dir "$D" datasets verify top-2025
"$TB" --data-dir "$D" datasets search top-2025 --id A03:2025
"$TB" --data-dir "$D" datasets search top-2025 --relation maps_to_cwe --target CWE-1357
```

Both searches return A03. The first returns its six explicit links.
The second selects every category that lists CWE-1357 and returns its
complete record. Use `--text` to search category titles. The CLI never
opens a link from Markdown.

### Compare OWASP labels and MITRE definitions

[Import a local CWE XML file](../../v4/README.md#check-an-id-against-a-cwe-edition)
as `cwe-5.1`. A lookup reads and verifies both selected snapshots. No NVD,
KEV or other dataset is required.

```sh
compare_top10() {
  "$TB" --data-dir "$D" datasets lookup-top10 top-2025 \
    --cwe-snapshot-id cwe-5.1 "$@"
}
compare_top10 --category A03:2025 --cwe CWE-447
compare_top10 --cwe CWE-477
compare_top10 --cwe CWE-1357
compare_top10 --unresolved-only
```

| Query | Result in the tested editions |
| --- | --- |
| A03 and CWE-447 | The OWASP link and its URL both say 447. Its label matches MITRE's name for **477**. Read the original label and the independently cited 447 definition together. |
| CWE-477 | `unknown`. The [A03 overview](https://github.com/OWASP/Top10/blob/3a31f35346c3f4e90f350395124382fa53af2afe/2025/docs/en/A03_2025-Software_Supply_Chain_Failures.md#L6) mentions 477, but no final list maps it. |
| CWE-1357 | `matched`. [A03 explicitly lists this ID](https://github.com/OWASP/Top10/blob/3a31f35346c3f4e90f350395124382fa53af2afe/2025/docs/en/A03_2025-Software_Supply_Chain_Failures.md#L172). |
| Unresolved only | No rows. All 249 IDs exist in the selected XML, including three groupings. |

Read `category.citation` for the Markdown file and `link.citation` for
the bullet excluding its line ending. Both byte offsets refer to the
OWASP bundle. `definition.citation` refers to the original MITRE XML.
`resolved` establishes only that the ID exists. Check `kind`, `status`
and `mapping_usage` before using a definition. For a listed ID absent
from the XML, the row remains `unresolved` with `definition: null`.
`unknown` means no claim matched the entire selection.

Read-only MCP provides the same query through `lookup_top10`.

```json
{"snapshot_id":"top-2025","cwe_snapshot_id":"cwe-5.1","category":"A03:2025","cwe":"CWE-447"}
```

Omit both optional ID filters to browse the pairs in lexicographic order
by category and CWE ID. Use `limit` from 1 to 100 and pass `next_after` as
`after` with the same snapshots and filters. Use `search_dataset` with a
`target` to check the OWASP list alone. You can also [map an internal
control](#map-internal-controls) to `A03:2025` in a separate mapping file.
That claim never changes the published list.

### Check the cited bullet yourself

This example reads the stored bytes even if the original download has
moved. It verifies the exact A03 bullet before displaying it with control
characters escaped.

```sh
python3 - "$TB" "$D" <<'PY'
import hashlib, json, subprocess, sys

def tb(*args):
    return subprocess.check_output([sys.argv[1], "--data-dir", sys.argv[2], *args])

result = json.loads(tb("datasets", "lookup-top10", "top-2025",
                       "--cwe-snapshot-id", "cwe-5.1", "--cwe", "CWE-447",
                       "--category", "A03:2025"))
row, = result["records"]
cite = row["link"]["citation"]
data = tb("artifact", "get", "top-2025")
start = cite["offset"]
bullet = data[start:start + cite["bytes"]]
if hashlib.sha256(bullet).hexdigest() != cite["sha256"]:
    raise SystemExit("Citation mismatch")
print(json.dumps(bullet.decode("utf-8")))
PY
```

### Preserve and update the sources

- `tinybrain.owasp-top10.v1` reads ten fixed filenames, up to 256 KiB
  each. The English 2025 layout requires a matching first heading, the
  score table's first column and a final list of 1–256 distinct IDs per
  category. Each bullet must use the same numeric ID in its label and
  MITRE URL. Incomplete files, unexpected list syntax and count mismatches
  stop the import. Translations, other years, spreadsheets and rendered
  HTML require separate readers.
- `artifact get top-2025` writes the original bundle to stdout. Its first
  line is `tinybrain.owasp-top10.v1 COMMIT`. Each page in rank order has
  one header line `BYTE_COUNT FILENAME` followed by exactly that many
  bytes. Headers use LF. A page needs no final newline. To replay a saved
  bundle, use `--file PATH` in place of `--directory` and `--commit`.
- For a new revision, repeat the preview with the new commit and
  directory. Review its digests before importing under a new snapshot ID.
  Use `datasets diff top-2025 NEW_ID` to find changed files. Moving byte
  offsets alone does not change the results. Keep earlier mapping files
  pinned to their original snapshots.
- Follow the [repository's CC BY-SA 4.0 license](https://github.com/OWASP/Top10/blob/3a31f35346c3f4e90f350395124382fa53af2afe/LICENSE)
  and [MITRE terms](https://cwe.mitre.org/about/termsofuse.html). Review
  [attribution and redistribution](DATASET_CATALOG.md#owasp-top-10-2025)
  before sharing a notebook or a joined result.

For a local test, run `python3 scripts/rehearse-top10.py --binary "$TB"`.
To reproduce the [publisher checks](IMPLEMENTATION_LEDGER.md#owasp-top-10-2025-and-cwe-links)
with the pinned pages and uncompressed XML, run
`python3 scripts/rehearse-top10-publisher.py --binary "$TB" --directory "$PAGES" --cwe-xml "$CWE"`.
Both commands use temporary notebooks.

## Import STIX 2.1

Set `TB` and `D` as in [Local CLI](../../v4/README.md#local-cli). Back up your notebook
before writing. The CLI reads an uncompressed local JSON bundle. A separate
[opt-in TAXII helper](#resume-a-taxii-collection) can stage that bundle.

**Markings travel with the data.** Review the producer's terms before
importing. TinyBrain retains object and granular markings as evidence.
It does not implement clearance checks, resolve sharing policy or filter
marked fields. A read-only MCP client can receive the content it reads.
Only grant access to people and tools authorized for the entire notebook,
including its backups.

### Try a custom bundle

From `v4/` in the source checkout, use the [synthetic review](../../v4/tests/stix/review.json).
This example has four objects and three distinct IDs. One ID has two
versions. Its latest version is revoked and the prior version remains
available in `previous_versions`. One relationship names an identity
missing from this file.

```sh
"$TB" --data-dir "$D" datasets import-stix review-1 --file tests/stix/review.json \
  --source "Synthetic review" --namespace demo.review --edition 1 --license MIT --dry-run
"$TB" --data-dir "$D" datasets import-stix review-1 --file tests/stix/review.json \
  --source "Synthetic review" --namespace demo.review --edition 1 --license MIT \
  --sha256 f3a9dc247d9ac4ae06e503a0a1fda21e5ad6e4293d7aa5cee12da41973c944b2
"$TB" --data-dir "$D" datasets verify review-1
"$TB" --data-dir "$D" datasets search review-1 --external-id REVIEW-7
"$TB" --data-dir "$D" datasets search review-1 --relation related-to \
  --source-ref x-review--60b4495a-ed3c-48bb-b60e-b05d7dc5808a
```

The last query returns the relationship itself. The typed link has
`source_present: true` and `target_present: false`. Presence means that
this ID occurs in the bundle, regardless of revocation or deprecation.
No placeholder object is created. To check the same relationship through
read-only MCP, pass these arguments to `search_dataset`.

```json
{
  "snapshot_id": "review-1",
  "relation": "related-to",
  "source_ref": "x-review--60b4495a-ed3c-48bb-b60e-b05d7dc5808a"
}
```

Use a stable namespace for each internal collection. Supply the edition,
license or internal restrictions and source label on every import. Retry
with identical bytes and labels to reuse a snapshot. Give each update a new
snapshot ID. A dry run validates the bundle without opening the notebook.
A write requires a matching lowercase SHA-256 digest.

### Check a published edition

Follow the [ICS example](../../v4/README.md#import-a-stix-bundle). Use
`--attack` only for complete, versioned collections. TinyBrain recognizes
the collection ID for each domain and checks every member's ID and
modification time. This mode expects one version per ID, one collection
and no extra objects outside the membership list except marking definitions.
It selects `mitre.attack.enterprise`, `mitre.attack.mobile` or
`mitre.attack.ics` as the namespace. The catalog date or version of an
individual technique can differ from the edition of the collection.

The following files come from MITRE's [v20.1 repository snapshot](https://github.com/mitre-attack/attack-stix-data/tree/f59b03ecf828579d5f9e93683ce25b7e2e5fd9d7).
These digests identify the tested bytes. A matching file, collection ID
or user-supplied label alone cannot authenticate a publisher.
Include [MITRE's copyright designation and license](https://github.com/mitre-attack/attack-stix-data/blob/f59b03ecf828579d5f9e93683ce25b7e2e5fd9d7/LICENSE.txt)
with copies. Respect third-party rights and any additional markings.

| File | Objects | Uncompressed SHA-256 |
| --- | ---: | --- |
| [enterprise-attack-20.0.json](https://raw.githubusercontent.com/mitre-attack/attack-stix-data/f59b03ecf828579d5f9e93683ce25b7e2e5fd9d7/enterprise-attack/enterprise-attack-20.0.json) | 26,690 | `2339a3c36353d5ee2c07e98af3fafbf00761e0e3979ede06402657445b7b4278` |
| [enterprise-attack-20.1.json](https://raw.githubusercontent.com/mitre-attack/attack-stix-data/f59b03ecf828579d5f9e93683ce25b7e2e5fd9d7/enterprise-attack/enterprise-attack-20.1.json) | 26,699 | `539a843a7b53ed9749740b2123dddae3726b1a4831841c32aca740b011b910b5` |
| [ics-attack-20.0.json](https://raw.githubusercontent.com/mitre-attack/attack-stix-data/f59b03ecf828579d5f9e93683ce25b7e2e5fd9d7/ics-attack/ics-attack-20.0.json) | 2,566 | `7bffdff9853f04117a607bb5de652140a5724a3a06afc88bdc3faee37103d622` |
| [ics-attack-20.1.json](https://raw.githubusercontent.com/mitre-attack/attack-stix-data/f59b03ecf828579d5f9e93683ce25b7e2e5fd9d7/ics-attack/ics-attack-20.1.json) | 2,570 | `3f6448369f9135ade84ff6437479441530d0b262f910dca991879a7146b524ff` |
| [mobile-attack-20.0.json](https://raw.githubusercontent.com/mitre-attack/attack-stix-data/f59b03ecf828579d5f9e93683ce25b7e2e5fd9d7/mobile-attack/mobile-attack-20.0.json) | 2,684 | `c7d6c923c1f8462ab1c5db0195d81e2585db9949d574128391c682f229c6695a` |
| [mobile-attack-20.1.json](https://raw.githubusercontent.com/mitre-attack/attack-stix-data/f59b03ecf828579d5f9e93683ce25b7e2e5fd9d7/mobile-attack/mobile-attack-20.1.json) | 2,706 | `632e2ec40848394f9873a7a3485fc32f92b861a4e7271f7e88e0cb02f11bb6af` |

In the [six checked files](IMPLEMENTATION_LEDGER.md#local-stix-21-and-mitre-attck),
12 nested references in ICS 20.0 point to four missing IDs. All four IDs
appear in ICS 20.1. Verifying the earlier snapshot still shows its gaps.

For a second edition, repeat the import with that edition's path, label,
digest and a new ID. Compare two snapshots from one domain. The following
commands assume both ICS files are present under the IDs shown. Run the
rehearsal from `v4/` with Python 3.11 or later.

```sh
"$TB" --data-dir "$D" datasets search ics-20.0 --unresolved-only
"$TB" --data-dir "$D" datasets search ics-20.1 --unresolved-only
"$TB" --data-dir "$D" datasets diff ics-20.0 ics-20.1
python3 scripts/rehearse-stix.py --binary "$TB" --data-dir "$D" \
  --snapshot-id ics-20.1 --before-id ics-20.0
```

The [rehearsal](../../v4/scripts/rehearse-stix.py) independently reads
the original files, checks every paginated object, reference and byte
citation, compares editions and samples CLI and MCP results. It prints
aggregate counts and digests. The reader verifies and parses the original
on each query, so a full rehearsal of a large bundle can take several minutes.

### Interpret a result

- `datasets list` reads the cached edition, attribution, terms and distinct
  ID count. `datasets verify` and `datasets search` also return
  `snapshot.stix` with the bundle ID and totals for all versions, including
  flags, references and missing references. Each occurrence counts, even
  when several objects refer to the same absent ID. ATT&CK membership
  contributes to the totals and is summarized in `collection`.
- The record ID is the STIX ID. `--external-id` matches any exact external
  ID on the latest version. Check `source_name` because several publishers
  can use the same label. `--kind` matches the STIX type. Literal text
  covers name, description, ATT&CK short name, external IDs and relationship
  type when present. `--source-ref`, `--target` and `--relation` must
  match the same link. The equivalent MCP fields are `source_ref`, `target`,
  `relation` and `external_id`.
- Use `--unresolved-only` (MCP `unresolved_only: true`) to find objects
  with missing references. This also applies to a missing relationship
  source or marking definition. When combined, `unresolved_only`,
  `source_ref`, `target` and `relation` must match the same link. Results
  count objects, so one object can account for several missing references.
- The latest version comes first. Older versions within the bundle appear
  in ascending time order under `previous_versions`. Filters apply to the
  latest version. `revoked` and `x_mitre_deprecated` are independent flags,
  both false when omitted. A changed relationship or an absent ID never
  implies revocation.
- `object_marking_refs` and `granular_markings` retain their original
  selectors and IDs. Look up a referenced marking with `--id` in the same
  snapshot. Selectors refer to the original JSON. The reader checks that
  they point to existing properties or array elements, including properties
  outside the projection.
- A relationship keeps its own ID, version, source and target. Other
  properties ending in `_ref` or `_refs` become explicit links with JSON
  Pointer paths. Extension definition IDs also become links. No schema
  resolution, pattern evaluation, URL retrieval or graph writes occur.
- Each `citation` gives the ID, byte offset, length and SHA-256 of the
  complete object. Retrieve the exact bundle with `artifact get SNAPSHOT_ID`.
  Unknown properties and extension payloads remain in those bytes. A diff
  compares raw object digests across every version of an ID. Whitespace
  inside the object counts as a change. Moving the object or resolving a
  formerly missing target alone leaves its digest unchanged.

### Import limits

The reader checks the [STIX 2.1](https://docs.oasis-open.org/cti/stix/v2.1/os/stix-v2.1-os.html)
bundle envelope and selected fields. It does not validate every object
schema or extension. Use a UTF-8 JSON bundle with `type`, `id` and a
nonempty `objects` array. Use canonical lowercase `type--UUID` IDs and
`spec_version` set to `2.1` on objects. Standard cyber-observables can omit
the version. Versioned objects need UTC `created` and `modified` timestamps
with three to nine fractional digits and a trailing `Z`. A duplicate key,
repeated ID and modification instant, conflicting creation time or version
after revocation rejects the import.

Limits include 64 MiB per bundle, 16 KiB for the envelope, 8 MiB per input
object, 50,000 objects, 64 versions per ID and 300,000 references. Indexed
lists and object links have a 256-item limit, with ATT&CK membership checked
separately. The projected fields and citation must fit within 64 KiB per
version and 128 MiB total before reference resolution. A result with
multiple versions can occupy up to 128 KiB for one ID.

## Import RSS 2.0

An RSS feed is a publisher's selection of notices at a particular time.
Keep each copy so you can answer questions like “When did the maintenance
window change?” even after the publisher rotates older items out of the feed.
TinyBrain records what the publisher said. It never visits article links,
downloads enclosures, renders HTML or turns a notice into a finding.

From `v4/`, set `TB` and `D` as in [Local CLI](../../v4/README.md#local-cli).
Back up your initialized notebook before importing. The native CLI and
read-only MCP queries work without network access.

### Compare two local feeds

Try the [first feed](../../v4/tests/rss/review-1.xml) and
[update](../../v4/tests/rss/review-2.xml). The source URL is a label.
Use the same namespace for both editions and a different one for each
independent feed. For your own XML, check the publisher, usage rights and
digest before committing. A dry run validates the file without opening the
notebook. The write requires the expected SHA-256.

```sh
read_notices() {
  n=$1
  shift
  "$TB" --data-dir "$D" datasets import-rss "rss.$n" \
    --file "tests/rss/review-$n.xml" --source https://example.invalid/feed.xml \
    --namespace demo.rss --edition "$n" --license MIT "$@"
}
read_notices 1 --dry-run
read_notices 1 --sha256 f8e94bf7402bfa74dc8e574cf9b61bf43f6067bdc97157d46078f5da127ce33a
read_notices 2 --sha256 99862524a8ad12314ae0dddf50f397d5206d17c4e7e5bd4a7cd205ad3000ce8b
"$TB" --data-dir "$D" datasets verify rss.2
"$TB" --data-dir "$D" datasets diff rss.1 rss.2
```

Each file contains three items. The comparison spans four distinct identities.

| Result | What happened |
| --- | --- |
| Added | A partner published a new notice. Its `source` preserves the original outlet and URL supplied by this feed. |
| Changed | The publisher postponed the window and updated the link. The same GUID ties the two versions together. |
| Unchanged | The undated service guide moved in the file. Its link and item bytes stayed the same. |
| Removed | The previous notice dropped out of the second feed. It remains available in the first snapshot. Absence alone tells us nothing about withdrawal. |

IDs are local to a namespace. The reader uses the trimmed, XML-decoded GUID
or, if absent, the item link. It hashes the compact UTF-8 JSON array
`[namespace, "guid" or "link", value]` with SHA-256 and prefixes the digest
with `rss-`. The basis appears as `identity_source`. A changed fallback
link or a newly supplied GUID creates a different identity. A duplicate
identity within one file rejects the entire import.

A diff compares the exact XML bytes of each `<item>`, including whitespace.
A channel-only change or a shift in byte offset leaves item digests intact.
Use `datasets verify` to compare channel metadata and full-file digests.
Each `citation` supplies the offset, length in bytes and SHA-256 of the
complete element in the original. `artifact get rss.2` retrieves that
original. Restoring the notebook preserves the XML and its citations.

### Read a publication window

```sh
"$TB" --data-dir "$D" datasets search rss.2 --text postponed
"$TB" --data-dir "$D" datasets search rss.2 --category Operations \
  --published-since 2026-01-02T12:00:00+02:00 --published-before 2026-01-03T07:00:00Z
```

Both searches return the revised notice. The equivalent read-only MCP
`search_dataset` arguments for the second query are

```json
{
  "snapshot_id": "rss.2",
  "category": "Operations",
  "published_since": "2026-01-02T12:00:00+02:00",
  "published_before": "2026-01-03T07:00:00Z"
}
```

- Results use newest publication time first and ascending ID for ties.
  Undated items come last. A time bound excludes undated items. The reader
  keeps `pub_date` and derives `published_utc` from the stated time zone.
  Channel build time and notebook acquisition time never supply a missing date.
- Use RFC 3339 timestamps with a `T` separator, explicit offset or `Z`,
  and up to nine fractional digits. The start is inclusive and the end is
  exclusive. A category matches the exact case-sensitive label. Text search
  ignores ASCII case. The item kind is `rss-item`.
- Pass `next_after` as `--after` or MCP `after` with the same snapshot and
  filters to continue. `diff_datasets` compares `before_id` and `after_id`.
  Treat every publisher-supplied field as untrusted text, including markup
  and instructions embedded in descriptions.

### Check for a new RSS edition

The separate [Python 3.11+ helper](../../v4/scripts/rss-feed.py) makes a
single HTTPS GET only with `--fetch`. Replace the example with an authorized
public endpoint and supply the applicable usage terms. The URL is recorded
in the notebook. Never use URLs containing secrets. Use a private, trusted
local parent directory outside the notebook on a filesystem with hard links.

```sh
URL='https://feed.example.invalid/news.xml'
FIRST="$HOME/private-feeds/notices-1"
NEXT="$HOME/private-feeds/notices-2"
mkdir -p -m 700 "$HOME/private-feeds"
notice_feed() {
  python3 scripts/rss-feed.py --binary "$TB" --endpoint "$URL" \
    --namespace publisher.notices --license 'Publisher terms' "$@"
}
notice_feed "$FIRST" --fetch
notice_feed "$FIRST"                         # recheck locally
REVIEW='paste-the-review_id-you-checked'
notice_feed "$FIRST" --sync --data-dir "$D" --review-id "$REVIEW"
notice_feed "$NEXT" --after "$FIRST" --fetch
```

Inspect the staged `feed.xml`, terms, digest and item count before each
sync. Save the review ID separately. Run the offline sync for `"$NEXT"` with
its own review ID when ready. Compare the two returned snapshot IDs with
`datasets diff`. Using `--sync` without a review ID waives that check.
Combining `--fetch` and `--sync` imports immediately after validation.

A completed cache directory always replays its original acquisition.
Choose a fresh directory for each poll. Here `--after` names a previous
cache directory. The helper verifies its feed and receipt before reusing
ETag or Last-Modified headers. HTTP 304 reuses the prior bytes. Without a
validator it requests the full feed. The same source, namespace, terms
and file digest yield the same snapshot, even when response headers change.
Keep the private cache and its validators separately from notebook backups.

The helper requires an exact HTTPS host and path, with optional port and
simple path segments. It refuses userinfo, query strings, fragments,
redirects and compressed bodies. TLS verification is required and the
socket inactivity timeout is 30 seconds. The helper does not send cookies or
credentials. There is no automatic polling, read state or push delivery.

**On a managed network**, add `--proxy-env HTTPS_PROXY` to each fetch if
that variable names an approved HTTP CONNECT proxy such as
`http://proxy.example.invalid:8080`. The helper ignores ambient proxy
settings by default. Proxy mode requires a DNS name or IPv4 address for
the HTTPS feed and an HTTP proxy origin without credentials, paths or
query parameters. The proxy sees the destination host and port. The
helper verifies the origin certificate before sending the feed path and
conditional headers. For other proxy setups, download the XML with an
approved client and use the local import above.

### Reader limits and verification

The `tinybrain.rss.v1` reader supports UTF-8 XML 1.0 with one
[RSS 2.0](https://www.rssboard.org/rss-specification) channel. Include
channel title, link and description. Each item needs a title or description
and a GUID or link. Dates are optional. Supplied dates need an explicit
zone and must pass calendar validation. Use escaped text or CDATA for HTML.
The reader skips namespaced extensions, rejects DTDs, custom entities and
processing instructions, and never resolves external resources. Atom and
RDF feeds require separate readers.

Limits include 4 MiB per feed, 10,000 items, 128 KiB per raw item,
64 KiB per projected record, 16 KiB per captured field or opening tag,
64 attributes per tag, 64 categories per item, 256 bytes per category,
128 bytes per date and 32 levels of XML nesting.

Run the [offline rehearsal](../../v4/scripts/rehearse-rss.py) with a disposable
notebook and the two synthetic files. It checks the six citations, simulates
a conditional request, rejects a mismatched review ID and compares CLI and
MCP results after restoring the original bytes.

```sh
python3 scripts/rehearse-rss.py --binary "$TB"
```

With an optimized build, add `--scale` to [check 10,000 synthetic items](../../v4/evidence/rss/4.0.0-beta.4.dev.9/review.json)
across 100 pages, a feed in reverse order and an over-limit import. This
takes longer because each query verifies the original file.

## Resume a TAXII collection

Use the [Python 3.11+ helper](../../v4/scripts/taxii-feed.py) from the
Beta 8 source checkout with the matching native CLI.
It reads [TAXII 2.1 Get Objects](https://docs.oasis-open.org/cti/taxii/v2.1/os/taxii-v2.1-os.html)
for one collection. Only `--fetch` enables HTTP requests. Only `--sync`
can write the notebook. The native CLI and MCP server stay offline.

### Stage and review

Choose a collection you are authorized to read and store. Use a **private,
trusted local directory** outside the notebook with room for the pages and
bundle. The filesystem must support hard links. Use a restricted parent
directory on Windows. Pages contain the original response bodies, including
any continuation tokens. Keep the cache as sensitive as the feed. The
endpoint is recorded in the notebook. Never put secrets in its path.

From `v4/`, set `TB` and `D` as in [Local CLI](../../v4/README.md#local-cli).
Back up the initialized notebook. Replace the illustrative URL, namespace
and terms with your own. Use a different namespace per collection and
access scope. This shell function keeps the options identical between runs.

```sh
URL='https://feed.example.invalid/api/collections/00000000-0000-4000-8000-000000000001/objects/'
BASE="$HOME/private-feeds/review-1"
NEXT="$HOME/private-feeds/review-2"
mkdir -p -m 700 "$HOME/private-feeds"
review_feed() {
  python3 scripts/taxii-feed.py --binary "$TB" --endpoint "$URL" \
    --namespace team.review --license 'Internal use only' "$@"
}
review_feed "$BASE" --fetch --max-pages 1
review_feed "$BASE" --fetch
```

For authenticated feeds, add `--auth-env TAXII_AUTH` to each fetch.
Supply the full Basic or Bearer Authorization value through that environment
variable using your secret manager. Omit the option offline. The helper binds
the variable name by digest. It cannot detect a change of account behind
that name. Start over in a new directory if visibility or permissions change.

A page budget counts newly downloaded pages. If `complete` is false,
run the same fetch again. On interruption or a temporary HTTP error, retry
when the provider allows. The helper rechecks saved pages before resuming.
If the token expired, start a fresh directory. A completed directory always
replays the same acquisition. An empty first result has no snapshot or
cursor. Start a new acquisition to check again.

For a nonempty result, inspect `bundle.json`, source terms, markings,
`count` (distinct IDs), `objects` (all versions) and
`unresolved_references`. Wait for `receipt.json` before relying on a
staged bundle. TinyBrain [retains markings without enforcing sharing
policy](#import-stix-21). Treat imported text as untrusted data.

```sh
review_feed "$BASE"                         # offline validation
REVIEW='paste-the-review_id-you-checked'
review_feed "$BASE" --sync --data-dir "$D" --review-id "$REVIEW"
```

The review ID binds the request, prior receipt, ordered page hashes and
date headers, and the validated bundle. Save it separately. A digest detects
changes relative to the reviewed bytes. It cannot authenticate a publisher.
Using `--sync` without a pin skips the review requirement. Combining it
with `--fetch` can import as soon as validation succeeds. A retry with
identical inputs reuses the snapshot. Save the returned `snapshot_id` for
`datasets search` or the read-only MCP tool `search_dataset`.

### Apply later additions

Keep the previous directory. Set `--after` to that directory on every
command for this update. Review the new result before importing it.

```sh
review_feed "$NEXT" --after "$BASE" --fetch
review_feed "$NEXT" --after "$BASE"
REVIEW='paste-the-new-review_id-here'
review_feed "$NEXT" --after "$BASE" --sync --data-dir "$D" --review-id "$REVIEW"
OLD_SNAPSHOT='snapshot_id-from-the-first-sync'
NEW_SNAPSHOT='snapshot_id-from-the-update'
"$TB" --data-dir "$D" datasets diff "$OLD_SNAPSHOT" "$NEW_SNAPSHOT"
```

`--after` checks the prior receipt and bundle,
then requests objects strictly later than the last server date added.
That cursor is independent of STIX `modified`. Each continuation repeats
the same filters and supplies the server's opaque `next` value. A new
acquisition keeps earlier versions and appends newly observed object
bytes. Identical prior objects are skipped. Conflicting bytes for the
same version stop the import. An empty update retains the cursor.
An unchanged bundle reuses its edition and snapshot ID.

**History covers what this client observed.** The default TAXII version
filter returns the latest version of each ID. Intermediate versions,
deletions, backdated additions and later arrivals sharing the last timestamp
can escape incremental polling. Absence never implies revocation. Periodically
take a fresh baseline in a new directory without `--after` and compare it
to the cumulative snapshot. Servers can change during pagination.

The native original is a generated STIX bundle. Its object bytes match the
pages exactly. Citation offsets refer to that bundle. The bundle edition
uses the last date added when its content changed. For a named ATT&CK release
with verified collection membership use [a publisher bundle](#check-a-published-edition).
Notebook backups include the generated bundle. Preserve the page cache and
receipts separately for acquisition audits and future updates.

### Supported server behavior

- Supply an exact HTTPS URL ending in `/collections/ID/objects/`. Use
  simple path segments with letters, digits, dots, underscores, tildes or
  hyphens. No discovery, redirects, query strings, userinfo, proxies or
  background polling. TLS certificate checks stay enabled.
- The helper requests STIX 2.1 and expects HTTP 200 with uncompressed
  `application/taxii+json;version=2.1`. Nonempty pages need
  `X-TAXII-Date-Added-First` and `X-TAXII-Date-Added-Last` in UTC with
  six fractional digits and a trailing `Z`. Dates may tie across pages.
  An empty terminal envelope omits `objects`.
- A page with `more: true` needs objects and a fresh `next` token.
  Servers that paginate solely by date are unsupported. Guessing a cursor
  could skip objects with equal timestamps. Repeated IDs in one acquisition,
  repeated tokens and out-of-order dates stop processing.
- Request 1 to 1,000 objects per page with `--limit` (default 500).
  Keep the same limit when resuming or replaying a directory. A traversal
  allows 4,096 pages, 16 MiB per response body and 128 MiB of accepted
  bodies in total. The socket inactivity timeout is 30 seconds. The
  [STIX limits](#import-limits) apply to the entire cumulative bundle,
  including 64 MiB and 50,000 object versions.

### Try it offline

Run the small [packaged workflow test](../../v4/scripts/rehearse-taxii.py)
with synthetic responses. It uses a temporary notebook, checks failed
updates and verifies CLI and MCP results after restoring a backup.

```sh
python3 scripts/rehearse-taxii.py --binary "$TB"
```

For the [larger rehearsal](../../v4/evidence/taxii/4.0.0-beta.4.dev.8/ics-update.json),
place [both pinned ICS files](#check-a-published-edition) in one directory
as `ics-attack-20.0.json` and `ics-attack-20.1.json`. Set `PUBLISHER` to
that directory. Only the transport is simulated. The two publisher collection
wrappers are excluded. The script runs both imports and checks all 5,146
citations against the local files.

```sh
python3 scripts/rehearse-taxii-updates.py --binary "$TB" --publisher "$PUBLISHER"
```

## Keep an NVD lookup reproducible

Start in `v4/` with Python 3.11+, Beta 8 and an initialized
notebook. Use `TB` and `D` from [Local CLI](../../v4/README.md#local-cli).
Back up before writing. Keep source files in a separate private directory.

### Pin a baseline

```sh
FEEDS="$HOME/nvd-cve"
python3 scripts/nvd-feed.py "$FEEDS" --all --check --fetch --binary "$TB" --data-dir "$D"
python3 scripts/nvd-feed.py "$FEEDS" --all --sync --fetch --binary "$TB" --data-dir "$D"
"$TB" --data-dir "$D" datasets nvd-status
```

- `--check` compares META files with the selected snapshots. It reports changes
  without downloading archives, importing records or writing the notebook.
  Read `changed` and any `sync_blocked` messages. A successful check can find changes.
- `--sync` reuses matching completed snapshots, including imports made by
  [#64](https://github.com/rainmana/tinybrain/pull/64). The helper reads all
  requested META files first. New downloads go into a directory named by the
  uncompressed digest. An existing edition is never overwritten. Keep the
  helper’s JSON receipt alongside the staged files.
- Without `--fetch`, supply the META files in the specified directory and
  JSON or gzip files for any missing imports. For an offline replay of one
  downloaded edition, point the helper at its digest directory. Omit both
  `--sync` and `--check` for the [standalone annual importer](#import-annual-nvd-feeds).
- To start smaller, use `--year 2002` or repeat `--year`. A later annual sync
  must include every year already pinned. You can expand to `--all` at any time.

TinyBrain verifies each annual original and its CVE ID years before publishing
the selected files together in Helix. If one file fails, the previous set stays
active. A completed individual file remains available through `datasets search`
and can be reused on retry. An interrupted file can resume from its checkpoint.
The revision and notebook identity guard publication against concurrent changes.

### Look up a CVE

```sh
SET=$("$TB" --data-dir "$D" datasets nvd-status | python3 -c 'import json,sys; print(json.load(sys.stdin)["set_id"])')
"$TB" --data-dir "$D" datasets lookup-nvd CVE-1999-0001
"$TB" --data-dir "$D" datasets lookup-nvd CVE-1999-0001 --set-id "$SET"
```

Save the `set_id` with your notes. Each set includes a `previous_set_id`
back to its predecessor. Pass an earlier ID to `datasets nvd-status --set-id ID`
or the read-only MCP tools `nvd_status` and `lookup_nvd`. The latter accepts
`{"cve":"CVE-1999-0001"}` and an optional `set_id`. A lookup reads the relevant
year by CVE identifier, including earlier IDs in 2002, and each pinned modified
file. It checks the matching raw byte ranges and returns their citations.

| Outcome | Interpretation |
| --- | --- |
| `found` | At least one record matched. Check the `latest` flags and the publisher's status, including `Rejected`. |
| `conflict` | Multiple records share the newest CVE modification instant and differ in original bytes. Even a formatting change can cause this. Review all the tied records. |
| `not_found` | The year was selected and no matching record appeared in this set. |
| `year_not_covered` | The annual file was absent and no rolling update matched. A rolling update can still supply a positive match with `year_covered: false`. |

The lookup orders claims by CVE `lastModified`. Values without a zone compare
as UTC. Equal instants keep newer modified feeds first for display. The original
timestamps and attributed scores remain available. The
[NVD API notes](https://nvd.nist.gov/developers/vulnerabilities) describe
changes that can leave `lastModified` unchanged. Never infer installation
exposure or remediation from a match or absence alone.

### Check for updates

```sh
python3 scripts/nvd-feed.py "$FEEDS" --modified --check --fetch --binary "$TB" --data-dir "$D"
python3 scripts/nvd-feed.py "$FEEDS" --modified --sync --fetch --binary "$TB" --data-dir "$D"
```

The [NIST modified feed](https://nvd.nist.gov/vuln/data-feeds) covers both new
and changed records in a rolling eight-day window. The helper uses the
offset-aware META `lastModifiedDate` for window ordering. A record dropping
out of the next window stays in the selected history. Check `stale_window`
for a source at least eight days old and `window_gap` for a missed interval.
A stale local file can still be used to reconstruct history.

Annual files have independent dates, so `initial_window_overlap_verified`
is false. Start with a fresh annual check. Neither file age nor a successful
transfer proves the absence of omissions upstream. Consecutive modified
files must advance by less than eight days. After a gap, 32 modified files
or one million cumulative rolling records, refresh the annual baseline.
An older annual META can simply mean that year has not changed. Compare
`--all --check` results with the publisher before starting a new window history.

After the first modified sync, use the [read-only rehearsal](../../v4/scripts/rehearse-nvd-updates.py)
to compare results from the CLI and MCP with the original snapshot queries.
Add `--set-id ID` to select a prior set containing one modified file.

```sh
python3 scripts/rehearse-nvd-updates.py --binary "$TB" --data-dir "$D"
```

The [Linux x64 receipt](../../v4/evidence/nvd/4.0.0-beta.4.dev.4-release.json)
covers 25 annual files and one 9,602-record update. An independent comparison
found 527 additional IDs, 276 newer records and 8,799 byte-identical repeats.

### Preview an NVD refresh

Use `--check` for a quick META comparison. Use `--preview` to see the actual
records that would change. Back up before staging. The helper can **import**
missing snapshots and resume partial imports. Completed imports are
searchable individually and included in backups. The active set stays in
place. Only `--fetch` contacts NIST. Omit it to use local META files and archives.

For example, after at least one modified sync, check what returning to
annual coverage would do. Save the review in a private directory outside the
notebook. The example uses the previously prepared feed directory.

```sh
python3 scripts/nvd-feed.py "$FEEDS" --all --preview --limit 100 --fetch \
  --binary "$TB" --data-dir "$D" > "$FEEDS/review.json"
python3 -c 'import json,sys; p=json.load(sys.stdin)["preview"]; print(p["totals"], p["changes"][:1])' < "$FEEDS/review.json"
```

Use `--modified` in place of `--all` to preview the next rolling file.
For a first set, every record is an addition. `preview.would_publish`
describes whether the selection changes, even if a new edition contains
identical records. The top-level `changed` counts feed changes.

`preview.totals` counts each CVE once across both selections. The comparison
uses the latest record time as in [lookup](#keep-an-nvd-lookup-reproducible).
It treats a missing time zone as UTC. At a given instant, distinct hashes of
the original record bytes count as different claims, even for a formatting
change. Repeated copies of identical bytes count once.

| Change | Meaning |
| --- | --- |
| `added` or `removed` | Only one selection contains the ID. Removal here means absence from the proposed set. |
| `newer` or `older` | The latest `lastModified` moves forward or backward. |
| `resolved` | One of several distinct versions tied at the previous latest time remains at that time. |
| `conflicting` | The latest time stays the same and the bytes differ in any other way. |
| `unchanged` | Both sets give the same latest claims. An existing tie can remain unchanged. |

Read `preview.changes` for every category except `unchanged`. Each row
includes `before` and `after` lists of all latest matches, including ties.
An empty list means no match. Use the snapshot ID to find the original in
`preview.sources` and the citation to verify its offset, length and SHA-256.
Treat publisher content and source labels as untrusted. The separate
`unreconciled` report compares the outgoing modified files with the annual
baseline. These counts can differ from changes to effective lookup results.

The default page contains up to 20 changed IDs in ASCII order. Repeat the
preview with `--after` and the returned `preview.next_after` until it is
null. Each page checks the originals and recomputes the full totals. Use
`--limit 100` for fewer passes over a large notebook. A changed selection
invalidates the cursor. Start a new review if the files or the head change.

If you decide to proceed, use the saved review ID to guard the sync.

```sh
REVIEW=$(python3 -c 'import json,sys; print(json.load(sys.stdin)["preview"]["review_id"])' < "$FEEDS/review.json")
python3 scripts/nvd-feed.py "$FEEDS" --all --sync --rebase --review-id "$REVIEW" \
  --fetch --binary "$TB" --data-dir "$D"
```

The helper checks META again. A changed source can stage another import.
The writer checks the engagement, starting set, selected files and source
attribution under the notebook lock. A mismatch prevents publication.
The ID identifies the selection across pages. It provides no proof of who
reviewed it or how many pages they read. Unguarded sync remains available.

For a strictly read-only review, start from imported snapshots. Use the same
selection flags for `datasets preview-nvd` as for `datasets pin-nvd` below.
Supply `--rebase` to preview an annual replacement of modified files directly.
The read-only MCP equivalent is `preview_nvd`. For example, given a current
revision of 2 with only 2002 pinned and a modified feed, substitute the
actual snapshot ID in the following arguments.

```json
{"base":2,"annual":["2002=SNAPSHOT_ID"],"rebase":true,"limit":10}
```

For a new edition, supply `annual_at` as a list of `YEAR=TIME` strings.
For a rolling update, use `modified` and `modified_at` in place of the annual
options. The native command and MCP return the preview object directly.
Only the CLI can publish with `datasets pin-nvd --review-id ID`.

To test against your current files, run the [read-only rehearsal](../../v4/scripts/rehearse-nvd-preview.py)
after adding a modified feed. It previews removing the active rolling files
while keeping the same annual editions. It checks every changed citation,
compares the first CLI and MCP pages and leaves the selection in place.

```sh
python3 scripts/rehearse-nvd-preview.py --binary "$TB" --data-dir "$D"
```

For the editions in the [Linux x64 receipt](../../v4/evidence/nvd/4.0.0-beta.4.dev.6-release.json),
527 CVEs would disappear and 276 would revert to older records. The other
449,918 IDs would keep the same latest claims.

### Refresh the annual files

Use the [guarded workflow](#preview-an-nvd-refresh) above to review changes
before publication. For an unguarded sync after checking only META, run the
following commands.

```sh
python3 scripts/nvd-feed.py "$FEEDS" --all --check --fetch --binary "$TB" --data-dir "$D"
python3 scripts/nvd-feed.py "$FEEDS" --all --sync --rebase --fetch --binary "$TB" --data-dir "$D"
```

**Rebasing replaces all active modified files with the selected annual
editions.** This can temporarily bring back older answers. Review the
`unreconciled` counts for missing IDs, older records and equal-time differences.
Keep the prior set ID for comparison, then check and sync the modified feed
again. A failed refresh leaves the prior selection active. Earlier editions
remain in the notebook and backups. There is no automatic polling or pruning.

For a manual selection, `datasets pin-nvd --base 0 --annual 2002=ID` publishes
the first set. Add `--annual-at 2002=TIME` for its META time. Append a modified
snapshot with `datasets pin-nvd --base 1 --modified ID --modified-at TIME`.
Use the actual current revision and offset-aware META timestamps. These labels
come from the caller. Only assign the modified role to a full modified feed.

## Import annual NVD feeds

A new notebook contains no CVE records. Each [NVD CVE JSON 2.0 annual file](https://nvd.nist.gov/vuln/data-feeds)
becomes a separate snapshot. The CLI and MCP work offline. Only the separate
[Python helper](../../v4/scripts/nvd-feed.py) with `--fetch` contacts NIST.
Run these examples from `v4/` with Beta 8, Python 3.11 or
later and an initialized notebook. Set `TB` and `D` as in
[Local CLI](../../v4/README.md#local-cli).

### Start with one local year

Put `nvdcve-2.0-2002.meta` and either `nvdcve-2.0-2002.json.gz` or
`nvdcve-2.0-2002.json` in a private directory outside the notebook.
The helper checks the uncompressed size and SHA-256 against META. It
expands gzip if needed and leaves the JSON in that directory. Supplying
both `--binary` and `--data-dir` also imports the verified file.

```sh
FEEDS="$HOME/Downloads/nvd-first"
RECEIPT=$(mktemp "$FEEDS/receipt-2002.XXXXXX")
python3 scripts/nvd-feed.py "$FEEDS" --year 2002 \
  --binary "$TB" --data-dir "$D" > "$RECEIPT"
cat "$RECEIPT"
```

Check for `"complete": true` and keep the receipt. It includes the record
count, the META and JSON digests and the snapshot ID `nvd-YEAR-SHA256`.
The edition is the JSON envelope's timestamp. List the first three
records in ID order, then use `--id` with an ID from the results for
an exact lookup.

```sh
ID=$(python3 -c 'import json, sys; print(json.load(sys.stdin)["feeds"][0]["snapshot_id"])' < "$RECEIPT")
"$TB" --data-dir "$D" datasets verify "$ID"
"$TB" --data-dir "$D" datasets search "$ID" --limit 3
"$TB" --data-dir "$D" datasets list --limit 100
```

The derived view includes the first English description when present,
publication and modification times, status including rejections, attributed
CVSS vectors and scores, and explicit numeric CWE references. Use
`--relation references_cwe --target CWE-20` to filter those links.
Configurations, translations and reference URLs remain in the original
JSON, available through `artifact get "$ID"`. A match alone cannot establish
whether a particular installation is affected.

### Opt in to downloads

Use a fresh destination. This first command checks NIST's META and fetches
one missing year without opening a notebook. The second requests every
annual file from 2002 through the current UTC year and imports each in turn.
Budget disk space for the expanded JSON files, notebook originals and indexes.

```sh
NEXT="$HOME/Downloads/nvd-next"
python3 scripts/nvd-feed.py "$NEXT" --year 2002 --fetch
RECEIPT=$(mktemp "$NEXT/receipt-all.XXXXXX")
python3 scripts/nvd-feed.py "$NEXT" --all --fetch --binary "$TB" --data-dir "$D" > "$RECEIPT"
```

The import receipt totals the records across the requested snapshots,
including any reused editions. Each entry in `feeds` gives the byte size,
record count and snapshot ID for one year. Repeat `--year` to select several
years. Omit `--fetch` to work entirely from local files, including with
`--all`. Downloads use a fixed NIST HTTPS
endpoint and reject redirects. A digest from the same endpoint checks
consistency without independently authenticating the publisher.

The helper stops at the first error and reports `failed_year`. Earlier
completed years stay available. Retry with the same files to reuse completed
imports. If META has changed, fetch into another directory. Changed JSON
gets a new snapshot ID. Compare two editions of the **same year** with
`datasets diff OLD_ID NEW_ID`. Use [pinned sets](#keep-an-nvd-lookup-reproducible) for updates from the
modified feed and lookups across years.

### Resume and verify a feed

For direct CLI imports, use `datasets import-nvd ID --file FILE --source LABEL --sha256 DIGEST`
with the uncompressed JSON and its lowercase SHA-256. Use `--dry-run` to
validate the file before writing. NVD and JSON Lines imports accept up to
4 GiB and 200,000 records per file. Each NVD object can occupy up to 16 MiB
with a derived view up to 64 KiB.

Add `--max-batches 1` to the direct import to pause after one block of up
to 512 records. Check `datasets status ID` for `processed` and `complete`.
After a pause or interruption, `datasets resume ID` continues from the
notebook's verified original once that original is stored. Pending imports
stay out of dataset listings and search until complete. A backup includes
the original and the last committed block. If ingestion stopped before
the original was stored, rerun the import with the same input. If a row
fails validation after acquisition, keep the original as evidence and use
a new ID for the corrected file. Choose `--dry-run` first to catch bad rows
without reserving the ID.

Feed searches check the index against its checkpoint, the file size and
the digest and ID of each record read. An exact ID lookup can skip unrelated
bytes. The CLI and MCP return a `citations` entry per record. Use its
zero-based `offset` and `bytes` length to read the exact range from the
uncompressed original, then compare its SHA-256 to `sha256`. For NVD
the range includes the enclosing `{"cve": ...}` object. For JSON Lines
it includes the line ending if present.

Use `datasets verify ID` to recheck the entire original's SHA-256.
`datasets diff` verifies both originals and compares raw record hashes by ID,
so even a formatting change inside a record can appear as a change.

**Attribution.** TinyBrain derives these views from the National Institute
of Standards and Technology's [National Vulnerability Database](https://doi.org/10.18434/M3436).
NIST does not endorse or certify TinyBrain. Retain the [NVD notices](https://nvd.nist.gov/developers)
and check third-party terms before redistributing content.

### Check a complete import

With the files and receipt from [the download example](#opt-in-to-downloads),
run the [offline rehearsal](../../v4/scripts/rehearse-nvd.py) from `v4/`.

```sh
python3 scripts/rehearse-nvd.py "$NEXT" --binary "$TB" --data-dir "$D" < "$RECEIPT"
```

The [Linux x64 rehearsal](../../v4/evidence/nvd/4.0.0-beta.4.dev.3-release.json)
covered 25 files for 2002–2026, including older CVEs in the 2002 file.
They contained 450,194 records in 3,080,099,054 uncompressed bytes. The
notebook occupied about 3.1 GiB on disk. The check hashes every original
and compares the first ten records per year across the CLI, MCP and
staged JSON, including byte citations, status, CVSS scores and CWE links.
Counts depend on the editions. These files have separate publication times
and do not represent a single point-in-time snapshot of every NVD service.

## Import NIST CSF 2.0

The CLI reads the NIST Cybersecurity Framework 2.0 **Reference Tool JSON export**. The
input stays local. For a short example with synthetic data, skip to
[Map internal controls](#map-internal-controls).

### Choose an export

1. Open the [NIST CSF Reference Tool](https://csrc.nist.gov/Projects/cybersecurity-framework/Filters#/csf/filters).
   Choose **Active** for current outcomes or **All** to include withdrawn
   categories and subcategories. Leave the other filters empty and all
   informative references unselected.
2. Export JSON. Keep the file unchanged and record the selection, source
   URL and digest. The tool creates `csf-export.json` in the browser.
   Do not pass the underlying web service response or an OSCAL catalog.
3. From `v4/`, set `TB` and `D` as in [Local CLI](../../v4/README.md#local-cli).
   Back up your initialized notebook. For the **Active** selection, preview
   the file before publishing it.

```sh
CORE="$HOME/Downloads/csf-export.json"
read_core() {
  "$TB" --data-dir "$D" datasets import-csf csf-active \
    --file "$CORE" --filters 'Active only' \
    --source 'https://csrc.nist.gov/Projects/cybersecurity-framework/Filters#/csf/filters' "$@"
}
read_core --dry-run
```

The dry run reads no notebook. Compare the file to your trusted copy.
The SHA-256 below pins the [tested export](../../v4/evidence/csf/4.0.0-beta.4.dev.10/publisher.json).
If the publisher revises it, inspect the changes before supplying a new
digest. Use a new snapshot ID for each revision. The filter label comes
from you. The JSON contains no reliable record of the settings you chose.

```sh
read_core --sha256 4b36aa35df19197084b2d4e743de3cd4de08325820a6a9dbd6e45f494bc996c3
"$TB" --data-dir "$D" datasets verify csf-active
"$TB" --data-dir "$D" datasets search csf-active --id PR.AA-05
"$TB" --data-dir "$D" datasets search csf-active --kind subcategory --relation parent --target PR.AA
"$TB" --data-dir "$D" datasets search csf-active --kind implementation_example --target PR.AA-05
```

The second search returns six subcategories. The last one finds the
publisher's implementation examples for a single outcome. Examples describe
possible ways to implement an outcome. They do not add requirements.

### Read the hierarchy and history

The [three verified exports](../../v4/scripts/rehearse-csf-publisher.py) have
different scopes. Each row in this table describes a separate file from the
same edition.

| Status filter | Functions | Categories | Subcategories | Examples | Total records | Withdrawn records |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Active | 6 | 22 | 106 | 363 | 497 | 0 |
| All | 6 | 34 | 185 | 363 | 588 | 91 |
| Withdrawn | 5 | 21 | 79 | 0 | 105 | 91 |

The Withdrawn export retains 14 current ancestors for context. It omits
134 explicit references present in All. For historical work, import All
as `csf-all` and search locally. Restricting keywords in the Reference Tool
can omit a needed withdrawal reason and cause validation to fail.

```sh
"$TB" --data-dir "$D" datasets search csf-all --csf-status withdrawn --id ID.AM-06
"$TB" --data-dir "$D" datasets search csf-all --relation withdrawal_reference --target GV.RR-02
"$TB" --data-dir "$D" datasets diff csf-active csf-all --limit 100
```

- Each `function`, `category`, `subcategory` and `implementation_example`
  has a record. Search descriptions, titles and withdrawal reasons with
  `--text`. Use `--csf-status active` or `--csf-status withdrawn`.
  Read-only MCP `search_dataset` takes `csf_status` and the same filters.
- A child has a `parent` link. The `party` links retain `first` and `third`
  only where supplied. A withdrawn ID retains its original wording,
  withdrawal reason and any explicit `withdrawal_reference` links.
  A link with `target_present: false` cites an ID missing from this file.
  Text alone never creates a link or redirects a lookup.
- Every element and projection cites its exact byte offset, length and
  SHA-256. A projection's citation ID identifies its original destination.
  Repeated markers and pointers with the same ID must have identical bytes.
  Diffs compare cited bytes, including whitespace and relationship changes.
  Moving intact objects leaves the comparison unchanged.
- The `tinybrain.csf.v1` reader accepts one `CSF_2_0_0` document in a
  request type 4 export. It checks current Core IDs against
  [Appendix A of CSWP 29](https://doi.org/10.6028/NIST.CSWP.29).
  It rejects missing parents, conflicting duplicates, unknown definitions
  without withdrawal reasons and external documents. The parser caps each
  file at 4 MiB, with up to 10,000 elements and 10,000 projections.
  Informative references need their own editions, terms and attribution.

## Map internal controls

Keep three independently versioned files. The first two hold the controls
and the outcomes. The third records **who linked which IDs, when and why**.
Updating the framework leaves the original comparison reproducible.

Use the [synthetic kiosk example](../../v4/tests/csf/) in a disposable
notebook. The text is fictional. Run these commands from `v4/` with
`TB` and `D` set as above.

```sh
"$TB" --data-dir "$D" datasets import controls.1 --file tests/csf/controls.json \
  --source 'Demo kiosk register' \
  --sha256 8fd982ef9ac5b0ffa0a75188b78e278375b44ff2543350b9848330f1f2499a37
"$TB" --data-dir "$D" datasets import-csf csf.1 --file tests/csf/core-1.json \
  --source 'Synthetic Core example' --filters 'Active only' \
  --sha256 062811e158f3fa31cf7f3896a106f02b802ed89def96904f9b57162f0012c277
"$TB" --data-dir "$D" datasets import-mapping mapping.1 --file tests/csf/mapping.json \
  --source 'Demo review' \
  --sha256 acfc32d96338f2d279520d5abb6f607a43c0408e3c4b107abe9c5ed910183a12
review_controls() {
  "$TB" --data-dir "$D" datasets lookup-mapping mapping.1 \
    --from-snapshot controls.1 --to-snapshot csf.1 "$@"
}
review_controls --source AC.1 --relation supports --target PR.AA-01
review_controls --unresolved-only
review_controls --source AC.3 --target PR.AA-02
```

| Result | Interpretation |
| --- | --- |
| `matched` with a `resolved` row | A reviewer linked AC.1 to PR.AA-01. Read the claim and both cited passages. |
| `matched` with two `unresolved` rows | The selected editions lack AC.2 or PR.AA-99. Each missing endpoint is `null`. The original assertion remains visible. |
| `unknown` with no rows | No explicit mapping matches the selection. A generic link in AC.3 cannot supply that evidence. |

The read-only MCP tool `lookup_mapping` accepts the same query. For example,
to start from a known target and see all claims that name it, pass

```json
{"mapping_id":"mapping.1","from_snapshot":"controls.1","to_snapshot":"csf.1","target":"PR.AA-01"}
```

Use `limit` (1–100) and pass `next_after` as `after` with the same selection.
Claims always retain their original direction. Every query verifies the three
original files. For each endpoint, the namespace, edition **and file digest**
must match. A wrong snapshot fails the query, even if its label is identical.
A missing match and a failed verification have different meanings.

### Prepare a mapping CSV

The [offline helper](../../v4/scripts/prepare-mapping.py) uses Python 3.11+
and the local executable. It reads both verified snapshots, fills in the
pins and checks the resulting JSON through a native dry run. It never
publishes to the notebook. Supply a private output directory outside the
notebook on a filesystem that supports hard links.

```sh
OUT=$(mktemp -d "$HOME/tinybrain-mapping.XXXXXX")
python3 scripts/prepare-mapping.py tests/csf/claims.csv "$OUT/mapping.json" \
  --binary "$TB" --data-dir "$D" --from-snapshot controls.1 --to-snapshot csf.1 \
  --namespace demo.mapping --edition 1 --license MIT > "$OUT/conversion.json"
cat "$OUT/conversion.json"
"$TB" --data-dir "$D" datasets import-mapping from-csv --file "$OUT/mapping.json" \
  --source 'Demo review from claims.csv' --dry-run
```

Check the records and both pins. The [example CSV](../../v4/tests/csf/claims.csv)
recreates the same claims as the hand-written JSON with more compact
formatting. It has its own file digest. Preserve your input and conversion
receipt alongside the derived edition. To commit this example, run

```sh
"$TB" --data-dir "$D" artifact put mapping-csv --file tests/csf/claims.csv \
  --source 'Demo review CSV' \
  --sha256 d033b801a7056b4f75064ca687c3a2c44199bcf84ae52d0b0ce42b659d53df59
"$TB" --data-dir "$D" datasets import-mapping from-csv --file "$OUT/mapping.json" \
  --source 'Demo review from mapping-csv' \
  --sha256 e67b6476bb8374e9dc5545f53415aa026b20c9dd1424e7a02ee386e4177d2e04
```

### Mapping format and updates

Use the exact UTF-8 CSV header
`id,source,relation,target,attribution,basis,effective_from,text`.
All eight fields must be present. Each ID is stable within the mapping
namespace. Give each assertion its own ID, even when two reviewers
address the same pair. Use a case-sensitive relation and exact record
IDs. The attribution names the claimant. The basis is `analyst` or
`publisher`. The effective time is an RFC 3339 timestamp with a zone.
It records when the claimant says the assertion takes effect. Queries
return the selected edition without applying a current-time filter.
Use `text` for rationale and scope, or leave it empty.

You can author [mapping JSON](../../v4/tests/csf/mapping.json) directly.
The `tinybrain.mapping.v1` envelope has its own namespace, edition,
license, `from` and `to` pins and a `records` array. Each endpoint can be
a `tinybrain.catalog.v1` JSON snapshot, including a [converted ASVS
edition](#convert-owasp-asvs-500), a `tinybrain.csf.v1` snapshot or an
[OWASP Top 10 category snapshot](#import-owasp-top-10-2025).
JSON Lines feeds and ordinary catalog links stay separate. Both CSV
and mapping JSON have a 4 MiB limit and allow up to 10,000 claims.
Attribution is limited to 512 bytes and text to 8 KiB per claim.

For a new endpoint edition, review the relationships again and create
another mapping snapshot. `datasets diff` reports `mapping_pins_changed`
and counts shared claim IDs as changed when either pin changes. This
prevents identical wording from hiding a change of scope. With the same
pins, diffs compare the exact bytes of each claim.

**A resolved link confirms that both IDs exist.** Check the underlying
evidence, applicability, withdrawals, effective dates and permissions
before relying on it. The notebook neither authenticates the claimant
nor decides compliance. Keep the original and derived files subject to
their respective usage terms.

### Reproduce the checks

From `v4/`, run `python3 scripts/rehearse-csf.py --binary "$TB" --scale`
to test the synthetic files and 10,000 claims in a temporary notebook.

For the [publisher check](IMPLEMENTATION_LEDGER.md#checking-the-publisher-exports),
save the three unfiltered status selections as `active.json`, `all.json`
and `withdrawn.json`. Run
`python3 scripts/rehearse-csf-publisher.py --binary "$TB" --active active.json --all all.json --withdrawn withdrawn.json`.
The rehearsal requires the exact file digests in the
[publisher receipt](../../v4/evidence/csf/4.0.0-beta.4.dev.10/publisher.json).
Add `--asvs-csv "$CSV"` to include the ASVS example below. Both rehearsals
work offline.

## Convert OWASP ASVS 5.0.0

Obtain the [English CSV](https://asvs.owasp.org/downloads/) for ASVS 5.0.0.
The offline [Python converter](../../v4/scripts/convert-asvs.py) accepts only
the [pinned release bytes](https://github.com/OWASP/ASVS/blob/c0930bfdda1bfca01b3a4b248667e6a95a8a25ae/5.0/docs_en/OWASP_Application_Security_Verification_Standard_5.0.0_en.csv).
Even a line-ending change fails the digest check. The converter uses the
Python standard library, prints both hashes and refuses to overwrite files.

From `v4/`, set `TB` and `D` as in [Local CLI](../../v4/README.md#local-cli).
Adjust the paths for your download and a new output file outside the repository.
Store the original and derived catalog under separate IDs.

```sh
CSV="$HOME/Downloads/OWASP_Application_Security_Verification_Standard_5.0.0_en.csv"
OUT="$HOME/Downloads/asvs-5-en.json"
python3 scripts/convert-asvs.py "$CSV" "$OUT"
"$TB" --data-dir "$D" artifact put asvs-5-en-csv --file "$CSV" \
  --source 'OWASP ASVS v5.0.0 English CSV' \
  --sha256 98c8fe911b9edb403af8ee05d3ce8201ecac2659e313b053890a62847cdcf680
"$TB" --data-dir "$D" datasets import asvs-5-en --file "$OUT" \
  --source 'Converted from asvs-5-en-csv' \
  --sha256 adf215fcd83afa8de3d08f54d8e12b589a78d54c400d004cf1a338c237b18772
"$TB" --data-dir "$D" datasets verify asvs-5-en
"$TB" --data-dir "$D" datasets search asvs-5-en --kind requirement --relation level --target 1 --limit 100
"$TB" --data-dir "$D" datasets search asvs-5-en --kind requirement --relation in_section --target V1.1
```

Expect 442 records in `owasp.asvs.en` edition `5.0.0`. The 17 chapters, 80
sections and 345 requirements keep their original IDs and wording. The
`in_chapter` and `in_section` links preserve the hierarchy. The `level`
target is the exact CSV `L` value. Level 1 returns 70 requirements, level 2
returns 183 and level 3 returns 92. These are separate groups. The last
query returns the two requirements in section `V1.1`.

OWASP ASVS contributors publish the standard under
[CC BY-SA 4.0](https://github.com/OWASP/ASVS/tree/c0930bfdda1bfca01b3a4b248667e6a95a8a25ae#license).
The JSON adaptation retains attribution, the pinned source, its digest and
a change notice. Keep those notices and the [same license](https://creativecommons.org/licenses/by-sa/4.0/)
when sharing the adaptation. Lookup alone gives no assurance that a requirement is met.

## Define a local catalog

**Custom vocabulary.** Give your catalog a namespace, edition and license.
Each record carries a stable `id`, a `kind` and `text`. Optional `links`
name a `relation` and `target`. For example, a local `requirement` can
link to a `policy` through `references`. Keep the same IDs when the wording changes.
Document what each relation means and which kinds it connects. These labels
express the catalog author's claims. A future [ontology](SPECIFICATION.md#9-security-specialized-graph-ontology)
could validate those rules and distinguish publisher links from analyst mappings.

For a larger catalog, use `datasets import-jsonl` with one UTF-8 JSON record
per line. Supply the edition metadata as flags. Each line holds a record
such as `{"id":"A.1","kind":"control","text":"Review access quarterly"}`.
Keep each line within 64 KiB including its line ending and each serialized
record within 8 KiB. Blank lines and duplicate IDs fail validation.

```sh
"$TB" --data-dir "$D" datasets import-jsonl controls-jan --file controls.jsonl \
  --namespace internal.controls --edition jan --license Internal \
  --source 'January control register' --dry-run
```

Check the reported count and digest. Replace `--dry-run` with
`--sha256 DIGEST` to commit. Use the same [resume and verification commands](#resume-and-verify-a-feed)
as for NVD.

### Import a literal text collection

[Try the two-edition checklist](../../v4/README.md#compare-two-editions-of-a-list)
first. Each literal gets a stable ID across reordering. For a larger example,
obtain the [pinned BLNS text](https://github.com/minimaxir/big-list-of-naughty-strings/blob/db33ec7b1d5d9616a88c76394b7d0897bd0b97eb/blns.txt)
and retain Max Woolf’s [MIT notice](https://github.com/minimaxir/big-list-of-naughty-strings/blob/db33ec7b1d5d9616a88c76394b7d0897bd0b97eb/LICENSE).
With both files in a separate directory and `D` set to a disposable notebook, run

```sh
"$TB" --data-dir "$D" artifact put blns-license --file LICENSE \
  --source 'Big List of Naughty Strings, Max Woolf' \
  --sha256 5ea677fecc9e664ea10b7e327a94b43dbb939d24ab78282a9038e9ac30c05508
"$TB" --data-dir "$D" datasets import-lines blns-db33ec7 --file blns.txt \
  --namespace blns --edition db33ec7b1d5d9616a88c76394b7d0897bd0b97eb \
  --source 'Max Woolf, github.com/minimaxir/big-list-of-naughty-strings' \
  --kind entry --license 'MIT, see blns-license' \
  --sha256 e87d3889599277616e183d4cf806bdf5b8cc408636c9bbba2b0701a211d98f7e
"$TB" --data-dir "$D" datasets verify blns-db33ec7
```

This file has 742 lines including duplicates, comments and blanks. The
line reader treats every entry as data. Keep the strings inert in downstream
clients too. For a later revision, keep the namespace and kind, supply a new
snapshot ID, commit and trusted file digest, then compare the two editions.

## Update a notebook offline

1. Obtain the file separately. Record its origin, edition and terms. Check
   the SHA-256 against a trusted source when available. A matching digest
   verifies the bytes. Confirm the publisher separately.
2. Import the next edition under a new snapshot ID. Keep earlier snapshots
   for citations. For a converted file, also retain the original and record
   the conversion version and both hashes.
3. Verify the new snapshot. Use `datasets diff BEFORE_ID AFTER_ID` on
   compatible editions, including two KEV snapshots. Review changed IDs
   in both editions. Absence alone does not establish withdrawal.
4. Record the snapshot ID, digest and source record ID with your conclusion.
   Recheck the lookup after restoring a backup.

## Proposed publisher adapters

These formats need dedicated parsers. The generic catalog accepts data
prepared in TinyBrain's format. It does not interpret a publisher's native
schema or download updates.

| Source | Import and update plan |
| --- | --- |
| [SOC 2](https://www.aicpa-cima.com/resources/download/2017-trust-services-criteria-with-revised-points-of-focus-2022) | Start with local references to AICPA's 2017 Trust Services Criteria and 2022 revised points of focus. Include copyrighted text only with permission. |
| [HIPAA Security Rule](https://www.hhs.gov/hipaa/for-professionals/security/index.html) | Pin the applicable [regulatory text](https://www.ecfr.gov/current/title-45/subtitle-A/subchapter-C/part-164/subpart-C) by date, section and paragraph. Track effective dates separately from proposed changes. |

**Organization-specific requirements** can use a local catalog now. Keep
internal policy revisions and external references distinct. A reviewer should
record applicability, scope, evidence, exceptions and the assessment date.
A mapping by itself establishes neither compliance nor an audit opinion.

<a id="before-adding-network-updates"></a>

## Future feed updates

Keep [CVE comparisons](#compare-nvd-and-kev) and [attributed mapping claims](#map-internal-controls) reproducible across updates. For enterprise feeds, keep
each organization's mappings and access rules separate from publisher data.
Keep [TAXII delivery](#resume-a-taxii-collection) separate from [local STIX imports](#import-stix-21). Keep [RSS items](#import-rss-20) separate from analyst assessments and follow-up decisions.

Require an explicit request naming the source and destination. Bound downloads
and decompression, validate redirects and save a receipt without credentials.
Stage each edition separately. Advance the update cursor only after validating
all pages, counts, record identities and hashes. Test a retry, a failed update
and a restart with the prior edition still readable. Keep import and search
usable with networking disabled. [Track adapter tests in #9](https://github.com/rainmana/tinybrain/issues/9).
