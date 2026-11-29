import { useCallback, useState } from "react";
import { EMPTY_SCENE, normalizeScene, pickSceneStyle } from "../constants";

/**
 * State daftar scene + form edit scene. Daftar scene adalah satu-satunya sumber pengaturan scene:
 * tidak ada pengaturan global yang menimpanya saat render.
 */
export default function useScenes() {
  const [scenes, setScenes] = useState([]);
  const [editingSceneIdx, setEditingSceneIdx] = useState(null);
  const [sceneForm, setSceneForm] = useState(EMPTY_SCENE);

  // Setelah simpan: isi (bg, teks, dll.) dikosongkan, tetapi gaya dipertahankan
  // supaya scene berikutnya otomatis seragam.
  const nextForm = (saved) => ({ ...EMPTY_SCENE, ...pickSceneStyle(saved) });

  const addOrUpdate = useCallback(() => {
    if (!sceneForm.text.trim()) {
      alert("Teks scene wajib diisi.");
      return false;
    }
    if (editingSceneIdx !== null) {
      setScenes((prev) => {
        const next = [...prev];
        next[editingSceneIdx] = { ...next[editingSceneIdx], ...sceneForm };
        return next;
      });
    } else {
      setScenes((prev) => [...prev, sceneForm]);
    }
    setEditingSceneIdx(null);
    setSceneForm(nextForm(sceneForm));
    return true;
  }, [sceneForm, editingSceneIdx]);

  const edit = useCallback((i) => {
    setEditingSceneIdx(i);
    setSceneForm(normalizeScene(scenes[i]));
  }, [scenes]);

  const remove = useCallback((i) => {
    setScenes((prev) => prev.filter((_, idx) => idx !== i));
    if (editingSceneIdx === i) {
      setEditingSceneIdx(null);
      setSceneForm(EMPTY_SCENE);
    }
  }, [editingSceneIdx]);

  const reset = useCallback(() => {
    setEditingSceneIdx(null);
    setSceneForm(EMPTY_SCENE);
  }, []);

  const replaceAll = useCallback((list) => {
    setScenes(Array.isArray(list) ? list.map(normalizeScene) : []);
    setEditingSceneIdx(null);
    setSceneForm(EMPTY_SCENE);
  }, []);

  // Salin satu kelompok gaya dari form ke SEMUA scene di daftar (aksi sekali jalan).
  const applyToAll = useCallback((keys) => {
    const patch = {};
    keys.forEach((k) => { patch[k] = k === "effects" ? { ...(sceneForm.effects || {}) } : sceneForm[k]; });
    setScenes((prev) => prev.map((s) => ({
      ...s, ...patch, ...(patch.effects ? { effects: { ...patch.effects } } : {}),
    })));
  }, [sceneForm]);

  return {
    scenes, setScenes,
    editingSceneIdx,
    sceneForm, setSceneForm,
    addOrUpdate, edit, remove, reset, replaceAll, applyToAll,
  };
}
