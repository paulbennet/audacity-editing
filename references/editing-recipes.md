# Editing recipes for songs

How to turn a listener's note ("fade from 6:18", "cut 3:27 to 3:54") into an
edit that sounds intended. Measure first (`scripts/analyze.py`), offer options
as previews when the choice is musical, then build the chosen one in Audacity.

## Contents
1. Reading the request
2. Fade-out
3. Trim silence at the start or end
4. Cut a section (beat-matched)
5. When a cut is still felt: transitions
6. Several edits in one song
7. Versions and re-dos
8. Joining songs into one nonstop file

## 1. Reading the request
- Times are positions in the **original** file, as the listener heard them.
- Check every time against the real length (`verify.py info`). A time past the
  end is a typo: ask, do not guess.
- "Fade out from X" means start at X and end where the music ends. Measure the
  music end (`analyze.py silence`). If X is near the end (within ~15 s of the
  music end) fade to the end. If it is far (the music stays loud for a long
  time after X), ask with options: short fade then remove the rest
  (recommended), long slow fade, or a stated length.
- Ask about ambiguous references once, with concrete options and numbers.

## 2. Fade-out
1. `analyze.py silence FILE` -> music end; `analyze.py levels FILE --start X-5 --end END`.
2. Use **exponential** shape (`AdjustableFade PRESET=ExponentialOut`): it falls
   evenly in dB, so it sounds like a steady fade. A linear fade that ends at the
   file end can still be loud when the music stops (one listener heard "no
   fade": linear reached only about -10 dB at the music end).
3. End the fade where the **music** ends, not at the file end; silence or delete the tail.
4. Look **inside** the fade window for events the ear still catches: a vocal
   jumping an octave, a new phrase, a cymbal. `analyze.py pitch FILE --start
   X --end END` (and `beatmap`). If one appears, end the fade before it,
   ideally in an instrumental gap after the last phrase, and remove the rest.
   Example: a vocal jumped A3 -> A4 at 6:20.5; the fade became 6:16.5-6:20.3
   through the instrumental gap, and the song ended at 6:20.3.
5. Verify: `verify.py levels OUT --at <start> <mid> <end>` -> below about -60 dB at the end.

## 3. Trim silence
- `analyze.py silence FILE` (threshold -50 dB; use -60 for quiet intros).
- Leading digital silence: delete 0 -> (music start - 0.05 s). Keep a few tens
  of ms so the first attack is whole. Delete it **last** (it moves every later time).
- Small lead-ins (< ~0.5 s) are normal; leave them unless asked.
- When songs will be merged, trim both ends consistently; the merge sets the gaps.

## 4. Cut a section (beat-matched)
A cut at arbitrary times removes a fraction of a beat; the groove stumbles even
when the splice is clean. Make the removed length a whole number of bars.

1. `analyze.py beats FILE --start A-30 --end B+30 --near A B` -> tempo, beat
   spacing (sd < 20 ms = steady/programmed), the beats near both points.
2. `analyze.py cutsearch FILE --cut-start A --cut-end B` -> candidates with
   whole beats/bars and a match score (similarity of 8 beats each side).
   Prefer bars (beats % 4 == 0) and 16-bar phrases; prefer points near the
   listener's times.
3. Render 2-4 options with `preview.py cut ... --xfade 0.03..0.05` (always
   include the listener's own points as option 0 for comparison) and let the
   listener choose by ear.
4. In Audacity, cut **15 ms before** each beat (keeps the drum attack after the
   join), with 5 ms fade-out / fade-in at the two splice points, then `delete`.
5. Verify: `verify.py splice OUT --at <join>` (clean) and
   `verify.py beats ORIGINAL OUT --at <join> [--shift <time removed earlier>]`
   (same spacing as the original).

## 5. When a cut is still felt: transitions
A beat-matched cut can still feel wrong when the musical **material** clashes,
for example a drum fill that leads into the removed section, followed by a
quiet part. Map the beats around both points:
`analyze.py beatmap FILE --start A-4 --end A+4` and the same around B. Look for:
drums dropping out (a break), a rise with many hits (a fill), held vocal notes,
and where the next part starts (usually a downbeat after a break).

Options to render as previews and let the listener pick:
- **Earlier/later bar-aligned points** that avoid the fill (`cutsearch` list).
- **Break:** fade the phrase out over the fill (`preview.py break`), pause, and
  start the next part with a short fade-in. Keep (fade + pause) a whole number
  of bars, or the next part lands off the bar.
- **Sustain:** keep the song until just after a held note, cut on the next
  matching beat, and land either in the original's own break before the new
  part or exactly on the new part's downbeat. In one case the listener chose
  "cut after the held note, land on the new part's downbeat" (15 bars removed).

Build the chosen option exactly as previewed (same points, lead and fades).

## 6. Several edits in one song
Apply them from the **end of the song toward the start**: fade-out first, then
later cuts, then earlier cuts, the leading-silence trim last. Every time stays
an original-file time, with no arithmetic. Record each edit in edits.json on the
original timeline; the viewer maps it to the edited timeline itself. For the
listener, also state where each edit lands in the edited file (fade 5:15
becomes 4:48 after a 27 s cut earlier in the song).

## 7. Versions and re-dos
- Never overwrite: before re-exporting, move the previous exports to
  `output/_superseded/<id>-vN/`; save the project as `(edited vN+1).aup3`.
- Redo from the work copy (or open the last good project), not by undo.
- Keep edits.json in step with the current version, then rebuild the viewer
  and the phone page.

## 8. Joining songs into one nonstop file
The listener picks and orders the songs; do not choose for them.
1. Use the FLAC masters (`output/lossless/`), all at the same sample rate.
2. Match loudness: measure each (`audacity_measure_file` or ffmpeg `ebur128`),
   bring them to one target (for example -14 LUFS integrated, true peak below
   -1 dBTP), or ask the listener for a target.
3. Join: choose per boundary a short gap (about 0.5-2 s) or a crossfade (2-6 s
   for songs that end/start softly). Preview the boundaries first
   (`preview.py` on the joined file around each join).
4. Build it in Audacity (tracks placed end-to-start with clip `start`
   positions, or `audacity_import start=<t>`), or with ffmpeg
   `concat`/`acrossfade` for gaps/crossfades; export FLAC + MP3.
5. Add track labels at each song start if the listener wants chapters.
