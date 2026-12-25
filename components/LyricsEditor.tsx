"use client";

import { useRef, useState, useEffect, useCallback } from "react";
import { getVideoUrl, adjustLyricsOffset, setSongLyrics } from "@/lib/api";

interface EditableLine {
  time: number | null; // seconds; null for unsynced lines
  text: string;
}

function parseLrc(lrc: string): EditableLine[] {
  const lines: EditableLine[] = [];
  const re = /^\[(\d+):(\d{2})\.(\d{2})\]\s*(.*)$/;
  for (const raw of lrc.split("\n")) {
    const m = re.exec(raw.trim());
    if (m) {
      const time = parseInt(m[1]) * 60 + parseInt(m[2]) + parseInt(m[3]) / 100;
      lines.push({ time, text: m[4] });
    }
  }
  return lines;
}

function parsePlainLyrics(plain: string): EditableLine[] {
  return plain
    .split("\n")
    .map((line) => line.trim())
    .filter((line) => line.length > 0)
    .map((text) => ({ time: null, text }));
}

function getInitialLines(
  lyricsSynced: string | null,
  lyricsPlain: string | null
): EditableLine[] {
  if (lyricsSynced) {
    const parsed = parseLrc(lyricsSynced);
    if (parsed.length > 0) return parsed;
  }
  return lyricsPlain ? parsePlainLyrics(lyricsPlain) : [];
}

function formatTimestamp(s: number): string {
  if (!s || !isFinite(s)) return "00:00:00.00";
  const hrs = Math.floor(s / 3600);
  const mins = Math.floor((s % 3600) / 60);
  const secs = s % 60;
  const wholeSecs = Math.floor(secs);
  const centis = Math.floor((secs - wholeSecs) * 100);
  return `${hrs.toString().padStart(2, "0")}:${mins.toString().padStart(2, "0")}:${wholeSecs.toString().padStart(2, "0")}.${centis.toString().padStart(2, "0")}`;
}

function formatLrcTime(s: number): string {
  const totalCentis = Math.max(0, Math.round(s * 100));
  const mins = Math.floor(totalCentis / 6000);
  const secs = Math.floor((totalCentis % 6000) / 100);
  const centis = totalCentis % 100;
  return `${mins.toString().padStart(2, "0")}:${secs.toString().padStart(2, "0")}.${centis.toString().padStart(2, "0")}`;
}

function Kbd({ children }: { children: React.ReactNode }) {
  return (
    <kbd className="px-1 py-0.5 bg-gray-800 border border-gray-700 rounded text-gray-400">
      {children}
    </kbd>
  );
}

interface LyricsEditorProps {
  songId: string;
  title: string;
  duration: number;
  lyricsSynced: string | null;
  lyricsPlain: string | null;
  lyricsSource: string | null;
  onClose: () => void;
  onSaved: () => void;
}

