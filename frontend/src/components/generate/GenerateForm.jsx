import React, { useEffect, useState } from "react";
import useAssets from "../../hooks/useAssets";
import useTts from "../../hooks/useTts";
import useBgm from "../../hooks/useBgm";
import useSfx from "../../hooks/useSfx";
import useFonts from "../../hooks/useFonts";
import useScenes from "../../hooks/useScenes";
import { api } from "../../api/client";
import { GEN_SUBTABS, CINE_DEFAULT, SCRIPT_FORMAT_FALLBACK, COLLAGE_DEFAULT, STORY_DEFAULT, STICKER_DEFAULT, KEYPOP_STYLE_IDS } from "../../constants";
import { buildStoryJson, downloadJson } from "../../storyExport";
import SubTabBar from "../layout/SubTabBar";
import CeritaTab from "./CeritaTab";
import SceneTab from "./SceneTab";
import PromptTab from "./PromptTab";
import TampilanTab from "./TampilanTab";
import AudioTab from "./AudioTab";

export default function GenerateForm({ render, active = true, entitiesApi }) {
  const assetsApi = useAssets();
  const tts = useTts();
  const bgm = useBgm();
  const sfx = useSfx();
  const [openTransition, setOpenTransition] = useState("none");
  const [openTransitionDuration, setOpenTransitionDuration] = useState(0.8);
  const [openSfx, setOpenSfx] = useState("");
  const [sfxVolume, setSfxVolume] = useState(0.8);
  const [sentencePause, setSentencePause] = useState("dynamic");
  const [pauseScale, setPauseScale] = useState(1.0);
  const [ttsUnit, setTtsUnit] = useState("scene");
  const [sentencesPerScene, setSentencesPerScene] = useState(6);
  const fonts = useFonts();
  const scenesApi = useScenes();

  const entityIdsKey = (entitiesApi.entities || []).map((e) => e.id).join("|");
  const { setScenes } = scenesApi;
  useEffect(() => {
    const valid = new Set((entitiesApi.entities || []).map((e) => e.id));
    setScenes((prev) => {
      let changed = false;
      const next = prev.map((s) => {
        const list = Array.isArray(s.entities) ? s.entities : [];
        const kept = list.filter((id) => valid.has(id));
        if (kept.length === list.length) return s;
        changed = true;
        return { ...s, entities: kept };
      });
      return changed ? next : prev;
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [entityIdsKey, setScenes]);

  const { loadAssets } = assetsApi;
  const reloadBgm = bgm.reload;
  const reloadSfx = sfx.reload;
  useEffect(() => {
    if (active) { loadAssets(); reloadBgm(); reloadSfx(); }
  }, [active, loadAssets, reloadBgm, reloadSfx]);

  const [genSub, setGenSub] = useState("cerita");

  const [theme, setTheme] = useState("");
  const [size, setSize] = useState("540x960");
  const [fps, setFps] = useState(15);
  const [outName, setOutName] = useState("");
  const [introText, setIntroText] = useState("");
  const [introPauseBefore, setIntroPauseBefore] = useState(1.0);
  const [introPauseAfter, setIntroPauseAfter] = useState(3.0);
  const [endPause, setEndPause] = useState(1.5);
    const [introStyle, setIntroStyle] = useState("");
    const [introAnim, setIntroAnim] = useState("typewriter");
    const [coldOpen, setColdOpen] = useState(false);
    const [recapMode, setRecapMode] = useState("off");
    const [recapTitle, setRecapTitle] = useState("");
    const [recapPoints, setRecapPoints] = useState("");
    const [hookMode, setHookMode] = useState("off");
    const [hookText, setHookText] = useState("");
    const [hookAnim, setHookAnim] = useState("word");
    const [introBg, setIntroBg] = useState("");
    const [concept, setConcept] = useState("off");
    const [openMode, setOpenMode] = useState("title");
    const [openAnim, setOpenAnim] = useState("fade");
    const [typingSound, setTypingSound] = useState(false);
  const [typingSoundVolume, setTypingSoundVolume] = useState(0.6);
  const [highlightStyle, setHighlightStyle] = useState("");
  const [quoteStyle, setQuoteStyle] = useState("");
  const [emphasisStyle, setEmphasisStyle] = useState("");
  const [emphasisColor, setEmphasisColor] = useState("");
  const [narasiDisplay, setNarasiDisplay] = useState("full");
  const [keypopStyle, setKeypopStyle] = useState("auto");
  const [introQuote, setIntroQuote] = useState(null);
  const [introFontMode, setIntroFontMode] = useState("auto");
  const [introFontPct, setIntroFontPct] = useState(7.5);
  const [bgSource, setBgSource] = useState("file");
  const [bgMix, setBgMix] = useState("off");
  const [bg2dPalette, setBg2dPalette] = useState("auto");
  const [bg2dStyle, setBg2dStyle] = useState("board");
  const [bg2dBoardTheme, setBg2dBoardTheme] = useState("");
  const [bg2dTextAnim, setBg2dTextAnim] = useState("");
  const [bg2dCounter, setBg2dCounter] = useState("");
  const [bg2dSlide, setBg2dSlide] = useState("");
  const [bg2dFrame, setBg2dFrame] = useState("");
  const [bg2dSteps, setBg2dSteps] = useState("");
  const [bg2dEnter, setBg2dEnter] = useState("");
  const [bg2dPost, setBg2dPost] = useState("");
  const [bg2dDim, setBg2dDim] = useState(0.4);
  const [collage, setCollage] = useState({ ...COLLAGE_DEFAULT });
  const [story, setStory] = useState({ ...STORY_DEFAULT });
  const [stickers, setStickers] = useState({ ...STICKER_DEFAULT, mascot: { ...STICKER_DEFAULT.mascot } });
  const [titleDuration, setTitleDuration] = useState(10.0);
  const [selectedTitleMedia, setSelectedTitleMedia] = useState("");
  const [introEffects, setIntroEffects] = useState({ ...CINE_DEFAULT });
  const [introAreaEffect, setIntroAreaEffect] = useState("auto");
  const [introTransition, setIntroTransition] = useState("fade");
  const [promptResult, setPromptResult] = useState(null);
  const DEFAULT_SERIES = { episode: 1, ringkasan: [], karakter: "", gaya: "" };
  const [series, setSeries] = useState(DEFAULT_SERIES);
  const [extendDirection, setExtendDirection] = useState("");
  const [extending, setExtending] = useState(false);

  const applyVideoSettings = (st) => {
    if (!st || typeof st !== "object") return;
    const set = (key, fn) => { if (st[key] !== undefined) fn(st[key]); };
    set("size", setSize); set("fps", setFps); set("out_name", setOutName);
    if (st.intro_font_pct !== undefined) {
      setIntroFontMode(st.intro_font_pct === null ? "auto" : "manual");
      if (st.intro_font_pct !== null) setIntroFontPct(st.intro_font_pct);
    }
    set("intro_pause_before", setIntroPauseBefore); set("intro_pause_after", setIntroPauseAfter);
    set("end_pause", setEndPause);
    set("intro_style", setIntroStyle); set("intro_anim", setIntroAnim);
    set("cold_open", setColdOpen); set("recap_mode", setRecapMode); set("recap_title", setRecapTitle);
    set("recap_points", (v) => setRecapPoints(String(v || "").split("|").join("\n")));
    set("hook_mode", setHookMode); set("hook_text", setHookText); set("hook_anim", setHookAnim); set("intro_bg", (v) => setIntroBg(v || "")); set("concept", setConcept);
    set("open_mode", setOpenMode); set("open_anim", setOpenAnim); set("intro_quote", setIntroQuote); set("intro_transition", setIntroTransition);
    set("typing_sound", setTypingSound); set("typing_sound_volume", setTypingSoundVolume);
    set("open_transition", setOpenTransition); set("open_transition_duration", setOpenTransitionDuration);
    set("open_sfx", setOpenSfx); set("sfx_volume", setSfxVolume);
    set("sentence_pause", setSentencePause); set("pause_scale", setPauseScale);
    set("tts_unit", (v) => setTtsUnit(v === "sentence" ? "sentence" : "scene"));
    set("narasi_font", fonts.setNarasiFont); set("intro_font", fonts.setIntroFont);
    set("highlight_style", setHighlightStyle); set("quote_style", setQuoteStyle); set("emphasis_style", setEmphasisStyle); set("emphasis_color", setEmphasisColor);
    set("narasi_display", (v) => setNarasiDisplay(["highlight", "summary", "keypop"].includes(v) ? v : "full"));
    set("keypop_style", (v) => setKeypopStyle(KEYPOP_STYLE_IDS.includes(v) ? v : "auto"));
    set("script_format", setScriptFormat);
    set("bg_source", setBgSource); set("bg_mix", setBgMix); set("bg2d_palette", setBg2dPalette);
    set("bg2d_style", setBg2dStyle);
    set("bg2d_board_theme", setBg2dBoardTheme);
    set("bg2d_text_anim", setBg2dTextAnim);
    set("bg2d_counter", setBg2dCounter);
    set("bg2d_slide", setBg2dSlide);
    set("bg2d_frame", setBg2dFrame);
    set("bg2d_steps", setBg2dSteps);
    set("bg2d_enter", setBg2dEnter);
    set("bg2d_post", setBg2dPost);
    set("bg2d_dim", setBg2dDim);
    if (st.collage && typeof st.collage === "object") setCollage({ ...COLLAGE_DEFAULT, ...st.collage });
    if (st.story && typeof st.story === "object") setStory({ ...STORY_DEFAULT, ...st.story });
    if (st.stickers && typeof st.stickers === "object") setStickers({ ...STICKER_DEFAULT, ...st.stickers, mascot: { ...STICKER_DEFAULT.mascot, ...(st.stickers.mascot || {}) } });
    set("title_duration", setTitleDuration); set("title_media", setSelectedTitleMedia);
    if (st.intro_effects && typeof st.intro_effects === "object") setIntroEffects({ ...CINE_DEFAULT, ...st.intro_effects });
    set("intro_area_effect", setIntroAreaEffect);
    if (st.tts_engine) tts.setEngine(st.tts_engine);
    set("tts_voice", tts.setVoice);
    if (st.tts_cast !== undefined || st.tts_voice_b) {
      const c = st.tts_cast && typeof st.tts_cast === "object" ? { ...st.tts_cast } : {};
      if (st.tts_voice_b && !Object.keys(c).some((k) => k.toLowerCase() === "b")) c.B = { voice: st.tts_voice_b };
      tts.setCast(c);
    }
    set("tts_preset", tts.setPreset);
    set("bgm", bgm.setSelected); set("bgm_volume", bgm.setVolume);
    set("bgm_fade_in", bgm.setFadeIn); set("bgm_fade_out", bgm.setFadeOut); set("bgm_ducking", bgm.setDucking);
    set("bgm_duck_depth", bgm.setDuckDepth); set("bgm_duck_hold", bgm.setDuckHold);
  };

  const onUploadStoryJson = async (data, opts = {}) => {
    if (!data) return;
    if (data.theme) setTheme(data.theme);
    if (data.intro_text) setIntroText(data.intro_text);
    applyVideoSettings(data.settings);
    if (Array.isArray(data.scenes)) scenesApi.replaceAll(data.scenes);
    setPromptResult(data.prompts && typeof data.prompts === "object" ? data.prompts : null);
    setSeries(data.series && typeof data.series === "object" ? { ...DEFAULT_SERIES, ...data.series } : DEFAULT_SERIES);
    if (Array.isArray(data.title_images) && data.title_images.length) {
      assetsApi.setSelTitle(data.title_images);
    }
    if (data.selected_assets) assetsApi.restoreSelection(data.selected_assets);
    if (Array.isArray(data.missing_assets) && data.missing_assets.length) {
      console.warn("[cerita] aset tidak ditemukan:", data.missing_assets);
      if (opts.notify) {
        const label = { bg: "bg", title_image: "gambar judul", bgm: "BGM" };
        const lines = data.missing_assets.slice(0, 8)
          .map((m) => `Scene ${m.scene}: ${label[m.kind] || m.kind} "${m.name}"`);
        const more = data.missing_assets.length - lines.length;
        alert("Aset berikut tidak ditemukan di projek ini:\n" + lines.join("\n") + (more > 0 ? `\n...dan ${more} lainnya` : ""));
      }
    }
    if (Array.isArray(data.entities)) {
      entitiesApi.replaceAll(data.entities);
    }
    setGenSub("cerita");
  };

  const buildStoryObj = () => {
    const titleImages = selectedTitleMedia && assetsApi.assets.titles.includes(selectedTitleMedia)
      ? [selectedTitleMedia, ...assetsApi.selTitle.filter((t) => t !== selectedTitleMedia)]
      : assetsApi.selTitle;
    return buildStoryJson({
      theme, introText, titleImages, bgFiles: assetsApi.useBg, bgVideos: assetsApi.useBgVideo,
      size, fps, outName, narasiFont: fonts.narasiFont, introFont: fonts.introFont,
      hookMode, hookText, hookAnim, introBg, concept, openMode, openAnim, coldOpen, recapMode, recapTitle, recapPoints,
      introStyle, introAnim, introQuote, introFontMode, introFontPct, highlightStyle, quoteStyle, emphasisStyle, emphasisColor, narasiDisplay, keypopStyle,
      introPauseBefore, introPauseAfter, endPause, introTransition,
      openTransition, openTransitionDuration, openSfx, sfxVolume, sentencePause, pauseScale, ttsUnit, typingSound, typingSoundVolume,
      ttsEngine: tts.engine, ttsVoice: tts.voice, ttsCast: tts.cast, ttsPreset: tts.preset,
      bgm: bgm.selected, bgmVolume: bgm.volume, bgmFadeIn: bgm.fadeIn, bgmFadeOut: bgm.fadeOut, bgmDucking: bgm.ducking, bgmDuckDepth: bgm.duckDepth, bgmDuckHold: bgm.duckHold,
      titleDuration, titleMedia: selectedTitleMedia, scriptFormat, bgSource, bgMix, bg2dPalette, bg2dStyle, bg2dBoardTheme, bg2dTextAnim, bg2dCounter, bg2dSlide, bg2dFrame, bg2dSteps, bg2dEnter, bg2dPost, bg2dDim, collage, story, stickers,
      introAreaEffect, introEffects,
      scenes: scenesApi.scenes, promptResult, series,
      entities: entitiesApi.entities,
    });
  };

  const onSaveStory = () => {
    if (!scenesApi.scenes.length && !theme.trim()) { alert("Belum ada cerita untuk disimpan."); return; }
    downloadJson(buildStoryObj(), (outName || "").replace(/\.mp4$/i, "") || theme);
  };

  const saveProjectStory = async () => {
    try {
      await api("/api/project-story", { method: "PUT", json: buildStoryObj() });
    } catch (err) {
      console.warn("Gagal menyimpan cerita projek otomatis:", err);
    }
  };

  useEffect(() => {
    let live = true;
    api("/api/project-story")
      .then((d) => { if (live && d && d.story) onUploadStoryJson(d.story); })
      .catch((err) => console.warn("Gagal memuat cerita projek:", err));
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const [drafting, setDrafting] = useState(false);
  const [aiStyle, setAiStyle] = useState(true);
  const [webSearch, setWebSearch] = useState(false);
  const [referenceText, setReferenceText] = useState("");
  const [stylePreset, setStylePreset] = useState("");
  const [stylePresets, setStylePresets] = useState([]);
  const [scriptFormat, setScriptFormat] = useState("");
  const [scriptFormats, setScriptFormats] = useState(SCRIPT_FORMAT_FALLBACK);
  const [scriptFormatsErr, setScriptFormatsErr] = useState(false);
  const changeScriptFormat = (fid) => {
    setScriptFormat(fid);
    const p = (scriptFormats.find((f) => f.id === fid) || {}).preset;
    if (!p) return;
    if (typeof p.cold_open === "boolean") setColdOpen(p.cold_open);
    if (p.hook_mode) setHookMode(p.hook_mode);
    if (p.open_mode) setOpenMode(p.open_mode);
    if (p.recap_mode) setRecapMode(p.recap_mode);
  };
  useEffect(() => {
    let live = true;
    api("/api/script-formats").then((d) => {
      if (!live) return;
      const l = Array.isArray(d.formats) ? d.formats : [];
      setScriptFormats(l.length ? l : SCRIPT_FORMAT_FALLBACK);
      setScriptFormatsErr(!l.length);
    }).catch(() => { if (live) { setScriptFormats(SCRIPT_FORMAT_FALLBACK); setScriptFormatsErr(true); } });
    return () => { live = false; };
  }, []);
  useEffect(() => {
    let live = true;
    api("/api/style-presets").then((d) => { if (live) setStylePresets(d.presets || []); }).catch(() => {});
    return () => { live = false; };
  }, []);
  const onApplyPreset = async () => {
    const n = scenesApi.scenes.length;
    if (!stylePreset) { alert("Pilih preset gaya dulu."); return; }
    if (!n) { alert("Belum ada scene. Buat draft dulu."); return; }
    if (!window.confirm(`Gaya ${n} scene (judul, transisi, cinematic) akan diganti dengan preset ini. Teks, judul, dan background tetap. Lanjut?`)) return;
    try {
      const data = await api("/api/style-presets/apply", { method: "POST", json: { preset: stylePreset, count: n } });
      scenesApi.setScenes((prev) => prev.map((s, i) => {
        const st = (data.scenes || [])[i] || {};
        return { ...s, ...st, effects: { ...CINE_DEFAULT, ...(s.effects || {}), ...(st.effects || {}) } };
      }));
      applyVideoSettings(data.settings);
    } catch (err) {
      alert("Gagal menerapkan preset: " + err.message);
    }
  };
  const onDraft = async () => {
    if (drafting) return;
    if (!theme.trim() && !referenceText.trim()) {
      alert("Isi tema atau bahan referensi dulu.");
      return;
    }
    const n = scenesApi.scenes.length;
    if (n > 0 && !window.confirm(`Draft baru menggantikan ${n} scene yang ada (scene yang ada dipakai AI sebagai petunjuk). Lanjut?`)) return;
    setDrafting(true);
    try {
      const data = await api("/api/story-draft", {
        method: "POST",
        json: {
          video_theme: theme,
          bg_files: assetsApi.useBg,
          bg_videos: assetsApi.useBgVideo,
          scenes: scenesApi.scenes,
          ai_style: aiStyle,
          web_search: webSearch,
          reference_text: referenceText,
          style_preset: stylePreset,
          script_format: scriptFormat,
          sentences_per_scene: Number(sentencesPerScene) || 6,
        },
      });
      scenesApi.replaceAll(data.scenes);
      if (Array.isArray(data.entities)) {
        const oldFiles = Object.fromEntries((entitiesApi.entities || []).map((e) => [e.id, e.file]));
        entitiesApi.replaceAll(data.entities.map((e) => ({ ...e, file: e.file || oldFiles[e.id] || "" })));
      }
      if ((aiStyle || stylePreset) && data.settings) applyVideoSettings(data.settings);
      if (data.intro_text) setIntroText(data.intro_text);
      setGenSub("scene");
      if (scriptFormat && data.script_format !== scriptFormat) {
        alert("Format naskah belum dipakai: server belum diperbarui. Salin file backend terbaru (app.py, storyvid/) lalu restart server.");
      }
      if (data.warnings && data.warnings.length) alert(data.warnings.join("\n"));
    } catch (err) {
      alert("Gagal membuat draft: " + err.message);
    } finally {
      setDrafting(false);
    }
  };

  const onExtend = async () => {
    if (drafting || extending) return;
    const n = scenesApi.scenes.length;
    if (!n) { alert("Belum ada episode. Impor JSON atau buat draft dulu."); return; }
    const cur = series.episode || 1;
    if (!window.confirm(`Buat episode ${cur + 1}? Episode ${cur} (${n} scene) akan DITIMPA episode baru. Tema, tokoh & gaya gambar, dan semua pengaturan video tetap dipakai. Episode lama diarsipkan otomatis di folder projek. Lanjut?`)) return;
    setExtending(true);
    try {
      const data = await api("/api/story-extend", {
        method: "POST",
        json: {
          video_theme: theme, intro_text: introText, scenes: scenesApi.scenes,
          prompts: promptResult, series, direction: extendDirection, main_bgm: bgm.selected || "",
          bg_files: assetsApi.useBg, bg_videos: assetsApi.useBgVideo, bg_source: bgSource,
          sentences_per_scene: Number(sentencesPerScene) || 6, script_format: scriptFormat, make_prompts: true,
          archive: buildStoryObj(),
          entities: entitiesApi.entities,
        },
      });
      scenesApi.replaceAll(data.scenes);
      if (Array.isArray(data.entities)) entitiesApi.replaceAll(data.entities);
      if (data.intro_text) setIntroText(data.intro_text);
      setSeries(data.series || { ...series, episode: cur + 1 });
      setPromptResult(data.prompts && typeof data.prompts === "object" ? data.prompts : null);
      const cleared = [];
      if (hookText.trim()) { setHookText(""); cleared.push("teks hook"); }
      if (recapPoints.trim()) { setRecapPoints(""); cleared.push("poin ringkasan akhir"); }
      setExtendDirection("");
      setGenSub("scene");
      const msgs = [...(data.warnings || [])];
      if (cleared.length) msgs.push(`Isian manual episode lama dikosongkan: ${cleared.join(", ")} (otomatis dari cerita baru).`);
      if (msgs.length) alert(msgs.join("\n"));
    } catch (err) {
      alert("Gagal membuat episode lanjutan: " + err.message);
    } finally {
      setExtending(false);
    }
  };

  // Daftar objek kolase (scene2d style=collage) hanya dikirim bila mode Gabung 2D = kolase; selain itu dibuang agar tidak dipakai papan 2D.
  const payloadScenes = () => (scenesApi.scenes || []).map((s) => {
    const sp = s && s.scene2d;
    if (!sp || sp.style !== "collage") return s;
    if (bgSource === "file" && bgMix === "collage" && Array.isArray(sp.objects) && sp.objects.length) return s;
    const { scene2d, ...rest } = s;
    return rest;
  });

  const buildPayload = () => ({
    video_theme: theme,
    out_name: outName.trim() || `story_${Date.now()}.mp4`,
    size,
    fps: Number(fps) || 15,
    bg_files: assetsApi.useBg,
    bg_videos: assetsApi.useBgVideo,
    title_images: selectedTitleMedia && assetsApi.assets.titles.includes(selectedTitleMedia)
      ? [selectedTitleMedia, ...assetsApi.selTitle.filter((t) => t !== selectedTitleMedia)]
      : assetsApi.selTitle,
    title_duration: Number(titleDuration) || 3.0,
    title_bg: selectedTitleMedia && assetsApi.assets.backgrounds.includes(selectedTitleMedia) ? selectedTitleMedia : undefined,
    intro_effects: introEffects,
    intro_area_effect: introAreaEffect,
    intro_text: introText || undefined,
    intro_pause_before: Number(introPauseBefore),
    intro_pause_after: Number(introPauseAfter),
    end_pause: Number(endPause),
    open_transition: openTransition,
    open_transition_duration: Number(openTransitionDuration),
    open_sfx: openSfx || undefined,
    sfx_volume: Number(sfxVolume),
    sentence_pause: sentencePause,
    pause_scale: Number(pauseScale) || 1.0,
    tts_unit: ttsUnit,
    intro_duration: null,
    intro_style: introStyle || undefined,
    intro_anim: introAnim || "typewriter",
    cold_open: !!coldOpen,
    recap_mode: recapMode || "off",
    recap_title: recapTitle || "",
    recap_points: recapPoints || "",
    hook_mode: hookMode || "off",
    hook_text: hookText || "",
    hook_anim: hookAnim || "word", intro_bg: introBg || "",
    concept: scriptFormat === "masalah_solusi" ? "masalah_solusi" : "off",
    open_mode: openMode || "title",
    open_anim: openAnim || "fade",
    typing_sound: typingSound,
    typing_sound_volume: Number(typingSoundVolume) || 0.6,
    highlight_style: highlightStyle || undefined,
    intro_transition: introTransition,
    bgm: bgm.selected || undefined,
    bgm_volume: Number(bgm.volume) || 0.20,
    bgm_fade_in: Number(bgm.fadeIn) >= 0 ? Number(bgm.fadeIn) : 1.0,
    bgm_fade_out: Number(bgm.fadeOut) >= 0 ? Number(bgm.fadeOut) : 2.5,
    bgm_ducking: bgm.ducking,
    bgm_duck_depth: bgm.duckDepth,
    bgm_duck_hold: bgm.duckHold,
    intro_quote: introQuote,
    intro_font_pct: introFontMode === "manual" ? Number(introFontPct) : null,
    scenes: payloadScenes(),
    bg_source: bgSource,
    bg_mix: bgSource === "file" ? bgMix : "off",
    bg2d_palette: bg2dPalette,
    bg2d_style: bg2dStyle,
    bg2d_board_theme: bg2dBoardTheme,
    bg2d_text_anim: bg2dTextAnim,
    bg2d_counter: bg2dCounter,
    bg2d_slide: bg2dSlide,
    bg2d_frame: bg2dFrame,
    bg2d_steps: bg2dSteps,
    bg2d_enter: bg2dEnter,
    bg2d_post: bg2dPost,
    bg2d_dim: bg2dDim,
    collage: bgSource === "file" && bgMix === "collage" ? collage : undefined,
    story: bgSource === "2d" && (bg2dStyle === "story" || bg2dStyle === "hybrid") ? story : undefined,
    stickers: stickers.mode !== "off" ? stickers : undefined,
    script_format: scriptFormat,
    tts_engine: tts.engine,
    tts_voice: tts.voice,
    tts_cast: Object.keys(tts.cast || {}).length ? tts.cast : undefined,
    tts_preset: tts.preset,
    narasi_font: fonts.narasiFont || undefined,
    intro_font: fonts.introFont || undefined,
    quote_style: quoteStyle || undefined,
    emphasis_style: emphasisStyle || undefined,
    emphasis_color: emphasisColor || undefined,
    narasi_display: ["highlight", "summary", "keypop"].includes(narasiDisplay) ? narasiDisplay : undefined,
    keypop_style: narasiDisplay === "keypop" && KEYPOP_STYLE_IDS.includes(keypopStyle) ? keypopStyle : undefined,
    entities: entitiesApi.entities,
  });

  const onSubmit = async (e) => {
    e.preventDefault();
    if (render.loading || drafting || extending) return;
    if (scenesApi.scenes.length === 0) {
      if (theme.trim()) await onDraft();
      else alert("Isi tema atau tambah scene dulu.");
      return;
    }
    const payload = buildPayload();
    saveProjectStory();
    try {
      await render.start(payload);
    } catch (err) {
      alert("Gagal memulai render: " + err.message);
    }
  };

  const props = {
    assetsApi, tts, bgm, sfx, fonts, render, scenesApi, buildPayload,
    openTransition, setOpenTransition, openTransitionDuration, setOpenTransitionDuration, openSfx, setOpenSfx,
    sfxVolume, setSfxVolume, sentencePause, setSentencePause, pauseScale, setPauseScale, ttsUnit, setTtsUnit,
    sentencesPerScene, setSentencesPerScene,
    theme, setTheme, size, setSize, fps, setFps, outName, setOutName,
    introText, setIntroText,
    introPauseBefore, setIntroPauseBefore, introPauseAfter, setIntroPauseAfter, endPause, setEndPause,
    coldOpen, setColdOpen, recapMode, setRecapMode, recapTitle, setRecapTitle, recapPoints, setRecapPoints,
    hookMode, setHookMode, hookText, setHookText, hookAnim, setHookAnim, introBg, setIntroBg, concept, setConcept,
    openMode, setOpenMode, openAnim, setOpenAnim,
    introStyle, setIntroStyle, introAnim, setIntroAnim, typingSound, setTypingSound,
    typingSoundVolume, setTypingSoundVolume,
    highlightStyle, setHighlightStyle, quoteStyle, setQuoteStyle,
    emphasisStyle, setEmphasisStyle, emphasisColor, setEmphasisColor, narasiDisplay, setNarasiDisplay, keypopStyle, setKeypopStyle, introQuote, setIntroQuote,
    introFontMode, setIntroFontMode, introFontPct, setIntroFontPct,
    bgSource, setBgSource, bgMix, setBgMix, bg2dPalette, setBg2dPalette,
    bg2dStyle, setBg2dStyle, bg2dBoardTheme, setBg2dBoardTheme,
    bg2dTextAnim, setBg2dTextAnim, bg2dCounter, setBg2dCounter, bg2dSlide, setBg2dSlide, bg2dFrame, setBg2dFrame, bg2dSteps, setBg2dSteps,
    bg2dEnter, setBg2dEnter, bg2dPost, setBg2dPost, bg2dDim, setBg2dDim, collage, setCollage, story, setStory, stickers, setStickers,
    titleDuration, setTitleDuration, selectedTitleMedia, setSelectedTitleMedia,
    introEffects, setIntroEffects, introAreaEffect, setIntroAreaEffect,
    introTransition, setIntroTransition, scene1Transition: (scenesApi.scenes[0] && scenesApi.scenes[0].transition_in) || "",
    onUploadStoryJson, onDraft, drafting, sceneCount: scenesApi.scenes.length,
    onExtend, extending, series, extendDirection, setExtendDirection, onResetSeries: () => setSeries(DEFAULT_SERIES),
    aiStyle, setAiStyle, webSearch, setWebSearch, referenceText, setReferenceText, stylePreset, setStylePreset, stylePresets, onApplyPreset,
    scriptFormat, setScriptFormat: changeScriptFormat, scriptFormats, scriptFormatsErr,
    promptResult, setPromptResult, onSaveStory, entities: entitiesApi.entities, entitiesApi,
  };

  return (
    <form onSubmit={onSubmit}>
      <SubTabBar
        tabs={GEN_SUBTABS}
        active={genSub}
        onChange={setGenSub}
        extra={(t) => (t.key === "scene" && scenesApi.scenes.length > 0 ? ` (${scenesApi.scenes.length})` : "")}
      />
      <div style={{ display: genSub === "cerita" ? "block" : "none" }}>
        <CeritaTab {...props} />
      </div>
      <div style={{ display: genSub === "scene" ? "block" : "none" }}>
        <SceneTab {...props} />
      </div>
      <div style={{ display: genSub === "prompt" ? "block" : "none" }}>
        <PromptTab {...props} />
      </div>
      <div style={{ display: genSub === "tampilan" ? "block" : "none" }}>
        <TampilanTab {...props} />
      </div>
      <div style={{ display: genSub === "audio" ? "block" : "none" }}>
        <AudioTab {...props} />
      </div>

      <button
        type="submit"
        disabled={render.loading || drafting || extending}
        style={{
          background: render.loading || drafting || extending ? "#C7D2FE" : "#6366F1",
          color: "#FFFFFF", border: "none", borderRadius: 12,
          padding: 14, fontSize: 15, fontWeight: 700, cursor: render.loading || drafting || extending ? "not-allowed" : "pointer",
          width: "100%", boxShadow: "0 4px 6px rgba(99, 102, 241, 0.3)",
          marginTop: 16,
        }}
      >
        {render.loading ? "Merender..." : extending ? "Menulis episode..." : drafting ? "Menulis draft..." : scenesApi.scenes.length === 0 ? "✨ Buat Draft" : "🎬 Generate Video"}
      </button>
    </form>
  );
}
