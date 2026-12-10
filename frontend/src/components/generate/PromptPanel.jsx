import React, { useEffect, useState } from "react";
import Select from "../common/Select";
import { api } from "../../api/client";
import { inputStyle } from "../../styles/theme";

const h = React.createElement;

const BOX = { border: "1px solid #E5E7EB", borderRadius: 12, padding: 10, marginTop: 16 };
const TITLE = { fontSize: 13, fontWeight: 700, color: "#1F2937", marginBottom: 6 };
const HINT = { fontSize: 11, color: "#6B7280", marginBottom: 8 };
const KIND_OPTIONS = [
  ["auto", "Otomatis (ikut background)"],
  ["image", "Gambar diam"],
  ["video", "Video"],
  ["frames", "Frame animasi"],
];
const ENT_LABEL = { character: "Karakter", location: "Lokasi", prop: "Properti" };
const KIND_NAME = { image: "gambar diam", video: "video", frames: "frame animasi" };

export async function copyText(text) {
  try {
    if (typeof navigator !== "undefined" && navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch (_) { }
  try {
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    ta.setSelectionRange(0, text.length);
    const ok = document.execCommand("copy");
    document.body.removeChild(ta);
    return ok;
  } catch (_) {
    return false;
  }
}

export function sceneKind(scene, assets, override) {
  if (override && override !== "auto") return override;
  const bg = String((scene && scene.bg) || "");
  if (bg && ((assets && assets.bgAnim) || []).includes(bg)) return "frames";
  if (bg && ((assets && assets.bgVideos) || []).includes(bg)) return "video";
  return "image";
}

export function isFilmScene(s) {
  const v = s && s.narration;
  if (v === false || v === 0) return true;
  return ["off", "false", "0", "no", "mati"].includes(String(v == null ? "on" : v).trim().toLowerCase());
}

export function allPromptsText(result) {
  const out = [];
  if (result.style) out.push(`GAYA VISUAL (sudah ada di tiap prompt): ${result.style}`);
  if (result.character) out.push(`TOKOH: ${result.character}`);
  (result.entities || []).forEach((e) => { if (e.prompt) out.push(`[Aset ${ENT_LABEL[e.type] || e.type}: ${e.name}] ${e.file}\n${e.prompt}`); });
  if (result.intro) out.push(`[Intro] ${result.intro.file}\n${result.intro.prompt}`);
  (result.scenes || []).forEach((sc) => {
    out.push(`=== Scene ${sc.index + 1} (${sc.kind_label}) ===`);
    (sc.items || []).forEach((it) => out.push(`[${it.label}] ${it.file}\n${it.prompt}`));
  });
  return out.join("\n\n");
}

function CopyBtn({ text, label = "Salin", style }) {
  const [done, setDone] = useState(false);
  const onClick = async () => {
    const ok = await copyText(text);
    if (!ok) { alert("Gagal menyalin otomatis. Tekan lama teks prompt lalu pilih Salin."); return; }
    setDone(true);
    setTimeout(() => setDone(false), 1500);
  };
  return h("button", {
    type: "button", onClick,
    style: { fontSize: 11, padding: "3px 10px", background: done ? "#D1FAE5" : "#EEF2FF", color: done ? "#047857" : "#4F46E5",
      border: "1px solid " + (done ? "#A7F3D0" : "#C7D2FE"), borderRadius: 6, cursor: "pointer", whiteSpace: "nowrap", ...style },
  }, done ? "Disalin ✓" : label);
}

export function sceneEntities(item, entities) {
  const ids = new Set(((item && item.entities) || []).map(String));
  const order = { character: 0, location: 1, prop: 2 };
  return (entities || []).filter((e) => ids.has(String(e.id)))
    .sort((a, b) => (order[a.type] ?? 3) - (order[b.type] ?? 3))
    .map((e) => ({ id: e.id, type: e.type, name: e.name, desc: e.desc, file: e.file || "" }));
}

export function canGenerateImage(item) {
  const f = String((item && item.file) || "");
  return !!(item && item.prompt) && !/\.(mp4|mov|mkv|webm)$/i.test(f);
}

function GenBtn({ item, assetsApi, entities = [] }) {
  const [st, setSt] = useState({ phase: "idle", text: "" });
  const busy = st.phase === "busy";
  const onClick = async () => {
    if (busy) return;
    setSt({ phase: "busy", text: "" });
    try {
      const d = await api("/api/generate-image", { method: "POST", json: { prompt: item.prompt, file: item.file, aspect: "9:16", ref: /^Gambar awal/i.test(String(item.label || "")), ref_file: item.ref_file || undefined, entities: sceneEntities(item, entities) } });
      if (assetsApi && assetsApi.loadAssets) await assetsApi.loadAssets();
      setSt({ phase: "done", text: "Tersimpan di aset: " + d.saved + (d.ref_used ? " · memakai referensi" + ((d.ref_names && d.ref_names.length) ? " " + d.ref_names.join(", ") : "") : "") + (d.note ? " · " + d.note : "") });
    } catch (err) {
      setSt({ phase: "error", text: err.message || "Gagal membuat gambar" });
    }
  };
  const done = st.phase === "done";
  return h(React.Fragment, null,
    h("button", {
      type: "button", onClick, disabled: busy,
      style: { fontSize: 11, padding: "3px 10px", background: busy ? "#DDD6FE" : done ? "#D1FAE5" : "#F5F3FF", color: busy ? "#6D28D9" : done ? "#047857" : "#6D28D9",
        border: "1px solid " + (done ? "#A7F3D0" : "#DDD6FE"), borderRadius: 6, cursor: busy ? "wait" : "pointer", whiteSpace: "nowrap" },
    }, busy ? "Membuat..." : done ? "Buat ulang 🎨" : "🎨 Buat gambar"),
    st.text ? h("div", { style: { flexBasis: "100%", fontSize: 11, marginTop: 3, wordBreak: "break-word", color: st.phase === "error" ? "#B91C1C" : "#047857" } }, st.text) : null);
}

export function canGenerateVideo(item) {
  const f = String((item && item.file) || "");
  return !!(item && item.prompt) && /\.mp4$/i.test(f) && /text-to-video/i.test(String(item.label || ""));
}

export function canGenerateVideoFromImage(item) {
  const f = String((item && item.file) || "");
  return !!(item && item.prompt) && /\.mp4$/i.test(f) && /^Gerak/i.test(String(item.label || ""));
}

function VideoGenBtn({ item, assetsApi, mode = "t2v" }) {
  const [st, setSt] = useState({ phase: "idle", text: "" });
  const busy = st.phase === "busy";
  const onClick = async () => {
    if (busy) return;
    setSt({ phase: "busy", text: "Mengirim ke AI Studio..." });
    try {
      const d = await api("/api/generate-video", { method: "POST", json: { prompt: item.prompt, file: item.file, mode } });
      for (;;) {
        await new Promise((r) => setTimeout(r, 4000));
        const j = await api("/api/generate-video/" + encodeURIComponent(d.job_id));
        if (j.phase === "done") {
          if (assetsApi && assetsApi.loadAssets) await assetsApi.loadAssets();
          setSt({ phase: "done", text: "Tersimpan di aset: " + j.saved + (j.note ? " · " + j.note : "") });
          return;
        }
        if (j.phase === "error") throw new Error(j.text || "Gagal membuat video");
        setSt({ phase: "busy", text: j.text || "Membuat video..." });
      }
    } catch (err) {
      setSt({ phase: "error", text: err.message || "Gagal membuat video" });
    }
  };
  const done = st.phase === "done";
  return h(React.Fragment, null,
    h("button", {
      type: "button", onClick, disabled: busy,
      style: { fontSize: 11, padding: "3px 10px", background: busy ? "#FDE68A" : done ? "#D1FAE5" : "#FFFBEB", color: busy ? "#92400E" : done ? "#047857" : "#B45309",
        border: "1px solid " + (done ? "#A7F3D0" : "#FDE68A"), borderRadius: 6, cursor: busy ? "wait" : "pointer", whiteSpace: "nowrap" },
    }, busy ? "Membuat video..." : done ? "Buat ulang 🎬" : (mode === "sfv" ? "🎬 Video dari gambar awal" : "🎬 Buat video")),
    st.text ? h("div", { style: { flexBasis: "100%", fontSize: 11, marginTop: 3, wordBreak: "break-word", color: st.phase === "error" ? "#B91C1C" : st.phase === "busy" ? "#92400E" : "#047857" } }, st.text) : null);
}

function EntityPromptItem({ ent, entitiesApi, imageStyle }) {
  const [st, setSt] = useState({ phase: "idle", text: "" });
  const live = ((entitiesApi && entitiesApi.entities) || []).find((x) => x.id === ent.id);
  const hasImage = !!(live && live.file);
  const busy = st.phase === "busy";
  const onClick = async () => {
    if (busy || !entitiesApi) return;
    setSt({ phase: "busy", text: "" });
    try {
      const d = await entitiesApi.generateEntity(ent.id, imageStyle === "auto" ? "" : imageStyle);
      setSt({ phase: "done", text: "Tersimpan di aset: " + d.file + (d.note ? " · " + d.note : "") });
    } catch (err) {
      setSt({ phase: "error", text: err.message || "Gagal membuat gambar" });
    }
  };
  return h("div", { style: { marginBottom: 8 } },
    h("div", { style: { display: "flex", justifyContent: "space-between", alignItems: "center", gap: 6, marginBottom: 3 } },
      h("div", { style: { minWidth: 0, fontSize: 11 } },
        h("strong", { style: { color: "#374151" } }, `${ENT_LABEL[ent.type] || ent.type}: ${ent.name}`),
        h("div", { style: { color: "#6B7280", fontFamily: "monospace", wordBreak: "break-all" } }, ent.file),
        h("div", { style: { color: "#7C3AED", fontSize: 10 } }, ent.scenes && ent.scenes.length ? "dipakai di scene " + ent.scenes.join(", ") : "belum dipakai scene mana pun")),
      h("div", { style: { display: "flex", flexWrap: "wrap", justifyContent: "flex-end", gap: 4, flexShrink: 0, maxWidth: "55%" } },
        ent.prompt ? h("button", {
          type: "button", onClick, disabled: busy,
          style: { fontSize: 11, padding: "3px 10px", background: busy ? "#DDD6FE" : st.phase === "done" || hasImage ? "#D1FAE5" : "#F5F3FF", color: busy ? "#6D28D9" : st.phase === "done" || hasImage ? "#047857" : "#6D28D9",
            border: "1px solid " + (hasImage ? "#A7F3D0" : "#DDD6FE"), borderRadius: 6, cursor: busy ? "wait" : "pointer", whiteSpace: "nowrap" },
        }, busy ? "Membuat..." : hasImage ? "Buat ulang 🎨" : "🎨 Buat gambar") : null,
        ent.prompt ? h(CopyBtn, { text: ent.prompt }) : null),
      st.text ? h("div", { style: { flexBasis: "100%", fontSize: 11, wordBreak: "break-word", color: st.phase === "error" ? "#B91C1C" : "#047857" } }, st.text) : null),
    ent.prompt ? h("textarea", {
      readOnly: true, value: ent.prompt, rows: Math.min(4, Math.max(2, Math.ceil(ent.prompt.length / 70))),
      style: { ...inputStyle, width: "100%", fontSize: 11, lineHeight: 1.4, resize: "vertical", boxSizing: "border-box" },
      onFocus: (e) => e.target.select(),
    }) : h("div", { style: { fontSize: 11, color: "#B45309" } }, "Deskripsi aset kosong, isi dulu supaya bisa dibuat gambarnya."));
}

function PromptItem({ item, assetsApi, entities }) {
  return h("div", { style: { marginBottom: 8 } },
    h("div", { style: { display: "flex", justifyContent: "space-between", alignItems: "center", gap: 6, marginBottom: 3 } },
      h("div", { style: { minWidth: 0, fontSize: 11 } },
        h("strong", { style: { color: "#374151" } }, item.label),
        h("div", { style: { color: "#6B7280", fontFamily: "monospace", wordBreak: "break-all" } }, item.file),
        item.ref_file ? h("div", { style: { color: "#7C3AED", fontSize: 10 } }, "↳ frame terakhir sebagai referensi: " + item.ref_file + " (bila sudah dibuat)") : null,
        item.entities && item.entities.length ? h("div", { style: { color: "#7C3AED", fontSize: 10 } }, "↳ gambar aset sebagai referensi: " + item.entities.join(", ")) : null),
      h("div", { style: { display: "flex", flexWrap: "wrap", justifyContent: "flex-end", gap: 4, flexShrink: 0, maxWidth: "55%" } },
        canGenerateImage(item) ? h(GenBtn, { item, assetsApi, entities }) : null,
        canGenerateVideo(item) ? h(VideoGenBtn, { item, assetsApi }) : null,
        canGenerateVideoFromImage(item) ? h(VideoGenBtn, { item, assetsApi, mode: "sfv" }) : null,
        h(CopyBtn, { text: item.prompt }))),
    h("textarea", {
      readOnly: true, value: item.prompt, rows: Math.min(4, Math.max(2, Math.ceil(item.prompt.length / 70))),
      style: { ...inputStyle, width: "100%", fontSize: 11, lineHeight: 1.4, resize: "vertical", boxSizing: "border-box" },
      onFocus: (e) => e.target.select(),
    }));
}

export default function PromptPanel({ assetsApi, scenesApi, theme, introText, bgSource, bgMix = "off", collage = null, stylePreset = "", scriptFormat = "", promptResult, setPromptResult, entities = [], entitiesApi }) {
  const [kindOverride, setKindOverride] = useState("auto");
  const [mixPick, setMixPick] = useState("auto");
  const [loading, setLoading] = useState(false);
  const [imageStyle, setImageStyle] = useState("auto");
  const [filmClipsMode, setFilmClipsMode] = useState("auto");
  const [filmDialog, setFilmDialog] = useState("ai");
  const [filmStyle, setFilmStyle] = useState("cine");
  const [vidTab, setVidTab] = useState("i2v");
  const [filmClips, setFilmClips] = useState(3);
  const [styleOptions, setStyleOptions] = useState([["auto", "Otomatis"]]);
  const result = promptResult || null;
  const setResult = setPromptResult || (() => {});

  useEffect(() => {
    let alive = true;
    api("/api/image-styles")
      .then((d) => { if (alive && Array.isArray(d.styles) && d.styles.length) setStyleOptions(d.styles.map((x) => [x.id, x.id === "auto" ? "Otomatis" : x.label])); })
      .catch(() => {});
    return () => { alive = false; };
  }, []);

  if (bgSource === "2d") {
    return h("div", { style: BOX },
      h("div", { style: TITLE }, "Prompt Gambar/Video"),
      h("div", { style: { fontSize: 11, color: "#6B7280" } },
        "Tidak berlaku untuk background 2D."));
  }

  const scenes = scenesApi.scenes || [];
  // Mode gabung 2D untuk prompt: ikut tab Cerita, atau dipaksa kolase objek / kartu foto (slide). Render tetap memakai pengaturan tab Cerita.
  const mix = mixPick === "auto" ? bgMix : mixPick;
  const mixNote = { collage: "Satu prompt per objek (latar putih polos, gaya seragam) -> obj_scene_<n>_<k>.",
    card: "Satu prompt per kartu foto (maks 4 per scene, komposisi 4:5) -> bg_scene_<n>_s1, _s2, ...",
    off: "Prompt gambar / video / frame penuh untuk tiap scene." }[mix] || "";
  const assets = (assetsApi && assetsApi.assets) || {};
  const payloadScenes = () => scenes.map((s) => ({
    text: s.text, title: s.title || "", bg: s.bg || "", bg_frame_mode: s.bg_frame_mode || "fps",
    narration: isFilmScene(s) ? "off" : (s.narration || "on"), film_clips: filmClipsMode === "auto" ? "auto" : filmClips, film_dialog: filmDialog, film_style: filmStyle,
    kind: sceneKind(s, assets, bgSource === "file" && mix !== "off" ? "image" : kindOverride),
    entities: Array.isArray(s.entities) ? s.entities : [],
  }));
  const entKey = (entities || []).map((e) => `${e.id}:${e.type}:${e.name}:${e.desc}`).join("~");
  const signature = (list) => `${mix}|${imageStyle}|${scriptFormat}|${entKey}\n` + list.map((s) => `${s.kind}|${s.bg_frame_mode}|${s.narration}|${s.narration === "off" ? `${s.film_clips}|${s.film_dialog}|${s.film_style}` : ""}|${(s.entities || []).join(",")}|${s.text}`).join("\n");

  const onMake = async () => {
    if (loading) return;
    if (!scenes.length) { alert("Belum ada scene."); return; }
    const list = payloadScenes();
    setLoading(true);
    try {
      const data = await api("/api/scene-prompts", {
        method: "POST",
        json: { video_theme: theme || "", intro_text: introText || "", bg_source: bgSource || "file", bg_mix: bgSource === "file" ? mix : "off", collage: bgSource === "file" && mix === "collage" ? (collage || undefined) : undefined, style_preset: stylePreset || "", script_format: scriptFormat || "", image_style: imageStyle === "auto" ? "" : imageStyle, entities: (entities || []).map((e) => ({ id: e.id, type: e.type, name: e.name, desc: e.desc, file: e.file || "" })), scenes: list },
      });
      setResult({ ...data, sig: signature(list) });
    } catch (err) {
      alert("Gagal membuat prompt: " + err.message);
    } finally {
      setLoading(false);
    }
  };

  const stale = !!result && !!result.sig && result.sig !== signature(payloadScenes());
  const kinds = scenes.map((s) => sceneKind(s, assets, bgSource === "file" && mix !== "off" ? "image" : kindOverride));
  const hasFilm = scenes.some(isFilmScene);
  const isI2V = (it) => /^(Gerak|Gambar awal)/i.test(String(it.label || ""));
  const isT2V = (it) => /text-to-video/i.test(String(it.label || ""));
  const hasVideoItems = !!result && (result.scenes || []).some((sc) => (sc.items || []).some((it) => isI2V(it) || isT2V(it)));
  const shown = (items) => (items || []).filter((it) => !hasVideoItems || (vidTab === "i2v" ? !isT2V(it) : !isI2V(it)));
  const shownResult = result ? { ...result, scenes: (result.scenes || []).map((sc) => ({ ...sc, items: shown(sc.items) })) } : null;
  const summary = ["image", "video", "frames"].map((k) => [k, kinds.filter((x) => x === k).length]).filter((p) => p[1] > 0)
    .map((p) => `${p[1]} ${KIND_NAME[p[0]]}`).join(", ");

  return h("div", { style: BOX },
    h("div", { style: TITLE }, "Prompt Gambar/Video"),
    bgSource === "file" && h("label", { style: { fontSize: 12, fontWeight: 600, color: "#374151", display: "block", marginBottom: 4 } }, "Mode gabung 2D"),
    bgSource === "file" && h(Select, {
      value: mixPick, onChange: setMixPick, style: { marginBottom: 4 },
      options: [["auto", `Ikut tab Cerita (${{ off: "tidak digabung", card: "kartu foto", collage: "kolase objek", backdrop: "latar papan" }[bgMix] || "tidak digabung"})`],
        ["collage", "Kolase objek"], ["card", "Kartu foto (slide)"]],
    }),
    bgSource === "file" && h("div", { style: { ...HINT, marginBottom: 6 } }, mixNote),
    bgSource === "file" && mixPick !== "auto" && mixPick !== bgMix && h("div", { style: { fontSize: 11, color: "#B45309", marginBottom: 6 } },
      `Render memakai Gabung 2D di tab Cerita (${{ off: "tidak digabung", card: "kartu foto", collage: "kolase objek", backdrop: "latar papan" }[bgMix] || "tidak digabung"}). Samakan sebelum generate video.`),
    !(bgSource === "file" && mix !== "off") && h("label", { style: { fontSize: 12, fontWeight: 600, color: "#374151", display: "block", marginBottom: 4 } }, "Jenis background"),
    !(bgSource === "file" && mix !== "off") && h(Select, { value: kindOverride, onChange: setKindOverride, options: KIND_OPTIONS, style: { marginBottom: 6 } }),
    h("label", { style: { fontSize: 12, fontWeight: 600, color: "#374151", display: "block", marginBottom: 4 } }, "Gaya gambar"),
    h(Select, { value: imageStyle, onChange: setImageStyle, options: styleOptions, style: { marginBottom: 6 } }),
    h("label", { style: { fontSize: 12, fontWeight: 600, color: "#374151", display: "block", marginBottom: 4 } }, "Klip per scene film"),
    h(Select, {
      value: filmClipsMode, onChange: setFilmClipsMode,
      options: [["auto", "Otomatis"], ["manual", "Manual"]],
      style: { marginBottom: 6 },
    }),
    filmClipsMode === "manual" && h("input", {
      type: "number", min: 1, max: 6, step: 1, value: filmClips,
      onChange: (e) => setFilmClips(Math.max(1, Math.min(6, Number(e.target.value) || 3))),
      style: { ...inputStyle, width: "100%", boxSizing: "border-box", marginBottom: 4 },
    }),
    h("label", { style: { fontSize: 12, fontWeight: 600, color: "#374151", display: "block", marginBottom: 4 } }, "Gaya film"),
    h(Select, {
      value: filmStyle, onChange: setFilmStyle,
      options: [["cine", "Sinematik"], ["vlog", "Vlog"]],
      style: { marginBottom: 6 },
    }),
    h("label", { style: { fontSize: 12, fontWeight: 600, color: "#374151", display: "block", marginBottom: 4 } }, "Dialog film"),
    h(Select, {
      value: filmDialog, onChange: setFilmDialog,
      options: [["ai", "AI tentukan dialog"], ["off", "Tanpa dialog"]],
      style: { marginBottom: 6 },
    }),
    h("button", {
      type: "button", onClick: onMake, disabled: loading || !scenes.length,
      style: { width: "100%", padding: "10px 14px", background: loading || !scenes.length ? "#C7D2FE" : "#6366F1", color: "#fff",
        border: "none", borderRadius: 10, fontSize: 13, fontWeight: 600, cursor: loading || !scenes.length ? "not-allowed" : "pointer" },
    }, loading ? "Menulis prompt..." : (result ? "Buat ulang prompt" : "Buat prompt") + (scenes.length ? ` (${scenes.length} scene: ${summary})` : "")),
    !scenes.length && h("div", { style: { ...HINT, marginTop: 6 } }, "Belum ada scene."),
    result && h("div", { style: { marginTop: 10 } },
      stale && h("div", { style: { fontSize: 11, color: "#B45309", background: "#FEF3C7", borderRadius: 8, padding: "6px 8px", marginBottom: 8 } },
        "Scene berubah. Buat ulang prompt."),
      (result.warnings || []).map((w, i) => h("div", { key: "w" + i, style: { fontSize: 11, color: "#B45309", marginBottom: 4 } }, "⚠ " + w)),
      h("div", { style: { background: "#F9FAFB", borderRadius: 8, padding: 8, fontSize: 11, color: "#374151", marginBottom: 8 } },
        h("div", null, h("strong", null, "Gaya visual: "), result.style || "-"),
        result.character ? h("div", { style: { marginTop: 3 } }, h("strong", null, "Tokoh: "), result.character) : null,
        null),
      hasVideoItems && h("div", { style: { display: "flex", gap: 6, marginBottom: 8 } },
        [["i2v", "🖼 Video dari gambar"], ["t2v", "📝 Video dari teks"]].map(([k, lb]) => h("button", {
          key: k, type: "button", onClick: () => setVidTab(k),
          style: { flex: 1, fontSize: 12, fontWeight: 600, padding: "6px 8px", borderRadius: 8, cursor: "pointer",
            border: "1px solid " + (vidTab === k ? "#6366F1" : "#E5E7EB"), background: vidTab === k ? "#EEF2FF" : "#fff", color: vidTab === k ? "#4338CA" : "#6B7280" },
        }, lb))),
      h("div", { style: { display: "flex", justifyContent: "flex-end", marginBottom: 8 } },
        h(CopyBtn, { text: allPromptsText(shownResult), label: "Salin semua prompt" })),
      (result.entities || []).length > 0 && h("div", { style: { borderTop: "1px solid #F3F4F6", paddingTop: 8 } },
        h("div", { style: { fontSize: 12, fontWeight: 700, marginBottom: 2 } }, "Aset cerita (karakter, lokasi, properti)"),
        h("div", { style: HINT }, "Buat gambar aset dulu. Gambarnya dipakai sebagai referensi di prompt background, judul, dan video scene yang memakainya, jadi deskripsinya tidak diulang di sana."),
        (result.entities || []).map((e) => h(EntityPromptItem, { key: "e" + e.id, ent: e, entitiesApi, imageStyle }))),
      result.intro && h("div", { style: { borderTop: "1px solid #F3F4F6", paddingTop: 8, marginTop: 4 } },
        h("div", { style: { fontSize: 12, fontWeight: 700, marginBottom: 4 } }, "Intro"),
        h(PromptItem, { item: result.intro, assetsApi })),
      (result.scenes || []).map((sc) => h("div", { key: "s" + sc.index, style: { borderTop: "1px solid #F3F4F6", paddingTop: 8, marginTop: 4 } },
        h("div", { style: { fontSize: 12, fontWeight: 700, marginBottom: 4 } },
          `Scene ${sc.index + 1} `, h("span", { style: { fontWeight: 400, color: "#6B7280" } }, `· ${sc.kind_label}`)),
        shown(sc.items).map((it, i) => h(PromptItem, { key: vidTab + i, item: it, assetsApi, entities }))))));
}
