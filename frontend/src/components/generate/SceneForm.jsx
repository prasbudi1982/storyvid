import React, { useEffect, useState } from "react";
import Select from "../common/Select";
import Field from "../common/Field";
import Slider from "../common/Slider";
import CineControls from "./CineControls";
import AssetPickerModal from "../modals/AssetPickerModal";
import AudioPreviewBtn from "../common/AudioPreviewBtn";
import { askName } from "../common/NamePrompt";
import { inputStyle } from "../../styles/theme";
import { api } from "../../api/client";
import { OPEN_MODE_OPTIONS, TITLE_EFFECT_LABEL, SCENE_STYLE_GROUPS, TRANSITION_OPTIONS, BG_MODE_OPTIONS, AREA_EFFECT_OPTIONS, TEXT_POS_GRID, TITLE_POS_OPTIONS, TITLE_SIZE_OPTIONS, baseName, CINE_DEFAULT, CINE_PRESET, canonAsset, AMBIENCE_MAX, AMBIENCE_VOLUME_DEFAULT } from "../../constants";

const BOX = { border: "1px solid #E5E7EB", borderRadius: 12, padding: 10, marginBottom: 10 };
const H = { fontSize: 12, fontWeight: 600, color: "#374151", marginBottom: 6 };
const HEAD = { display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 6 };

// Validasi teks scene untuk mode film (voice over mati): teks harus berupa adegan yang bisa difilmkan.
function FilmFit({ text, filmStyle }) {
  const [res, setRes] = useState(null);
  useEffect(() => {
    if (!String(text || "").trim()) { setRes(null); return undefined; }
    let live = true;
    const t = setTimeout(() => {
      api("/api/film-check", { method: "POST", json: { text, film_style: filmStyle || "" } })
        .then((d) => { if (live) setRes(d.result || null); }).catch(() => {});
    }, 600);
    return () => { live = false; clearTimeout(t); };
  }, [text, filmStyle]);
  if (!res) return null;
  const col = { ok: ["#ECFDF5", "#047857"], warn: ["#FFFBEB", "#B45309"], bad: ["#FEF2F2", "#B91C1C"] }[res.level] || ["#F3F4F6", "#374151"];
  const head = { ok: "✓ Teks cocok untuk mode film", warn: "⚠ Teks kurang cocok untuk mode film", bad: "✕ Teks tidak cocok untuk mode film" }[res.level];
  return (
    <div style={{ background: col[0], color: col[1], borderRadius: 8, padding: "6px 8px", fontSize: 11, marginTop: 8 }}>
      <b>{head} ({res.score}/100)</b>
      {(res.reasons || []).map((r, i) => <div key={"r" + i} style={{ marginTop: 2 }}>• {r}</div>)}
      {(res.tips || []).map((r, i) => <div key={"t" + i} style={{ marginTop: 2, opacity: 0.9 }}>→ {r}</div>)}
    </div>
  );
}

function SfxSelect({ value, onChange, sfx }) {
  return (
    <Select
      value={value || ""}
      onChange={onChange}
      placeholder="(tanpa suara)"
      options={sfx?.options || []}
    />
  );
}

// Salin kelompok gaya dari form ke semua scene di daftar (aksi sekali jalan, bukan pengaturan global).
function ApplyAll({ group, label, onApplyAll }) {
  return (
    <button type="button" onClick={() => onApplyAll(SCENE_STYLE_GROUPS[group], label)}
      style={{ fontSize: 10, padding: "2px 8px", background: "#EEF2FF", color: "#4F46E5", border: "1px solid #C7D2FE", borderRadius: 4, cursor: "pointer", whiteSpace: "nowrap" }}>
      Terapkan ke semua
    </button>
  );
}

