# Feature 45: Side-by-side lyrics editor layout

## Summary
Redesign the lyrics editor modal so video and lyrics sit side by side on desktop
screens, using nearly the full viewport so low-resolution monitors can show many
lyric lines without entering fullscreen.

## Motivation
The editor was constrained to `max-w-4xl` with a vertical stack (video above
lyrics). On smaller monitors this left only ~1 lyric line visible unless the
browser was made fullscreen.

## Layout changes
- Modal expands to `98vw` / max `1600px` wide and `95vh` tall with minimal padding.
- Desktop (`lg+`) main area is a two-column grid:
  - Left column: video, transport/seek controls, instructions and shortcut legend.
  - Right column: independently scrollable lyrics list with selected-line /
    anchor / offset controls pinned at the bottom.
- Narrow screens keep a stacked layout with a minimum lyrics height.
- Left column scrolls internally if the viewport is very short; lyrics column
  always keeps the remaining height for verses.

## Scope
- `components/LyricsEditor.tsx` only

## Acceptance Criteria
- [ ] On desktop widths (>= 1024px) video and lyrics are side by side
- [ ] Editor uses most of the viewport instead of `max-w-4xl`
- [ ] Lyrics list gets full column height and shows many lines on 1366x768
- [ ] All existing controls, shortcuts, and unsynced anchoring still work
