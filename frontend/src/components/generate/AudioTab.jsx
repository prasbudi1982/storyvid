import React from "react";
import Card from "../common/Card";
import Field from "../common/Field";
import Select from "../common/Select";
import Slider from "../common/Slider";
import Button from "../common/Button";
import AudioPreviewBtn from "../common/AudioPreviewBtn";
import CastCard from "./CastCard";

const ENGINE_LABELS = { aistudio: "AI Studio (berbayar)", edge: "Edge", gtts: "gTTS", espeak: "eSpeak" };

export default function AudioTab({ tts, bgm, sfxVolume, setSfxVolume, sentencePause = "dynamic", setSentencePause, pauseScale = 1, setPauseScale, ttsUnit = "scene", setTtsUnit, scenesApi }) {
  return (
    <>
      <Card title="Musik Latar (BGM)">
        <Field label="BGM">
          <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
            <Select
              value={bgm.selected}
              onChange={bgm.setSelected}
              placeholder="(tanpa BGM)"
              options={bgm.list.map((n) => [n, n])}
            />
            {bgm.selected && <AudioPreviewBtn src={`/api/bgm/${encodeURIComponent(bgm.selected)}`} style={{ padding: "8px 12px", fontSize: 13 }} />}
          </div>
        </Field>
        {bgm.selected && (
          <>
            <Slider label="Volume BGM" value={bgm.volume} onChange={bgm.setVolume} min={0} max={1} step={0.05} format={(v) => `${Math.round(v * 100)}%`} />
            <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12, color: "#374151", cursor: "pointer", marginBottom: 10 }}>
              <input type="checkbox" checked={bgm.ducking} onChange={(e) => bgm.setDucking(e.target.checked)} />
              Ducking (turun saat narasi)
            </label>
            {bgm.ducking && (
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10, marginBottom: 6 }}>
                <Slider label="Kedalaman" value={bgm.duckDepth} onChange={bgm.setDuckDepth} min={3} max={30} step={1} format={(v) => `-${Math.round(v)} dB`} />
                <Slider label="Tahan" value={bgm.duckHold} onChange={bgm.setDuckHold} min={0} max={2} step={0.1} format={(v) => `${Number(v).toFixed(1)} dtk`} />
              </div>
            )}
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
              <Slider label="Fade-in" value={bgm.fadeIn} onChange={bgm.setFadeIn} min={0} max={10} step={0.5} format={(v) => `${Number(v).toFixed(1)} dtk`} />
              <Slider label="Fade-out" value={bgm.fadeOut} onChange={bgm.setFadeOut} min={0} max={10} step={0.5} format={(v) => `${Number(v).toFixed(1)} dtk`} />
            </div>
          </>
        )}
      </Card>

      <Card title="Efek Suara">
        <Slider
          label="Volume" value={sfxVolume} onChange={setSfxVolume}
          min={0} max={2} step={0.05} format={(v) => `${Math.round(v * 100)}%`}
        />
      </Card>

      <Card title="Jeda Kalimat">
        <Field
          label="Mode"
          hint={sentencePause === "dynamic" ? "Sesuai tanda baca" : "Jeda alami TTS"}
        >
          <Select
            value={sentencePause}
            onChange={setSentencePause}
            options={[["dynamic", "Dinamis"], ["off", "Alami"]]}
          />
        </Field>
        {sentencePause === "dynamic" && (
          <Slider
            label="Skala jeda" value={pauseScale} onChange={setPauseScale}
            min={0.3} max={2} step={0.1} format={(v) => `${Number(v).toFixed(1)}x`}
          />
        )}
      </Card>

      <Card title="Cache Suara">
        <Field
          label="Satuan"
          hint={ttsUnit === "sentence" ? "Hemat kredit" : "Lebih mulus"}
        >
          <Select
            value={ttsUnit}
            onChange={setTtsUnit}
            options={[["scene", "Per scene"], ["sentence", "Per kalimat"]]}
          />
        </Field>
      </Card>

      <Card title="Suara (TTS)">
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
          <Field label="Engine">
            <Select
              value={tts.engine}
              onChange={tts.setEngine}
              options={Object.keys(tts.voices).map((eng) => [eng, ENGINE_LABELS[eng] || eng.toUpperCase()])}
            />
          </Field>
          <Field label="Suara">
            <Select
              value={tts.voice}
              onChange={tts.setVoice}
              options={(tts.voices[tts.engine] || []).map((v) => [v.id, v.label])}
            />
          </Field>
        </div>
        {tts.engine === "aistudio" && (() => {
          const cur = (tts.voices.aistudio || []).find((v) => v.id === tts.voice);
          return cur?.sample ? (
            <div style={{ display: "flex", alignItems: "center", gap: 8, margin: "-2px 0 8px", fontSize: 11, color: "#6B7280" }}>
              <AudioPreviewBtn src={cur.sample} label="Sampel (gratis)" />
            </div>
          ) : null;
        })()}
        <Field
          label="Intonasi"
          hint={(tts.presets || []).find((p) => p.id === tts.preset)?.desc || "Bisa beda tiap scene"}
        >
          <Select
            value={tts.preset}
            onChange={tts.setPreset}
            options={(tts.presets || []).map((p) => [p.id, p.label])}
          />
        </Field>
        <Button
          variant="primary"
          onClick={() => tts.testVoice().catch((e) => alert("Gagal tes suara: " + e.message))}
          disabled={tts.testPlaying}
          style={{ width: "100%", marginTop: 6 }}
        >
          {tts.testPlaying ? "▶️ Memutar..." : "🔊 Tes Suara"}
        </Button>
      </Card>

      <CastCard tts={tts} scenes={scenesApi?.scenes || []} />
    </>
  );
}
