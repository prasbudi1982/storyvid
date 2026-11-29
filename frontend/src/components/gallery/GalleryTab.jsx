import React, { useCallback, useEffect, useRef, useState } from "react";
import { api, mediaUrl } from "../../api/client";
import Card from "../common/Card";
import PublishKitModal from "../modals/PublishKitModal";

export default function GalleryTab() {
  const [videos, setVideos] = useState([]);
  const [playing, setPlaying] = useState({});
  const [kitFor, setKitFor] = useState(null);   // nama video yang sedang dibuatkan thumbnail & judul
  const videoRefs = useRef({});
  const load = useCallback(async () => {
    try {
      const data = await api("/api/videos");
      setVideos(data.videos || []);
    } catch (e) { console.error(e); }
  }, []);

  useEffect(() => { load(); }, [load]);

  const togglePlay = (name, el) => {
    if (!el) return;
    if (el.paused) {
      el.play();
      setPlaying((prev) => ({ ...prev, [name]: true }));
    } else {
      el.pause();
      setPlaying((prev) => ({ ...prev, [name]: false }));
    }
  };

  const toggleFullscreen = (el) => {
    if (!el) return;
    if (document.fullscreenElement) {
      document.exitFullscreen();
    } else {
      el.requestFullscreen().catch(() => {});
    }
  };

  const remove = async (name) => {
    if (!window.confirm(`Hapus video "${name}"?`)) return;
    try {
      await api(`/api/video/${encodeURIComponent(name)}`, { method: "DELETE" });
      setVideos((prev) => prev.filter((v) => v.name !== name));
      setPlaying((prev) => { const { [name]: _, ...rest } = prev; return rest; });
    } catch (e) {
      alert("Gagal hapus: " + e.message);
    }
  };

  return (
    <Card title="Gallery Video">
      {videos.length === 0 ? (
        <div style={{ fontSize: 13, color: "#94a3b8" }}>Belum ada video.</div>
      ) : (
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(260px, 1fr))", gap: 14 }}>
          {videos.map((v) => {
            const dlPath = `/api/download/${encodeURIComponent(v.name)}`;
            const dlUrl = mediaUrl(dlPath);
            const dlLink = mediaUrl(dlPath, { dl: 1 });
            const sizeMB = ((v.size || 0) / 1024 / 1024).toFixed(2);
            const isPlaying = playing[v.name];
            return (
              <div key={v.name} style={{ border: "1px solid #E5E7EB", borderRadius: 10, overflow: "hidden", background: "#fff", display: "flex", flexDirection: "column" }}>
                <div style={{ position: "relative", width: "100%", aspectRatio: "16 / 9", background: "#000", overflow: "hidden" }}>
                  <video
                    ref={(el) => { videoRefs.current[v.name] = el; }}
                    src={dlUrl}
                    muted playsInline
                    style={{ width: "100%", height: "100%", objectFit: "contain", display: "block", background: "#000" }}
                    onError={(e) => { e.target.style.display = "none"; }}
                  />
                  <button
                    type="button"
                    onClick={() => togglePlay(v.name, videoRefs.current[v.name])}
                    style={{ position: "absolute", left: "50%", top: "50%", transform: "translate(-50%, -50%)", width: 44, height: 44, borderRadius: "50%", background: "rgba(0,0,0,0.6)", color: "#fff", border: "none", cursor: "pointer", display: "flex", alignItems: "center", justifyContent: "center", zIndex: 3 }}
                  >
                    {isPlaying ? "⏸" : "▶"}
                  </button>
                  <button
                    type="button"
                    onClick={() => toggleFullscreen(videoRefs.current[v.name])}
                    style={{ position: "absolute", right: 8, bottom: 8, width: 30, height: 30, borderRadius: 6, background: "rgba(0,0,0,0.5)", color: "#fff", border: "none", cursor: "pointer", display: "flex", alignItems: "center", justifyContent: "center", zIndex: 3, fontSize: 12 }}
                  >
                    ⛶
                  </button>
                  <div style={{ position: "absolute", bottom: 6, right: 8, background: "rgba(0,0,0,0.55)", color: "#fff", padding: "2px 8px", borderRadius: 4, fontSize: 11, fontWeight: 600, zIndex: 2 }}>
                    {sizeMB} MB
                  </div>
                </div>
                <div style={{ padding: 10, display: "flex", flexDirection: "column", gap: 6 }}>
                  <div style={{ fontSize: 13, fontWeight: 600, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{v.name}</div>
                  <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                    <a
                      href={dlUrl}
                      target="_blank" rel="noreferrer"
                      style={{ padding: "4px 10px", background: "#6366F1", color: "#fff", textDecoration: "none", borderRadius: 6, fontSize: 11, fontWeight: 600 }}
                    >
                      Buka
                    </a>
                    <a
                      href={dlLink}
                      style={{ padding: "4px 10px", background: "#10B981", color: "#fff", textDecoration: "none", borderRadius: 6, fontSize: 11, fontWeight: 600 }}
                    >
                      Download
                    </a>
                    <button
                      type="button"
                      onClick={() => setKitFor(v.name)}
                      style={{ padding: "4px 10px", background: "#F59E0B", color: "#fff", border: "none", borderRadius: 6, fontSize: 11, fontWeight: 600, cursor: "pointer" }}
                    >
                      Thumbnail & Judul
                    </button>
                    <button
                      type="button"
                      onClick={() => remove(v.name)}
                      style={{ padding: "4px 10px", background: "#ef4444", color: "#fff", border: "none", borderRadius: 6, fontSize: 11, fontWeight: 600, cursor: "pointer", marginLeft: "auto" }}
                    >
                      Hapus
                    </button>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}
      <PublishKitModal open={!!kitFor} video={kitFor} onClose={() => setKitFor(null)} />
    </Card>
  );
}
