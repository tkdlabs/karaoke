# Feature 44: Keyboard shortcuts and seek controls in the lyrics editor

## Summary
Add keyboard shortcuts for lyrics editing/playback plus quick transport seek
controls so users do not need the mouse for every line.

## Shortcuts
- `Space` — play / pause (ignores key repeat)
- `ArrowLeft` / `ArrowRight` — seek back / forward 5 seconds
- `Home` — seek to the beginning (0s)
- `Enter` — Anchor & Next (when a line is selected)
- `Shift+Enter` — Apply Offset (synced mode only, when a line is selected)

Shortcuts are ignored while typing in inputs/textareas/selects/contenteditable
elements and when Ctrl/Meta/Alt modifiers are held.

## UI
- Transport row gets **Start**, **−5s**, and **+5s** buttons (with shortcut
  tooltips) alongside Play/Pause.
- Editor footer shows a compact shortcut legend; Shift+Enter is only shown in
  synced mode.

## Scope
- `components/LyricsEditor.tsx` only

## Acceptance Criteria
- [ ] Space toggles playback without scrolling the page or re-triggering repeated keydowns
- [ ] Left/Right seek by ±5s, clamped to video bounds; Home seeks to 0
- [ ] Enter triggers Anchor & Next; Shift+Enter triggers Apply Offset only in synced mode
- [ ] Transport buttons Start/-5s/+5s work with mouse
- [ ] Shortcut hints visible in editor; TypeScript/ESLint/build pass
