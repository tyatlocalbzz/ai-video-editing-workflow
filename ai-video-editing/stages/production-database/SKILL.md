---
name: production-database
description: Find and register verified video production evidence in the existing client records. Use for source coverage, actual original timecodes, exact revisions, handoffs, approvals, publication and skill run history.
---


# Production Records

## Reuse and release history

Index original ID, timebase and half-open source range per stream. Keep capture, actual review extent, story candidate, selection, edit version and published use as separate observations. Include audio-only ranges, overlays, crops, speed changes and proxy-to-original mapping. Search across prior jobs for overlaps before suggesting an unused moment. A second crop of the same frames counts as reuse. Mark verified available portions separately from unknown history and shots waiting on a pickup. Preserve exact destination evidence and publication date. Tie later stop, stay and act observations to the same release, cut decision and source ranges.

Use the authorized client assignment and evidence store. Resolve the actual client, shoot, piece, sequence and revision IDs before searching or writing. Keep briefs, tasks and decisions in their owning system and originals, projects and exports in their established library. Reuse already verified work and reconcile contradictory versions or source IDs.

## Editing decisions

At a meaningful review, selection, edit or verification checkpoint, append a short dated entry to the existing private job history. Reuse the same record and event ID across retries. Save the finding while working, including failed tests and changes of direction that affect the edit. Group routine operations. On resuming, read the last decision and verify the current cut. Point the user to the entry on handoff.

Identify the skill and revision or content hash when known. Record the exact version and stage, source or timeline range, review method and track, observed evidence, action or recommendation, brief editorial reason, result and remaining uncertainty. Identify an alternative only if it was actually compared. Distinguish proposals, completed edits, measured checks and human decisions. Keep private reasoning, credentials, full transcripts, raw tool output and unrelated client details out of the record.

Use the existing authorized history directly when it supports these fields. For a local Markdown history, run [edit_log.py](scripts/edit_log.py) with Python 3 and the record path, supplying one JSON object on stdin. Use the version field for the exact job or asset and the stage field for the operation and skill revision. If no history exists, use one `Editing decisions.md` in the private project working folder. Keep it outside deliveries, originals, installed skills and source repositories. The helper appends and reads back a checkpoint, skips identical retries and rejects conflicting IDs. Correct an entry with a new ID referencing the prior one. Without Python, append the same fields manually. If writing is unavailable or outside scope, include the entry in the response and say it was not saved. Verify the destination before claiming persistence.

```json
{"id":"v03-mix-07","version":"Interview v03","stage":"Mix","evidence":"Export 00:07–00:10, stereo mix heard with picture. Music masked the last word.","decision":"Lowered the bed during the answer.","why":"The last word changes the meaning.","result":"Word audible on replay of v03.","remaining":"Full export review pending."}
```

## Production evidence

| Checkpoint | Record |
| --- | --- |
| Planning/intake | Existing assignment, original IDs and native clocks, verified copies, permitted transcripts, sync and coverage gaps. |
| Footage understanding | Reviewed intervals, method and evidence level, unknowns and source links that matter downstream. |
| Editorial and story review | Purpose, must-keep promise, planned ranges, exact reviewed assembly, reviewer and decisions. |
| Edit and return | Saved project/sequence/revision, actual original source in/out and clock, sequence placements and roles for video, dialogue and other audio. Reconcile proxies to originals and nested/retimed placements where possible. Flag mappings that cannot be verified. |
| Export, delivery and publication | Exact render and matching sequence, what passed, approval, recipient access, delivery and observed schedule/live evidence. Keep review and master versions distinct. |
| Workflow learning | Skill ID and published revision or content hash, assignment and stage, input and result links, evidence, author/date, and friction or rework observed. Record measured time or steps only when measured. Link the subsequent skill change and the real assignment or fixture that tested it. |

Keep planned selects separate from actual uses. On retry use the same verified evidence identity. Check storage and access directly when they matter. A missing row or an unqualified tool leaves a gap; it does not establish absence or authorize a new write. Follow the client's review and sharing rules.

When a real skill run reveals a reusable improvement, failure or useful comparison, add a short entry to the existing workflow history and link its assignment and evidence. Capture the prior and revised behavior so a later test can tell whether the change helped. Routine production evidence can stay in the assignment and be linked when needed.

Use the [portable production record](../../templates/production-record.md) when the client has no existing tracker. Keep the same evidence fields when mapping it into their system.
