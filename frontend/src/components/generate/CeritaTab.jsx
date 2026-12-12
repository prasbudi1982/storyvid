import React, { useState } from "react";
import Card from "../common/Card";
import Collapsible from "../common/Collapsible";
import Field from "../common/Field";
import Select from "../common/Select";
import Slider from "../common/Slider";
import LatarAI from "./LatarAI";
import { inputStyle } from "../../styles/theme";
import { api } from "../../api/client";
import { INTRO_BG_OPTIONS } from "../../constants";
import { TRANSITION_OPTIONS, BG_SOURCE_OPTIONS, BG_MIX_OPTIONS, BOARD_THEME_OPTIONS, BOARD_TEXT_ANIM_OPTIONS, BOARD_COUNTER_OPTIONS, BOARD_SLIDE_OPTIONS, BOARD_FRAME_OPTIONS, BOARD_STEPS_OPTIONS, BOARD_ENTER_OPTIONS, BOARD_POST_OPTIONS, COLLAGE_DEFAULT, BG2D_STYLE_OPTIONS, STORY_DEFAULT, STORY_GENRE_OPTIONS, STORY_SETTING_OPTIONS, STORY_TIME_OPTIONS, STORY_SETTING_BY_GENRE, STORY_TIME_BY_GENRE, STORY_INTENSITY_OPTIONS, COLLAGE_ENTER_OPTIONS, COLLAGE_MOTION_OPTIONS, COLLAGE_BG_OPTIONS, INTRO_ANIM_OPTIONS, HOOK_MODE_OPTIONS, OPEN_MODE_OPTIONS, RECAP_MODE_OPTIONS } from "../../constants";

