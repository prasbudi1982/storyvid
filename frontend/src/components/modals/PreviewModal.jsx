import React from "react";
import { mediaUrl } from "../../api/client";

/**
 * Modal preview aset (gambar/video) ukuran besar.
 * Props: open, kind, name, isVideo, onClose, src (opsional: URL sendiri, mis. video hasil render di Gallery)
 */
export default function PreviewModal({ open, kind, name, isVideo, onClose, src: srcProp }) {
  if (!open) return null;
  const src = srcProp || mediaUrl(`/api/asset/${kind}/${encodeURIComponent(name)}`);
  return (
    <div
      onClick={onClose}
      style={{
        position: "fixed", inset: 0, background: "rgba(0,0,0,0.75)",
        zIndex: 1000, display: "flex", alignItems: "center",
        justifyContent: "center", padding: 16,
      }}
    >
      <div
        onClick={(e) => e.stopPropagation()}
        style={{ maxWidth: 480, width: "100%", textAlign: "center" }}
      >
        {isVideo ? (
          <video
            src={src} controls autoPlay
            style={{ maxWidth: "100%", maxHeight: "80vh", borderRadius: 12 }}
          />
        ) : (
          <img
            src={src} alt={name}
            style={{ maxWidth: "100%", maxHeight: "80vh", borderRadius: 12 }}
          />
        )}
        <div style={{ color: "#fff", marginTop: 8, fontSize: 12 }}>{name}</div>
        <button
          type="button"
          onClick={onClose}
          style={{
            marginTop: 12, padding: "8px 16px", background: "#6366F1",
            color: "#fff", border: "none", borderRadius: 8,
            fontSize: 13, fontWeight: 600, cursor: "pointer",
          }}
        >
          Tutup
        </button>
      </div>
    </div>
  );
}
