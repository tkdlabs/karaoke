# Feature 43: Add timestamps to unsynced lyrics in the lyrics editor

## Summary
Let the lyrics editor open plain (unsynced) lyrics and assign timestamps line by
line in anchor mode, creating synced LRC lyrics without leaving the app.

## Motivation
Songs whose lyrics were imported as plain text (`lyrics_plain` only) cannot use
the lyrics editor today because it requires `lyrics_synced`. Users need a way to
play the video, anchor each line at its start time, and save the result as LRC.

## Behaviour
- Editor can open when either synced or plain lyrics exist.
- Synced lyrics keep both modes:
  - **Apply Offset** shifts the selected line and following lines.
  - **Anchor & Next** shifts and advances to the next line.
- Plain lyrics open as untimed lines (`[--:--.--]`) in anchor mode:
  - **Anchor & Next** sets the selected line's timestamp to the current video
    time and advances to the next untimed line.
  - Offset mode is hidden because there are no existing timestamps to shift.
  - When all lines are anchored, the editor saves the generated LRC through
    `PUT /api/songs/{id}/lyrics` (preserving plain lyrics/source), then switches
    to synced mode where offset editing is available.
- Library action shows "Edit Lyrics" for synced songs and "Add Timestamps" for
  plain-only songs.

## Scope
- `components/LyricsEditor.tsx`: accept plain lyrics, untimed line state, anchor
  workflow, conditional offset UI
- `components/SongLibrary.tsx`: open editor for plain lyrics and label action
- No backend API changes (reuses existing `PUT /api/songs/{id}/lyrics`)

## Acceptance Criteria
- [ ] Plain-only lyrics can be opened in the lyrics editor
- [ ] Anchor & Next assigns timestamps and advances through untimed lines
- [ ] Saving when all lines are anchored produces synced LRC and preserves plain lyrics
- [ ] Offset controls only appear once timestamps exist (synced mode)
- [ ] Existing synced lyrics editing behaviour unchanged; build/lint/tests pass
