import React, { useEffect, useMemo, useState } from "react";
import Select from "../common/Select";
import { api, mediaUrl } from "../../api/client";
import { inputStyle } from "../../styles/theme";
import {
  COLLAGE_ENTER_OPTIONS, COLLAGE_MOTION_OPTIONS, COLLAGE_SIZE_OPTIONS, COLLAGE_EXIT_OPTIONS, COLLAGE_POS_OPTIONS,
} from "../../constants";

const BOX = { border: "1px solid #E5E7EB", borderRadius: 12, padding: 10, marginTop: 10, marginBottom: 10 };
const H = { fontSize: 12, fontWeight: 600, color: "#374151" };
const MINI = { fontSize: 10, color: "#6B7280", marginBottom: 2, display: "block" };
const SMALL_BTN = {
  fontSize: 11, padding: "4px 10px", background: "#EEF2FF", color: "#4F46E5",
  border: "1px solid #C7D2FE", borderRadius: 6, cursor: "pointer", whiteSpace: "nowrap",
};
const ICON_BTN = {
  width: 28, height: 28, padding: 0, background: "#F3F4F6", color: "#374151",
  border: "1px solid #E5E7EB", borderRadius: 6, cursor: "pointer", fontSize: 13, lineHeight: 1,
};
const CHECKER = {
  backgroundColor: "#fff",
  backgroundImage: "linear-gradient(45deg,#e5e7eb 25%,transparent 25%,transparent 75%,#e5e7eb 75%),linear-gradient(45deg,#e5e7eb 25%,transparent 25%,transparent 75%,#e5e7eb 75%)",
  backgroundSize: "12px 12px", backgroundPosition: "0 0,6px 6px",
};
const MAX_PER_SENT = 4;

