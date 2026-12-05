import React from "react";
import { mediaUrl } from "../../api/client";

export default function AssetGrid({
  kind, items, animNames, isOn, onDelete, onPreview, rev, isVideo,
}) {
  const animSet = new Set(animNames || []);
  const mkind = isVideo ? "bg_video" : kind;
  if (!items.length) {
    return (
      <div style={{ fontSize: 12, color: "#94a3b8", marginTop: 4 }}>Belum ada.</div>
    );
  }
  const thumbStyle = (n) => ({
    width: "100%", aspectRatio: "1 / 1", objectFit: "contain",
    background: "#e2e8f0", borderRadius: 4, cursor: "pointer",
    border: kind === "bg" ? "none" : isOn(n) ? "2px solid #16a34a" : "2px solid transparent",
    boxSizing: "border-box",
    boxShadow: "0 1px 2px rgba(0,0,0,0.1)",
  });
  return (
    <div
      style={{
        display: "grid",
        gridTemplateColumns: "repeat(auto-fill, minmax(84px, 1fr))",
        gap: 10, marginTop: 8,
      }}
    >
      {items.map((n) => {
        const src = mediaUrl(`/api/asset/${mkind}/${encodeURIComponent(n)}`, { v: rev });
        return (
          <div
            key={n}
            style={{
              fontSize: 11, textAlign: "center", position: "relative",
              display: "flex", flexDirection: "column", gap: 4,
            }}
          >
            {isVideo ? (
              <video
                src={src} alt={n} muted loop playsInline preload="metadata"
                onClick={() => onPreview && onPreview(mkind, n, true)}
                style={thumbStyle(n)}
                poster="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='84' height='84' viewBox='0 0 84 84'%3E%3Crect width='84' height='84' fill='%23e2e8f0'/%3E%3Cpath d='M26 26l32 22-32 22z' fill='%2364748b'/%3E%3C/svg%3E"
              />
            ) : (
              <img
                src={src} alt={n}
                onClick={() => onPreview && onPreview(kind, n, false)}
                style={thumbStyle(n)}
              />
            )}
            {animSet.has(n) && (
              <div
                style={{
                  position: "absolute", top: 2, left: 2, fontSize: 9,
                  fontWeight: 700, color: "#fff", background: "#6366F1",
                  padding: "1px 4px", borderRadius: 3,
                }}
              >
                ANIM
              </div>
            )}
            <div
              style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}
              title={n}
            >
              {n}
            </div>
            <button
              type="button"
              onClick={() => onDelete(n)}
              style={{
                padding: "4px 0", fontSize: 11, width: "100%",
                background: "#ef4444", color: "#fff",
                border: "none", borderRadius: 10, cursor: "pointer",
                fontWeight: 600,
              }}
            >
              Hapus
            </button>
          </div>
        );
      })}
    </div>
  );
}
