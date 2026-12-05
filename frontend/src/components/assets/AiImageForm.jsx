import React from "react";
import { api } from "../../api/client";

const ASPECTS = [
  ["9:16", "9:16 (vertikal)"],
  ["16:9", "16:9 (lebar)"],
  ["1:1", "1:1 (kotak)"],
  ["3:4", "3:4"],
  ["4:3", "4:3"],
];

const field = {
  width: "100%", boxSizing: "border-box", padding: "8px 10px", fontSize: 13,
  border: "1px solid #D1D5DB", borderRadius: 8, fontFamily: "inherit",
};

export default function AiImageForm({ type, busy, onGenerate, onClose }) {
  const [prompt, setPrompt] = React.useState("");
  const [name, setName] = React.useState("");
  const [aspect, setAspect] = React.useState("9:16");
  const [style, setStyle] = React.useState("auto");
  const [styles, setStyles] = React.useState([{ id: "auto", label: "Otomatis (ikut prompt)" }]);
  const [msg, setMsg] = React.useState(null);

  React.useEffect(() => {
    let alive = true;
    api("/api/image-styles").then((d) => { if (alive && Array.isArray(d.styles) && d.styles.length) setStyles(d.styles); }).catch(() => {});
    return () => { alive = false; };
  }, []);

  const submit = async () => {
    if (!prompt.trim() || busy) return;
    setMsg(null);
    try {
      const d = await onGenerate({ prompt: prompt.trim(), name: name.trim(), aspect, style });
      setMsg({ ok: true, text: `Tersimpan sebagai "${d.name}".` });
      setName("");
    } catch (e) {
      setMsg({ ok: false, text: e.message || "Gagal membuat gambar" });
    }
  };

  return (
    <div style={{ background: "#F5F3FF", border: "1px solid #DDD6FE", borderRadius: 10, padding: 10, marginBottom: 10 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 6 }}>
        <span style={{ fontSize: 12, fontWeight: 700, color: "#5B21B6" }}>
          ✨ Buat {type === "title" ? "gambar judul" : "background"} dengan AI
        </span>
        <button type="button" onClick={onClose} disabled={busy}
          style={{ border: "none", background: "transparent", fontSize: 16, cursor: "pointer", color: "#6B7280" }}>×</button>
      </div>
      <textarea
        rows={3} value={prompt} onChange={(e) => setPrompt(e.target.value)} disabled={busy}
        placeholder={type === "title"
          ? "Contoh: kartu judul bergaya poster film horor, kabut tebal, tanpa teks"
          : "Contoh: hutan berkabut saat senja, suasana misterius, sinematik"}
        style={{ ...field, resize: "vertical", marginBottom: 6 }}
      />
      <div style={{ display: "flex", gap: 6, marginBottom: 6 }}>
        <input
          value={name} onChange={(e) => setName(e.target.value)} disabled={busy}
          placeholder="Nama aset (kosong = otomatis)" style={{ ...field, flex: 1 }}
        />
        <select value={aspect} onChange={(e) => setAspect(e.target.value)} disabled={busy} style={{ ...field, width: "auto" }}>
          {ASPECTS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
      </div>
      <select value={style} onChange={(e) => setStyle(e.target.value)} disabled={busy} title="Gaya gambar"
        style={{ ...field, marginBottom: 6 }}>
        {styles.map((o) => <option key={o.id} value={o.id}>🎨 {o.label}</option>)}
      </select>
      <button
        type="button" onClick={submit} disabled={busy || !prompt.trim()}
        style={{
          width: "100%", padding: "8px 12px", border: "none", borderRadius: 8, fontSize: 13, fontWeight: 700, color: "#fff",
          background: busy || !prompt.trim() ? "#C4B5FD" : "#7C3AED", cursor: busy || !prompt.trim() ? "not-allowed" : "pointer",
        }}
      >
        {busy ? "Membuat gambar… (bisa 10–30 detik)" : "Buat & simpan ke aset"}
      </button>
      {msg && (
        <div style={{ marginTop: 6, fontSize: 12, color: msg.ok ? "#047857" : "#B91C1C", wordBreak: "break-word" }}>{msg.text}</div>
      )}
    </div>
  );
}
