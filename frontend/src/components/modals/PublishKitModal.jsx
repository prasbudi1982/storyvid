import React, { useEffect, useRef, useState } from "react";
import { api, mediaUrl } from "../../api/client";
import { inputStyle, primaryBtn, secondaryBtn } from "../../styles/theme";

/**
 * Paket publikasi untuk satu video: saran judul / deskripsi / hashtag (AI) dan pembuat thumbnail.
 *  - Saran AI dibuat dari naskah cerita tersimpan projek (/api/publish-kit). Ketuk teks untuk menyalin.
 *  - Thumbnail: latar dari gambar AI atau frame video (otomatis memilih frame terbaik), lalu teks besar digambar di atas
 *    (kata **penting** berwarna kuning). Ganti teks/gaya tanpa membuat ulang latar (tanpa biaya AI lagi).
 * Props: open, onClose, video (nama file mp4 di output, boleh kosong).
 */
const PLATFORMS = [["youtube", "YouTube"], ["shorts", "YouTube Shorts"], ["tiktok", "TikTok"], ["instagram", "Instagram Reels"]];
const ASPECTS = [["16:9", "16:9 (YouTube)"], ["9:16", "9:16 (Shorts/Reels/TikTok)"], ["1:1", "1:1 (kotak)"]];
const TEXT_STYLES = [["yellow", "Kuning + kontur"], ["white", "Putih + kontur"], ["box", "Kotak gelap"]];
const TEXT_POS = [["", "Otomatis"], ["top", "Atas"], ["center", "Tengah"], ["bottom", "Bawah"]];

const INK = "#1F2937";   // warna teks modal: sistem gelap (prefers-color-scheme: dark) membuat teks bawaan abu-abu/putih di atas kartu putih
const lbl = { fontSize: 12, fontWeight: 600, color: "#374151", margin: "10px 0 4px", display: "block" };
const box = { border: "1px solid #E5E7EB", borderRadius: 10, padding: 10, marginTop: 10 };

async function copyText(t) {
  try { await navigator.clipboard.writeText(t); return true; } catch (_) {
    const ta = document.createElement("textarea");
    ta.value = t; ta.style.position = "fixed"; ta.style.opacity = "0";
    document.body.appendChild(ta); ta.select();
    let ok = false;
    try { ok = document.execCommand("copy"); } catch (__) { /* abaikan */ }
    document.body.removeChild(ta);
    return ok;
  }
}