export function LyricsEditor({
  songId,
  title,
  duration: totalDuration,
  lyricsSynced,
  lyricsPlain,
  lyricsSource,
  onClose,
  onSaved,
}: LyricsEditorProps) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const lyricsContainerRef = useRef<HTMLDivElement>(null);
  const seekBarRef = useRef<HTMLDivElement>(null);

  const [isPlaying, setIsPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [selectedLineIndex, setSelectedLineIndex] = useState<number | null>(null);
  const [isSaving, setIsSaving] = useState(false);
  const [saveMessage, setSaveMessage] = useState<string | null>(null);
  const [lines, setLines] = useState<EditableLine[]>(() =>
    getInitialLines(lyricsSynced, lyricsPlain)
  );
  const [mode, setMode] = useState<"synced" | "unsynced">(() => {
    if (lyricsSynced && parseLrc(lyricsSynced).length > 0) return "synced";
    return "unsynced";
  });

  const isSynced = mode === "synced";
  const anchoredCount = lines.filter((line) => line.time != null).length;
  const selectedLine = selectedLineIndex != null ? lines[selectedLineIndex] : null;

  // Find the current lyric line index
  const currentLineIndex = (() => {
    let idx = -1;
    for (let i = 0; i < lines.length; i++) {
      const time = lines[i].time;
      if (time != null && time <= currentTime) idx = i;
    }
    return idx;
  })();

  // Auto-scroll: prioritize selected line, fall back to current playback line
  const scrollTarget = selectedLineIndex ?? currentLineIndex;
  useEffect(() => {
    if (scrollTarget < 0 || !lyricsContainerRef.current) return;
    const container = lyricsContainerRef.current;
    const el = container.children[scrollTarget] as HTMLElement | undefined;
    if (el) {
      el.scrollIntoView({ block: "center", behavior: "smooth" });
    }
  }, [scrollTarget]);

  // Update currentTime from video
  useEffect(() => {
    const video = videoRef.current;
    if (!video) return;

    const onTimeUpdate = () => setCurrentTime(video.currentTime);
    const onPlay = () => setIsPlaying(true);
    const onPause = () => setIsPlaying(false);

    video.addEventListener("timeupdate", onTimeUpdate);
    video.addEventListener("play", onPlay);
    video.addEventListener("pause", onPause);

    return () => {
      video.removeEventListener("timeupdate", onTimeUpdate);
      video.removeEventListener("play", onPlay);
      video.removeEventListener("pause", onPause);
    };
  }, []);

  const handlePlayPause = useCallback(() => {
    const video = videoRef.current;
    if (!video) return;
    if (video.paused) {
      video.play().catch(() => {});
    } else {
      video.pause();
    }
  }, []);

  const seekTo = useCallback(
    (time: number) => {
      const upper = totalDuration > 0 ? totalDuration : Number.POSITIVE_INFINITY;
      const clamped = Math.max(0, Math.min(upper, time));
      const video = videoRef.current;
      if (video) video.currentTime = clamped;
      setCurrentTime(clamped);
    },
    [totalDuration]
  );

  const seekBy = useCallback(
    (delta: number) => {
      const base = videoRef.current?.currentTime ?? 0;
      seekTo(base + delta);
    },
    [seekTo]
  );

  const handleSeek = useCallback(
    (e: React.MouseEvent<HTMLDivElement>) => {
      const bar = seekBarRef.current;
      if (!bar) return;
      const rect = bar.getBoundingClientRect();
      const ratio = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
      seekTo(ratio * totalDuration);
    },
    [totalDuration, seekTo]
  );

  const handleApply = useCallback(async () => {
    if (selectedLineIndex == null || mode !== "synced") return;
    setIsSaving(true);
    setSaveMessage(null);
    try {
      const updated = await adjustLyricsOffset(songId, currentTime, selectedLineIndex);
      if (updated.lyrics_synced) {
        setLines(parseLrc(updated.lyrics_synced));
      }
      setSaveMessage("Lyrics adjusted successfully!");
      setSelectedLineIndex(null);
      onSaved();
    } catch (err) {
      setSaveMessage(
        err instanceof Error ? err.message : "Failed to adjust lyrics"
      );
    } finally {
      setIsSaving(false);
    }
  }, [songId, currentTime, selectedLineIndex, mode, onSaved]);

  const saveAnchoredLyrics = useCallback(
    async (anchoredLines: EditableLine[]) => {
      const lrc = anchoredLines
        .map((line) => `[${formatLrcTime(line.time ?? 0)}]${line.text}`)
        .join("\n");

      setIsSaving(true);
      setSaveMessage(null);
      try {
        const updated = await setSongLyrics(songId, {
          synced_lyrics: lrc,
          plain_lyrics: lyricsPlain,
          source: lyricsSource || "manual",
        });
        setLines(
          updated.lyrics_synced ? parseLrc(updated.lyrics_synced) : anchoredLines
        );
        setMode("synced");
        setSelectedLineIndex(null);
        setSaveMessage("Lyrics synced successfully!");
        onSaved();
      } catch (err) {
        setSaveMessage(
          err instanceof Error ? err.message : "Failed to save synced lyrics"
        );
      } finally {
        setIsSaving(false);
      }
    },
    [songId, lyricsPlain, lyricsSource, onSaved]
  );

  const handleAnchorAndNext = useCallback(async () => {
    if (selectedLineIndex == null) return;

    if (mode === "unsynced") {
      const wasAnchored = lines[selectedLineIndex]?.time != null;
      const updatedLines = lines.map((line, i) =>
        i === selectedLineIndex ? { ...line, time: currentTime } : line
      );
      setLines(updatedLines);
      setSaveMessage(null);

      const hasUntimed = updatedLines.some((line) => line.time == null);
      if (hasUntimed) {
        // Re-anchoring an already-timestamped line should correct it in place
        // instead of jumping away to the next untimed line.
        if (wasAnchored) return;

        let nextIndex = updatedLines.findIndex(
          (line, i) => i > selectedLineIndex && line.time == null
        );
        if (nextIndex === -1) {
          nextIndex = updatedLines.findIndex((line) => line.time == null);
        }
        setSelectedLineIndex(nextIndex === -1 ? null : nextIndex);
        return;
      }

      await saveAnchoredLyrics(updatedLines);
      return;
    }

    setIsSaving(true);
    setSaveMessage(null);
    try {
      const updated = await adjustLyricsOffset(songId, currentTime, selectedLineIndex);
      const updatedLyrics = updated.lyrics_synced || "";
      if (updated.lyrics_synced) {
        setLines(parseLrc(updated.lyrics_synced));
      }
      const nextLines = parseLrc(updatedLyrics);
      if (selectedLineIndex + 1 < nextLines.length) {
        setSelectedLineIndex(selectedLineIndex + 1);
      } else {
        setSelectedLineIndex(null);
        setSaveMessage("All lines anchored!");
      }
      onSaved();
    } catch (err) {
      setSaveMessage(
        err instanceof Error ? err.message : "Failed to adjust lyrics"
      );
    } finally {
      setIsSaving(false);
    }
  }, [
    mode,
    lines,
    songId,
    currentTime,
    selectedLineIndex,
    saveAnchoredLyrics,
    onSaved,
  ]);

  const handleLyricClick = useCallback((index: number) => {
    setSelectedLineIndex((prev) => (prev === index ? null : index));
    setSaveMessage(null);
  }, []);

  const handleLyricDoubleClick = useCallback(
    (time: number | null) => {
      if (time == null) return;
      seekTo(time);
    },
    [seekTo]
  );

  // Keyboard shortcuts: Space play/pause, arrows ±5s, Home start, Enter/Shift+Enter anchor/offset
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.ctrlKey || e.metaKey || e.altKey) return;

      const target = e.target as HTMLElement | null;
      if (
        target &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.tagName === "SELECT" ||
          target.isContentEditable)
      ) {
        return;
      }

      switch (e.key) {
        case " ":
          e.preventDefault();
          if (e.repeat) return;
          handlePlayPause();
          break;
        case "ArrowLeft":
          e.preventDefault();
          seekBy(-5);
          break;
        case "ArrowRight":
          e.preventDefault();
          seekBy(5);
          break;
        case "Home":
          e.preventDefault();
          seekTo(0);
          break;
        case "Enter":
          if (selectedLineIndex == null) return;
          e.preventDefault();
          if (e.repeat || isSaving) return;
          if (e.shiftKey) {
            if (isSynced) handleApply();
          } else {
            handleAnchorAndNext();
          }
          break;
      }
    };

    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [
    handlePlayPause,
    seekBy,
    seekTo,
    selectedLineIndex,
    isSaving,
    isSynced,
    handleApply,
    handleAnchorAndNext,
  ]);

  const progress = totalDuration > 0 ? (currentTime / totalDuration) * 100 : 0;

  return (
    <div className="fixed inset-0 bg-black/80 z-50 flex items-center justify-center p-2 sm:p-4">
      <div className="bg-gray-900 rounded-lg w-[98vw] max-w-[1600px] h-[95vh] max-h-[95vh] overflow-hidden flex flex-col">
        {/* Header */}
        <div className="flex items-center justify-between px-4 py-2 border-b border-gray-700 shrink-0">
          <div className="min-w-0">
            <h3 className="text-sm font-medium truncate">Edit Lyrics — {title}</h3>
            {!isSynced && lines.length > 0 && (
              <span className="text-xs text-yellow-400">
                Unsynced — {anchoredCount}/{lines.length} lines anchored
              </span>
            )}
          </div>
          <button
            onClick={() => {
              videoRef.current?.pause();
              onClose();
            }}
            className="text-gray-400 hover:text-white text-lg px-2"
          >
            X
          </button>
        </div>

        {/* Side-by-side on desktop, stacked on narrow screens */}
        <div className="flex-1 min-h-0 flex flex-col overflow-y-auto lg:overflow-hidden lg:grid lg:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)]">
          {/* Left column: video + transport + instructions */}
          <div className="flex flex-col shrink-0 min-w-0 border-b lg:border-b-0 lg:border-r border-gray-700 lg:min-h-0 lg:overflow-y-auto">
            <video
              ref={videoRef}
              src={getVideoUrl(songId, "original")}
              playsInline
              preload="auto"
              className="w-full aspect-video bg-black shrink-0"
              onClick={handlePlayPause}
            />

            {/* Transport controls */}
            <div className="px-4 py-2 space-y-2 shrink-0 border-b border-gray-700">
              <div className="flex items-center gap-3 flex-wrap">
                <button
                  onClick={handlePlayPause}
                  className="px-4 py-1.5 text-sm bg-blue-700 hover:bg-blue-600 rounded shrink-0"
                >
                  {isPlaying ? "Pause" : "Play"}
                </button>
                <button
                  onClick={() => seekTo(0)}
                  title="Seek to beginning (Home)"
                  className="px-2 py-1 text-xs bg-gray-700 hover:bg-gray-600 rounded shrink-0"
                >
                  Start
                </button>
                <button
                  onClick={() => seekBy(-5)}
                  title="Seek back 5 seconds (Left Arrow)"
                  className="px-2 py-1 text-xs bg-gray-700 hover:bg-gray-600 rounded shrink-0"
                >
                  −5s
                </button>
                <button
                  onClick={() => seekBy(5)}
                  title="Seek forward 5 seconds (Right Arrow)"
                  className="px-2 py-1 text-xs bg-gray-700 hover:bg-gray-600 rounded shrink-0"
                >
                  +5s
                </button>
                <span className="text-sm font-mono text-gray-200">
                  {formatTimestamp(currentTime)}
                </span>
                <span className="text-xs text-gray-500">/</span>
                <span className="text-sm font-mono text-gray-400">
                  {formatTimestamp(totalDuration)}
                </span>
              </div>

              {/* Seek bar */}
              <div
                ref={seekBarRef}
                onClick={handleSeek}
                className="w-full h-2 bg-gray-700 rounded cursor-pointer relative"
              >
                <div
                  className="h-full bg-blue-500 rounded"
                  style={{ width: `${progress}%` }}
                />
              </div>
            </div>

            {/* Instructions + shortcuts */}
            <div className="px-4 py-3 space-y-2">
              <p className="text-xs text-gray-500">
                {isSynced
                  ? "Click a line to select it, then Apply Offset to shift it and all following lines to the current video time, or Anchor & Next to shift and advance. Double-click to seek."
                  : "Unsynced lyrics: click a line, play or seek to where it starts, then Anchor & Next to add its timestamp. Offset mode becomes available once every line is anchored."}
              </p>
              <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-gray-500">
                <span>
                  <Kbd>Space</Kbd> Play/Pause
                </span>
                <span>
                  <Kbd>←</Kbd>/<Kbd>→</Kbd> ±5s
                </span>
                <span>
                  <Kbd>Home</Kbd> Start
                </span>
                <span>
                  <Kbd>Enter</Kbd> Anchor &amp; Next
                </span>
                {isSynced && (
                  <span>
                    <Kbd>Shift</Kbd>+<Kbd>Enter</Kbd> Apply Offset
                  </span>
                )}
              </div>
            </div>
          </div>

          {/* Right column: lyrics + action controls */}
          <div className="flex flex-col min-h-[45vh] min-w-0 lg:min-h-0">
            <div
              ref={lyricsContainerRef}
              className="flex-1 overflow-y-auto px-4 py-2 min-h-0"
            >
              {lines.length === 0 ? (
                <p className="text-gray-500 text-sm">No lyrics to display.</p>
              ) : (
                lines.map((line, i) => {
                  const isSelected = i === selectedLineIndex;
                  const isCurrent = i === currentLineIndex;
                  return (
                    <div
                      key={i}
                      onClick={() => handleLyricClick(i)}
                      onDoubleClick={() => handleLyricDoubleClick(line.time)}
                      className={`py-1 px-2 rounded cursor-pointer text-sm font-mono transition-colors ${
                        isSelected
                          ? "bg-orange-900/60 text-orange-200 ring-1 ring-orange-500"
                          : isCurrent
                            ? "bg-blue-900/50 text-blue-200"
                            : "text-gray-400 hover:bg-gray-800"
                      }`}
                    >
                      <span
                        className={`mr-2 ${
                          line.time == null ? "text-gray-700" : "text-gray-600"
                        }`}
                      >
                        {line.time != null
                          ? `[${formatLrcTime(line.time)}]`
                          : "[--:--.--]"}
                      </span>
                      {line.text || <span className="text-gray-700">♪</span>}
                    </div>
                  );
                })
              )}
            </div>

            {/* Anchor / offset controls */}
            <div className="px-4 py-3 border-t border-gray-700 shrink-0 space-y-2">
              <div className="flex items-center gap-3 flex-wrap">
                {selectedLine && selectedLineIndex != null && (
                  <>
                    <span className="text-xs text-gray-400">Selected:</span>
                    <span className="text-sm font-mono text-orange-300 truncate max-w-xs">
                      {selectedLine.time != null
                        ? `[${formatLrcTime(selectedLine.time)}] `
                        : ""}
                      {selectedLine.text || "♪"}
                    </span>
                    <span className="text-xs text-gray-500">→</span>
                    <span className="text-sm font-mono text-green-300">
                      {formatTimestamp(currentTime)}
                    </span>
                    {isSynced && (
                      <button
                        onClick={handleApply}
                        disabled={isSaving}
                        className="px-3 py-1.5 text-sm bg-green-700 hover:bg-green-600 rounded disabled:opacity-50 shrink-0"
                      >
                        {isSaving ? "Applying..." : "Apply Offset"}
                      </button>
                    )}
                    <button
                      onClick={handleAnchorAndNext}
                      disabled={isSaving}
                      className="px-3 py-1.5 text-sm bg-orange-700 hover:bg-orange-600 rounded disabled:opacity-50 shrink-0"
                    >
                      {isSaving ? "..." : "Anchor & Next"}
                    </button>
                  </>
                )}
                {selectedLineIndex == null && (
                  <span className="text-xs text-gray-500 italic">No line selected</span>
                )}
              </div>
              {saveMessage && (
                <p
                  className={`text-xs ${
                    saveMessage.includes("success")
                      ? "text-green-400"
                      : "text-red-400"
                  }`}
                >
                  {saveMessage}
                </p>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
