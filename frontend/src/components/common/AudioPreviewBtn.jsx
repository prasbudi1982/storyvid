import React, { useEffect, useRef, useState } from "react";
import { mediaUrl } from "../../api/client";

// Satu pemutar bersama: memutar preview baru otomatis menghentikan yang sedang berbunyi.
let sharedAudio = null;
let sharedStop = null;
let sharedOwner = null;

function stopShared() {
  if (sharedAudio) { sharedAudio.pause(); sharedAudio.src = ""; }
  if (sharedStop) sharedStop();
  sharedAudio = null;
  sharedStop = null;
  sharedOwner = null;
}

/**
 * Tombol preview audio (▶ / ⏹). Klik pertama memutar, klik lagi menghentikan.
 * @param {string} src    path API audio, mis. "/api/bgm/nama", atau URL penuh (https://...)
 * @param {string} [label] teks setelah ikon (opsional)
 */
export default function AudioPreviewBtn({ src, label, disabled, style }) {
  const [playing, setPlaying] = useState(false);
  const [error, setError] = useState(false);
  const owner = useRef({});

  // Berhenti saat tombol dilepas dari layar atau file yang dipilih berganti.
  useEffect(() => () => { if (sharedOwner === owner.current) stopShared(); }, [src]);

  const toggle = () => {
    if (playing) { stopShared(); return; }
    stopShared();
    setError(false);
    const audio = new Audio(/^https?:\/\//.test(src) ? src : mediaUrl(src));
    sharedAudio = audio;
    sharedStop = () => setPlaying(false);
    sharedOwner = owner.current;
    audio.onended = () => { if (sharedAudio === audio) stopShared(); };
    audio.onerror = () => { if (sharedAudio === audio) stopShared(); setError(true); };
    setPlaying(true);
    audio.play().catch(() => { if (sharedAudio === audio) stopShared(); setError(true); });
  };

  return (
    <button
      type="button"
      onClick={toggle}
      disabled={disabled || !src}
      title={error ? "Gagal memutar audio" : playing ? "Hentikan preview" : "Putar preview"}
      style={{
        padding: "4px 8px", background: error ? "#9CA3AF" : playing ? "#F59E0B" : "#6366F1", color: "#fff",
        border: "none", borderRadius: 6, fontSize: 11, cursor: disabled || !src ? "not-allowed" : "pointer",
        whiteSpace: "nowrap", ...style,
      }}
    >
      {error ? "⚠" : playing ? "⏹" : "▶"}{label ? ` ${label}` : ""}
    </button>
  );
}
