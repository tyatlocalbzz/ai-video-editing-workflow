# AI video editing workflow

Give your AI a shoot, an audience and a place to start. It can find worthwhile moments, build a source-linked edit plan, and help you and an editor keep working on the same cut. The workflow covers both Premiere Pro and edits built with code. Start at whichever step your project has reached.

## Set it up for your client

Download the full repository or open it in your AI workspace. Ask your AI:

> Read ai-video-editing/SKILL.md and set up the complete ai-video-editing folder for this project. Use our existing client brief to fill in a project-local client profile. Check which media tools and editing applications you can actually use. Run the sample render if the dependencies are available. Tell me where the outputs are and which step we can start with on my footage.

The [workflow map](ai-video-editing/SKILL.md) opens eight production skills. Start at the stage your assignment needs. Set sources, voice, formats, approved graphics, review owners and delivery destinations in [one client profile](ai-video-editing/templates/client-profile.md). Keep the complete folder together when installing or updating. Leave client profiles and actual edits in your own project folder.

For a playable example, [render the practice cut](ai-video-editing/references/tool-guide.md#run-a-neutral-picture-test). For a text-only first run, try the exercise below.

## Try it in five minutes

Download this repository using **Code → Download ZIP** and unzip it. Open the folder in your AI workspace, or attach [the skill](ai-video-editing/SKILL.md), [the editorial notes](ai-video-editing/references/editorial.md) and [the sample transcript](example/source.md) to a chat. Paste this:

> Use the AI video editing skill on the sample transcript. Make a short for someone about to glue up their first shelf. Show me the exact source ranges you would keep, in order, why they belong, and which shot should carry each line. Stop at the paper edit.

Compare the result with [one worked cut](example/worked-cut.md). Another order can work if it delivers the lesson and the source supports it. To see how captions follow a reorder, run the command in the worked cut. The sample is fictional and includes a transcript and shot notes. Working with moving picture requires your own media.

## Use it on your next job

- **In an existing AI workflow**, point your project instructions to the [skill](ai-video-editing/SKILL.md) and keep its folder together. In a host that supports local agent skills, copy the entire `ai-video-editing` folder to its skill directory. You can also use the Markdown files directly in a chat. Attach the linked reference for the stage you need if the chat cannot open local files.
- **Give it a brief.** “Use the video editing workflow. My viewer is ___. They should leave remembering ___. The footage/transcript is ___. The latest editable cut is ___ [or this is a new shoot]. Work in ___ and bring me ___ for review. Keep ___.”
- **Bring your own style.** Supply a finished example, a caption preset or a brand guide if you have one. A transcript is enough for a paper edit. For a Premiere change the operator needs the project, linked media and working control of Premiere. For a coded render they need readable media and a working encoder.
- **Pick up a human revision.** Give the AI the editor’s actual saved revision and the matching review video. Ask it to identify what changed before it applies earlier notes.

| What you have | Start here | What you get back |
| --- | --- | --- |
| A shoot idea or new cards | [Planning and intake](ai-video-editing/references/editorial.md) | Capture brief, verified inventory and gaps |
| Hours of footage or a transcript | [Source review and story](ai-video-editing/references/editorial.md) | Source-linked selects and a paper edit |
| An approved story or an existing timeline | [Premiere or code](ai-video-editing/references/execution.md) | A separate editable revision and matching preview |
| A cut ready for another editor | [Review and handoff](ai-video-editing/references/handoff.md) | A playable version, dependencies and a clear return point |

You’re welcome to use and adapt this material in your own editing workflow.

## Production tools

The kit includes waveform matching, a verified source-package builder, clean and styled portrait and landscape rendering, source-timed overlays, a Premiere caption handoff, and frame comparison. The [tool guide](ai-video-editing/references/tool-guide.md) lists the supported formats, dependencies and commands. The stage skills also work with an editor's existing tools. Use the client's approved font files and treatments when a format already has a look.

To run the media examples in a dedicated Python environment, install Pillow, NumPy and SciPy there (`python -m pip install Pillow numpy scipy`). Install FFmpeg and FFprobe on the host and make both available on PATH. Keep the checkout for the demos if the installed skill directory contains only the skill itself.
