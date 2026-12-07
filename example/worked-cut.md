# One worked cut

The viewer is about to glue up a shelf. The thing worth remembering is to dry-fit it while the joint can still be adjusted.

| Edit time | Source A | What carries the beat |
| --- | --- | --- |
| 0–4s | 4–8s | Start on the rocking shelf. We see the problem before hearing the advice. |
| 4–8s | 0–4s | The unopened bottle and “before I open the glue” set up the choice. |
| 8–12s | 12–16s | The hands fitting the pieces are the explanation. Keep the action visible. |
| 12–16s | 16–20s | Hold the corner close-up. The gap closes as the maker corrects it. |
| 16–20s | 20–24s | Pressing the now-steady shelf pays off the opening shot. |

The clamp aside drops out. The source notes support the proposed action match. A real edit would still require listening to the reordered join and checking the change in hand position. No added diagram is needed for this example.

## Try a revision

From the repository root with Python 3.8 or later:

```sh
python3 ai-video-editing/scripts/map_captions.py example/cut.json > preview.vtt
```

Use `py -3` in place of `python3` if that is your Windows Python launcher. The first cue should say “This shelf used to rock” and the last should end at 00:00:20.000. Now remove the second range, `[0, 96]`, from a copy of the plan. Re-run the command on that copy. The glue-bottle line drops out and the last cue ends at 00:00:16.000. If you instead trim a range through a cue, the tool flags the exact source frames for review.