const stripExt = (n) => String(n || "").replace(/\.(png|jpe?g|webp)$/i, "");
const clip = (s, n) => (String(s).length > n ? String(s).slice(0, n - 1) + "…" : String(s));
const wordsOf = (s) => Array.from(new Set(String(s || "").split(/[^\p{L}\p{N}'-]+/u).filter((w) => w.length > 1)));

function Mini({ label, children, style }) {
  return (
    <div style={{ minWidth: 0, ...style }}>
      <span style={MINI}>{label}</span>
      {children}
    </div>
  );
}

const compact = { ...inputStyle, width: "100%", padding: 6, fontSize: 12, borderRadius: 8 };

// Daftar objek kolase satu scene (scene2d style=collage): thumbnail, kata pemicu, posisi, ukuran, gaya masuk, gerak.
// Kosong = otomatis (AI menata saat render).
export default function CollageObjects({ assetsApi, sceneForm, setSceneForm, sceneNo }) {
  const spec = sceneForm.scene2d && sceneForm.scene2d.style === "collage" ? sceneForm.scene2d : null;
  const objects = spec && Array.isArray(spec.objects) ? spec.objects : [];
  const text = String(sceneForm.text || "");
  const rev = assetsApi?.rev;
  const [avail, setAvail] = useState({ objects: [], sentences: [] });
  const [busy, setBusy] = useState("");
  const [note, setNote] = useState("");

  useEffect(() => {
    let live = true;
    const t = setTimeout(() => {
      api("/api/collage-assets", { method: "POST", json: { scene: sceneNo, text } })
        .then((d) => { if (live) setAvail({ objects: d.objects || [], sentences: d.sentences || [] }); })
        .catch(() => { if (live) setAvail({ objects: [], sentences: [] }); });
    }, 400);
    return () => { live = false; clearTimeout(t); };
  }, [sceneNo, text, rev]);

  const sentences = avail.sentences;
  const nSent = Math.max(1, sentences.length);

  const setObjects = (list) => setSceneForm((prev) => {
    const { scene2d, ...rest } = prev;
    if (!list.length) return rest;
    return { ...rest, scene2d: { ...(scene2d && scene2d.style === "collage" ? scene2d : {}), style: "collage", objects: list } };
  });
  const patchObj = (i, p) => setObjects(objects.map((o, k) => (k === i ? { ...o, ...p } : o)));
  const move = (i, d) => {
    const j = i + d;
    if (j < 0 || j >= objects.length) return;
    const next = [...objects];
    [next[i], next[j]] = [next[j], next[i]];
    setObjects(next);
  };

  const used = new Set(objects.map((o) => stripExt(o.name)));
  const unused = avail.objects.filter((o) => !used.has(stripExt(o.name)));

  const loadFromAssets = () => {
    if (!avail.objects.length) { setNote(`Belum ada aset obj_scene_${sceneNo}_1. Unggah di tab Aset (nama obj_scene_${sceneNo}_1, _2, ...).`); return; }
    const n = avail.objects.length;
    setObjects(avail.objects.map((o, k) => ({
      name: stripExt(o.name), sentence: Math.floor((k * nSent) / n), word: "", pos: "", size: "", enter: "", motion: "", exit: "sentence",
    })));
    setNote("");
  };

  const planWithAi = async () => {
    if (!text.trim()) { setNote("Isi teks scene dulu."); return; }
    setBusy("ai"); setNote("");
    try {
      const d = await api("/api/collage-plan", {
        method: "POST",
        json: { scene: sceneNo, text, names: objects.length ? objects.map((o) => stripExt(o.name)) : undefined },
      });
      setObjects((d.objects || []).map((o) => ({
        name: stripExt(o.name), sentence: Number(o.sentence) || 0, word: o.word || "", pos: o.pos || "",
        size: o.size || "", enter: o.enter || "", motion: o.motion || "", exit: o.exit || "sentence",
      })));
      setNote(d.note || "Susunan dari AI. Ubah seperlunya.");
    } catch (e) {
      setNote("Gagal: " + e.message);
    } finally {
      setBusy("");
    }
  };

  const perSentence = useMemo(() => {
    const c = {};
    objects.forEach((o) => { c[o.sentence] = (c[o.sentence] || 0) + 1; });
    return c;
  }, [objects]);

  return (
    <div style={BOX}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 6, flexWrap: "wrap", marginBottom: 6 }}>
        <div style={H}>Objek kolase (scene {sceneNo})</div>
        <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
          <button type="button" onClick={loadFromAssets} style={SMALL_BTN}>Muat dari aset</button>
          <button type="button" onClick={planWithAi} disabled={busy === "ai"} style={{ ...SMALL_BTN, opacity: busy === "ai" ? 0.6 : 1 }}>
            {busy === "ai" ? "AI menata..." : "Susun dengan AI"}
          </button>
          {objects.length > 0 && (
            <button type="button" onClick={() => { if (window.confirm("Hapus semua pengaturan objek scene ini? Render akan menata otomatis.")) setObjects([]); }}
              style={{ ...SMALL_BTN, background: "#FEF2F2", color: "#B91C1C", borderColor: "#FECACA" }}>
              Otomatis
            </button>
          )}
        </div>
      </div>

      {!objects.length && (
        <div style={{ fontSize: 11, color: "#6B7280" }}>
          {avail.objects.length
            ? `${avail.objects.length} aset objek ditemukan (obj_scene_${sceneNo}_1...). Tanpa daftar di sini, AI menata saat render. Klik "Muat dari aset" untuk mengatur sendiri.`
            : `Belum ada aset obj_scene_${sceneNo}_1. Buat lewat tab Prompt, lalu unggah di tab Aset.`}
        </div>
      )}
      {note && <div style={{ fontSize: 11, color: "#4F46E5", marginTop: 6 }}>{note}</div>}

      {objects.map((o, i) => {
        const name = stripExt(o.name);
        const missing = avail.objects.length > 0 && !avail.objects.some((x) => stripExt(x.name) === name)
          && !(assetsApi?.assets?.backgrounds || []).includes(name);
        const sIdx = Math.max(0, Math.min(nSent - 1, Number(o.sentence) || 0));
        const sWords = wordsOf(sentences[sIdx]);
        const listId = `kolase-kata-${sceneNo}-${i}`;
        return (
          <div key={name + i} style={{ border: "1px solid #E5E7EB", borderRadius: 10, padding: 8, marginTop: 8, background: "#FAFAFA" }}>
            <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
              <img
                src={mediaUrl(`/api/asset/bg/${encodeURIComponent(name)}`, { v: rev })} alt={name}
                style={{ width: 56, height: 56, objectFit: "contain", borderRadius: 6, border: "1px solid #E5E7EB", flexShrink: 0, ...CHECKER }}
              />
              <div style={{ flex: 1, minWidth: 0 }}>
                <div style={{ fontSize: 12, fontWeight: 600, color: missing ? "#B91C1C" : "#111827", overflow: "hidden", textOverflow: "ellipsis" }}>
                  {i + 1}. {name}{missing ? " (file tidak ditemukan)" : ""}
                </div>
                {perSentence[o.sentence] > MAX_PER_SENT && (
                  <div style={{ fontSize: 10, color: "#B45309" }}>Maks {MAX_PER_SENT} objek per kalimat; kelebihan bergeser ke kalimat berikutnya.</div>
                )}
              </div>
              <div style={{ display: "flex", gap: 4 }}>
                <button type="button" style={ICON_BTN} onClick={() => move(i, -1)} disabled={i === 0} aria-label="Naik">↑</button>
                <button type="button" style={ICON_BTN} onClick={() => move(i, 1)} disabled={i === objects.length - 1} aria-label="Turun">↓</button>
                <button type="button" style={{ ...ICON_BTN, color: "#B91C1C" }} onClick={() => setObjects(objects.filter((_, k) => k !== i))} aria-label="Hapus">✕</button>
              </div>
            </div>

            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8, marginTop: 8 }}>
              <Mini label="Kalimat" style={{ gridColumn: "1 / -1" }}>
                <Select
                  value={String(sIdx)} onChange={(v) => patchObj(i, { sentence: Number(v), word: "" })} style={compact}
                  options={(sentences.length ? sentences : [text || "(teks kosong)"]).map((s, k) => [String(k), `${k + 1}. ${clip(s, 46)}`])}
                />
              </Mini>
              <Mini label="Kata pemicu">
                <input
                  type="text" value={o.word || ""} list={listId} placeholder="otomatis"
                  onChange={(e) => patchObj(i, { word: e.target.value })} style={compact}
                />
                <datalist id={listId}>{sWords.map((w) => <option key={w} value={w} />)}</datalist>
              </Mini>
              <Mini label="Posisi">
                <Select value={o.pos || ""} onChange={(v) => patchObj(i, { pos: v })} options={COLLAGE_POS_OPTIONS} style={compact} />
              </Mini>
              <Mini label="Ukuran">
                <Select value={o.size || ""} onChange={(v) => patchObj(i, { size: v })} options={COLLAGE_SIZE_OPTIONS} style={compact} />
              </Mini>
              <Mini label="Hilang">
                <Select value={o.exit || "sentence"} onChange={(v) => patchObj(i, { exit: v })} options={COLLAGE_EXIT_OPTIONS} style={compact} />
              </Mini>
              <Mini label="Gaya masuk">
                <Select value={o.enter || ""} onChange={(v) => patchObj(i, { enter: v })} options={COLLAGE_ENTER_OPTIONS} style={compact} />
              </Mini>
              <Mini label="Gerak">
                <Select value={o.motion || ""} onChange={(v) => patchObj(i, { motion: v })} options={COLLAGE_MOTION_OPTIONS} style={compact} />
              </Mini>
            </div>
          </div>
        );
      })}

      {objects.length > 0 && unused.length > 0 && (
        <div style={{ marginTop: 8, display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
          <span style={{ fontSize: 11, color: "#6B7280" }}>Tambah:</span>
          {unused.map((u) => (
            <button key={u.name} type="button" style={SMALL_BTN}
              onClick={() => setObjects([...objects, { name: stripExt(u.name), sentence: nSent - 1, word: "", pos: "", size: "", enter: "", motion: "", exit: "sentence" }])}>
              + {stripExt(u.name)}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
