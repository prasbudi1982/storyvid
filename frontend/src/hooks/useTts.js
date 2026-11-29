import { useCallback, useEffect, useState } from "react";
import { api, API_BASE } from "../api/client";

/**
 * State TTS: engine, voice, daftar voices per engine, dan test suara.
 */
export default function useTts() {
  const [engine, setEngine] = useState("edge");
  const [voice, setVoice] = useState("id-ID-GadisNeural");
  const [cast, setCast] = useState({});         // pemeran dialog bernama: { nama: { voice, preset } } ([Budi], [Sinta], ...)
  const [voices, setVoices] = useState({});
  const [preset, setPreset] = useState("netral");   // intonasi suara global: formal, santai, horror, dst.
  const [presets, setPresets] = useState([]);       // [{id, label, desc}] dari /api/tts-presets
  const [testPlaying, setTestPlaying] = useState(false);

  const loadVoices = useCallback(async () => {
    try {
      const data = await api("/api/tts-voices");
      setVoices(data.voices || {});
      const defaultVoice = data.default || "id";
      const list = data.voices || {};
      const currentVoices = list[engine] || [];
      const voiceExists = currentVoices.some((v) => v.id === voice);
      if (!voiceExists) {
        let engineForDefault = Object.keys(list)[0];
        for (const eng of Object.keys(list)) {
          if ((list[eng] || []).some((v) => v.id === defaultVoice)) {
            engineForDefault = eng;
            break;
          }
        }
        setEngine(engineForDefault);
        setVoice(defaultVoice);
      }
    } catch (e) {
      console.error("Gagal memuat daftar suara TTS", e);
    }
  }, [engine, voice]);

  useEffect(() => { loadVoices(); }, []); // sekali saat mount

  useEffect(() => {
    api("/api/tts-presets")
      .then((d) => setPresets(d.presets || []))
      .catch((e) => console.error("Gagal memuat preset intonasi", e));
  }, []);

  const changeEngine = useCallback((eng) => {
    setEngine(eng);
    const first = (voices[eng] || [])[0]?.id || "";
    setVoice(first);
  }, [voices]);

  const testVoice = useCallback(async (text) => {
    try {
      const res = await api("/api/tts-test", {
        method: "POST",
        json: {
          text: text || "Ini coba suara TTS, silakan dengarkan.",
          engine,
          voice,
          preset,
        },
        raw: true,
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.error || "Gagal tes suara");
      }
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      setTestPlaying(true);
      const audio = new Audio(url);
      audio.play();
      audio.onended = () => setTestPlaying(false);
      return url;
    } catch (e) {
      console.error("Gagal tes suara TTS", e);
      throw e;
    }
  }, [engine, voice, preset]);

  return {
    engine, voice, voices, cast, setCast,
    preset, presets, setPreset,
    setEngine: changeEngine,
    setVoice,
    testPlaying,
    testVoice,
    reloadVoices: loadVoices,
    API_BASE,
  };
}
