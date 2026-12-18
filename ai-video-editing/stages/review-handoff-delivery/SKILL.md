---
name: review-handoff-delivery
description: Prepare exact-version video review, editable editor handoffs and returns, verified exports, approved delivery and publication status. Use for playback, access, approvals, scheduling and delivery evidence.
---


# Review, Handoff & Delivery

Review the exact receiving version. Account for picture and sound coverage separately. Report missing ranges, sampled frames, listening, automated checks, actual normal-speed playback and human approval distinctly. Recheck revised passages in context. Keep the private decision history out of the recipient package. Use [direct review](../footage-understanding/SKILL.md#examine-the-recording-directly) where supported. Record material findings and decisions in the [job history](../production-database/SKILL.md#editing-decisions).

Use the existing assignment, current client routing and exact saved version. Each checkpoint has a version, evidence, next owner and remaining decision.

## Review a cut

### Blind belief review

For a new or substantially recut story or teaching piece, test what the cut communicates before revealing the brief. Use a fresh, authorized reviewer who has not seen the target, notes or earlier explanation. Run this first for that reviewer, before any analytical passes. Keep the exact video including its in-frame hook, dialogue captions and sound. Withhold the separate cover, external title, post copy, intended belief, CTA notes and leading questions. For alternate versions of one story, only the first exposure is fresh for that reviewer. Use a neutral presentation inside the authorized workspace if the card gives the answer away. Do not contact anyone or expand access without authorization.

For teaching, ask after one normal-speed watch, “Who is it for? What is the speaker saying? Which example do you remember? What would you think or do differently? Where did you get lost?” Save the reviewer’s own words before disclosing the brief. A reviewer with only text or stills can flag a wording gap. Leave the full blind viewing pending. If the reviewer already knows the goal, label the result a **self-check**. If playback or a fresh reviewer is unavailable, log the limitation and leave the blind review pending. Continue the authorized edit and review handoff.

Only after saving the unprompted takeaway, ask “What do you remember seeing? What did it mean to you?” Save the answer separately before revealing the goal or showing alternatives. If the object stuck but its meaning did not, check the connection at the reveal. Preserve the original first response and distinguish viewer recall from an editor’s prediction.

Compare the independent takeaway with the intended outcome and the source evidence. Mark **aligned**, **partial** or **different**, with the time where the evidence lands or the thread breaks. Accept a matching idea in different words. If only the post supplies the main point, find a recorded bridge, narrow the promise or identify a missing pickup. Treat the result as editorial evidence. Human approval and measured audience change remain separate.

### Completion evidence

Use the existing assignment and the exact export. Distinguish a story assembly, playable first cut, editorial review, fresh independent review and readiness for approval. Report each completed check separately. Only call the cut ready for approval after required playback, continuity, independent alignment, package and technical checks pass. Keep draft review available when checks are pending. Record actual approval, webhook acceptance, draft creation and verified publication separately. Never infer permission from a status.

For code edits run `python3 scripts/check_review.py PLAN VIDEO` from this skill before claiming readiness. On a native timeline apply the same checks to markers and review evidence. Use existing plan fields or a temporary mapping. No additional tracking system. The checker reads evidence and runs signal checks when export_checks is supplied. It never certifies playback or sends anything.

- Use integer timeline frames in `frames` (duration) and `joins` (all boundaries, including insert returns and split audio cuts). Put evidence in `review` with version, timebase, sha256 of the exact export, source_use, visual_decision, visual_test (“compared” or “no optional layer”) and open_issues (empty only after resolution).
- Mark picture, sound, muted, continuity, meaning, packaging and technical “complete” only for checks actually done. Picture and sound require continuous normal-speed playback. In cuts, give each distinct internal frame one row with frame, visibility, awkwardness, decision and replayed (true after normal-speed playback). For audio_only true use “N/A” visibility. Verify adjacent one-frame boundaries in playback before setting single_frame_verified true on the earlier row. Preserve original grades alongside rechecks. Samples are provisional.
- In blind, keep fresh and full_playback booleans, unaided response, separate picture recall and match. Present one anonymous clip at normal speed to a fresh authorized reviewer, collect the first answer before prompting for recall, then compare with the intended takeaway. No self-grading as independent. Preserve old evidence but invalidate grades and responses for a changed file until rechecked.

### Automated export checks

Follow the [export checks](references/export-checks.md) for each new review file. Compare optional stems against the mix. Check speaking, returning graphics, the final word and end hold in real playback. Keep checks that could not run visible. Verify the receiving file, access and link separately for the agreed platform. Keep all plans, metadata and review evidence private. Publish or change access only with authorization.

### Review the assembly

For a first assembly, use the [Editorial story review](../standalone-clip-editing/SKILL.md#review-the-first-story-assembly-with-a-person). Give the reviewer the proven playable version or exact saved sequence and a small set of specific decisions. Track what they watched and heard separately from export and technical checks. Record decisions and revision requests in the existing review thread. Verify permissions and playback as far as access permits.

## Hand an editable project to an editor or receive it back

- Match the assignment and approved starting cut with the actual project path or collaboration ID, **exact sequence**, duration and a recognizable opening or comparison file. Open it and compare. A different sequence in the correct project is a mismatch. Include the brief, must-keep beats, creative latitude and required dependencies. Give the editor one explicit return destination for the review export, matching editable revision and new assets. Include the agreed first-review date or ask the editor to propose one when confirming first playback.
- Use the verified collaboration route for the recipient's machine. For a standalone handoff include the editable project and identity-matched media or attached proxies. For a shared project pin the published checkpoint and state how linked media is acquired locally. Preserve original links and separate required synchronized audio, fonts/plugins or reusable assets. A low-resolution playback proof is separate from full-resolution producer export.
- Mark **Package ready** once the instructions agree with the assignment, the return and first-review instructions are explicit, and the preparer has checked the exact sequence with linked picture and dialogue in a fresh local extraction or the verified collaboration setup. Mark **Editor started** separately when the editor confirms that the named sequence plays with picture and dialogue on their machine. Send only when authorized and use the agreed channel. On return, match the actual native sequence against the handed-off checkpoint, capture changes and log original source ranges actually used through [Production Records](../production-database/SKILL.md).
- For cross-machine Premiere projects use the [proxy and return procedure](references/return.md).

## Export, deliver and track release

Use the client-approved settings and delivery destinations. For an originals-based master, verify sources and required audio online, export with the intended media settings, and compare the actual master against the approved version. Decode through the end and check beginning, ending, audio, frame size, duration, captions and important joins. Watch and listen to the whole exact export where available. Log decode, sampling, real playback, and approval as separate facts. Recheck the affected range and dependents after a change.

Match deliverables, title, thumbnail, assets, rights and destination to the approved version and promised content. Record delivery only from actual sharing or receipt. Record schedule only with platform, account, scheduled date/time and time zone as observed. Record publication separately after confirming the live URL and expected asset. Route publishing to the authorized owner and use their existing records.
