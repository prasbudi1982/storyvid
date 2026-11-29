import React, { useEffect, useRef, useState } from "react";
import { api, mediaUrl } from "../../api/client";
import { primaryBtn, secondaryBtn } from "../../styles/theme";

/**
 * Preview satu scene TANPA render penuh.
 *  - Frame: 9 gambar merata di sepanjang scene; geser slider untuk melihat, "Detik" untuk satu waktu tertentu.
 *  - Render scene: render scene itu beresolusi penuh (TTS asli) ke cache lossless. Render video penuh berikutnya
 *    memakai cache ini, jadi hanya scene yang berubah yang digambar ulang. Klip kecil (tanpa suara) ikut ditampilkan.
 *  - Suara: "Cepat" = suara tiruan (offline, timing kira-kira); "Asli" = TTS sebenarnya (hasil cache dipakai ulang).
 * Props: open, onClose, buildPayload (fungsi dari GenerateForm), scenes (daftar scene), sceneIdx (indeks di daftar).
 */
export default function ScenePreviewModal({ open, onClose, buildPayload, scenes, sceneIdx }) {
  const [mode, setMode] = useState("frames");
  const [tts, setTts] = useState("quick");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [frames, setFrames] = useState([]);
  const [duration, setDuration] = useState(null);
  const [pos, setPos] = useState(0);
  const [clip, setClip] = useState("");
  const [sec, setSec] = useState("");
  const [info, setInfo] = useState(null);
  const reqId = useRef(0);

  // Indeks scene di backend = urutan di antara scene yang punya teks.
  const backendIdx = (() => {
    if (sceneIdx === null || sceneIdx === undefined) return 0;
    return scenes.slice(0, sceneIdx).filter((s) => String(s.text || "").trim()).length;
  })();

  useEffect(() => {
    if (open) { setFrames([]); setClip(""); setError(""); setPos(0); setDuration(null); setInfo(null); }
  }, [open, sceneIdx]);

  if (!open) return null;

  const run = async (extra = {}) => {
    const my = ++reqId.current;
    setLoading(true); setError("");
    try {
      const payload = { ...buildPayload(), scene_index: backendIdx, mode, tts, ...extra };
      const data = await api(mode === "render" ? "/api/render-scene" : "/api/preview", { method: "POST", json: payload });
      if (my !== reqId.current) return;
      if (mode === "render") {
        setClip(data.url ? mediaUrl(data.url) : "");
        setInfo({ mb: data.cache_mb, before: data.cached_before });
      } else {
        setFrames(data.frames.map((f) => ({ ...f, url: mediaUrl(f.url) })));
        setDuration(data.duration);
        setPos(0);
      }
    } catch (e) {
      if (my === reqId.current) setError(e.message);
    } finally {
      if (my === reqId.current) setLoading(false);
    }
  };

  const cur = frames[Math.min(pos, frames.length - 1)];
  const seg = (active) => ({
    ...secondaryBtn, flex: 1, padding: "8px 6px", fontSize: 12,
    background: active ? "#6366F1" : "#fff", color: active ? "#fff" : "#374151",
  });

  return (
    <div
      onClick={onClose}
      style={{ position: "fixed", inset: 0, background: "rgba(0,0,0,0.75)", zIndex: 1000,
               display: "flex", alignItems: "center", justifyContent: "center", padding: 12 }}
    >
      <div
        onClick={(e) => e.stopPropagation()}
        style={{ background: "#fff", borderRadius: 16, padding: 14, width: "100%", maxWidth: 440,
                 maxHeight: "94vh", overflowY: "auto", boxSizing: "border-box" }}
      >
        <div style={{ fontWeight: 700, fontSize: 15, marginBottom: 8 }}>Preview Scene {(sceneIdx ?? 0) + 1}</div>

        <div style={{ display: "flex", gap: 6, marginBottom: 6 }}>
          <button type="button" style={seg(mode === "frames")} onClick={() => setMode("frames")}>Frame</button>
          <button type="button" style={seg(mode === "render")} onClick={() => setMode("render")}>Render scene</button>
        </div>
        {mode === "frames" ? (
          <div style={{ display: "flex", gap: 6, marginBottom: 10 }}>
            <button type="button" style={seg(tts === "quick")} onClick={() => setTts("quick")}>Suara cepat</button>
            <button type="button" style={seg(tts === "real")} onClick={() => setTts("real")}>Suara asli</button>
          </div>
        ) : null}

        <button type="button" disabled={loading} onClick={() => run()} style={{ ...primaryBtn, width: "100%", opacity: loading ? 0.6 : 1 }}>
          {loading ? (mode === "render" ? "Merender scene..." : "Menyiapkan...") : (mode === "render" ? (info ? "Render ulang scene" : "Render scene ke cache") : (frames.length ? "Perbarui preview" : "Buat preview"))}
        </button>

        {error && (
          <pre style={{ whiteSpace: "pre-wrap", fontSize: 11, color: "#B91C1C", background: "#FEF2F2",
                        borderRadius: 8, padding: 8, marginTop: 10, maxHeight: 140, overflow: "auto" }}>{error}</pre>
        )}

        {mode === "frames" && cur && (
          <div style={{ marginTop: 12, textAlign: "center" }}>
            <img src={cur.url} alt="frame" style={{ maxWidth: "100%", maxHeight: "56vh", borderRadius: 10, border: "1px solid #E5E7EB" }} />
            <input type="range" min={0} max={frames.length - 1} value={pos}
                   onChange={(e) => setPos(Number(e.target.value))} style={{ width: "100%", marginTop: 8 }} />
            <div style={{ fontSize: 12, color: "#6B7280" }}>
              {cur.t.toFixed(1)} dtk{duration ? ` dari ${duration.toFixed(1)} dtk` : ""}
            </div>
            <div style={{ display: "flex", gap: 6, marginTop: 8, alignItems: "center" }}>
              <input type="number" min={0} step={0.1} placeholder="Detik" value={sec}
                     onChange={(e) => setSec(e.target.value)}
                     style={{ flex: 1, padding: 8, borderRadius: 8, border: "1px solid #CCC", fontSize: 13 }} />
              <button type="button" disabled={loading || sec === ""} style={{ ...secondaryBtn, padding: "8px 12px", fontSize: 12 }}
                      onClick={() => run({ times: [String(sec)] })}>
                Lihat detik ini
              </button>
            </div>
          </div>
        )}

        {mode === "render" && info && (
          <div style={{ marginTop: 12, textAlign: "center" }}>
            {clip && <video src={clip} controls autoPlay playsInline style={{ maxWidth: "100%", maxHeight: "60vh", borderRadius: 10 }} />}
            <div style={{ fontSize: 12, color: "#047857", marginTop: 6, fontWeight: 600 }}>
              {info.before ? "Sudah ada di cache" : "Tersimpan di cache"} · {info.mb} MB
            </div>
          </div>
        )}

        <button type="button" onClick={onClose} style={{ ...secondaryBtn, width: "100%", marginTop: 12 }}>Tutup</button>
      </div>
    </div>
  );
}
