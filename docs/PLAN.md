# CreatorOS implementation plan after the local build

**Priority — finish one short on this laptop.** Keep the Windows process and SQLite database available without Docker, the old server, mobile access, external accounts or paid services. The private app uses the current local data file. Preserve drafts through schema upgrades. The original phone and hosting work is deferred until explicitly requested.

## Next milestone · M1 local content control

Estimated 5–9 focused engineering days. Ranges are planning estimates for one developer, excluding content production and external review. Start with one owner, one laptop and manual output.

| Sequence | Work | Depends on | Acceptance evidence |
|---|---|---|---|
| 1 · protect existing work | Add a timestamped SQLite backup and asset manifest command. Restore to a separate directory with external effects locked. Test owner password recovery via local CLI with session revocation. | Current build | Create and edit a draft, back up, restore and sign in. Verify exact text and active session revocation. Document recovery time. |
| 2 · immutable versions | Migrate each current draft to content plus revision 1, retaining original IDs, timestamps and edit counters. Add source links, evidence, rights notes and a history panel. | 1 | Verify migration on populated copies. Two concurrent edits yield one success and one conflict. Older revisions remain readable. |
| 3 · local media | Add explicit import beside temporary preview. Store files under generated IDs in local/media, enforce size and disk limits, inspect with local ffprobe, hash bytes and serve authenticated HTTP ranges. No arbitrary paths. | 2 | Import one owned MP4, seek through it, restart and replay. Block invalid media, missing provenance and unauthenticated range requests. |
| 4 · review | Add a real review queue distinct from samples. Show the exact file, script, sources, account label, caption, disclosure, visibility, local time and deadline. Add approve, reject and request changes. | 2–3 | Record immutable owner decisions. Bind approval to artifact, version, destination and settings. Any relevant edit, changed file or missed window blocks reuse. |
| 5 · calendar and export | Add a local agenda and an exclusive owner-confirmed export path for a reviewed MP4, caption, title, checklist and evidence. Keep automatic dispatch absent. | 4 | Test simultaneous approvals, changed caption, reschedule, cancellation, restart and missing file. A manual export must never appear as a published post. |

**M1 exit** — complete a full review of one original 30–60 second short on this laptop, including one rejected revision and a corrected approved export. Keep the real publish switch locked. Save the test evidence and timing.

## Remaining milestones

| Milestone and estimate | Work in priority order | Dependencies and release gate |
|---|---|---|
| M2 · local production, 5–10 days | Benchmark one 1080×1920 template with local FFmpeg, captions and owner-provided narration. Add a local queue, one renderer, cancellation, recovery after sleep and checksum verification. Evaluate optional creative providers separately. | M1 artifact contract. Produce and inspect an actual MP4, record wall time, peak memory and storage, then interrupt a render and recover without duplicate completion. No always-on scheduling assumption. |
| M3 · optional publishing, 4–8 days plus external waits | Begin with one read-only account. Verify OAuth redirect support for the chosen local application flow, scopes, channel identity and revocation. Add one adapter at a time. Prefer manual handoff whenever access is missing. | M1 approval and M2 QA. Explicit owner confirmation before any external upload, including tests. Persist provider IDs, stop on ambiguous outcomes and reconcile before retry. If the laptop wakes late, expire the window. Defer any connector requiring public ingress. |
| M4 · evidence and analytics, 3–6 days | Start with owner-entered source URLs and verified claims. Introduce opt-in feeds and platform-specific measured snapshots. Keep sample series in a separate mode. Add refresh quotas and freshness warnings. | Source records can start after M1. Real analytics requires M3 read access. Compare against an authorized provider sample and test unavailable, stale and revoked data. |
| M5 · optional commerce sandbox, 5–10 days | Build local product versions and price checks in paise. Use synthetic capture, refund and dispute events, one entitlement per order line and a delivery outbox. Scope any public service as a separate future decision. | No public checkout from the laptop. Verify invalid signatures, duplicate events, refund ordering, expired delivery and reconciliation. Live sales need a reviewed public host, merchant approval, terms and explicit authorization. |
| M6 · resilience, 3–6 days | Repeat restore drills with media, verify disk thresholds, run dependency checks and audit sensitive actions. Add an optional assistant limited to typed internal proposals. | Apply access and cost controls throughout earlier phases. Verify fail-closed behavior after restart, no secret leakage, no paid routes and no agent approval authority. |
| M7 · deferred | Consider remote operation, Android, additional channels and hosting only if actual usage warrants them. | Separate owner decision. No dependency for M1–M2. |

## Operating rules for the laptop

- Keep one active render. Measure free space before and after a real export. Warn at 75% disk use and suspend new renders at 85% unless revised after benchmarking. Keep the source and final file until a separate backup is verified.
- Local tasks can only run while the laptop and relevant process are awake. On resume, reopen queued jobs, quarantine incomplete files and ask before any overdue external action.
- Continue with zero paid AI allowance. Require separate evidence of entitlement and rights for every service, model, voice and asset. Recheck official API and licensing information at each integration, using the [review](REVIEW.md) as the starting point.
- Each milestone ships with migration notes, restart tests, screenshots, cost observations and a dated list of unresolved issues. Separate demonstrations from live verification.
