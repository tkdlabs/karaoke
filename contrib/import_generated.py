#!/usr/bin/env python3
"""Import pipeline-generated karaoke videos into the karaoke app.

This is a companion script, deliberately kept out of the backend API. It reads
the karaoke-mv pipeline's sidecars/state, copies the finished clean video and
its already-separated stems into the app's data directory, imports the synced
lyrics, and then asks the app's own bulk variants endpoint to generate the
usual 7-pitch x 3-vocal (0/25/100) variants.

Typical usage (run on the machine that hosts the backend):

    python3 contrib/import_generated.py --dry-run
    python3 contrib/import_generated.py --apply

Only songs whose pipeline state has synced lyrics and generated media are
imported. Instrumental tracks without lyrics are skipped. Re-running the
script is safe: completed copies/rows are left alone and only missing files
or outstanding variants are processed.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_SOURCE = "/media/nas/MusicVideosKaraoke"
DEFAULT_DATA_DIR = os.environ.get(
    "DATA_DIR", "/home/tom/deployments/karaoke/data"
)
DEFAULT_API_URL = "http://127.0.0.1:8001"

LRC_TIMESTAMP_RE = re.compile(r"\[[0-9]{1,2}:[0-9]{2}(?:\.[0-9]{1,3})?\]")


# ── Data structures ───────────────────────────────────────────────────────────


@dataclass
class Candidate:
  song_id: str
  sidecar: Path | None
  state_path: Path | None
  clean_video: Path
  vocals: Path
  instrumental: Path
  title: str
  artist: str
  album: str | None
  year: str | None
  duration: float
  lyrics_synced: str
  lyrics_plain: str | None
  lyrics_source: str | None
  created_at: str | None = None


@dataclass
class Outcome:
  imported: list[str] = field(default_factory=list)
  existing: list[str] = field(default_factory=list)
  skipped: list[tuple[str, str]] = field(default_factory=list)
  failed: list[tuple[str, str]] = field(default_factory=list)
  variant_ids: list[str] = field(default_factory=list)


# ── Helpers ───────────────────────────────────────────────────────────────────


def now_iso() -> str:
  return datetime.now(timezone.utc).isoformat()


def read_json(path: Path) -> dict | None:
  try:
    with path.open("r", encoding="utf-8") as fh:
      data = json.load(fh)
    return data if isinstance(data, dict) else None
  except (OSError, ValueError):
    return None


def resolve_under(root: Path, rel: str | None) -> Path | None:
  if not rel:
    return None
  path = Path(rel)
  if not path.is_absolute():
    path = root / path
  try:
    path.resolve().relative_to(root.resolve())
  except ValueError:
    # Outside the source root: reject, this is not pipeline media.
    return None
  return path


def derive_plain(synced: str) -> str:
  lines = []
  for line in synced.splitlines():
    text = LRC_TIMESTAMP_RE.sub("", line).strip()
    if text:
      lines.append(text)
  return "\n".join(lines)


def human_size(num: float) -> str:
  for unit in ("B", "KiB", "MiB", "GiB"):
    if num < 1024 or unit == "GiB":
      return f"{num:.1f} {unit}"
    num /= 1024
  return f"{num:.1f} GiB"


def ffprobe_duration(path: Path) -> float:
  try:
    result = subprocess.run(
      [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(path),
      ],
      capture_output=True,
      text=True,
      timeout=30,
    )
    if result.returncode == 0:
      return float(result.stdout.strip())
  except (OSError, ValueError, subprocess.SubprocessError):
    pass
  return 0.0


def make_thumbnail(video: Path, out: Path, duration: float) -> None:
  """Grab a frame ~20% into the video. Writes via a temporary file."""
  stamp = max(1.0, duration * 0.2) if duration > 0 else 1.0
  tmp = out.with_suffix(".tmp.jpg")
  cmd = [
    "ffmpeg",
    "-loglevel",
    "error",
    "-y",
    "-ss",
    f"{stamp:.3f}",
    "-i",
    str(video),
    "-frames:v",
    "1",
    "-vf",
    "scale=640:-2",
    "-q:v",
    "3",
    str(tmp),
  ]
  result = subprocess.run(cmd, capture_output=True, timeout=120)
  if result.returncode != 0 or not tmp.exists() or tmp.stat().st_size == 0:
    tmp.unlink(missing_ok=True)
    raise RuntimeError(
      f"thumbnail extraction failed: {result.stderr.decode(errors='replace')[-300:]}"
    )
  tmp.replace(out)


def copy_if_needed(src: Path, dst: Path) -> bool:
  """Copy src to dst atomically unless an identical-size copy already exists."""
  if dst.exists() and dst.stat().st_size == src.stat().st_size:
    return False
  dst.parent.mkdir(parents=True, exist_ok=True)
  tmp = dst.with_name(dst.name + ".part")
  try:
    shutil.copy2(src, tmp)
    tmp.replace(dst)
  finally:
    tmp.unlink(missing_ok=True)
  return True


# ── Candidate discovery ───────────────────────────────────────────────────────


def candidate_from_json(
  root: Path,
  *,
  sidecar_path: Path | None,
  state_path: Path | None,
  sidecar: dict | None,
  state: dict | None,
) -> tuple[Candidate | None, str]:
  sidecar = sidecar or {}
  state = state or {}
  outputs = state.get("outputs_json") if isinstance(state.get("outputs_json"), dict) else {}
  stem_info = state.get("stems_json") if isinstance(state.get("stems_json"), dict) else {}
  enriched = state.get("enriched_json") if isinstance(state.get("enriched_json"), dict) else {}
  lyrics = enriched.get("lyrics") if isinstance(enriched.get("lyrics"), dict) else {}

  song_id = sidecar.get("song_id") or state.get("id")
  if not song_id and sidecar_path is not None:
    song_id = sidecar_path.name.split(" ")[0] or None
  if not song_id:
    return None, "no song id"

  generated = bool(sidecar.get("generated") or outputs.get("generated"))
  if not generated:
    return None, "not a generated video"

  clean_rel = sidecar.get("clean") or outputs.get("clean")
  clean_video = resolve_under(root, clean_rel)
  if clean_video is None or not clean_video.is_file():
    return None, "clean video missing"

  vocals = resolve_under(root, stem_info.get("vocals"))
  instrumental = resolve_under(root, stem_info.get("instrumental"))
  if vocals is None or not vocals.is_file():
    return None, "pipeline vocals stem missing"
  if instrumental is None or not instrumental.is_file():
    return None, "pipeline instrumental stem missing"

  synced = (lyrics.get("synced") or "").strip()
  if not synced:
    return None, "no synced lyrics (instrumental track)"

  plain = (lyrics.get("plain") or "").strip() or derive_plain(synced)
  lyrics_source = lyrics.get("source") or sidecar.get("lyrics_source") or "generated-pipeline"
  duration = outputs.get("duration") or sidecar.get("duration") or 0.0
  try:
    duration = float(duration)
  except (TypeError, ValueError):
    duration = 0.0
  if duration <= 0:
    duration = ffprobe_duration(clean_video)

  title = sidecar.get("title") or state.get("title")
  artist = sidecar.get("artist") or state.get("artist")
  if not title or not artist:
    return None, "missing title/artist metadata"

  if state_path is None:
    rel_state = sidecar.get("state")
    state_path = resolve_under(root, rel_state) if rel_state else None
    if state_path is None:
      state_path = root / ".karaoke-mv" / "songs" / f"{song_id}.json"

  return (
    Candidate(
      song_id=song_id,
      sidecar=sidecar_path,
      state_path=state_path,
      clean_video=clean_video,
      vocals=vocals,
      instrumental=instrumental,
      title=title,
      artist=artist,
      album=sidecar.get("album") or state.get("album"),
      year=sidecar.get("year") or state.get("year"),
      duration=duration,
      lyrics_synced=synced,
      lyrics_plain=plain or None,
      lyrics_source=lyrics_source,
      created_at=sidecar.get("created_at") or outputs.get("created_at"),
    ),
    "",
  )


def discover(source: Path, song_ids: set[str] | None) -> tuple[list[Candidate], list[tuple[str, str]]]:
  """Return (candidates, skip reasons). Reads sidecars first, then state files."""
  candidates: dict[str, Candidate] = {}
  skipped: list[tuple[str, str]] = []

  # 1. Sidecars next to the rendered videos are the primary index.
  for sidecar_path in sorted(source.rglob("*.generated.json")):
    sidecar = read_json(sidecar_path)
    if sidecar is None:
      skipped.append((str(sidecar_path), "unreadable sidecar"))
      continue
    sid = sidecar.get("song_id")
    if song_ids and sid not in song_ids:
      continue
    rel_state = sidecar.get("state")
    state_path = resolve_under(source, rel_state) if rel_state else None
    state = read_json(state_path) if state_path else None
    candidate, reason = candidate_from_json(
      source,
      sidecar_path=sidecar_path,
      state_path=state_path,
      sidecar=sidecar,
      state=state,
    )
    if candidate is None:
      skipped.append((sid or sidecar_path.name, reason))
    else:
      candidates[candidate.song_id] = candidate

  # 2. Fall back to pipeline state for generated outputs without a sidecar.
  state_dir = source / ".karaoke-mv" / "songs"
  if state_dir.is_dir():
    for state_path in sorted(state_dir.glob("*.json")):
      sid = state_path.stem
      if sid in candidates:
        continue
      if song_ids and sid not in song_ids:
        continue
      state = read_json(state_path)
      if not state:
        continue
      outputs = state.get("outputs_json") if isinstance(state.get("outputs_json"), dict) else {}
      if not outputs.get("generated") or not outputs.get("clean"):
        if song_ids and sid in song_ids:
          _, reason = candidate_from_json(
            source,
            sidecar_path=None,
            state_path=state_path,
            sidecar=None,
            state=state,
          )
          skipped.append((sid, reason))
        continue
      sidecar_path = None
      rel_sidecar = outputs.get("sidecar")
      if rel_sidecar:
        maybe = resolve_under(source, rel_sidecar)
        if maybe is not None and maybe.is_file():
          sidecar_path = maybe
      sidecar = read_json(sidecar_path) if sidecar_path else None
      candidate, reason = candidate_from_json(
        source,
        sidecar_path=sidecar_path,
        state_path=state_path,
        sidecar=sidecar,
        state=state,
      )
      if candidate is None:
        skipped.append((sid, reason))
      else:
        candidates[candidate.song_id] = candidate

  return list(candidates.values()), skipped


# ── Database ──────────────────────────────────────────────────────────────────


def db_connect(db_path: Path) -> sqlite3.Connection:
  if not db_path.is_file():
    raise RuntimeError(f"database not found: {db_path} (is the backend installed?)")
  conn = sqlite3.connect(str(db_path), timeout=60)
  conn.row_factory = sqlite3.Row
  conn.execute("PRAGMA journal_mode=WAL")
  cols = {row["name"] for row in conn.execute("PRAGMA table_info(songs)")}
  if "generated" not in cols:
    conn.close()
    raise RuntimeError(
      "songs.generated column is missing. Restart the karaoke backend once so "
      "db._migrate can add it, then re-run this script."
    )
  return conn


def get_song_row(conn: sqlite3.Connection, song_id: str) -> dict | None:
  row = conn.execute("SELECT * FROM songs WHERE id = ?", (song_id,)).fetchone()
  return dict(row) if row else None


def write_song_row(
  conn: sqlite3.Connection, candidate: Candidate, paths: "ImportPaths"
) -> tuple[dict, bool]:
  """Insert or refresh the importer-owned fields. Returns (row, created)."""
  now = now_iso()
  row = get_song_row(conn, candidate.song_id)
  values = {
    "title": candidate.title,
    "artist": candidate.artist,
    "duration": candidate.duration,
    "source_url": f"generated:{candidate.song_id}",
    "video_filename": paths.video.name,
    "thumbnail_url": None,
    "generated": 1,
    "status": "ready",
    "error_message": None,
    "lyrics_synced": candidate.lyrics_synced,
    "lyrics_plain": candidate.lyrics_plain,
    "lyrics_source": candidate.lyrics_source,
    "vocals_filename": paths.vocals.name,
    "instrumental_filename": paths.instrumental.name,
    "stems_status": "ready",
    "stems_error": None,
    "updated_at": now,
  }
  if row is None:
    payload = {"id": candidate.song_id, **values, "variants_status": None, "created_at": now}
    cols = ", ".join(payload)
    marks = ", ".join("?" for _ in payload)
    conn.execute(f"INSERT INTO songs ({cols}) VALUES ({marks})", list(payload.values()))
    conn.commit()
    return get_song_row(conn, candidate.song_id) or payload, True

  assignments = ", ".join(f"{key} = ?" for key in values)
  conn.execute(
    f"UPDATE songs SET {assignments} WHERE id = ?",
    [*values.values(), candidate.song_id],
  )
  conn.commit()
  return get_song_row(conn, candidate.song_id) or row, False


@dataclass
class ImportPaths:
  video: Path
  vocals: Path
  instrumental: Path
  thumbnail: Path


def target_paths(data_dir: Path, song_id: str) -> ImportPaths:
  return ImportPaths(
    video=data_dir / "videos" / f"{song_id}.mp4",
    vocals=data_dir / "audio" / f"{song_id}_vocals.mp3",
    instrumental=data_dir / "audio" / f"{song_id}_instrumental.mp3",
    thumbnail=data_dir / "thumbnails" / f"{song_id}.jpg",
  )


# ── HTTP / variants ───────────────────────────────────────────────────────────


def api_request(api_url: str, method: str, path: str, payload: dict | None = None) -> dict:
  body = None
  headers = {}
  if payload is not None:
    body = json.dumps(payload).encode()
    headers["Content-Type"] = "application/json"
  req = urllib.request.Request(api_url.rstrip("/") + path, data=body, headers=headers, method=method)
  try:
    with urllib.request.urlopen(req, timeout=60) as resp:
      raw = resp.read()
  except urllib.error.HTTPError as exc:
    detail = exc.read().decode(errors="replace")[:500]
    raise RuntimeError(f"{method} {path} -> HTTP {exc.code}: {detail}") from exc
  except urllib.error.URLError as exc:
    raise RuntimeError(f"{method} {path} failed: {exc.reason}") from exc
  return json.loads(raw) if raw else {}


def bulk_status(api_url: str) -> dict:
  return api_request(api_url, "GET", "/api/bulk/status")


def wait_for_idle(api_url: str, timeout: float = 3600) -> None:
  deadline = time.monotonic() + timeout
  announced = False
  while True:
    status = bulk_status(api_url)
    if not status.get("active"):
      return
    if not announced:
      print(
        f"  waiting for an existing bulk operation to finish: "
        f"{status.get('operation_type')} {status.get('completed')}/{status.get('total')}"
      )
      announced = True
    if time.monotonic() >= deadline:
      raise RuntimeError("timed out waiting for the existing bulk operation")
    time.sleep(5)


def trigger_variants(api_url: str, song_ids: list[str], timeout: float) -> dict:
  if not song_ids:
    return {"skipped": "no songs need variants"}

  wait_for_idle(api_url)

  # Ensure all rows are visible to the running backend.
  for sid in song_ids:
    api_request(api_url, "GET", f"/api/songs/{sid}")

  print(f"Triggering app variant generation for {len(song_ids)} song(s)...")
  operation = api_request(
    api_url, "POST", "/api/bulk/variants", {"song_ids": song_ids}
  )
  op_id = operation.get("operation_id")
  print(
    f"  operation {op_id}: {operation.get('total')} song(s), "
    "7 pitches x 3 vocal levels (0/25/100)"
  )

  deadline = time.monotonic() + timeout
  last_line = ""
  while True:
    status = bulk_status(api_url)
    active = status.get("active")
    line = (
      f"  {status.get('completed', 0)}/{status.get('total', 0)} done, "
      f"{status.get('failed', 0)} failed"
    )
    current = status.get("current_song_title")
    if current:
      line += f" (now: {current})"
    if line != last_line:
      print(line)
      last_line = line
    if not active:
      break
    if time.monotonic() >= deadline:
      raise RuntimeError(
        f"timed out after {timeout:.0f}s waiting for variants; operation {op_id} "
        "may still be running"
      )
    time.sleep(5)

  if status.get("failed"):
    errors = status.get("errors") or {}
    raise RuntimeError(
      f"bulk variants reported {status['failed']} failure(s): "
      + "; ".join(f"{k}: {v}" for k, v in list(errors.items())[:5])
    )

  # Verify each song's final state via the app API.
  pending = []
  for sid in song_ids:
    song = api_request(api_url, "GET", f"/api/songs/{sid}")
    if song.get("variants_status") != "ready":
      pending.append(f"{sid}={song.get('variants_status')}")
  if pending:
    raise RuntimeError("variants not ready after bulk completion: " + ", ".join(pending))
  print(f"  variants ready for {len(song_ids)} song(s)")
  return {"operation_id": op_id, "status": "ready", "song_ids": song_ids}


# ── Main import ───────────────────────────────────────────────────────────────


def process_candidate(
  candidate: Candidate,
  data_dir: Path,
  conn: sqlite3.Connection,
  *,
  dry_run: bool,
  outcome: Outcome,
) -> bool:
  paths = target_paths(data_dir, candidate.song_id)
  existing = get_song_row(conn, candidate.song_id)
  existing_complete = bool(
    existing
    and existing.get("generated")
    and existing.get("stems_status") == "ready"
    and paths.video.is_file()
    and paths.vocals.is_file()
    and paths.instrumental.is_file()
    and existing.get("lyrics_synced")
  )

  print(
    f"  {candidate.song_id}  {candidate.artist} — {candidate.title} "
    f"({candidate.duration:.1f}s)"
  )
  print(f"    video: {candidate.clean_video} ({human_size(candidate.clean_video.stat().st_size)})")
  print(f"    stems: {candidate.vocals.name}, {candidate.instrumental.name}")
  print(f"    lyrics: {candidate.lyrics_source} ({len(candidate.lyrics_synced)} chars)")

  if dry_run:
    if existing_complete:
      outcome.existing.append(candidate.song_id)
      if existing and existing.get("variants_status") != "ready":
        outcome.variant_ids.append(candidate.song_id)
    else:
      outcome.imported.append(candidate.song_id)
      outcome.variant_ids.append(candidate.song_id)
    return True

  try:
    for src, dst in (
      (candidate.clean_video, paths.video),
      (candidate.vocals, paths.vocals),
      (candidate.instrumental, paths.instrumental),
    ):
      copied = copy_if_needed(src, dst)
      print(f"    {'copied' if copied else 'present'}: {dst}")

    if not paths.thumbnail.is_file() or paths.thumbnail.stat().st_size == 0:
      make_thumbnail(paths.video, paths.thumbnail, candidate.duration)
      print(f"    thumbnail: {paths.thumbnail}")
    else:
      print(f"    thumbnail present: {paths.thumbnail}")

    row, created = write_song_row(conn, candidate, paths)
  except Exception as exc:  # keep going with the other songs
    outcome.failed.append((candidate.song_id, str(exc)))
    print(f"    FAILED: {exc}")
    return False

  if created:
    outcome.imported.append(candidate.song_id)
  else:
    outcome.existing.append(candidate.song_id)

  if (row or {}).get("variants_status") not in ("ready", "processing"):
    outcome.variant_ids.append(candidate.song_id)
  return True


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
  parser = argparse.ArgumentParser(
    description="Import karaoke-mv generated videos and generate app variants."
  )
  parser.add_argument("--source", default=DEFAULT_SOURCE, help="pipeline output root")
  parser.add_argument("--data-dir", default=DEFAULT_DATA_DIR, help="karaoke app DATA_DIR")
  parser.add_argument("--api-url", default=DEFAULT_API_URL, help="karaoke backend URL")
  parser.add_argument(
    "--dry-run",
    dest="dry_run",
    action="store_true",
    default=True,
    help="show what would happen (default)",
  )
  parser.add_argument(
    "--apply",
    "--no-dry-run",
    dest="dry_run",
    action="store_false",
    help="actually copy files, write rows, and generate variants",
  )
  parser.add_argument(
    "--no-variants",
    action="store_true",
    help="import songs but do not trigger bulk variant generation",
  )
  parser.add_argument("--limit", type=int, default=None, help="import at most N new songs")
  parser.add_argument(
    "--song-ids",
    default=None,
    help="comma-separated song ids to restrict the import to",
  )
  parser.add_argument(
    "--variant-timeout",
    type=float,
    default=7200,
    help="seconds to wait for bulk variants (default 7200)",
  )
  return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
  args = parse_args(argv)
  source = Path(args.source).expanduser()
  data_dir = Path(args.data_dir).expanduser()
  song_ids = {
    token.strip() for token in (args.song_ids or "").split(",") if token.strip()
  } or None

  print(f"Source:   {source}")
  print(f"Data dir: {data_dir}")
  print(f"API:      {args.api_url}")
  print(f"Mode:     {'DRY RUN' if args.dry_run else 'APPLY'}")
  if song_ids:
    print(f"Song IDs: {', '.join(sorted(song_ids))}")

  if not source.is_dir():
    print(f"ERROR: source directory not found: {source}", file=sys.stderr)
    return 2
  for binary in ("ffmpeg", "ffprobe"):
    if shutil.which(binary) is None:
      print(f"ERROR: {binary} is not installed or not on PATH", file=sys.stderr)
      return 2

  db_path = data_dir / "karaoke.db"
  try:
    conn = db_connect(db_path)
  except (RuntimeError, sqlite3.Error) as exc:
    print(f"ERROR: {exc}", file=sys.stderr)
    return 2

  outcome = Outcome()
  try:
    candidates, discovery_skips = discover(source, song_ids)
    outcome.skipped.extend(discovery_skips)

    # New imports first, so --limit applies to songs not already present.
    new_candidates: list[Candidate] = []
    present_candidates: list[Candidate] = []
    for candidate in candidates:
      row = get_song_row(conn, candidate.song_id)
      (present_candidates if row else new_candidates).append(candidate)

    if args.limit is not None:
      new_candidates = new_candidates[: max(0, args.limit)]
      present_candidates = []  # a limited run only touches this run's new songs

    selected = new_candidates + present_candidates
    if song_ids:
      found = {c.song_id for c in selected}
      already_explained = {sid for sid, _ in outcome.skipped}
      for missing in sorted(song_ids - found - already_explained):
        outcome.failed.append((missing, "song id not found or not importable"))

    if not args.dry_run:
      for subdir in ("videos", "audio", "thumbnails"):
        (data_dir / subdir).mkdir(parents=True, exist_ok=True)

    print(f"\nCandidates: {len(candidates)} found, {len(selected)} selected for this run")
    for candidate in selected:
      process_candidate(candidate, data_dir, conn, dry_run=args.dry_run, outcome=outcome)
  finally:
    conn.close()

  variant_result: dict = {}
  if not args.no_variants and outcome.variant_ids and not args.dry_run:
    print()
    try:
      variant_result = trigger_variants(args.api_url, outcome.variant_ids, args.variant_timeout)
    except Exception as exc:
      outcome.failed.append(("variants", str(exc)))
      print(f"ERROR: variant generation failed: {exc}", file=sys.stderr)
  elif args.no_variants:
    print("\nVariant generation skipped (--no-variants).")

  print("\n" + "=" * 72)
  print("Summary")
  print("=" * 72)
  print(f"  data dir:        {data_dir}")
  print(f"  new imports:     {len(outcome.imported)}")
  for sid in outcome.imported:
    print(f"    + {sid}")
  print(f"  already present: {len(outcome.existing)}")
  for sid in outcome.existing:
    print(f"    = {sid}")
  print(f"  skipped:         {len(outcome.skipped)}")
  for sid, reason in outcome.skipped:
    print(f"    - {sid}: {reason}")
  print(f"  failed:          {len(outcome.failed)}")
  for sid, reason in outcome.failed:
    print(f"    ! {sid}: {reason}")
  if variant_result:
    print(
      f"  variants:        ready ({len(variant_result.get('song_ids', []))} songs, "
      f"operation {variant_result.get('operation_id')})"
    )
  elif args.no_variants:
    print("  variants:        skipped")
  elif outcome.variant_ids:
    print(f"  variants:        {len(outcome.variant_ids)} song(s) would be queued")
  else:
    print("  variants:        nothing to do")

  if args.dry_run:
    print("\nDry run: no files or database rows were changed.")

  return 1 if outcome.failed else 0


if __name__ == "__main__":
  sys.exit(main())
