# Driving Audacity through the MCP server

Tool names below are the server's (`audacity_*`); some agents prefix them
(`mcp__audacity__audacity_status`). Load the schemas you need in one batch.

## Contents
1. Rules that prevent most failures
2. Session lifecycle (fresh project, dialogs, launch)
3. Per-song recipe (tool sequence)
4. Tool notes
5. Timelines and offsets
6. When something goes wrong

## 1. Rules that prevent most failures
- **One call at a time.** The pipe is a single queue to one Audacity window.
  Parallel calls race; if one fails, the rest run against the wrong state.
- **One agent at a time** on the pipe.
- **Scripted effects have no undo entry.** Save a project (or rely on a clean
  re-import of the work copy) before destructive work; to redo, start again
  from the work copy, never "undo" blindly.
- **Never edit originals.** Import the work copy from `init_project.py`.
- **Never replay an edit automatically** after a timeout: inspect first.
- **Set the project rate** to the source rate (`SetProject Rate=48000` for
  48 kHz sources) before exporting, or Audacity resamples to its 44.1 kHz default.
- **Save to new paths.** `audacity_project save` refuses an existing file (it
  would open a blocking "overwrite?" dialog). Use versioned names.

## 2. Session lifecycle
```
audacity_status                         -> running? tracks?
audacity_fresh backupTo=<new .aup3>     -> empty project (Windows restarts Audacity;
                                           on macOS/Linux save + quit Audacity yourself)
  if "blocking startup dialog":
    audacity_dialogs                    -> look: usually "Automatic Crash Recovery"
    audacity_recover reconnect=false    -> entries listed; check they are empty leftovers
    audacity_dialogs close=true         -> Skip
    audacity_launch                     -> attach to the running Audacity
audacity_status                         -> tracks: []
```
The crash-recovery dialog after `audacity_fresh` is expected: the restart leaves
the previous empty session behind. Before skipping, confirm the listed entries
hold no project (`audacity_recover` lists them; an `.aup3unsaved` with an
empty `project` table is safe). With Audacity stopped,
`audacity_recover discardRecovery=true` clears stale entries (files are kept).
`backupTo` must be a new path each time.

## 3. Per-song recipe
```
audacity_import file=<work copy> name="<id> - <title>"
audacity_command SetProject {Rate: 48000}        # source rate
audacity_status                                   # note the exact end time
# edits from the END of the song toward the START (original-file times stay valid):
audacity_select track=0 start=<fade start> end=<fade end>
audacity_command AdjustableFade {PRESET: "ExponentialOut"}
audacity_edit action=silence track=0 start=<music end> end=<track end>   # clean tail, optional
audacity_edit action=delete  track=0 start=<after fade> end=<track end>  # or trim the tail away
audacity_fade track=0 direction=out start=<cut A - 0.005> end=<cut A>     # 5 ms splice fades
audacity_fade track=0 direction=in  start=<cut B> end=<cut B + 0.005>
audacity_edit action=delete track=0 start=<cut A> end=<cut B>            # closes the gap
audacity_edit action=delete track=0 start=0 end=<lead-in end>            # leading silence last
audacity_status                                   # end time = expected length?
audacity_project action=save file=output/projects/<id> - <title> (edited vN).aup3
audacity_export file=output/lossless/<id> - <title> (edited).flac
```
Then encode the listening copy with ffmpeg (the MCP export has no bitrate option):
`ffmpeg -i "<flac>" -c:a libmp3lame -b:a 320k "output/<id> - <title> (edited).mp3"`.

To change only the start of a finished version, open its project instead of
redoing everything: `audacity_fresh` -> `audacity_project open` -> `SetProject Rate`
-> edit -> save as `(edited vN+1)`.

## 4. Tool notes
| Tool | Notes |
|---|---|
| `audacity_status` | tracks with start/end; cheapest "is it alive" check |
| `audacity_project_info` | also active project paths and the real render rate |
| `audacity_import` | `start` places the clip; name it `<id> - <title>` |
| `audacity_select` | needed before `audacity_command` effects (they act on the selection) |
| `audacity_command` | catalogue effects; `audacity_describe <name>` lists parameters. `AdjustableFade` presets: LinearIn/Out, ExponentialIn/Out, LogarithmicIn/Out, RoundedIn/Out, CosineIn/Out, SCurveIn/Out |
| `audacity_fade` | linear FadeIn/FadeOut on a range; use for tiny splice fades |
| `audacity_edit` | `delete` closes the gap; `split_delete` keeps timing (leaves a hole); `silence` keeps length |
| `audacity_export` | format from extension (.wav .flac .mp3 .ogg); exports the rendered mix |
| `audacity_project` | `open` into an empty project; `save` to a NEW path only |
| `audacity_measure_file` | peak/RMS/LUFS of a file (LUFS/true peak need ffmpeg+ffprobe) |
| `audacity_dialogs` / `audacity_recover` | see section 6 |

Nyquist prompt, macros, preferences and similar commands are deliberately
blocked by the server.

## 5. Timelines and offsets
- Audacity removes the MP3 encoder delay, so its time is ~20-50 ms earlier
  than ffmpeg/librosa time for the same MP3 (for example the file starts at
  0.023 s in ffmpeg). Beat-level and phrase-level choices are unaffected; for
  sample-exact checks measure the exported FLAC.
- All times in edits.json and in conversation with the user are the
  ORIGINAL file's times. Editing from the end toward the start keeps them
  valid inside Audacity without recalculation.

## 6. When something goes wrong
| Symptom | Do |
|---|---|
| tool timeout | `audacity_dialogs` (a modal dialog blocks the pipe); close it; `audacity_status`; check the edit state before any retry |
| "pipe not reachable (ENOENT)" | Audacity is not running or restarting: `audacity_launch` (handle dialogs first) |
| "needs exactly one running Audacity" | it is closed: `audacity_launch` |
| wrong result after an effect | there is no undo: re-import the work copy (or open the last saved project) and redo |
| project file looks changed after edits | Audacity autosaves into the open .aup3; save versions to new paths and treat the opened one as read-only by convention |
