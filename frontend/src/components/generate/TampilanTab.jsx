import React, { useState } from "react";
import Card from "../common/Card";
import Field from "../common/Field";
import Select from "../common/Select";
import Slider from "../common/Slider";
import { askName } from "../common/NamePrompt";
import AssetPickerModal from "../modals/AssetPickerModal";
import { api, mediaUrl } from "../../api/client";
import CineControls from "./CineControls";
import StickerCard from "./StickerCard";
import { baseName, INTRO_QUOTE_OPTIONS, TRANSITION_OPTIONS, AREA_EFFECT_OPTIONS, CINE_DEFAULT, CINE_PRESET, KEYPOP_STYLE_OPTIONS } from "../../constants";

export default function TampilanTab({
  fonts, highlightStyle, setHighlightStyle,
  quoteStyle, setQuoteStyle, emphasisStyle, setEmphasisStyle, emphasisColor = "", setEmphasisColor,
  narasiDisplay = "full", setNarasiDisplay, keypopStyle = "auto", setKeypopStyle,
  introStyle, setIntroStyle, introQuote, setIntroQuote,
  introFontMode, setIntroFontMode, introFontPct, setIntroFontPct,
  assetsApi, introText, endPause, setEndPause,
  titleDuration, setTitleDuration, selectedTitleMedia, setSelectedTitleMedia,
  introTransition, setIntroTransition, scene1Transition = "", bgSource = "file",
  introEffects, setIntroEffects, introAreaEffect, setIntroAreaEffect,
  stickers, setStickers,
}) {
  const is2d = bgSource === "2d";
  const [pickerOpen, setPickerOpen] = useState(false);
  const [uploadingTitle, setUploadingTitle] = useState(false);
  const pickerItems = assetsApi.assets.backgrounds.filter(
    (n) => !assetsApi.assets.bgVideos.includes(n) && !assetsApi.assets.bgAnim.includes(n),
  );
  const patchIntroFx = (p) => setIntroEffects((prev) => ({ ...prev, ...p }));
  const estIntroTyping = introText ? Math.max(3, introText.length / 10) : 0;
  const estTotal = introText ? 1 + estIntroTyping + 3 : 0;

  const handleUploadTitle = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const def = baseName(file.name);
    const asked = await askName("Nama gambar judul", def, { title: "Upload Gambar Judul", fileName: file.name, noSpace: true, okLabel: "Upload", hint: "Dipakai AI. Tanpa spasi." });
    if (asked === null) { e.target.value = ""; return; }
    setUploadingTitle(true);
    try {
      const d = await assetsApi.uploadForScene(file, "bg", asked.trim() || def);
      setSelectedTitleMedia(d.name);
    } catch (err) {
      alert("Gagal upload: " + err.message);
    } finally {
      e.target.value = "";
      setUploadingTitle(false);
    }
  };

  const quoteOn = introQuote ?? INTRO_QUOTE_OPTIONS.map((o) => o[0]);
  const toggleQuote = (id, on) =>
    setIntroQuote(INTRO_QUOTE_OPTIONS.map((o) => o[0]).filter((k) => (k === id ? on : quoteOn.includes(k))));
  return (
    <>
      <Card title="Gambar Judul">
        {is2d ? (
          <div style={{ fontSize: 11, color: "#6B7280", background: "#F3F4F6", borderRadius: 8, padding: 8, marginBottom: 8 }}>
            Background 2D otomatis; gambar judul tidak dipakai.
          </div>
        ) : (
          <>
        <Field
          label="Gambar opening"
          hint="Gambar diam"
        >
          <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            <div style={{ display: "flex", gap: 6, alignItems: "center", flexWrap: "wrap" }}>
              <span style={{ fontSize: 12, color: "#6B7280", flex: "1 1 100%" }}>
                {selectedTitleMedia ? `📌 ${selectedTitleMedia}` : "(belum dipilih)"}
              </span>
              <button
                type="button"
                onClick={() => setPickerOpen(true)}
                style={{
                  padding: "8px 14px", background: "#6366F1", color: "#fff",
                  border: "none", borderRadius: 10, fontSize: 13,
                  fontWeight: 600, cursor: "pointer",
                }}
              >
                Pilih dari Gallery
              </button>
              <label
                style={{
                  padding: "8px 14px",
                  background: uploadingTitle ? "#C7D2FE" : "#10B981",
                  color: "#fff", borderRadius: 10, fontSize: 13,
                  fontWeight: 600, cursor: uploadingTitle ? "not-allowed" : "pointer",
                  whiteSpace: "nowrap",
                }}
              >
                {uploadingTitle ? "Mengunggah..." : "Upload"}
                <input
                  type="file" accept="image/*"
                  onChange={handleUploadTitle}
                  disabled={uploadingTitle}
                  style={{ display: "none" }}
                />
              </label>
              {selectedTitleMedia && (
                <button
                  type="button"
                  onClick={() => setSelectedTitleMedia("")}
                  style={{
                    padding: "8px 14px", background: "#E5E7EB", color: "#374151",
                    border: "none", borderRadius: 10, fontSize: 13,
                    fontWeight: 600, cursor: "pointer",
                  }}
                >
                  Reset
                </button>
              )}
            </div>
            {selectedTitleMedia && (
              <div style={{ textAlign: "center" }}>
                <img
                  src={mediaUrl(`/api/asset/bg/${encodeURIComponent(selectedTitleMedia)}`, { v: assetsApi.rev })}
                  alt={selectedTitleMedia}
                  style={{ maxWidth: "100%", maxHeight: 120, borderRadius: 8, background: "#e2e8f0" }}
                />
              </div>
            )}
          </div>
        </Field>
        <Field
          label="Gambar pre-roll"
          hint="Dari tab Aset"
        >
          {assetsApi.assets.titles.length === 0 ? (
            <div style={{ fontSize: 12, color: "#9CA3AF" }}>Belum ada. Upload di tab Aset.</div>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
              {assetsApi.assets.titles.map((t) => (
                <label key={t} style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13, color: "#374151", cursor: "pointer" }}>
                  <input
                    type="checkbox"
                    checked={assetsApi.selTitle.includes(t)}
                    onChange={(e) => assetsApi.setSelTitle((prev) => (e.target.checked ? [...prev, t] : prev.filter((x) => x !== t)))}
                  />
                  {t}
                </label>
              ))}
            </div>
          )}
        </Field>
          </>
        )}
        {introText ? (
          <div
            style={{
              fontSize: 11, color: "#6B7280", background: "#F3F4F6",
              borderRadius: 8, padding: 8, marginTop: 4,
            }}
          >
            ℹ️ Durasi otomatis dari teks intro: <b>{estTotal.toFixed(1)} dtk</b>
          </div>
        ) : is2d ? null : (
          <Slider
            label="Durasi pre-roll"
            value={titleDuration} onChange={setTitleDuration}
            min={1} max={30} step={0.5}
            format={(v) => `${Number(v).toFixed(1)} dtk`}
          />
        )}
        <Field
          label="Transisi ke scene 1"
          hint="Bila ada judul/intro. Transisi Masuk scene 1 di tab Scene menimpa ini"
        >
          {scene1Transition ? (
            <div style={{ fontSize: 11, color: "#6B7280", background: "#F3F4F6", borderRadius: 8, padding: 8 }}>
              Scene 1 sudah punya transisi sendiri (<b>{scene1Transition}</b>), jadi pengaturan ini tidak dipakai. Ubah di tab Scene, bagian Transisi Masuk.
            </div>
          ) : (
            <Select
              value={introTransition}
              onChange={setIntroTransition}
              options={TRANSITION_OPTIONS}
            />
          )}
        </Field>
      </Card>

      <Card title="Efek Intro">
        <Field
          label="Animasi area (AI)"
          hint="Area dipilih AI"
        >
          <Select value={introAreaEffect} onChange={setIntroAreaEffect} options={AREA_EFFECT_OPTIONS} />
        </Field>
        <details>
          <summary style={{ fontSize: 12, fontWeight: 600, color: "#4F46E5", cursor: "pointer", display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <span>🎞️ Cinematic</span>
            <span style={{ display: "flex", gap: 6 }} onClick={(e) => e.stopPropagation()}>
              <button type="button" onClick={() => patchIntroFx({ ...CINE_PRESET })}
                style={{ fontSize: 10, padding: "2px 8px", background: "#4F46E5", color: "#fff", border: "none", borderRadius: 4, cursor: "pointer" }}>
                Preset
              </button>
              <button type="button" onClick={() => setIntroEffects({ ...CINE_DEFAULT })}
                style={{ fontSize: 10, padding: "2px 8px", background: "#E5E7EB", color: "#374151", border: "none", borderRadius: 4, cursor: "pointer" }}>
                Reset
              </button>
            </span>
          </summary>
          <div style={{ marginTop: 8 }}>
            <CineControls val={introEffects} patch={patchIntroFx} idp="intro" showGlow={false} />
          </div>
        </details>
      </Card>

      {stickers && setStickers && <StickerCard stickers={stickers} setStickers={setStickers} />}

      <Card title="Gaya Intro">
        <Field label="Gaya font">
          <Select
            value={introStyle}
            onChange={setIntroStyle}
            placeholder="(bawaan)"
            options={fonts.fontStyles.map((st) => [st.id, st.label])}
          />
        </Field>
        <Field
          label="Quote style (intro)"
          hint="Boleh lebih dari satu"
        >
          <div style={{ display: "flex", flexWrap: "wrap", gap: 14 }}>
            {INTRO_QUOTE_OPTIONS.map(([id, label]) => (
              <label key={id} style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 13 }}>
                <input
                  type="checkbox"
                  checked={quoteOn.includes(id)}
                  onChange={(e) => toggleQuote(id, e.target.checked)}
                />
                {label}
              </label>
            ))}
          </div>
        </Field>
        <Field
          label="Ukuran font"
          hint={introFontMode === "auto" ? "Menyesuaikan panjang teks" : "Tetap dikecilkan bila panjang"}
        >
          <Select
            value={introFontMode}
            onChange={setIntroFontMode}
            options={[["auto", "Auto"], ["manual", "Manual"]]}
          />
          {introFontMode === "manual" && (
            <div style={{ marginTop: 8 }}>
              <Slider
                label="Ukuran" value={introFontPct} onChange={setIntroFontPct}
                min={3} max={14} step={0.5} format={(v) => `${v}% lebar`}
              />
            </div>
          )}
        </Field>
      </Card>

      <Card title="Narasi">
        <Field label="Font">
          <Select
            value={fonts.narasiFont}
            onChange={fonts.setNarasiFont}
            placeholder="(bawaan sistem)"
            options={fonts.fonts.map((f) => [f.id, f.label])}
          />
        </Field>
        <Field label="Highlight">
          <Select
            value={highlightStyle}
            onChange={setHighlightStyle}
            placeholder="(bawaan)"
            options={fonts.highlightStyles.map((st) => [st.id, st.label])}
          />
        </Field>
        <Field label="Tampilan" hint="Suara tetap penuh">
          <Select
            value={narasiDisplay}
            onChange={setNarasiDisplay}
            options={[
              ["full", "Narasi penuh"],
              ["highlight", "Hanya quote & emphasis"],
              ["summary", "Ringkasan narasi (kata kunci)"],
              ["keypop", "Kata kunci besar (pop)"],
            ]}
          />
        </Field>
        {narasiDisplay === "keypop" && (
          <Field label="Gaya kata kunci" hint="AI pilih per kata; posisi otomatis">
            <Select
              value={keypopStyle}
              onChange={setKeypopStyle}
              options={KEYPOP_STYLE_OPTIONS}
            />
          </Field>
        )}
        <Field label="Quote style (narasi)">
          <Select
            value={quoteStyle}
            onChange={setQuoteStyle}
            placeholder="(bawaan)"
            options={[
              ["left-border", "Left border"],
              ["bg-shade", "BG shade"],
              ["italic-quote", "Italic quote"],
            ]}
          />
        </Field>
        <Field label="Emphasis style">
          <Select
            value={emphasisStyle}
            onChange={setEmphasisStyle}
            placeholder="(bawaan)"
            options={[
              ["bold", "Bold"],
              ["underline", "Underline"],
              ["bg-highlight", "BG highlight"],
            ]}
          />
        </Field>
        <Field label="Warna emphasis" hint="Warna kata **bold**: emas semua, atau berganti warna per kata kunci (gaya Musafir Waktu)">
          <Select
            value={emphasisColor}
            onChange={setEmphasisColor}
            placeholder="(bawaan: emas)"
            options={[
              ["gold", "Emas"],
              ["rainbow", "Warna-warni (berputar)"],
            ]}
          />
        </Field>
      </Card>

      <Card title="Penutup">
        <Slider
          label="Jeda akhir" value={endPause}
          onChange={setEndPause} min={0} max={10} step={0.5}
          format={(v) => `${Number(v).toFixed(1)}s`}
        />
      </Card>

      <AssetPickerModal
        open={pickerOpen}
        title="Pilih Gambar Opening"
        items={pickerItems}
        kind="bg"
        selected={selectedTitleMedia}
        onSelect={(name) => { setSelectedTitleMedia(name); setPickerOpen(false); }}
        onClose={() => setPickerOpen(false)}
        rev={assetsApi.rev}
      />
    </>
  );
}
