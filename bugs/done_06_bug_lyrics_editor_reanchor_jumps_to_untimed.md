# Bug 06: Re-anchoring a timestamped line jumps to first untimed line

## Description
While adding timestamps to unsynced lyrics, clicking an already-anchored line and
pressing Enter (or clicking Anchor & Next) to correct its timestamp updates the
line locally but immediately moves the selection to the next untimed line
(wrapping to the first untimed line when needed), scrolling away from the line
being corrected. This makes it look like the selected line was not re-anchored
and prevents repeatedly adjusting the same line.

## Expected
- Anchoring an untimed line keeps the existing sequential behaviour: assign the
  timestamp and advance to the next untimed line.
- Re-anchoring an already-timestamped line while other lines remain untimed
  updates that line's timestamp and keeps the selection on it.
- Once every line has a timestamp, the lyrics are saved as synced LRC as before.

## Fix
In `LyricsEditor.tsx`'s unsynced `handleAnchorAndNext`, detect whether the
selected line already had a timestamp before updating. If so and some lines are
still untimed, return without changing `selectedLineIndex`.
