import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import { baseName } from "../constants";

/**
 * State BGM: daftar, pilihan, upload, delete, dan parameter global.
 */
export default function useBgm() {
  const [list, setList] = useState([]);
  const [selected, setSelected] = useState("");
  const [volume, setVolume] = useState(0.20);
  const [ducking, setDucking] = useState(false);
  const [duckDepth, setDuckDepth] = useState(12);     // dB turun saat narasi bicara
  const [duckHold, setDuckHold] = useState(0.6);      // detik jeda antar bunyi yang tetap dianggap bicara
  const [fadeIn, setFadeIn] = useState(1.0);
  const [fadeOut, setFadeOut] = useState(2.5);
  const [uploading, setUploading] = useState(false);

  const load = useCallback(async () => {
    try {
      const data = await api("/api/bgms");
      setList(data.bgms || []);
    } catch (e) {
      console.error("Gagal memuat BGM", e);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const uploadFiles = useCallback(async (fileList, askName) => {
    const files = Array.from(fileList || []);
    if (!files.length) return [];
    setUploading(true);
    const errors = [];
    try {
      for (const file of files) {
        const def = baseName(file.name);
        const asked = await askName(def, file);
        if (asked === null) continue;
        const fd = new FormData();
        fd.append("file", file);
        fd.append("name", asked.trim() || def);
        try {
          await api("/api/upload_bgm", { method: "POST", form: fd });
        } catch (err) {
          errors.push(`${file.name}: ${err.message}`);
        }
      }
    } finally {
      await load();
      setUploading(false);
    }
    return errors;
  }, [load]);

  const remove = useCallback(async (name) => {
    const fd = new FormData();
    fd.append("name", name);
    await api("/api/delete_bgm", { method: "POST", form: fd });
    if (selected === name) setSelected("");
    await load();
  }, [load, selected]);

  return {
    list, selected, setSelected,
    volume, setVolume,
    ducking, setDucking, duckDepth, setDuckDepth, duckHold, setDuckHold,
    fadeIn, setFadeIn,
    fadeOut, setFadeOut,
    uploading,
    uploadFiles,
    remove,
    reload: load,
  };
}
