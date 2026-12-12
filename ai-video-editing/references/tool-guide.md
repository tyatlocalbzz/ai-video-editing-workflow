# Production tools

Use tools from the complete skill folder. For command examples below, start at the repository root. Use Python 3.10+, FFmpeg and FFprobe on PATH. The portrait and caption renderers need Pillow. Waveform matching also uses NumPy and SciPy. Install optional Python packages in a project virtual environment. Basic planning, editorial review and the subtitle mapper have no media-tool dependency.

Use the host’s [video and audio understanding](../stages/footage-understanding/SKILL.md#examine-the-recording-directly) for editorial review. Test with an authorized short passage. Verify both a visible change and an audible event before relying on joint review. Use [the decision log](../stages/production-database/SKILL.md#editing-decisions) to record results and gaps.

| Need | Tool and operating limits |
| --- | --- |
| Match a camera and separate recorder | [Shoot audio](../stages/footage-ingest/scripts/shoot_audio.py) accepts a camera/recorder inventory and a new job directory. Start with `--match-only`. Inspect the anchors and unresolved matches. The remux path verifies packet and decoded sample hashes and preserves separate originals. |
| Produce the source handoff | [Source package builder](../stages/footage-ingest/references/intake.md) works from verified identities, existing timed transcripts, speaker evidence and sync receipts. Use the client's transcription service first. |
| Render a portrait story in one encode | [Portrait renderer](../tools/portrait/render.py) produces a clean or styled 720×1280 or 1080×1920 MP4 from one source with sound. Plan ranges and cues are on its normalized 30 fps clock. A hook is optional. Use two short lines when selecting the stepped hook and asterisks for approved spoken emphasis. An artwork cue can reveal a cleared PNG, or a two-row comparison can reveal progress values in sync. |
| Hand editable captions to Premiere | [Caption handoff](../tools/caption-handoff/render.py) writes a video-only ProRes 4444 overlay, its editable cue JSON and placement timecode. This preset is portrait 1080×1920 at 30 fps non-drop. Edit the cues and rebuild the overlay when the dialogue moves. |
| Apply a quiet lower third or prompt | [Glass overlay](../tools/glass/scripts/apply_glass.py) processes RGB picture or float PCM for optional sound. Give each cue an id, a kind (`lower_third` or `prompt`), text and start/end seconds. Optional role text appears under the name. Use this only if it fits the client's visual language. |
| Verify visual changes | [Frame pairs](../tools/review/frame_pairs.py) compares chosen moments. [Exact frames](../tools/review/verify_exact_frames.py) compares decoded picture and presentation times for parity. Check audio and listen separately. |
| Check the outgoing editor note | [Handoff checker](../tools/handoff/check_starting_sequence.py) checks the explicit sequence, project and return instructions. Keep recipient playback separate. |

## Run a neutral picture test

From the repository root, run:

~~~sh
python example/try_render.py my-first-edit
~~~

Open `my-first-edit/styled.mp4` and `clean.mp4`. The generated pattern and tone make this a technical fixture. Open the plan beside them. Change a retained range or remove the hook, save the plan under a new name in the same folder, and render a new version:

~~~sh
python ai-video-editing/tools/portrait/render.py my-first-edit/revision.json my-first-edit/v002.mp4
~~~

For a client job, supply clean source footage with audio, subject-appropriate crop, reviewed phrases and an approved design. The plan can set `caption_size`, `caption_baseline`, `accent` for the progress comparison, and `crop_center_x`. For other formats use the client's native sequence or renderer. To build the Premiere overlay sample:

~~~sh
python ai-video-editing/tools/caption-handoff/render.py ai-video-editing/tools/caption-handoff/starter-cues.json caption-delivery-v001
~~~

Keep the editable project, plan and media dependencies beside the review export. Native Premiere operations still require a working installation and a supported control route on that editor's machine.

## Render a landscape dialogue cut

The [landscape exporter](../tools/landscape/render.py) creates a 1280×720 review from one 16:9 source with sound. Match the plan's frame rate to the actual constant-frame-rate source. Retained spans use elapsed seconds. Source word intervals and coverage use frames. The export keeps a single picture encode, duration-preserving dialogue blends, optional full-frame inserts and editable caption cues. Review each new join by ear.

~~~sh
python ai-video-editing/tools/landscape/render.py --source source.mp4 --plan example/landscape-plan.json --words example/landscape-words.json --cues cues-v001.json --output review-v001.mp4
~~~

Use the two example JSON files with a generated 30 fps, five-second landscape test source. Supply real ranges and reviewed word timings on your own footage. Use `--clean` in place of the words and cues arguments for a clean version. Copy the style JSON into the client project and pass `--style` to adjust phrase length, baseline or emphasis. The landscape renderer uses NumPy and Pillow.

The portrait, landscape and Premiere overlay paths share the same phrase-caption renderer. To use another client's typefaces, set `VIDEO_CAPTION_FONT_REGULAR`, `VIDEO_CAPTION_FONT_HEAVY` and `VIDEO_CAPTION_FONT_ITALIC` to their licensed font files for that job. Check the actual crop and line breaks after changing type. The stepped hook uses its own bundled Inter treatment.
