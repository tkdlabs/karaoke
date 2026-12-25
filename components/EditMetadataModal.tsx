"use client";

import { useState } from "react";
import { updateSongMetadata } from "@/lib/api";
import type { Song } from "@/types/karaoke";

interface EditMetadataModalProps {
  song: Song;
  onClose: () => void;
  onSaved: () => void;
}

export function EditMetadataModal({
  song,
  onClose,
  onSaved,
}: EditMetadataModalProps) {
  const [title, setTitle] = useState(song.title);
  const [artist, setArtist] = useState(song.artist ?? "");
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState("");

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const trimmedTitle = title.trim();
    if (!trimmedTitle) {
      setError("Title is required");
      return;
    }

    setIsSaving(true);
    setError("");
    try {
      await updateSongMetadata(song.id, {
        title: trimmedTitle,
        artist: artist.trim() || null,
      });
      onSaved();
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save metadata");
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-black/60 flex items-start justify-center z-50 pt-16 overflow-y-auto">
      <form
        onSubmit={handleSubmit}
        className="bg-gray-900 border border-gray-700 rounded-lg w-full max-w-md mx-4"
      >
        <div className="flex items-center justify-between p-4 border-b border-gray-700">
          <h2 className="font-semibold">Edit Song Info</h2>
          <button
            type="button"
            onClick={onClose}
            className="text-gray-400 hover:text-white px-2 py-1"
          >
            Close
          </button>
        </div>

        <div className="p-4 space-y-3">
          <label className="block">
            <span className="block text-xs text-gray-400 mb-1">Title</span>
            <input
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              autoFocus
              disabled={isSaving}
              className="w-full bg-gray-800 border border-gray-600 rounded px-3 py-2 text-sm focus:outline-none focus:border-blue-500"
            />
          </label>
          <label className="block">
            <span className="block text-xs text-gray-400 mb-1">Artist</span>
            <input
              type="text"
              value={artist}
              onChange={(e) => setArtist(e.target.value)}
              placeholder="Unknown artist"
              disabled={isSaving}
              className="w-full bg-gray-800 border border-gray-600 rounded px-3 py-2 text-sm focus:outline-none focus:border-blue-500"
            />
          </label>
          {error && <p className="text-red-400 text-sm">{error}</p>}
        </div>

        <div className="flex justify-end gap-2 p-4 border-t border-gray-700">
          <button
            type="button"
            onClick={onClose}
            disabled={isSaving}
            className="px-3 py-1.5 text-sm bg-gray-700 hover:bg-gray-600 rounded disabled:opacity-50"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={isSaving || !title.trim()}
            className="px-3 py-1.5 text-sm bg-blue-600 hover:bg-blue-700 rounded disabled:opacity-50"
          >
            {isSaving ? "Saving..." : "Save"}
          </button>
        </div>
      </form>
    </div>
  );
}