function pickImage(assetsApi, kind, promptLabel) {
  return new Promise((resolve) => {
    const input = document.createElement("input");
    input.type = "file"; input.accept = "image/*";
    input.onchange = async () => {
      const file = input.files?.[0];
      if (!file) return resolve(null);
      const def = baseName(file.name);
      const asked = await askName(`Nama ${promptLabel}`, def, {
        title: `Upload ${promptLabel}`, fileName: file.name, noSpace: true, okLabel: "Upload",
        hint: "Dipakai AI. Tanpa spasi, sesuai isi gambar.",
      });
      if (asked === null) return resolve(null);
      try {
        const d = await assetsApi.uploadForScene(file, kind, asked.trim() || def);
        resolve(d.name);
      } catch (e) {
        alert("Gagal upload: " + e.message);
        resolve(null);
      }
    };
    input.click();
  });
}

export default function SceneForm({
  assetsApi, fonts, bgm, sfx, sceneForm, setSceneForm, onApplyAll, bgSource = "file", ttsPresets = [],
}) {
  const [pickerKind, setPickerKind] = useState(null);

  const patch = (p) => setSceneForm((prev) => ({ ...prev, ...p }));
  const ambience = Array.isArray(sceneForm.ambience) ? sceneForm.ambience : [];
  const setAmb = (i, p) => patch({ ambience: ambience.map((x, k) => (k === i ? { ...x, ...p } : x)) });
  const addAmb = () => {
    const used = new Set(ambience.map((x) => x.name));
    const first = (bgm?.list || []).find((n) => !used.has(n));
    if (!first) { alert("Belum ada file lain di daftar BGM. Unggah suara latar (hujan, angin, ...) di tab Aset > BGM."); return; }
    patch({ ambience: [...ambience, { name: first, volume: AMBIENCE_VOLUME_DEFAULT }] });
  };
  const patchFx = (p) => setSceneForm((prev) => ({ ...prev, effects: { ...(prev.effects || {}), ...p } }));

  const openPicker = (kind) => setPickerKind(kind);

  // Animasi area (AI): aktif untuk background gambar diam, dan untuk frame animasi bila pergantian frame
  // = "berdasarkan kalimat" (area tiap kalimat dibaca dari frame-nya). Video, frame mode fps/lipsync, dan
  // latar 2D sudah bergerak sendiri -> animasi area dimatikan (sama dengan aturan backend).
  const bgName = String(sceneForm.bg || "");
  const bgIsAnim = !!bgName && (assetsApi.assets.bgAnim || []).includes(bgName);
  const bgIsVideo = !!bgName && (assetsApi.assets.bgVideos || []).includes(bgName);
  const clips = Array.isArray(sceneForm.bg_clips) ? sceneForm.bg_clips : [];
  const addClip = () => {
    const vids = assetsApi.assets.bgVideos || [];
    const first = vids.find((n) => n !== bgName && !clips.includes(n)) || vids.find((n) => n !== bgName) || vids[0];
    if (!first) { alert("Belum ada video lain di aset. Unggah video di tab Aset."); return; }
    patch({ bg_clips: [...clips, first] });
  };
  const bgIs2d = bgSource === "2d";   // sumber background global (tab Cerita)
  // Mode film: video latar = bg (klip pertama) + bg_clips, ditampilkan sebagai SATU daftar klip berurutan.
  // film_auto = klip diambil otomatis dari aset menurut nama (bg_scene_<nomor>_k1, _k2, ...).
  const filmMode = sceneForm.narration === "off";
  const filmVideos = assetsApi.assets.bgVideos || [];
  const filmAuto = !!sceneForm.film_auto;
  const filmList = bgName ? [bgName, ...clips] : [...clips];
  const setFilmList = (list) => patch({ bg: list[0] || "", bg_clips: list.slice(1) });
  const addFilmClip = () => {
    const next = filmVideos.find((n) => !filmList.includes(n)) || filmVideos[0];
    if (!next) { alert("Belum ada video di aset. Unggah video di tab Aset."); return; }
    setFilmList([...filmList, next]);
  };
  const filmHasBadClip = filmList.some((n) => !filmVideos.includes(n));
  const frameBySentence = (sceneForm.bg_frame_mode || "fps") === "sentence";
  const areaDisabled = bgIs2d || bgIsVideo || (bgIsAnim && !frameBySentence);
  const areaOffReason = bgIs2d
    ? "latar 2D otomatis"
    : bgIsVideo
    ? "background video"
    : bgIsAnim
    ? "frame tidak berdasarkan kalimat"
    : "";

  const pickerItems = pickerKind === "bg"
    ? assetsApi.assets.backgrounds
    : pickerKind === "title_image"
    ? assetsApi.assets.titles
    : [];

  const pickerSelected = pickerKind === "bg"
    ? sceneForm.bg
    : pickerKind === "title_image"
    ? sceneForm.title_image
    : "";

  const onPickerSelect = (name) => {
    if (pickerKind === "bg") patch({ bg: name });
    if (pickerKind === "title_image") patch({ title_image: name });
    setPickerKind(null);
  };

  // Nama aset dari JSON (mis. "judul_scene_1") disamakan dengan nama file sebenarnya ("title_judul_scene_1.png")
  // supaya field terisi saat edit scene. Nama yang tetap tidak ditemukan ditampilkan sebagai opsi peringatan.
  const A = assetsApi.assets;
  useEffect(() => {
    const fixes = {};
    const chk = (key, options, prefix = "") => {
      const v = sceneForm[key];
      if (!v || options.includes(v)) return;
      const hit = canonAsset(v, options, prefix);
      if (hit && hit !== v) fixes[key] = hit;
    };
    if (A.titles?.length) chk("title_image", A.titles, "title_");
    if (A.backgrounds?.length) chk("bg", A.backgrounds);
    if (Object.keys(fixes).length) setSceneForm((prev) => ({ ...prev, ...fixes }));
  }, [sceneForm.title_image, sceneForm.bg, A.titles, A.backgrounds, setSceneForm]);
  const withCurrent = (options, value) => (
    value && !options.some((o) => o[0] === value) ? [...options, [value, `⚠ ${value} (file tidak ditemukan)`]] : options
  );

  return (
    <>
      <div style={BOX}>
        <div style={HEAD}>
          <div style={{ ...H, marginBottom: 0 }}>Voice Over</div>
          <ApplyAll group="voiceover" label="pengaturan voice over / mode film" onApplyAll={onApplyAll} />
        </div>
        <Select
          value={sceneForm.narration || "on"}
          onChange={(v) => patch({ narration: v })}
          options={[["on", "Aktif"], ["off", "Mati (mode film)"]]}
        />
        {sceneForm.narration === "off" && (
          <>
            <FilmFit text={sceneForm.text} filmStyle={sceneForm.film_style} />
            {!bgIs2d && (
              <>
                <Field label="Video latar">
                  <Select
                    value={filmAuto ? "auto" : "manual"}
                    onChange={(v) => patch({ film_auto: v === "auto" })}
                    options={[
                      ["manual", "Pilih dari aset"],
                      ["auto", "Otomatis (bg_scene_N_k1, _k2…)"],
                    ]}
                  />
                </Field>
                {!filmAuto && (
                  <>
                    {filmList.length === 0 && (
                      <div style={{ fontSize: 11, color: "#B45309", background: "#FEF3C7", borderRadius: 8, padding: "6px 8px", marginBottom: 6 }}>
                        ⚠ Belum ada video latar (durasi 6 dtk).
                      </div>
                    )}
                    {filmHasBadClip && (
                      <div style={{ fontSize: 11, color: "#B45309", background: "#FEF3C7", borderRadius: 8, padding: "6px 8px", marginBottom: 6 }}>
                        ⚠ Ada klip yang bukan video / tidak ditemukan.
                      </div>
                    )}
                    {filmList.map((c, i) => (
                      <div key={i} style={{ display: "flex", gap: 8, marginBottom: 6 }}>
                        <Select
                          value={c}
                          onChange={(v) => setFilmList(filmList.map((x, k) => (k === i ? v : x)))}
                          options={withCurrent(filmVideos.map((n) => [n, n]), c)}
                          style={{ flex: 1 }}
                        />
                        <button type="button" onClick={() => setFilmList(filmList.filter((_, k) => k !== i))}
                          style={{ padding: "8px 12px", background: "#EF4444", color: "#fff", border: "none", borderRadius: 10, fontSize: 13, fontWeight: 600, cursor: "pointer" }}>Hapus</button>
                      </div>
                    ))}
                    <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
                      <button type="button" onClick={addFilmClip}
                        style={{ padding: "8px 16px", background: "#6366F1", color: "#fff", border: "none", borderRadius: 10, fontSize: 13, fontWeight: 600, cursor: "pointer" }}>+ Klip</button>
                      {filmList.length > 1 && (
                        <Select
                          value={String(sceneForm.clip_xfade ?? 0.3)}
                          onChange={(v) => patch({ clip_xfade: Number(v) })}
                          options={[["0", "Potong langsung"], ["0.3", "Crossfade 0,3 dtk"], ["0.6", "Crossfade 0,6 dtk"], ["1", "Crossfade 1 dtk"]]}
                          style={{ flex: 1 }}
                        />
                      )}
                    </div>
                  </>
                )}
              </>
            )}
            {bgIs2d && (
              <Field label="Durasi (detik)">
                <input type="number" min={1} max={600} step={1} value={sceneForm.film_duration ?? 6}
                  onChange={(e) => patch({ film_duration: Number(e.target.value) || 6 })}
                  style={{ ...inputStyle, width: "100%" }} />
              </Field>
            )}
          </>
        )}
      </div>

      {!(filmMode && !bgIs2d) && (
      <div style={BOX}>
        <div style={HEAD}>
          <div style={{ ...H, marginBottom: 0 }}>Background</div>
        </div>
        {bgIs2d ? (
          <div style={{ fontSize: 11, color: "#6B7280" }}>
            Background 2D otomatis (diatur di tab Cerita).
          </div>
        ) : (
        <>
        <div style={{ display: "flex", gap: 8 }}>
          <Select
            value={sceneForm.bg}
            onChange={(v) => patch({ bg: v })}
            placeholder="(otomatis)"
            options={withCurrent(assetsApi.assets.backgrounds.map((n) => [
              n, n + (assetsApi.assets.bgAnim.includes(n) ? " (ANIM)" : ""),
            ]), sceneForm.bg)}
            style={{ flex: 1 }}
          />
          <button type="button" onClick={() => openPicker("bg")} style={{ padding: "8px 16px", background: "#6366F1", color: "#fff", border: "none", borderRadius: 10, fontSize: 13, fontWeight: 600, cursor: "pointer" }}>Pilih</button>
          <button type="button" onClick={async () => { const n = await pickImage(assetsApi, "bg", "background"); if (n) patch({ bg: n }); }} style={{ padding: "8px 16px", background: "#10B981", color: "#fff", border: "none", borderRadius: 10, fontSize: 13, fontWeight: 600, cursor: "pointer" }}>Upload</button>
        </div>
        {bgIsVideo && (
          <div style={{ marginTop: 8 }}>
            {clips.map((c, i) => (
              <div key={i} style={{ display: "flex", gap: 8, marginBottom: 6 }}>
                <Select
                  value={c}
                  onChange={(v) => patch({ bg_clips: clips.map((x, k) => (k === i ? v : x)) })}
                  options={withCurrent((assetsApi.assets.bgVideos || []).map((n) => [n, n]), c)}
                  style={{ flex: 1 }}
                />
                <button type="button" onClick={() => patch({ bg_clips: clips.filter((_, k) => k !== i) })}
                  style={{ padding: "8px 12px", background: "#EF4444", color: "#fff", border: "none", borderRadius: 10, fontSize: 13, fontWeight: 600, cursor: "pointer" }}>Hapus</button>
              </div>
            ))}
            <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
              <button type="button" onClick={addClip}
                style={{ padding: "8px 16px", background: "#6366F1", color: "#fff", border: "none", borderRadius: 10, fontSize: 13, fontWeight: 600, cursor: "pointer" }}>+ Klip</button>
              {clips.length > 0 && (
                <Select
                  value={String(sceneForm.clip_xfade ?? 0.3)}
                  onChange={(v) => patch({ clip_xfade: Number(v) })}
                  options={[["0", "Potong langsung"], ["0.3", "Crossfade 0,3 dtk"], ["0.6", "Crossfade 0,6 dtk"], ["1", "Crossfade 1 dtk"]]}
                  style={{ flex: 1 }}
                />
              )}
            </div>
          </div>
        )}
        </>
        )}
      </div>
      )}

      {!bgIs2d && !filmMode && (
      <div style={BOX}>
        <div style={HEAD}>
          <div style={{ ...H, marginBottom: 0 }}>Animasi BG</div>
          <ApplyAll group="animasi" label="pengaturan animasi background" onApplyAll={onApplyAll} />
        </div>
        <Field label="Pergantian frame">
          <Select
            value={sceneForm.bg_frame_mode || "fps"}
            onChange={(v) => patch({ bg_frame_mode: v })}
            options={BG_MODE_OPTIONS}
          />
        </Field>
        {(sceneForm.bg_frame_mode || "fps") === "fps" && (
          <Slider label="FPS frame" value={sceneForm.bg_fps || 8} onChange={(v) => patch({ bg_fps: v })} min={1} max={30} step={1} />
        )}
        {sceneForm.bg_frame_mode === "sentence" && (
          <>
            <Field label="Transisi frame">
              <Select value={sceneForm.frame_transition || "fade"} onChange={(v) => patch({ frame_transition: v })} options={TRANSITION_OPTIONS} />
            </Field>
            <Slider
              label="Durasi transisi" value={Number(sceneForm.frame_transition_duration) || 0.3}
              onChange={(v) => patch({ frame_transition_duration: v })} min={0.05} max={1.5} step={0.05}
              format={(v) => `${Number(v).toFixed(2)}s`}
            />
            <Field label="Efek suara">
              <SfxSelect value={sceneForm.frame_sfx} onChange={(v) => patch({ frame_sfx: v })} sfx={sfx} />
            </Field>
          </>
        )}
      </div>
      )}

      <div style={BOX}>
        <div style={H}>Judul Scene</div>
        <input value={sceneForm.title || ""} onChange={(e) => patch({ title: e.target.value })} style={{ ...inputStyle, width: "100%" }} />
      </div>

      <div style={BOX}>
        <div style={HEAD}>
          <div style={{ ...H, marginBottom: 0 }}>Gaya Judul</div>
          <ApplyAll group="judul" label="gaya judul" onApplyAll={onApplyAll} />
        </div>
        <Field
          label="Pembuka scene"
          hint="Kartu quote"
        >
          <Select
            value={sceneForm.open_mode || ""}
            onChange={(v) => patch({ open_mode: v })}
            placeholder="(ikut global)"
            options={OPEN_MODE_OPTIONS}
          />
        </Field>
        {sceneForm.open_mode === "quote" && (
          <Field label="Teks quote" hint="Kosong = otomatis">
            <input
              value={sceneForm.open_quote || ""}
              onChange={(e) => patch({ open_quote: e.target.value })}
              maxLength={200}
              style={{ ...inputStyle, width: "100%" }}
            />
          </Field>
        )}
        <Field label="Font">
          <Select
            value={sceneForm.title_font || ""}
            onChange={(v) => patch({ title_font: v })}
            placeholder="(bawaan sistem)"
            options={fonts.fonts.map((f) => [f.id, f.label])}
          />
        </Field>
        <Field label="Efek">
          <Select
            value={sceneForm.title_effect || ""}
            onChange={(v) => patch({ title_effect: v })}
            placeholder="(bawaan)"
            options={Object.keys(TITLE_EFFECT_LABEL).map((ef) => [ef, TITLE_EFFECT_LABEL[ef]])}
          />
        </Field>
        <Field label="Ukuran font">
          <Select
            value={sceneForm.title_size || "auto"}
            onChange={(v) => patch({ title_size: v })}
            options={TITLE_SIZE_OPTIONS}
          />
        </Field>
        <Field label="Letak">
          <Select
            value={sceneForm.title_pos || "top"}
            onChange={(v) => patch({ title_pos: v })}
            options={TITLE_POS_OPTIONS}
          />
        </Field>
        <Field label="Gaya font">
          <Select
            value={sceneForm.title_style || ""}
            onChange={(v) => patch({ title_style: v })}
            placeholder="(bawaan)"
            options={fonts.fontStyles.map((st) => [st.id, st.label])}
          />
        </Field>
        <Slider
          label="Jeda sebelum" value={Number(sceneForm.title_pause_before) || 0}
          onChange={(v) => patch({ title_pause_before: v })} min={0} max={5} step={0.1}
          format={(v) => `${Number(v).toFixed(1)}s`}
        />
        <Slider
          label="Lama tampil" value={Number(sceneForm.title_duration) || 3}
          onChange={(v) => patch({ title_duration: v })} min={0.5} max={10} step={0.1}
          format={(v) => `${Number(v).toFixed(1)}s`}
        />
        <Slider
          label="Jeda sesudah" value={Number(sceneForm.title_pause_after) || 0}
          onChange={(v) => patch({ title_pause_after: v })} min={0} max={5} step={0.1}
          format={(v) => `${Number(v).toFixed(1)}s`}
        />
      </div>

      {bgIs2d ? (
        <div style={{ ...BOX, fontSize: 11, color: "#6B7280" }}>
          Judul: background 2D otomatis.
        </div>
      ) : (
      <>
      <div style={BOX}>
        <div style={H}>Gambar Judul</div>
        <div style={{ display: "flex", gap: 8 }}>
          <Select value={sceneForm.title_image || ""} onChange={(v) => patch({ title_image: v })}
            placeholder="(tanpa gambar)"
            options={withCurrent((assetsApi.assets.titles || []).map((n) => [n, n]), sceneForm.title_image)} style={{ flex: 1 }} />
          <button type="button" onClick={() => setPickerKind("title_image")} style={{ padding: "8px 16px", background: "#6366F1", color: "#fff", border: "none", borderRadius: 10, fontSize: 13, fontWeight: 600, cursor: "pointer" }}>Pilih</button>
          <button type="button" onClick={async () => { const n = await pickImage(assetsApi, "title", "gambar judul"); if (n) patch({ title_image: n }); }} style={{ padding: "8px 16px", background: "#10B981", color: "#fff", border: "none", borderRadius: 10, fontSize: 13, fontWeight: 600, cursor: "pointer" }}>Upload</button>
        </div>
      </div>

      </>
      )}

      <div style={BOX}>
        <div style={H}>Teks Scene</div>
        <textarea
          value={sceneForm.text}
          onChange={(e) => patch({ text: e.target.value })}
          placeholder="Narasi atau dialog…"
          style={{ ...inputStyle, width: "100%", minHeight: 80 }}
        />
      </div>

      <div style={BOX}>
        <div style={H}>Intonasi (opsional)</div>
        <Select
          value={sceneForm.tone || ""}
          onChange={(v) => patch({ tone: v })}
          placeholder="(ikut tab Audio)"
          options={ttsPresets.map((p) => [p.id, p.label])}
        />
        {sceneForm.tone && (
          <div style={{ fontSize: 11, color: "#6B7280", marginTop: 4 }}>
            {ttsPresets.find((p) => p.id === sceneForm.tone)?.desc}
          </div>
        )}
      </div>

      <div style={BOX}>
        <div style={H}>BGM (opsional)</div>
        <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
          <Select
            value={sceneForm.bgm || ""}
            onChange={(v) => patch({ bgm: v })}
            placeholder="(ikut tab Audio)"
            options={(bgm?.list || []).map((n) => [n, n])}
          />
          {sceneForm.bgm && <AudioPreviewBtn src={`/api/bgm/${encodeURIComponent(sceneForm.bgm)}`} style={{ padding: "8px 12px", fontSize: 13 }} />}
        </div>
      </div>

      <div style={BOX}>
        <div style={H}>Suara Latar (maks {AMBIENCE_MAX})</div>
        {ambience.map((x, i) => (
          <div key={i} style={{ marginBottom: 6 }}>
            <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
              <Select
                value={x.name || ""}
                onChange={(v) => setAmb(i, { name: v })}
                options={(bgm?.list || []).map((n) => [n, n])}
              />
              <AudioPreviewBtn src={`/api/bgm/${encodeURIComponent(x.name)}`} style={{ padding: "8px 12px", fontSize: 13 }} />
              <button type="button" onClick={() => patch({ ambience: ambience.filter((_, k) => k !== i) })}
                style={{ padding: "8px 10px", border: "1px solid #E5E7EB", background: "#fff", borderRadius: 8, cursor: "pointer", color: "#B91C1C" }}>
                ✕
              </button>
            </div>
            <Slider label="Volume" value={Number(x.volume) || AMBIENCE_VOLUME_DEFAULT} onChange={(v) => setAmb(i, { volume: v })}
              min={0.03} max={0.35} step={0.01} format={(v) => Number(v).toFixed(2)} />
          </div>
        ))}
        {ambience.length < AMBIENCE_MAX && (
          <button type="button" onClick={addAmb}
            style={{ fontSize: 12, padding: "6px 10px", background: "#EEF2FF", color: "#4F46E5", border: "1px solid #C7D2FE", borderRadius: 8, cursor: "pointer" }}>
            + Suara latar
          </button>
        )}
      </div>

      <div style={BOX}>
        <div style={HEAD}>
          <div style={{ ...H, marginBottom: 0 }}>Transisi Masuk</div>
          <ApplyAll group="transisi" label="transisi" onApplyAll={onApplyAll} />
        </div>
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8, marginBottom: 8 }}>
          <Select
            value={sceneForm.transition_in || "fade"}
            onChange={(v) => patch({ transition_in: v })}
            options={TRANSITION_OPTIONS}
          />
          <Select
            value={sceneForm.transition_dir || "left"}
            onChange={(v) => patch({ transition_dir: v })}
            options={[
              ["left", "Kiri"], ["right", "Kanan"], ["up", "Atas"], ["down", "Bawah"],
            ]}
          />
        </div>
        <Slider
          label="Durasi transisi"
          value={Number(sceneForm.transition_duration) || 0.6}
          onChange={(v) => patch({ transition_duration: v })}
          min={0.1} max={2} step={0.1}
          format={(v) => `${Number(v).toFixed(1)}s`}
        />
        <Field label="Efek suara">
          <SfxSelect value={sceneForm.transition_sfx} onChange={(v) => patch({ transition_sfx: v })} sfx={sfx} />
        </Field>
      </div>

      {(sceneForm.title || "").trim() && (
        <div style={BOX}>
          <div style={HEAD}>
            <div style={{ ...H, marginBottom: 0 }}>Transisi Judul</div>
            <ApplyAll group="judul_konten" label="transisi judul ke konten" onApplyAll={onApplyAll} />
          </div>
          <Field label="Efek">
            <Select value={sceneForm.title_transition || "none"} onChange={(v) => patch({ title_transition: v })} options={TRANSITION_OPTIONS} />
          </Field>
          {(sceneForm.title_transition || "none") !== "none" && (
            <>
              <Slider
                label="Durasi" value={Number(sceneForm.title_transition_duration) || 0.5}
                onChange={(v) => patch({ title_transition_duration: v })} min={0.1} max={2} step={0.1}
                format={(v) => `${Number(v).toFixed(1)}s`}
              />
              <Field label="Efek suara">
                <SfxSelect value={sceneForm.title_transition_sfx} onChange={(v) => patch({ title_transition_sfx: v })} sfx={sfx} />
              </Field>
            </>
          )}
        </div>
      )}

      <div style={BOX}>
        <div style={HEAD}>
          <div style={{ ...H, marginBottom: 0 }}>Narasi</div>
          <ApplyAll group="teks" label="posisi teks" onApplyAll={onApplyAll} />
        </div>
        <Field label="Animasi">
          <Select
            value={sceneForm.anim}
            onChange={(v) => patch({ anim: v })}
            options={[
              ["karaoke", "Karaoke"], ["popin", "Pop In"], ["typewriter", "Typewriter"],
            ]}
          />
        </Field>
        <Field label="Posisi teks">
          <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 44px)", gap: 4 }}>
            {TEXT_POS_GRID.map(([key, icon, label]) => {
              const on = (sceneForm.text_pos || "bottom-center") === key;
              return (
                <button
                  key={key} type="button" title={label} aria-label={label}
                  onClick={() => patch({ text_pos: key })}
                  style={{
                    height: 36, borderRadius: 6, fontSize: 16, cursor: "pointer",
                    border: on ? "2px solid #4F46E5" : "1px solid #D1D5DB",
                    background: on ? "#EEF2FF" : "#fff", color: on ? "#4F46E5" : "#6B7280",
                  }}
                >
                  {icon}
                </button>
              );
            })}
          </div>
        </Field>
      </div>

      <div style={BOX}>
        <div style={HEAD}>
          <div style={{ ...H, marginBottom: 0 }}>Animasi Area (AI)</div>
          <ApplyAll group="area" label="animasi area" onApplyAll={onApplyAll} />
        </div>
        <Field label="Efek">
          <Select
            value={areaDisabled ? "none" : (sceneForm.area_effect || "auto")}
            onChange={(v) => patch({ area_effect: v })}
            options={AREA_EFFECT_OPTIONS}
            disabled={areaDisabled}
          />
        </Field>
        {areaDisabled && (
          <div style={{ fontSize: 11, color: "#B45309" }}>
            Dimatikan: {areaOffReason}.
          </div>
        )}
      </div>

      <div style={BOX}>
        <details>
          <summary style={{ fontSize: 12, fontWeight: 600, color: "#4F46E5", cursor: "pointer", display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <span>🎞️ Cinematic</span>
            <span style={{ display: "flex", gap: 6 }} onClick={(e) => e.stopPropagation()}>
              <ApplyAll group="cinematic" label="efek cinematic" onApplyAll={onApplyAll} />
              <button type="button"
                onClick={() => patchFx({ ...CINE_PRESET })}
                style={{ fontSize: 10, padding: "2px 8px", background: "#4F46E5", color: "#fff", border: "none", borderRadius: 4, cursor: "pointer" }}>
                Preset
              </button>
              <button type="button"
                onClick={() => patchFx({ ...CINE_DEFAULT })}
                style={{ fontSize: 10, padding: "2px 8px", background: "#E5E7EB", color: "#374151", border: "none", borderRadius: 4, cursor: "pointer" }}>
                Reset
              </button>
            </span>
          </summary>
          <div style={{ marginTop: 8 }}>
            <CineControls val={sceneForm.effects || {}} patch={patchFx} idp="scene" />
          </div>
        </details>
      </div>

      <AssetPickerModal
        open={pickerKind !== null}
        title="Pilih Background"
        items={pickerItems}
        kind="bg"
        bgVideos={assetsApi.assets.bgVideos}
        selected={pickerSelected}
        onSelect={onPickerSelect}
        onClose={() => setPickerKind(null)}
        rev={assetsApi.rev}
      />
    </>
  );
}