export default function PublishKitModal({ open, onClose, video }) {
  const [platform, setPlatform] = useState("youtube");
  const [aspect, setAspect] = useState("16:9");
  const [kit, setKit] = useState(null);
  const [kitBusy, setKitBusy] = useState(false);
  const [source, setSource] = useState(video ? "frame" : "ai");
  const [prompt, setPrompt] = useState("");
  const [imgStyle, setImgStyle] = useState("cinematic");
  const [text, setText] = useState("");
  const [textStyle, setTextStyle] = useState("yellow");
  const [textPos, setTextPos] = useState("");
  const [font, setFont] = useState("");
  const [frameTime, setFrameTime] = useState("");
  const [cover, setCover] = useState(null);       // { name, src, url, aspect, bytes, time }
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const [styles, setStyles] = useState([]);
  const [fonts, setFonts] = useState([]);
  const req = useRef(0);

  useEffect(() => {
    if (!open) return;
    setSource(video ? "frame" : "ai"); setError(""); setNote("");
    api("/api/image-styles").then((d) => setStyles(d.styles || [])).catch(() => {});
    api("/api/fonts").then((d) => setFonts(d.fonts || [])).catch(() => {});
  }, [open, video]);

  if (!open) return null;

  const flash = (m) => { setNote(m); setTimeout(() => setNote(""), 1800); };
  const copy = async (t, what) => flash((await copyText(t)) ? `${what} disalin` : "Gagal menyalin");

  const suggest = async () => {
    setKitBusy(true); setError("");
    try {
      const d = await api("/api/publish-kit", { method: "POST", json: { platform, aspect } });
      setKit(d);
      if (d.thumb?.image_prompt && !prompt) setPrompt(d.thumb.image_prompt);
      if (d.thumb?.texts?.length && !text) setText(d.thumb.texts[0]);
    } catch (e) { setError(e.message); } finally { setKitBusy(false); }
  };

  const make = async (reuse) => {
    const my = ++req.current;
    setBusy(true); setError("");
    try {
      const useSrc = reuse && cover?.src && cover.aspect === aspect;      // ganti aspek -> latar baru (potongan beda)
      const json = { aspect, text, text_style: textStyle, text_pos: textPos, font };
      if (useSrc) { json.source = "src"; json.src = cover.src; }
      else if (source === "frame") { json.source = "frame"; json.video = video; json.time = frameTime === "" ? "" : Number(frameTime); }
      else { json.source = "ai"; json.prompt = prompt; json.style = imgStyle; }
      const d = await api("/api/cover-make", { method: "POST", json });
      if (my === req.current) setCover({ ...d, aspect });
    } catch (e) { if (my === req.current) setError(e.message); } finally { if (my === req.current) setBusy(false); }
  };

  const seg = (on) => ({ ...secondaryBtn, flex: 1, padding: "7px 6px", fontSize: 12, background: on ? "#6366F1" : "#fff", color: on ? "#fff" : "#374151" });
  const chip = { padding: "6px 10px", borderRadius: 8, border: "1px solid #D1D5DB", background: "#F9FAFB", color: INK, fontSize: 12, fontFamily: "inherit", lineHeight: 1.4, cursor: "pointer", textAlign: "left" };
  const chipOn = { ...chip, background: "#EEF2FF", borderColor: "#6366F1", color: "#312E81", fontWeight: 700 };
  const tag = { display: "inline-block", marginRight: 6, padding: "1px 6px", borderRadius: 4, background: "#E0E7FF", color: "#3730A3", fontSize: 10, fontWeight: 700, letterSpacing: 0.3 };

  return (
    <div onClick={onClose} style={{ position: "fixed", inset: 0, background: "rgba(0,0,0,0.75)", zIndex: 1000, display: "flex", alignItems: "center", justifyContent: "center", padding: 12 }}>
      <div onClick={(e) => e.stopPropagation()} style={{ background: "#fff", borderRadius: 16, padding: 14, width: "100%", maxWidth: 480, maxHeight: "94vh", overflowY: "auto", boxSizing: "border-box", color: INK, colorScheme: "light" }}>
        <div style={{ fontWeight: 700, fontSize: 15 }}>Thumbnail & Judul{video ? ` · ${video}` : ""}</div>
        {note && <div style={{ fontSize: 12, color: "#047857", fontWeight: 600, marginTop: 4 }}>{note}</div>}

        <div style={box}>
          <div style={{ fontWeight: 600, fontSize: 13 }}>1. Saran judul, deskripsi, hashtag (AI)</div>
          <label style={lbl}>Platform</label>
          <select value={platform} onChange={(e) => setPlatform(e.target.value)} style={{ ...inputStyle, width: "100%" }}>
            {PLATFORMS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select>
          <button type="button" disabled={kitBusy} onClick={suggest} style={{ ...primaryBtn, width: "100%", marginTop: 10, opacity: kitBusy ? 0.6 : 1 }}>
            {kitBusy ? "AI sedang menulis..." : kit ? "Buat saran baru" : "Buat saran dari naskah"}
          </button>
          {kit && (
            <div style={{ marginTop: 10 }}>
              <div style={{ fontSize: 12, fontWeight: 600, color: "#374151", marginBottom: 4 }}>Judul (ketuk untuk menyalin)</div>
              <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                {kit.titles.map((t, i) => (
                  <button key={i} type="button" style={chip} onClick={() => copy(t.text, "Judul")}>
                    <span style={tag}>{(t.angle || "judul").toUpperCase()}</span>
                    {t.text}{t.too_long ? <span style={{ color: "#92400E", fontWeight: 600 }}> (agak panjang)</span> : null}
                  </button>
                ))}
              </div>
              <div style={{ fontSize: 12, fontWeight: 600, color: "#374151", margin: "10px 0 4px" }}>Deskripsi</div>
              <textarea readOnly value={kit.description} rows={6} style={{ ...inputStyle, width: "100%", boxSizing: "border-box", fontSize: 12 }} />
              <button type="button" style={{ ...secondaryBtn, marginTop: 4, padding: "6px 10px", fontSize: 12 }} onClick={() => copy(kit.description, "Deskripsi")}>Salin deskripsi</button>
              {kit.hashtags.length > 0 && (
                <>
                  <div style={{ fontSize: 12, fontWeight: 600, color: "#374151", margin: "10px 0 4px" }}>Hashtag</div>
                  <button type="button" style={{ ...chip, width: "100%" }} onClick={() => copy(kit.hashtags.join(" "), "Hashtag")}>{kit.hashtags.join(" ")}</button>
                </>
              )}
              {kit.thumb?.texts?.length > 0 && (
                <>
                  <div style={{ fontSize: 12, fontWeight: 600, color: "#374151", margin: "10px 0 4px" }}>Pilih cepat teks thumbnail (ketuk untuk memakai)</div>
                  <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                    {kit.thumb.texts.map((t, i) => <button key={i} type="button" style={text === t ? chipOn : chip} onClick={() => setText(t)}>{t.replace(/\*\*/g, "")}</button>)}
                  </div>
                </>
              )}
            </div>
          )}
        </div>

        <div style={box}>
          <div style={{ fontWeight: 600, fontSize: 13 }}>2. Thumbnail</div>
          <label style={lbl}>Latar</label>
          <div style={{ display: "flex", gap: 6 }}>
            <button type="button" style={seg(source === "ai")} onClick={() => setSource("ai")}>Gambar AI</button>
            <button type="button" disabled={!video} style={{ ...seg(source === "frame"), opacity: video ? 1 : 0.4 }} onClick={() => setSource("frame")}>Frame video</button>
          </div>
          {source === "ai" ? (
            <>
              <label style={lbl}>Prompt gambar (Inggris){kit?.thumb?.image_prompt && prompt !== kit.thumb.image_prompt ? (
                <button type="button" onClick={() => setPrompt(kit.thumb.image_prompt)} style={{ ...chip, marginLeft: 8, padding: "2px 8px" }}>pakai saran AI</button>) : null}</label>
              <textarea value={prompt} onChange={(e) => setPrompt(e.target.value)} rows={3} placeholder="Buat saran AI dulu, atau tulis sendiri" style={{ ...inputStyle, width: "100%", boxSizing: "border-box", fontSize: 12 }} />
              <label style={lbl}>Gaya gambar</label>
              <select value={imgStyle} onChange={(e) => setImgStyle(e.target.value)} style={{ ...inputStyle, width: "100%" }}>
                {(styles.length ? styles : [{ id: "cinematic", label: "Sinematik" }]).map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}
              </select>
            </>
          ) : (
            <>
              <label style={lbl}>Detik frame (kosong = frame terbaik otomatis)</label>
              <input type="number" min={0} step={0.1} value={frameTime} onChange={(e) => setFrameTime(e.target.value)} placeholder="otomatis" style={{ ...inputStyle, width: "100%", boxSizing: "border-box" }} />
            </>
          )}
          <label style={lbl}>Ukuran</label>
          <select value={aspect} onChange={(e) => setAspect(e.target.value)} style={{ ...inputStyle, width: "100%" }}>
            {ASPECTS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select>
          <label style={lbl}>Teks thumbnail (bungkus kata penting dengan **)</label>
          <input value={text} onChange={(e) => setText(e.target.value)} placeholder="RAHASIA **TERLARANG**" style={{ ...inputStyle, width: "100%", boxSizing: "border-box" }} />
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
            <div><label style={lbl}>Gaya teks</label>
              <select value={textStyle} onChange={(e) => setTextStyle(e.target.value)} style={{ ...inputStyle, width: "100%" }}>
                {TEXT_STYLES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
              </select></div>
            <div><label style={lbl}>Posisi</label>
              <select value={textPos} onChange={(e) => setTextPos(e.target.value)} style={{ ...inputStyle, width: "100%" }}>
                {TEXT_POS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
              </select></div>
          </div>
          <label style={lbl}>Font</label>
          <select value={font} onChange={(e) => setFont(e.target.value)} style={{ ...inputStyle, width: "100%" }}>
            <option value="">Bawaan</option>
            {fonts.map((f) => <option key={f.id} value={f.id}>{f.label}</option>)}
          </select>

          <button type="button" disabled={busy || (source === "ai" && !prompt.trim())} onClick={() => make(false)}
                  style={{ ...primaryBtn, width: "100%", marginTop: 12, opacity: busy ? 0.6 : 1 }}>
            {busy ? "Membuat..." : cover ? "Buat latar baru + thumbnail" : "Buat thumbnail"}
          </button>
          {cover && cover.aspect === aspect && (
            <button type="button" disabled={busy} onClick={() => make(true)} style={{ ...secondaryBtn, width: "100%", marginTop: 6, opacity: busy ? 0.6 : 1 }}>
              Ganti teks/gaya saja (latar sama, tanpa biaya AI)
            </button>
          )}
          {error && <pre style={{ whiteSpace: "pre-wrap", fontSize: 11, color: "#B91C1C", background: "#FEF2F2", borderRadius: 8, padding: 8, marginTop: 10, maxHeight: 140, overflow: "auto" }}>{error}</pre>}
          {cover && (
            <div style={{ marginTop: 12, textAlign: "center" }}>
              <img src={mediaUrl(cover.url, { t: cover.name })} alt="thumbnail" style={{ maxWidth: "100%", maxHeight: "50vh", borderRadius: 10, border: "1px solid #E5E7EB" }} />
              <div style={{ fontSize: 11, color: "#6B7280", marginTop: 4 }}>
                {(cover.bytes / 1024).toFixed(0)} KB{cover.time != null ? ` · frame ${Number(cover.time).toFixed(1)} dtk` : ""}
              </div>
              <a href={mediaUrl(cover.url, { dl: 1 })} style={{ display: "inline-block", marginTop: 6, padding: "6px 14px", background: "#10B981", color: "#fff", borderRadius: 8, fontSize: 12, fontWeight: 600, textDecoration: "none" }}>Download JPG</a>
            </div>
          )}
        </div>

        <button type="button" onClick={onClose} style={{ ...secondaryBtn, width: "100%", marginTop: 12 }}>Tutup</button>
      </div>
    </div>
  );
}
