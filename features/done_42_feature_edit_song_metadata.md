# Feature 42: Edit song metadata (title/artist)

## Summary
Allow editing a song's title and artist from the admin web frontend.

## Motivation
Titles and artists from YouTube searches or manual imports can be wrong or
noisy. Admins should be able to correct display metadata without deleting and
reimporting the song (which would discard lyrics, stems, variants, and exports).

## Scope
- Backend: `PUT /api/songs/{id}/metadata` accepting `{title, artist}`. Trims
  values, rejects an empty title, allows clearing the artist, and returns the
  updated song. Registered on `write_router` so it is unavailable in
  `SERVE_MODE` like other admin writes.
- Shared types + API client: `UpdateSongMetadataRequest` and
  `updateSongMetadata()`.
- Frontend: "Edit Info" action on each library card opens a small modal to
  edit title and artist; saving refreshes the library.
- No changes to audio files, lyrics, thumbnails, or processing pipelines.

## Acceptance Criteria
- [ ] Editing title/artist persists to SQLite and updates the library card
- [ ] Empty/whitespace-only title is rejected; artist can be cleared
- [ ] Missing song returns 404; endpoint is blocked in serve mode
- [ ] New backend tests pass, plus frontend lint/build
