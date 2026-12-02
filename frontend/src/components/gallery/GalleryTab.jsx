import React, { useCallback, useEffect, useState } from "react";
import { api, mediaUrl } from "../../api/client";
import AssetSection from "../assets/AssetSection";
import PreviewModal from "../modals/PreviewModal";
import PublishKitModal from "../modals/PublishKitModal";

// Gallery Video: tampilan sama seperti tab Aset (kartu lipat + grid thumbnail kecil, ketuk untuk preview).
const btn = (bg) => ({
  display: "block", boxSizing: "border-box", width: "100%", padding: "4px 0", fontSize: 11, fontWeight: 600,
  background: bg, color: "#fff", border: "none", borderRadius: 10, cursor: "pointer",
  textAlign: "center", textDecoration: "none",
});

export default function GalleryTab() {
  const [videos, setVideos] = useState([]);
  const [open, setOpen] = useState(true);
  const [preview, setPreview] = useState({ open: false, name: "" });
  const [kitFor, setKitFor] = useState(null);   // nama video yang sedang dibuatkan thumbnail & judul
  const [failed, setFailed] = useState({});     // thumbnail yang gagal dimuat -> tampilkan ikon putar

  const load = useCallback(async () => {
    try {
      const data = await api("/api/videos");
      setVideos(data.videos || []);
    } catch (e) { console.error(e); }
  }, []);

  useEffect(() => { load(); }, [load]);

  const remove = async (name) => {
    if (!window.confirm(`Hapus video "${name}"?`)) return;
    try {
      await api(`/api/video/${encodeURIComponent(name)}`, { method: "DELETE" });
      setVideos((prev) => prev.filter((v) => v.name !== name));
    } catch (e) {
      alert("Gagal hapus: " + e.message);
    }
  };

  const thumbBox = {
    position: "relative", width: "100%", aspectRatio: "1 / 1", background: "#e2e8f0", borderRadius: 4,
    cursor: "pointer", overflow: "hidden", boxShadow: "0 1px 2px rgba(0,0,0,0.1)",
  };

  return (
    <>
      <AssetSection icon="🎬" title="Gallery Video" count={videos.length} open={open} onToggleOpen={() => setOpen((o) => !o)}>
        {videos.length === 0 ? (
          <div style={{ fontSize: 12, color: "#94a3b8", marginTop: 4 }}>Belum ada video.</div>
        ) : (
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(84px, 1fr))", gap: 10, marginTop: 8 }}>
            {videos.map((v) => {
              const sizeMB = ((v.size || 0) / 1024 / 1024).toFixed(1);
              const thumb = mediaUrl(`/api/thumbnail/${encodeURIComponent(v.name)}`, { v: Math.round(v.mtime || 0) });
              return (
                <div key={v.name} style={{ fontSize: 11, textAlign: "center", display: "flex", flexDirection: "column", gap: 4 }}>
                  <div style={thumbBox} onClick={() => setPreview({ open: true, name: v.name })}>
                    {!failed[v.name] && (
                      <img
                        src={thumb} alt={v.name} loading="lazy"
                        onError={() => setFailed((p) => ({ ...p, [v.name]: true }))}
                        style={{ width: "100%", height: "100%", objectFit: "contain", display: "block" }}
                      />
                    )}
                    <div style={{
                      position: "absolute", left: "50%", top: "50%", transform: "translate(-50%, -50%)", width: 26, height: 26,
                      borderRadius: "50%", background: "rgba(0,0,0,0.55)", color: "#fff", fontSize: 11,
                      display: "flex", alignItems: "center", justifyContent: "center", paddingLeft: 2, boxSizing: "border-box",
                    }}>▶</div>
                  </div>
                  <div style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", color: "#1F2937" }} title={v.name}>{v.name}</div>
                  <div style={{ fontSize: 10, color: "#6B7280", marginTop: -3 }}>{sizeMB} MB</div>
                  <a href={mediaUrl(`/api/download/${encodeURIComponent(v.name)}`, { dl: 1 })} style={btn("#10B981")}>Download</a>
                  <button type="button" onClick={() => setKitFor(v.name)} style={btn("#F59E0B")} title="Thumbnail & Judul">Thumbnail</button>
                  <button type="button" onClick={() => remove(v.name)} style={btn("#ef4444")}>Hapus</button>
                </div>
              );
            })}
          </div>
        )}
      </AssetSection>
      <PreviewModal
        open={preview.open} isVideo name={preview.name}
        src={preview.name ? mediaUrl(`/api/download/${encodeURIComponent(preview.name)}`) : ""}
        onClose={() => setPreview({ open: false, name: "" })}
      />
      <PublishKitModal open={!!kitFor} video={kitFor} onClose={() => setKitFor(null)} />
    </>
  );
}