export default function CeritaTab({
  assetsApi, fonts,
  theme, setTheme, size, setSize, fps, setFps, outName, setOutName,
  introText, setIntroText,
  introPauseBefore, setIntroPauseBefore, introPauseAfter, setIntroPauseAfter,
  openTransition, setOpenTransition, openTransitionDuration, setOpenTransitionDuration, openSfx, setOpenSfx, sfx,
  typingSound, setTypingSound, typingSoundVolume, setTypingSoundVolume,
  introAnim = "typewriter", setIntroAnim,
  coldOpen = false, setColdOpen, recapMode = "off", setRecapMode, recapTitle = "", setRecapTitle,
  recapPoints = "", setRecapPoints,
  hookMode = "off", setHookMode, hookText = "", setHookText, hookAnim = "word", setHookAnim,
  introBg = "", setIntroBg,
  concept = "off", setConcept,
  openMode = "title", setOpenMode, openAnim = "fade", setOpenAnim,
  bgSource, setBgSource, bgMix = "off", setBgMix, bg2dPalette, setBg2dPalette,
  bg2dStyle, setBg2dStyle, bg2dBoardTheme, setBg2dBoardTheme, bg2dTextAnim, setBg2dTextAnim, bg2dCounter, setBg2dCounter, bg2dSlide, setBg2dSlide, bg2dFrame = "", setBg2dFrame, bg2dSteps = "", setBg2dSteps, bg2dEnter = "", setBg2dEnter, bg2dPost = "", setBg2dPost, bg2dDim = 0.4, setBg2dDim, collage = COLLAGE_DEFAULT, setCollage, story = STORY_DEFAULT, setStory,
  onUploadStoryJson, onDraft, drafting, sceneCount,
  aiStyle, setAiStyle, webSearch = false, setWebSearch, referenceText = "", setReferenceText, stylePreset = "", setStylePreset, stylePresets = [], onApplyPreset,
  scriptFormat = "", setScriptFormat, scriptFormats = [], scriptFormatsErr = false,
  sentencesPerScene = 6, setSentencesPerScene,
  onSaveStory, promptResult,
  onExtend, extending = false, series = { episode: 1 }, extendDirection = "", setExtendDirection, onResetSeries,
}) {
  const [uploadingJson, setUploadingJson] = useState(false);
  const [storyJson, setStoryJson] = useState(null);
  const [ytUrl, setYtUrl] = useState("");
  const [webQuery, setWebQuery] = useState("");
  const [refBusy, setRefBusy] = useState("");
  const [refMsg, setRefMsg] = useState("");

  // Hasil transkrip/web ditambahkan ke kolom referensi (bukan menimpa) supaya bisa digabung lalu disunting sebelum draft.
  const addRef = (head, body) => {
    if (!setReferenceText) return;
    setReferenceText((referenceText ? referenceText.trimEnd() + "\n\n" : "") + head + "\n" + body);
  };
  const fetchYoutube = async () => {
    if (!ytUrl.trim() || refBusy) return;
    setRefBusy("yt"); setRefMsg("");
    try {
      const d = await api("/api/reference/youtube", { method: "POST", json: { url: ytUrl.trim() } });
      addRef(`### Video YouTube (${d.source === "transkrip" ? "transkrip" : "catatan Gemini"})`, d.text);
      setYtUrl("");
      setRefMsg(d.source === "transkrip" ? "Transkrip ditambahkan. Sunting lalu buat draft." : "Transkrip diblokir, isi video dibaca Gemini. Sunting lalu buat draft.");
    } catch (err) {
      setRefMsg("Gagal: " + err.message);
    } finally { setRefBusy(""); }
  };
  const searchWeb = async () => {
    const q = (webQuery.trim() || theme || "").trim();
    if (!q || refBusy) { if (!q) setRefMsg("Isi kata kunci atau tema dulu."); return; }
    setRefBusy("web"); setRefMsg("");
    try {
      const d = await api("/api/reference/web", { method: "POST", json: { query: q } });
      addRef(`### Web: ${q}`, d.text);
      setRefMsg("Hasil web ditambahkan. Hapus bagian yang tidak perlu lalu buat draft.");
    } catch (err) {
      setRefMsg("Gagal: " + err.message);
    } finally { setRefBusy(""); }
  };
  const patchStory = (p) => setStory && setStory((prev) => ({ ...STORY_DEFAULT, ...prev, ...p }));
  const hybridOn = bgSource === "2d" && bg2dStyle === "hybrid";         // hybrid: kartu papan dan kartu cerita tampil bersamaan
  const storyOn = bgSource === "2d" && (bg2dStyle === "story" || hybridOn);
  const boardOn = bgSource === "2d" && bg2dStyle !== "story";           // papan presentasi (board atau hybrid)
  const boardUsed = boardOn || (bgSource === "file" && (bgMix === "card" || bgMix === "backdrop"));
  const collageOn = bgSource === "file" && bgMix === "collage";
  const patchCollage = (p) => setCollage && setCollage((prev) => ({ ...COLLAGE_DEFAULT, ...prev, ...p }));
  const A = assetsApi?.assets || {};
  const bgImageOptions = (A.backgrounds || [])
    .filter((n) => !/^obj_scene_\d+_\d+$/.test(n) && !(A.bgVideos || []).includes(n) && !(A.bgAnim || []).includes(n))
    .map((n) => [n, n]);

  const handleJson = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploadingJson(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      const data = await api("/api/upload-story", { method: "POST", form: fd });
      setStoryJson(data);
      onUploadStoryJson(data, { notify: true });
    } catch (err) {
      alert("Gagal memuat JSON cerita: " + err.message);
    } finally {
      e.target.value = "";
      setUploadingJson(false);
    }
  };


  return (
    <>
      <Card title="Tema Cerita">
        <Field label="Tema">
          <textarea
            value={theme}
            onChange={(e) => setTheme(e.target.value)}
            placeholder="Contoh: Kisah penjual kopi keliling"
            style={{ ...inputStyle, width: "100%", minHeight: 90, resize: "vertical" }}
          />
        </Field>
        <label style={{ display: "flex", alignItems: "flex-start", gap: 8, fontSize: 12, color: "#374151", marginBottom: 8, cursor: "pointer" }}>
          <input
            type="checkbox" checked={!!aiStyle} onChange={(e) => setAiStyle(e.target.checked)}
            style={{ marginTop: 2 }}
          />
          <span>
            <b>AI atur gaya video</b> (transisi, font, cinematic). Matikan agar gaya scene yang sudah Anda isi tidak ditimpa saat draft ulang
          </span>
        </label>
        <label style={{ display: "flex", alignItems: "flex-start", gap: 8, fontSize: 12, color: "#374151", marginBottom: 8, cursor: "pointer" }}>
          <input
            type="checkbox" checked={!!webSearch} onChange={(e) => setWebSearch && setWebSearch(e.target.checked)}
            style={{ marginTop: 2 }}
          />
          <span>
            <b>Cari referensi web</b> (Tavily) untuk fakta terbaru. Cocok untuk topik berita, sejarah, sains; tidak perlu untuk fiksi
          </span>
        </label>
        <div style={{ border: "1px solid #E5E7EB", borderRadius: 10, padding: 10, marginBottom: 10, background: "#F9FAFB" }}>
          <div style={{ fontSize: 13, fontWeight: 700, color: "#374151", marginBottom: 6 }}>Bahan referensi (bisa disunting)</div>
          <div style={{ display: "flex", gap: 6, marginBottom: 6 }}>
            <input
              type="text" value={ytUrl} onChange={(e) => setYtUrl(e.target.value)} placeholder="Link YouTube"
              style={{ ...inputStyle, flex: 1, minWidth: 0 }}
            />
            <button
              type="button" onClick={fetchYoutube} disabled={!!refBusy || !ytUrl.trim()}
              style={{ padding: "0 12px", borderRadius: 8, border: "none", background: refBusy || !ytUrl.trim() ? "#C7D2FE" : "#6366F1", color: "#fff", fontSize: 12, fontWeight: 700, whiteSpace: "nowrap" }}
            >{refBusy === "yt" ? "Mengambil..." : "Ambil transkrip"}</button>
          </div>
          <div style={{ display: "flex", gap: 6, marginBottom: 6 }}>
            <input
              type="text" value={webQuery} onChange={(e) => setWebQuery(e.target.value)} placeholder="Kata kunci web (kosong = pakai tema)"
              style={{ ...inputStyle, flex: 1, minWidth: 0 }}
            />
            <button
              type="button" onClick={searchWeb} disabled={!!refBusy}
              style={{ padding: "0 12px", borderRadius: 8, border: "none", background: refBusy ? "#C7D2FE" : "#0EA5E9", color: "#fff", fontSize: 12, fontWeight: 700, whiteSpace: "nowrap" }}
            >{refBusy === "web" ? "Mencari..." : "Cari web"}</button>
          </div>
          {refMsg && <div style={{ fontSize: 12, color: refMsg.startsWith("Gagal") ? "#B91C1C" : "#047857", marginBottom: 6 }}>{refMsg}</div>}
          <textarea
            value={referenceText} onChange={(e) => setReferenceText && setReferenceText(e.target.value)}
            placeholder="Hasil transkrip / pencarian muncul di sini. Edit, hapus, atau tulis sendiri; isinya dipakai AI sebagai bahan draft."
            style={{ ...inputStyle, width: "100%", minHeight: 130, resize: "vertical", fontSize: 12 }}
          />
          <div style={{ display: "flex", justifyContent: "space-between", fontSize: 11, color: "#6B7280", marginTop: 4 }}>
            <span>Bila terisi, pembacaan otomatis link YouTube dan centang Cari referensi web dilewati.{referenceText.length > 12000 ? " Hanya 12.000 karakter pertama dipakai." : ""}</span>
            <button type="button" onClick={() => { setReferenceText && setReferenceText(""); setRefMsg(""); }} disabled={!referenceText}
              style={{ border: "none", background: "none", color: referenceText ? "#B91C1C" : "#9CA3AF", fontSize: 11, fontWeight: 700 }}>Kosongkan</button>
          </div>
        </div>
        <Field label="Format naskah" hint="Gaya draft AI; mengisi Konsep Video">
          <Select
            value={scriptFormat}
            onChange={setScriptFormat}
            options={[["", "Otomatis (sesuai tema)"], ...scriptFormats.filter((f) => f.main !== false || f.id === scriptFormat).map((f) => [f.id, f.label + (f.main === false ? " (format lama)" : "") + (f.film === "good" ? " 🎬" : "")])]}
          />
        </Field>
        {scriptFormatsErr && (
          <div style={{ fontSize: 11, color: "#B45309", marginTop: -4, marginBottom: 8 }}>
            ⚠ Server belum memuat daftar format. Memakai daftar cadangan; format baru baru berpengaruh setelah backend diperbarui dan server di-restart.
          </div>
        )}
        {scriptFormat && (
          <div style={{ fontSize: 11, color: "#6B7280", marginTop: -4, marginBottom: 8 }}>
            {(scriptFormats.find((f) => f.id === scriptFormat) || {}).desc}
            <div style={{ marginTop: 3, color: { good: "#047857", ok: "#B45309", poor: "#B91C1C" }[(scriptFormats.find((f) => f.id === scriptFormat) || {}).film] || "#6B7280" }}>
              🎬 {(scriptFormats.find((f) => f.id === scriptFormat) || {}).film_note}
            </div>
          </div>
        )}
        <Field label="Gaya video">
          <Select
            value={stylePreset}
            onChange={setStylePreset}
            options={[["", "Otomatis (AI)"], ...stylePresets.map((p) => [p.id, p.label])]}
          />
        </Field>
        {stylePreset && (
          <div style={{ fontSize: 11, color: "#6B7280", marginTop: -4, marginBottom: 8 }}>
            {(stylePresets.find((p) => p.id === stylePreset) || {}).desc}
            <button
              type="button" onClick={onApplyPreset} disabled={!sceneCount}
              style={{
                display: "block", width: "100%", marginTop: 6, padding: "8px 10px", borderRadius: 8,
                border: "1px solid #C7D2FE", background: "#EEF2FF", color: "#3730A3", fontSize: 12, fontWeight: 600,
                cursor: sceneCount ? "pointer" : "not-allowed", opacity: sceneCount ? 1 : 0.6,
              }}
            >
              🎨 Terapkan ke semua scene ({sceneCount})
            </button>
          </div>
        )}
        <Slider
          label="Kalimat per scene" value={sentencesPerScene} onChange={(v) => setSentencesPerScene(Number(v))}
          min={2} max={14} step={1} format={(v) => `maks ${v} (min ${Math.max(2, Math.round(Number(v) * 0.6))})`}
        />
        <button
          type="button" onClick={onDraft} disabled={drafting || extending}
          style={{
            width: "100%", marginBottom: 6, padding: "10px 12px", borderRadius: 10, border: "none",
            background: drafting ? "#C7D2FE" : "#10B981", color: "#fff", fontSize: 13, fontWeight: 700,
            cursor: drafting ? "not-allowed" : "pointer",
          }}
        >
          {drafting ? "Menulis draft..." : sceneCount > 0 ? `✨ Buat Ulang Draft (${sceneCount} scene)` : "✨ Buat Draft AI"}
        </button>
        <div style={{ borderTop: "1px dashed #D1D5DB", paddingTop: 10, marginBottom: 12 }}>
          <Field label="Arahan episode berikutnya (opsional)">
            <textarea
              value={extendDirection}
              onChange={(e) => setExtendDirection && setExtendDirection(e.target.value)}
              placeholder="Contoh: Budi bertemu saingan baru"
              style={{ ...inputStyle, width: "100%", minHeight: 60, resize: "vertical" }}
            />
          </Field>
          <button
            type="button" onClick={onExtend} disabled={drafting || extending || sceneCount === 0}
            style={{
              width: "100%", marginBottom: 6, padding: "10px 12px", borderRadius: 10, border: "none",
              background: drafting || extending || sceneCount === 0 ? "#C7D2FE" : "#F59E0B", color: "#fff", fontSize: 13, fontWeight: 700,
              cursor: drafting || extending || sceneCount === 0 ? "not-allowed" : "pointer",
            }}
          >
            {extending ? "Menulis episode..." : `📚 Buat Episode ${(series.episode || 1) + 1} (timpa ep. ${series.episode || 1})`}
          </button>
          <div style={{ fontSize: 11, color: "#6B7280" }}>
            {sceneCount === 0 ? "Belum ada scene." : ""}
            {(series.episode || 1) > 1 && onResetSeries ? (
              <>
                {" "}
                <button type="button" onClick={() => { if (window.confirm("Reset serial ke episode 1 (ringkasan alur, tokoh, dan gaya gambar serial dihapus)?")) onResetSeries(); }}
                  style={{ background: "none", border: "none", color: "#B45309", textDecoration: "underline", fontSize: 11, cursor: "pointer", padding: 0 }}>
                  Reset serial
                </button>
              </>
            ) : null}
          </div>
        </div>
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
          <Field label="Ukuran">
            <Select
              value={size}
              onChange={setSize}
              options={[
                ["540x960", "540×960 (Portrait)"],
                ["720x1280", "720×1280 (Portrait HD)"],
                ["360x640", "360×640 (Kecil)"],
                ["1080x1920", "1080×1920 (Full HD)"],
              ]}
            />
          </Field>
          <Field label="FPS">
            <input
              type="number" min="12" max="60" value={fps}
              onChange={(e) => setFps(e.target.value)}
              style={{ ...inputStyle, width: "100%" }}
            />
          </Field>
        </div>
      </Card>

      <Card title="Latar">
        <Field
          label="Sumber"
          hint="Berlaku untuk semua scene"
        >
          <Select value={bgSource} onChange={setBgSource} options={BG_SOURCE_OPTIONS} />
        </Field>
        {bgSource === "file" && (
          <Field
            label="Gabung 2D"
            hint={bgMix === "collage" ? "1 objek = 1 gambar: obj_scene_<n>_<k>" : bgMix === "backdrop" ? "Papan 2D tampil di atas gambar/video scene" : "Foto per kalimat (maks 4)"}
          >
            <Select value={bgMix} onChange={setBgMix} options={BG_MIX_OPTIONS} />
          </Field>
        )}
        {bgSource === "2d" && (
          <Field label="Gaya 2D" hint="Papan presentasi untuk explainer, Cerita untuk video bercerita, Hybrid = papan tampil di atas adegan cerita">
            <Select value={bg2dStyle} onChange={setBg2dStyle} options={BG2D_STYLE_OPTIONS} />
          </Field>
        )}
      </Card>

      {storyOn && (
        <Card title="Adegan cerita">
          <div style={{ fontSize: 11, color: "#6B7280", marginBottom: 10 }}>
            Karakter siluet, latar bersuasana, dan efek yang dipicu kalimat, menyesuaikan genre. Adegan disusun AI dari narasi (cadangan: kata kunci).
          </div>
          <Field label="Genre"><Select value={story.genre} onChange={(v) => patchStory({ genre: v, setting: "", time: "" })} options={STORY_GENRE_OPTIONS} /></Field>
          <Field label="Lokasi" hint="Kosong = ikut cerita; terisi = dipakai semua scene"><Select value={story.setting} onChange={(v) => patchStory({ setting: v })} options={STORY_SETTING_BY_GENRE[story.genre] || STORY_SETTING_OPTIONS} /></Field>
          <Field label="Waktu / cuaca"><Select value={story.time} onChange={(v) => patchStory({ time: v })} options={STORY_TIME_BY_GENRE[story.genre] || STORY_TIME_OPTIONS} /></Field>
          <Field label="Model tokoh" hint="Berlaku untuk semua genre"><Select value={story.look || "silhouette"} onChange={(v) => patchStory({ look: v })} options={[["silhouette", "Otomatis (sesuai genre)"], ["shadow", "Siluet"], ["color", "Berwarna"], ["modern", "Modern"], ["stickman", "Stickman"]]} /></Field>
        </Card>
      )}

      {bgSource === "file" && bgMix === "collage" && (
        <Card title="Kolase objek">
          <div style={{ fontSize: 11, color: "#6B7280", marginBottom: 10 }}>
            Tiap objek = satu PNG transparan: <b>obj_scene_&lt;n&gt;_&lt;k&gt;</b>. Objek muncul saat kata pemicunya diucapkan.
            Gambar berlatar polos dipotong otomatis saat diunggah. Atur per objek di tab Scene.
          </div>
          <Field label="Gaya masuk" hint="Menimpa pilihan AI. Isian per objek di tab Scene tetap menang">
            <Select value={collage.enter} onChange={(v) => patchCollage({ enter: v })} options={COLLAGE_ENTER_OPTIONS} />
          </Field>
          <Field label="Gerak bawaan" hint="Gerak halus setelah objek tampil">
            <Select value={collage.motion} onChange={(v) => patchCollage({ motion: v })} options={COLLAGE_MOTION_OPTIONS} />
          </Field>
          <Field label="Teks papan" hint="Judul / kata kunci singkat di atas layar, diganti tiap kalimat. Hanya digambar bila scene punya aset objek">
            <Select value={collage.text === "off" ? "off" : "on"} onChange={(v) => patchCollage({ text: v })} options={[["on", "Tampil"], ["off", "Sembunyikan"]]} />
          </Field>
          <Field label="Latar">
            <Select value={collage.bg} onChange={(v) => patchCollage({ bg: v })} options={COLLAGE_BG_OPTIONS} />
          </Field>
          {collage.bg === "paper" && (
            <Field label="Tema kertas">
              <Select value={bg2dBoardTheme} onChange={setBg2dBoardTheme} options={BOARD_THEME_OPTIONS} />
            </Field>
          )}
          {collage.bg === "color" && (
            <Field label="Warna latar">
              <input
                type="color" value={/^#[0-9a-f]{6}$/i.test(collage.color) ? collage.color : COLLAGE_DEFAULT.color}
                onChange={(e) => patchCollage({ color: e.target.value })}
                style={{ width: 64, height: 36, padding: 2, border: "1px solid #CCCCCC", borderRadius: 8, background: "#fff" }}
              />
            </Field>
          )}
          {collage.bg === "image" && (
            <Field label="Gambar latar" hint="Kosong = bg_scene_<n>, lalu gambar bg scene">
              <Select value={collage.image} onChange={(v) => patchCollage({ image: v })} options={bgImageOptions} placeholder="(otomatis)" />
            </Field>
          )}
        </Card>
      )}

      {boardUsed && (
        <Card title="Papan">
            <Field label="Tema papan">
              <Select value={bg2dBoardTheme} onChange={setBg2dBoardTheme} options={BOARD_THEME_OPTIONS} />
            </Field>
            <Field label="Animasi teks papan" hint="Cara teks, daftar, dan tabel muncul">
              <Select value={bg2dTextAnim} onChange={setBg2dTextAnim} options={BOARD_TEXT_ANIM_OPTIONS} />
            </Field>
        </Card>
      )}

      {(boardUsed || storyOn || collageOn) && (
        <Card title="Tampilan">
          <Field label="Tampilan film" hint="Vignette, grain, blend">
            <Select value={bg2dPost} onChange={setBg2dPost} options={BOARD_POST_OPTIONS} />
          </Field>
          {(hybridOn || (bgSource === "file" && bgMix === "backdrop")) && (
            <Slider
              label="Redup latar"
              value={hybridOn ? (Number.isFinite(Number(story.dim)) ? Number(story.dim) : 0.4) : bg2dDim}
              onChange={(v) => (hybridOn ? patchStory({ dim: Number(v) }) : setBg2dDim(Number(v)))}
              min={0} max={0.85} step={0.05}
              format={(v) => (Number(v) <= 0 ? "mati" : `${Math.round(Number(v) * 100)}%`)}
            />
          )}
        </Card>
      )}

      {(boardUsed || storyOn) && (
        <Collapsible title="Lanjutan (2D)">
          {boardUsed && (
            <>
            <Field label="Counter angka" hint="75%, Rp 1.500.000 berhitung naik dari 0">
              <Select value={bg2dCounter} onChange={setBg2dCounter} options={BOARD_COUNTER_OPTIONS} />
            </Field>
            <Field label="Slide papan" hint="Satu layar per kalimat">
              <Select value={bg2dSlide} onChange={setBg2dSlide} options={BOARD_SLIDE_OPTIONS} />
            </Field>
            <Field label="Wadah perangkat" hint="Bingkai ponsel, jendela, atau kartu">
              <Select value={bg2dFrame} onChange={setBg2dFrame} options={BOARD_FRAME_OPTIONS} />
            </Field>
            <Field label="Nomor langkah" hint="Badge urutan pada elemen">
              <Select value={bg2dSteps} onChange={setBg2dSteps} options={BOARD_STEPS_OPTIONS} />
            </Field>
            </>
          )}
          {storyOn && (
            <>
          <Field label="Intensitas efek" hint="Kilat, guncangan, zoom kaget, detak jantung"><Select value={story.intensity} onChange={(v) => patchStory({ intensity: v })} options={STORY_INTENSITY_OPTIONS} /></Field>
          <Field label="Kamera pelan mendekat"><Select value={story.camera} onChange={(v) => patchStory({ camera: v })} options={[["on", "Aktif"], ["off", "Mati"]]} /></Field>
          <Field label="Perencana adegan"><Select value={story.planner} onChange={(v) => patchStory({ planner: v })} options={[["ai", "AI (cadangan kata kunci)"], ["keyword", "Kata kunci saja (offline)"]]} /></Field>
          <LatarAI />
            </>
          )}
        </Collapsible>
      )}

      <Card title="Pembuka">
        <Field label="Efek kartu masuk" hint="Hook, intro, judul, ringkasan: hanya bila Transisi awal = tanpa transisi">
          <Select value={bg2dEnter} onChange={setBg2dEnter} options={BOARD_ENTER_OPTIONS} />
        </Field>
        <Field label="Transisi awal" hint="Detik pertama video">
          <Select value={openTransition} onChange={setOpenTransition} options={TRANSITION_OPTIONS} />
        </Field>
        {openTransition !== "none" && (
          <>
            <Slider
              label="Durasi" value={openTransitionDuration}
              onChange={setOpenTransitionDuration} min={0.2} max={3} step={0.1}
              format={(v) => `${Number(v).toFixed(1)}s`}
            />
            <Field label="Efek suara">
              <Select
                value={openSfx} onChange={setOpenSfx} placeholder="(tanpa suara)"
                options={sfx?.options || []}
              />
            </Field>
          </>
        )}
      </Card>

      <Card title="Teks Intro">
        <Field
          label="Teks intro"
          hint="Kosong = tanpa intro"
        >
          <input
            type="text" value={introText}
            onChange={(e) => setIntroText(e.target.value)}
            placeholder="Contoh: Kisah Penjual Kopi"
            style={{ ...inputStyle, width: "100%" }}
          />
        </Field>
        <Field label="Font">
          <Select
            value={fonts.introFont}
            onChange={fonts.setIntroFont}
            placeholder="(default / ikut sistem)"
            options={fonts.fonts.map((f) => [f.id, f.label])}
          />
        </Field>
        {introText.trim() && (
          <>
            <Slider
              label="Jeda sebelum" value={introPauseBefore}
              onChange={setIntroPauseBefore} min={0} max={10} step={0.5}
              format={(v) => `${Number(v).toFixed(1)}s`}
            />
            <Slider
              label="Jeda sesudah" value={introPauseAfter}
              onChange={setIntroPauseAfter} min={0} max={10} step={0.5}
              format={(v) => `${Number(v).toFixed(1)}s`}
            />
          </>
        )}
        <Field label="Animasi">
          <Select
            value={introAnim}
            onChange={setIntroAnim}
            options={INTRO_ANIM_OPTIONS}
          />
        </Field>
        <div style={{ marginTop: 4 }}>
          <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13, color: "#374151", cursor: "pointer" }}>
            <input
              type="checkbox"
              checked={!!typingSound}
              disabled={introAnim !== "typewriter"}
              onChange={(e) => setTypingSound(e.target.checked)}
            />
            Suara mesin ketik{introAnim !== "typewriter" ? " (khusus typewriter)" : ""}
          </label>
          {typingSound && (
            <div style={{ marginTop: 6 }}>
              <Slider
                label="Volume"
                value={typingSoundVolume}
                onChange={setTypingSoundVolume}
                min={0} max={1} step={0.05}
                format={(v) => `${Math.round(v * 100)}%`}
              />
            </div>
          )}
        </div>
      </Card>

      <Card title="Konsep Video">
        <div style={{ marginBottom: 8 }}>
          <label style={{ display: "flex", alignItems: "flex-start", gap: 8, fontSize: 13, color: "#374151", cursor: "pointer" }}>
            <input type="checkbox" checked={!!coldOpen} onChange={(e) => setColdOpen(e.target.checked)} />
            <span>
              Cold open (tanpa intro &amp; kartu judul)
            </span>
          </label>
        </div>
        <Field
          label="Ringkasan akhir"
          hint="Kartu poin di akhir video"
        >
          <Select value={recapMode} onChange={setRecapMode} options={RECAP_MODE_OPTIONS} />
        </Field>
        {recapMode !== "off" && (
          <Field label="Judul ringkasan" hint="Kosong = Ringkasan">
            <input
              value={recapTitle}
              onChange={(e) => setRecapTitle(e.target.value)}
              maxLength={40}
              style={{ ...inputStyle, width: "100%" }}
            />
          </Field>
        )}
        {recapMode === "text" && (
          <Field label="Poin ringkasan" hint="Satu per baris (2-6)">
            <textarea
              value={recapPoints}
              onChange={(e) => setRecapPoints(e.target.value)}
              placeholder={"Catat semua pengeluaran\nSisihkan tabungan lebih dulu"}
              style={{ ...inputStyle, width: "100%", minHeight: 90, resize: "vertical" }}
            />
          </Field>
        )}
        <Field
          label="Hook pembuka"
          hint="Kalimat menarik sebelum intro"
        >
          <Select value={hookMode} onChange={setHookMode} options={HOOK_MODE_OPTIONS} />
        </Field>
        {hookMode === "text" && (
          <Field label="Teks hook">
            <input
              value={hookText}
              onChange={(e) => setHookText(e.target.value)}
              maxLength={300}
              placeholder="Mis. Tahukah kamu, gajimu habis karena satu kebiasaan ini?"
              style={{ ...inputStyle, width: "100%" }}
            />
          </Field>
        )}
        {hookMode !== "off" && (
          <Field label="Animasi hook">
            <Select value={hookAnim} onChange={setHookAnim} options={INTRO_ANIM_OPTIONS} />
          </Field>
        )}
        <Field
          label="Latar teks hook & intro"
          hint="Polos = tanpa latar"
        >
          <Select value={introBg} onChange={setIntroBg} options={INTRO_BG_OPTIONS} />
        </Field>
        <Field
          label="Pembuka scene"
          hint="Kartu quote di tiap scene"
        >
          <Select value={openMode} onChange={setOpenMode} options={OPEN_MODE_OPTIONS} />
        </Field>
        {openMode === "quote" && (
          <Field label="Animasi quote">
            <Select value={openAnim} onChange={setOpenAnim} options={INTRO_ANIM_OPTIONS} />
          </Field>
        )}
      </Card>

      <Card title="Simpan / Impor JSON">
        <button
          type="button" onClick={onSaveStory}
          style={{
            width: "100%", marginBottom: 6, padding: "9px 12px", borderRadius: 8, border: "none",
            background: "#0EA5E9", color: "#fff", fontSize: 12, fontWeight: 700, cursor: "pointer",
          }}
        >
          💾 Simpan JSON
        </button>
        <label
          style={{
            display: "flex", alignItems: "center", gap: 8,
            padding: "8px 12px",
            background: uploadingJson ? "#C7D2FE" : "#6366F1",
            color: "#fff", borderRadius: 8, fontSize: 12, fontWeight: 700,
            cursor: uploadingJson ? "not-allowed" : "pointer", whiteSpace: "nowrap",
          }}
        >
          Impor JSON
          <input
            type="file" accept=".json"
            onChange={handleJson} disabled={uploadingJson}
            style={{ display: "none" }}
          />
        </label>
        {storyJson && (
          <div
            style={{
              marginTop: 10, padding: 10, background: "#F0FDF4",
              border: "1px solid #BBF7D0", borderRadius: 8,
              fontSize: 12, color: "#166534",
            }}
          >
            <div style={{ fontWeight: 700, marginBottom: 4 }}>✓ JSON dimuat</div>
            <div><b>Tema:</b> {storyJson.theme || "(kosong)"}</div>
            <div><b>Intro:</b> {storyJson.intro_text || "(kosong)"}</div>
            <div><b>Scene:</b> {storyJson.scenes?.length || 0}</div>
          </div>
        )}
      </Card>

      <Card title="Output">
        <Field label="Nama file (opsional)" hint="Kosong = otomatis">
          <input
            type="text" value={outName}
            onChange={(e) => setOutName(e.target.value)}
            placeholder="Contoh: kisah_kopi.mp4"
            style={{ ...inputStyle, width: "100%" }}
          />
        </Field>
      </Card>
    </>
  );
}
