import React from "react";
import { mediaUrl } from "../../api/client";

/**
 * Modal progress render. Tutup otomatis saat sukses (lihat useRender),
 * dan tetap terbuka saat error agar user bisa melihat pesan error.
 *
 * Props:
 *   open, status {running, message, progress, error, output}, onClose
 */
export default function RenderProgressModal({ open, status, onClose, onCancel }) {
  if (!open) return null;
  const { message, progress = 0, error, output } = status || {};
  const done = !error && output;

  return (
    <div
      style={{
        position: "fixed", inset: 0, background: "rgba(0,0,0,0.7)",
        zIndex: 1000, display: "flex", alignItems: "center",
        justifyContent: "center", padding: 16,
      }}
    >
      <div
        style={{
          background: "#fff", borderRadius: 12, padding: 24,
          maxWidth: 380, width: "100%",
        }}
      >
        <div style={{ fontSize: 16, fontWeight: 700, marginBottom: 12 }}>
          {error ? "❌ Render Gagal" : done ? "✅ Selesai" : "⏳ Merender..."}
        </div>
        <div style={{ fontSize: 13, color: "#4B5563", marginBottom: 8 }}>
          {message || "..."}
        </div>
        <div
          style={{
            height: 8, background: "#E5E7EB", borderRadius: 999,
            overflow: "hidden", marginBottom: 8,
          }}
        >
          <div
            style={{
              width: `${Math.min(progress, 100)}%`, height: "100%",
              background: error ? "#DC2626" : "#6366F1",
              transition: "width 0.3s ease",
            }}
          />
        </div>
        <div style={{ fontSize: 11, color: "#9CA3AF", marginBottom: 12 }}>
          {Math.round(progress)}%
        </div>
        {error && (
          <div
            style={{
              fontSize: 11, color: "#991B1B", background: "#FEE2E2",
              border: "1px solid #FECACA", borderRadius: 6,
              padding: 8, marginBottom: 12, maxHeight: 120, overflowY: "auto",
              whiteSpace: "pre-wrap", wordBreak: "break-word",
            }}
          >
            {error}
          </div>
        )}
        {done && (
          <a
            href={mediaUrl(`/api/download/${encodeURIComponent(output)}`, { dl: 1, ...(status?.project ? { project: status.project } : {}) })}
            style={{
              display: "block", textAlign: "center",
              padding: 10, background: "#6366F1", color: "#fff",
              borderRadius: 8, fontSize: 13, fontWeight: 600,
              textDecoration: "none", marginBottom: 8,
            }}
          >
            ⬇️ Download Video
          </a>
        )}
        {status?.running && onCancel && (
          <button
            type="button"
            onClick={() => onCancel().catch((e) => alert("Gagal batal: " + e.message))}
            style={{
              width: "100%", padding: 10, background: "#DC2626", color: "#fff",
              border: "none", borderRadius: 8, fontSize: 13,
              fontWeight: 600, cursor: "pointer", marginBottom: 8,
            }}
          >
            ✖ Batal Render
          </button>
        )}
        {(error || done || progress >= 100) && (
          <button
            type="button"
            onClick={onClose}
            style={{
              width: "100%", padding: 10, background: "#E5E7EB",
              color: "#374151", border: "none", borderRadius: 8,
              fontSize: 13, fontWeight: 600, cursor: "pointer",
            }}
          >
            Tutup
          </button>
        )}
      </div>
    </div>
  );
}
