import React from "react";
import { mediaUrl } from "../../api/client";

/**
 * Modal pilih aset (bg / title / video bg).
 * Props:
 *   open, title, items, kind, bgVideos (untuk deteksi video),
 *   selected (string), onSelect(name), onClose, rev
 */
export default function AssetPickerModal({
  open, title, items, kind, bgVideos = [], selected, onSelect, onClose, rev,
}) {
  if (!open) return null;
  return (
    <div
      onClick={onClose}
      style={{
        position: "fixed", inset: 0, background: "rgba(0,0,0,0.6)",
        zIndex: 1000, display: "flex", alignItems: "center",
        justifyContent: "center", padding: 16,
      }}
    >
      <div
        onClick={(e) => e.stopPropagation()}
        style={{
          background: "#fff", borderRadius: 12, padding: 16,
          maxWidth: 480, width: "100%", maxHeight: "80vh",
          overflowY: "auto",
        }}
      >
        <div style={{ fontSize: 16, fontWeight: 700, marginBottom: 12 }}>{title}</div>
        {items.length === 0 ? (
          <div style={{ fontSize: 13, color: "#94a3b8" }}>Belum ada aset.</div>
        ) : (
          <div
            style={{
              display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(84px, 1fr))",
              gap: 8,
            }}
          >
            {items.map((n) => {
              const isVideo = bgVideos.includes(n);
              const src = mediaUrl(`/api/asset/${isVideo ? "bg_video" : kind}/${encodeURIComponent(n)}`, { v: rev });
              const chosen = selected === n;
              return (
                <div key={n} style={{ width: 84, fontSize: 11, textAlign: "center" }}>
                  {isVideo ? (
                    <video
                      src={src} alt={n} muted loop playsInline preload="metadata"
                      onClick={() => onSelect(n)}
                      style={{
                        width: 84, height: 84, objectFit: "contain",
                        background: "#e2e8f0", borderRadius: 8, cursor: "pointer",
                        border: chosen ? "2px solid #16a34a" : "2px solid transparent",
                        boxSizing: "border-box",
                      }}
                    />
                  ) : (
                    <img
                      src={src} alt={n}
                      onClick={() => onSelect(n)}
                      style={{
                        width: 84, height: 84, objectFit: "contain",
                        background: "#e2e8f0", borderRadius: 8, cursor: "pointer",
                        border: chosen ? "2px solid #16a34a" : "2px solid transparent",
                        boxSizing: "border-box",
                      }}
                    />
                  )}
                  <div
                    style={{
                      overflow: "hidden", textOverflow: "ellipsis",
                      whiteSpace: "nowrap", marginTop: 2,
                    }}
                    title={n}
                  >
                    {n}
                  </div>
                </div>
              );
            })}
          </div>
        )}
        <button
          type="button"
          onClick={onClose}
          style={{
            marginTop: 12, padding: "8px 16px", background: "#E5E7EB",
            color: "#374151", border: "none", borderRadius: 8,
            fontSize: 13, fontWeight: 600, cursor: "pointer", width: "100%",
          }}
        >
          Tutup
        </button>
      </div>
    </div>
  );
}
