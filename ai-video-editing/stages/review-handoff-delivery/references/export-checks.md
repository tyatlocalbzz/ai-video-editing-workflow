# Export checks

Use a temporary projection of the existing plan. Keep it private. Run from the review skill with Python 3, NumPy, ffmpeg and ffprobe.

```sh
python3 scripts/check_export.py PLAN.json VIDEO.mp4
python3 scripts/check_export.py PLAN.json VIDEO.mp4 DRIVE_METADATA.json EXPECTED_FOLDER_ID
```

The second command compares a fresh Drive readback to the local export and a prior receipt or approved upload target. Keep metadata private. Request id, name, parents, size, sha256Checksum (or md5Checksum), webViewLink and permissions with type, role, emailAddress or id, domain and allowFileDiscovery. Use connector fields id, title, parent_ids, size, sha256_checksum (or md5_checksum), url and permissions. Pass the intended folder ID separately.

Put the expected file id and permissions in `export_checks.drive` under `id` and `permissions`. Use the same permission fields in both views. Set `title` there only for an explicitly accepted name. Record the upload response ID before the independent readback. Preserve the approved audience through authorized changes. Never copy the current sharing state into the expectation to clear a finding. Missing permission data requires a manual check. Verify the intended viewer can open and play the exact link separately. Keep metadata, plans and findings outside the review folder.

For aligned full-length tracks, append `--dialogue voice.wav --music music.wav` to either checker. Confirm the same start, duration and mix revision. A match on a track means a similar wave near the same join. Inspect the actual words. Both stems matching keeps the dialogue warning. Without both stems, repeats stay unclassified. Summary groups retain all frames in the JSON findings. Missing independent spoken intervals means timing is unverified, even when burned-in captions match the cue file.

Use integer, end-exclusive frames on the final constant frame rate timeline. Use the exact rate, such as "30000/1001". Example only.

```json
{
  "frames": 600, "joins": [300],
  "export_checks": {
    "fps": 30, "expect_hook": true,
    "sources": [["camera-original",110,410],["camera-original",900,1200]],
    "safe": [50,180,990,1590],
    "protect": [{"in":0,"out":100,"box":[200,500,600,800]}],
    "cues": [
      {"kind":"hook","in":0,"out":450,"box":[80,210,910,320]},
      {"kind":"speech","in":50,"out":95,"spoken":[51,95],"box":[100,900,960,1000]}
    ]
  }
}
```

- Include all picture and sound boundaries, insert returns and split edits. Supply visible source ranges in each original’s clock. Resolve aliases, proxies and nested edits first. Inspect matches, deliberate callbacks and alternate angles in context.
- Derive cues from actual render inputs. Use an empty list only for no text. Split repositioned hooks into adjacent intervals. Use expect_hook=false when no hook was planned. Set hook_seconds to match the agreed hook duration. For an entrance fade set hook_start_frame to the first fully readable frame. Measure fully readable intervals and keep fades outside them. Compare speech with independent spoken frame ranges, never copies of cue times. Set tolerance in frames if the two-frame diagnostic is too strict for the intentional reading hold.
- Use measured text bounds in output pixels, left/top/right/bottom. Supply a safe rectangle for the platform or override it on a cue for the speaker panel. Protect known faces and action with timed boxes. Recheck movement, contrast and actual baked text at phone size. Missing bounds and missing speech references require a manual check.
- Signal checks sample the last two seconds of picture and analyze the first audio stream in mono. Use silent=true only for intentionally absent audio. Review flags for nearby repeated audio, clicks and fading. Natural quiet, rhythmic sounds and intentional edits can trigger them. Listen to all channels and joins. These checks cannot prove sync, meaning, caption accuracy or continuous playback.
- Exit 0 means no automated findings in the supplied scope. Exit 1 includes review items or a failed run. Diagnose tool errors separately. Keep unresolved items in the existing review record. Include export_checks in new plans so check_review.py reruns the scan before approval review. For a finding resolved through direct review, record its exact message and a specific explanation in review.resolved_findings for that file hash only. Fix errors and rerender when needed. Keep legacy plans usable.
