export const STORY_FORMAT = "storyvid-cerita";

const slug = (s) => String(s || "").toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "").slice(0, 40);

export function buildStoryJson(s) {
  const prompts = s.promptResult
    ? (() => { const { sig, ...rest } = s.promptResult; return rest; })()
    : null;
  return {
    _format: STORY_FORMAT,
    _versi: 1,
    _disimpan: new Date().toISOString(),
    theme: s.theme || "",
    intro_text: s.introText || "",
    title_images: s.titleImages || [],
    aset_dipilih: { bg_files: s.bgFiles || [], bg_videos: s.bgVideos || [] },
    pengaturan_video: {
      size: s.size, fps: Number(s.fps) || 15, out_name: s.outName || "",
      narasi_font: s.narasiFont || "", intro_font: s.introFont || "",
      intro_style: s.introStyle || "", intro_anim: s.introAnim || "typewriter", intro_quote: s.introQuote,
      cold_open: !!s.coldOpen, recap_mode: s.recapMode || "off", recap_title: s.recapTitle || "",
      recap_points: String(s.recapPoints || "").split("\n").map((x) => x.trim()).filter(Boolean).join("|"),
      hook_mode: s.hookMode || "off", hook_text: s.hookText || "", hook_anim: s.hookAnim || "word", intro_bg: s.introBg || "",
      concept: s.concept || "off",
      open_mode: s.openMode || "title", open_anim: s.openAnim || "fade",
      intro_font_pct: s.introFontMode === "manual" ? Number(s.introFontPct) : null,
      highlight_style: s.highlightStyle || "", quote_style: s.quoteStyle || "", emphasis_style: s.emphasisStyle || "", emphasis_color: s.emphasisColor || "",
      narasi_display: ["highlight", "summary", "keypop"].includes(s.narasiDisplay) ? s.narasiDisplay : "full",
      keypop_style: s.narasiDisplay === "keypop" && s.keypopStyle && s.keypopStyle !== "auto" ? s.keypopStyle : "",
      intro_pause_before: Number(s.introPauseBefore), intro_pause_after: Number(s.introPauseAfter), end_pause: Number(s.endPause),
      intro_transition: s.introTransition,
      open_transition: s.openTransition, open_transition_duration: Number(s.openTransitionDuration), open_sfx: s.openSfx || "",
      sfx_volume: Number(s.sfxVolume),
      sentence_pause: s.sentencePause || "dynamic", pause_scale: Number(s.pauseScale) || 1,
      tts_unit: s.ttsUnit === "sentence" ? "sentence" : "scene",
      typing_sound: !!s.typingSound, typing_sound_volume: Number(s.typingSoundVolume),
      tts_engine: s.ttsEngine, tts_voice: s.ttsVoice, tts_cast: s.ttsCast || {}, tts_preset: s.ttsPreset || "netral",
      bgm: s.bgm || "", bgm_volume: Number(s.bgmVolume), bgm_fade_in: Number(s.bgmFadeIn), bgm_fade_out: Number(s.bgmFadeOut),
      bgm_ducking: !!s.bgmDucking,
      bgm_duck_depth: Number(s.bgmDuckDepth) || 12,
      bgm_duck_hold: s.bgmDuckHold === undefined || s.bgmDuckHold === "" ? 0.6 : Number(s.bgmDuckHold),
      title_duration: Number(s.titleDuration), title_media: s.titleMedia || "",
      script_format: s.scriptFormat || "",
      bg_source: s.bgSource, bg_mix: s.bgMix || "off", bg2d_palette: s.bg2dPalette,
      bg2d_style: s.bg2dStyle, bg2d_board_theme: s.bg2dBoardTheme || "", bg2d_text_anim: s.bg2dTextAnim || "", bg2d_counter: s.bg2dCounter || "", bg2d_slide: s.bg2dSlide || "", bg2d_frame: s.bg2dFrame || "", bg2d_steps: s.bg2dSteps || "", bg2d_enter: s.bg2dEnter || "", bg2d_post: s.bg2dPost || "",
      bg2d_dim: Number.isFinite(s.bg2dDim) ? s.bg2dDim : 0.4,
      story: s.story && typeof s.story === "object" ? { genre: s.story.genre || "horror", setting: s.story.setting || "", time: s.story.time || "", intensity: s.story.intensity || "mid", camera: s.story.camera === "off" ? "off" : "on", look: s.story.look === "color" ? "color" : "silhouette", planner: s.story.planner === "keyword" ? "keyword" : "ai", dim: Number.isFinite(Number(s.story.dim)) ? Math.max(0, Math.min(0.85, Number(s.story.dim))) : 0.4 } : undefined,
      collage: s.collage && typeof s.collage === "object" ? { enter: s.collage.enter || "", motion: s.collage.motion || "", bg: s.collage.bg || "paper", color: s.collage.color || "", image: s.collage.image || "", text: s.collage.text === "off" ? "off" : "on" } : undefined,
      stickers: s.stickers && typeof s.stickers === "object" ? s.stickers : undefined,
      intro_area_effect: s.introAreaEffect, intro_effects: s.introEffects,
    },
    scenes: s.scenes || [],
    prompt_gambar_video: prompts,
    seri: s.series || { episode: 1, ringkasan: [], karakter: "", gaya: "" },
    entities: s.entities || [],
  };
}

export function downloadJson(obj, baseName) {
  const name = `${slug(baseName) || "cerita"}.json`;
  const blob = new Blob([JSON.stringify(obj, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url; a.download = name;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  setTimeout(() => URL.revokeObjectURL(url), 2000);
  return name;
}
