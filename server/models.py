"""Pydantic models for the karaoke API."""

from pydantic import BaseModel


class SearchResult(BaseModel):
    video_id: str
    title: str
    artist: str
    duration: float
    thumbnail_url: str
    url: str


class AddSongRequest(BaseModel):
    url: str
    title: str
    artist: str
    duration: float
    thumbnail_url: str


class UpdateSongMetadataRequest(BaseModel):
    title: str
    artist: str | None = None


class Song(BaseModel):
    id: str
    title: str
    artist: str | None = None
    duration: float | None = None
    source_url: str
    video_filename: str | None = None
    thumbnail_url: str | None = None
    generated: bool = False
    status: str = "pending"
    error_message: str | None = None
    lyrics_synced: str | None = None
    lyrics_plain: str | None = None
    lyrics_source: str | None = None
    vocals_filename: str | None = None
    instrumental_filename: str | None = None
    stems_status: str | None = None  # None | "processing" | "ready" | "error"
    stems_error: str | None = None
    export_filename: str | None = None
    export_status: str | None = None  # None | "processing" | "ready" | "error"
    export_error: str | None = None
    export_vocal_level: float | None = None
    export_progress: float | None = None  # 0.0-1.0
    overlay_lyrics_filename: str | None = None
    overlay_romanized_filename: str | None = None
    overlay_status: str | None = None  # None | "processing" | "ready" | "error"
    overlay_error: str | None = None
    overlay_progress: float | None = None  # 0.0-1.0
    variants_status: str | None = None  # None | "processing" | "ready" | "error"
    variants_error: str | None = None
    variants_progress: float | None = None  # 0.0-1.0
    created_at: str
    updated_at: str


class LyricsSearchResult(BaseModel):
    track_id: int
    track_name: str
    artist_name: str
    album_name: str
    duration: float
    lyrics_type: str  # "synced" | "plain" | "instrumental" | "none"
    synced_lyrics: str | None = None
    plain_lyrics: str | None = None
    preview: list[str] = []


class SetLyricsRequest(BaseModel):
    synced_lyrics: str | None = None
    plain_lyrics: str | None = None
    source: str  # e.g. "lrclib:12345" or "manual"


class AdjustLyricsRequest(BaseModel):
    anchor_time: float  # new timestamp in seconds for the anchor line
    anchor_line_index: int  # 0-based index of the lyric line to anchor


class ExportRequest(BaseModel):
    vocal_level: float = 0.3  # 0.0 = pure instrumental, 1.0 = full vocals


class OverlayRequest(BaseModel):
    romanize: bool = True  # render romanized text below CJK lyrics


class VariantsRequest(BaseModel):
    eq_match: bool = False  # frequency-dependent EQ correction (gentle in vocal range, stronger in bass/treble)
    exciter: bool = False  # apply harmonic exciter to restore brightness lost during vocal removal
    passes: int = 1  # 1=standard, 2-3=multi-pass recovery of leaked instrumental


class LyricsLine(BaseModel):
    time_ms: int
    text: str
    romanized: str | None = None


class LyricsResponse(BaseModel):
    song_id: str
    has_lyrics: bool
    lines: list[LyricsLine]


class BulkStemsRequest(BaseModel):
    song_ids: list[str] | None = None
    eq_match: bool = False
    exciter: bool = False
    passes: int = 1
    clear_existing: bool = False


class BulkVariantsRequest(BaseModel):
    song_ids: list[str] | None = None
    eq_match: bool = False
    exciter: bool = False
    passes: int = 1
    clear_existing: bool = False


class BulkOperationResponse(BaseModel):
    operation_id: str
    operation_type: str
    total: int
    song_ids: list[str]


class BulkStatusResponse(BaseModel):
    active: bool
    operation_id: str | None = None
    operation_type: str | None = None
    status: str | None = None
    total: int = 0
    completed: int = 0
    failed: int = 0
    current_song_id: str | None = None
    current_song_title: str | None = None
    queue: list[str] = []
    errors: dict[str, str] = {}
