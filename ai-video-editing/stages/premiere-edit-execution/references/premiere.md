# Native Premiere execution

Turn the current instruction or approved edit plan into a saved, editable Premiere sequence. Use the existing assignment as the handoff. The same agent can decide and execute within one request when both are in scope.

## Resolve the requested change

Identify the saved project path and exact sequence, source or sequence clock, intended changes, and constraints that affect the operation. Recover missing technical details from the project or source evidence. For a decision the user has delegated about meaning, story, pacing, or source choice, apply [Editorial](../../standalone-clip-editing/SKILL.md) within that scope, then resume execution. Bring consequential editorial choices outside the assignment back for a decision. Continue work that is independent of the open choice.

## Choose the execution method

Use the verified native panel, Premiere UI procedure, or supported interchange path that fits the installation and operation. Use Premiere or a read-only project audit to verify saved state. Match the documented Premiere build, OS, workspace, and shortcut preset before using local shortcuts. A missing panel or unavailable shortcut calls for checking the app's current controls and choosing another supported path.

For a precise seek, use a verified guarded timecode panel when available. Pin the intended project and sequence, stop playback, enter the timecode in the displayed format, and confirm the displayed destination. With the native UI, identify the intended Timeline or Program Monitor timecode control from the live accessibility tree or screenshot, verify focus before entering the value, and confirm the displayed destination after committing it. Record the exact control and shortcut only after they work on that installation.

## Verify the active edit and playback

- **Confirm the active edit.** Match the full saved project path and exact sequence name before editing, seeking, checking playback, or saving. Recheck after switching projects, sequences, or workspaces, or when focus returns from a panel or dialog. Saved copies can share sequence names and Premiere IDs. Confirm the intended Timeline or Program Monitor has focus before using transport keys.
- **Read back precise seeks.** Use the sequence's displayed timecode format. After seeking, read back the actual Timeline or Program Monitor frame and compare it with the intended frame before proceeding. If either the active edit or frame differs, resolve the mismatch first.
- **Report audio evidence separately.** Timeline inspection checks clip placement, mute and solo states, and configured routing. Play the passage and observe the master meter to verify signal reaches the mix. Listen to verify the audible source, sync, levels, and joins. Record which checks ran and any listening limitation.

## Make and verify a timeline change

For a trim, ripple, placement or other edit, establish the expected result first. Identify affected tracks and linked items, source patches, targeting, locks and sync locks as applicable. For a ripple, note the expected duration change and which downstream dialogue, captions, graphics and markers should shift. Use the verified native operation for the current scope, then compare the resulting boundaries, source ranges, timing and tracks with the plan before continuing.

If focus, target or result is wrong, stop additional edits. If you know the last operation caused the change, undo it and confirm the expected earlier state. If the state is uncertain, inspect the sequence and use a verified checkpoint or a disposable copy for diagnosis. Record what was restored and what still needs work.

Save and verify the exact sequence. For a returned or revised edit, compare actual placements with the selected checkpoint. When export is in scope, use the project's established export and review route. Record the saved sequence, actual changed ranges, verification method and any gaps in playback, media or export checks. Use the existing production record where the assignment calls for it.


## Start chronology-sensitive Premiere edits with synced sources

For a new documentary, event or other chronology-sensitive edit in Premiere, make **Synced Sources** the first sequence. Reuse a verified equivalent when available. A single-camera edit with verified embedded audio can start from the source clip. Respect pre-Premiere review boundaries and resume an existing story revision from its current sequence.

1. **Establish the source clock.** Place full original recorder clips on separate, named mic or channel tracks. Use the recorder's embedded sample reference to position split WAVs when it is present and consistent. Use verified shared timecode or a verified sync map across devices. Otherwise confirm offsets against scratch audio or visible anchors in multiple separated windows, including near both ends of long takes to check for drift. Preserve real gaps and overlaps. Record how sequence time maps back to the reference recording.
2. **Place picture and flag estimates.** Use named camera or angle tracks. Mark a placement **Estimated sync** in both the timeline and placement notes when it relies on calibrated device timestamps alone or the waveform or visual evidence is weak, conflicting, or too sparse to verify. Record the method and uncertainty. Recheck estimates before using them for lips, reactions, or a specific action. Keep clips with no defensible placement in an unsynced bin. Leave camera gaps visible and mark key dialogue and actions. Keep scratch and alternate mics accessible, with redundant audio muted by default.
3. **Verify what Premiere saved.** Keep the original source path or ID, track, source in/out, sequence start/end and sync status in the placement map. A supported interchange import can place a large batch. Save the native project, then read back the saved sequence using Premiere or a read-only project audit. Compare actual tracks, clip counts, original paths and link status, source ranges and frame positions against the map. Check intended gaps, markers and track mute states. For an existing edit, compare the saved story placements with the pre-change checkpoint. Resolve import or relink discrepancies before handoff.
4. **Spot-check playback before handoff.** In the exact saved project, play at normal speed across a representative synced dialogue or action anchor, an audio-only gap if present, and a recorder join or late anchor on longer timelines. Check picture, the intended mic, and audible sync or doubling using [the execution playback checks](#verify-the-active-edit-and-playback). Record sample locations, remaining estimates and any checks you could not complete. Give the recipient the exact project and sequence names and a useful marker to start from.

### Audition cleanup for noisy dialogue

- Try Adobe Podcast Enhance Speech for background noise or room echo that competes with usable speech. Choose the best synced original mic first. When cloud processing is authorized, send an audio-only WAV of the affected dialogue with usable handles. Keep the original and download the enhancement separately. Address missing or clipped words and source-sync issues in the edit.
- In Premiere, align the enhanced and original audio to the same picture on separate tracks. Measure integrated LUFS over the same spoken range with one version audible at a time and the same mixer routing. Adjust the enhanced clip's gain by the loudness difference, then remeasure and check peaks. Alternate the mute buttons and replay the same words at the same listening volume. Use the take that preserves the speaker's words, consonants, breaths, and natural voice. Check the choice in the full mix.
- Verify matching boundaries and compare waveform anchors near the start, middle, and end. Check visible speech and nearby edits at normal speed. If offsets vary, resolve the timing before using the audio. Keep the original accessible and link both comparison clips to picture when they need to trim together. Record the settings, chosen take, and checks actually completed.

## Record an operation you verify

Record its objective, expected timeline result, required project and track state, live focus/navigation, exact command, readback and recovery. Include the Premiere build, OS, workspace or shortcuts used, and the observed result. Label a trial separately from a repeatable procedure. Use the app's supported controls or interchange when the local shortcut or panel cannot be verified.
