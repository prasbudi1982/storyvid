import { useCallback, useEffect, useMemo, useState } from "react";
import { api, API_BASE } from "../api/client";
import { baseName } from "../constants";

const EMPTY_ASSETS = {
  backgrounds: [], bgAnim: [],
  bgVideos: [], refs: [], titles: [],
};

export default function useAssets() {
  const [assets, setAssets] = useState(EMPTY_ASSETS);
  const [offBg, setOffBg] = useState([]);
  const [offBgVideo, setOffBgVideo] = useState([]);
  const [selTitle, setSelTitle] = useState([]);
  const [selSceneTitle, setSelSceneTitle] = useState([]);
  const [selTitleBgVideo, setSelTitleBgVideo] = useState("");
  const [rev, setRev] = useState(Date.now());
  const [uploading, setUploading] = useState(false);
  const [sceneUploading, setSceneUploading] = useState(null);

  const loadAssets = useCallback(async () => {
    try {
      const data = await api("/api/assets");
      setAssets({
        backgrounds: data.backgrounds || [],
        bgAnim: data.bg_anim || [],
        bgVideos: data.bg_videos || [],
        refs: data.refs || [],
        titles: data.titles || [],
      });
      setSelTitle((prev) => prev.filter((t) => (data.titles || []).includes(t)));
      setRev(Date.now());
    } catch (e) {
      console.error("Gagal memuat daftar aset", e);
    }
  }, []);

  useEffect(() => { loadAssets(); }, [loadAssets]);

  const uploadOne = useCallback(async (file, type, name) => {
    const fd = new FormData();
    fd.append("file", file);
    fd.append("type", type);
    fd.append("name", name);
    return api("/api/upload", { method: "POST", form: fd });
  }, []);

  const uploadFiles = useCallback(async (fileList, type, askName) => {
    const files = Array.from(fileList || []);
    if (!files.length) return [];
    setUploading(true);
    const errors = [];
    try {
      for (const file of files) {
        const def = baseName(file.name);
        const asked = await askName(def, file);
        if (asked === null) continue;
        try {
          const d = await uploadOne(file, type, asked.trim() || def);
          if (type === "title") setSelTitle((p) => (p.includes(d.name) ? p : [...p, d.name]));
          if (type === "bg") setOffBg((p) => p.filter((x) => x !== d.name));
        } catch (err) {
          errors.push(`${file.name}: ${err.message}`);
        }
      }
    } finally {
      await loadAssets();
      setUploading(false);
    }
    return errors;
  }, [uploadOne, loadAssets]);

  const uploadBgAnim = useCallback(async (files, name) => {
    if (!files.length) return { ok: false, errors: ["tidak ada file"] };
    setUploading(true);
    try {
      const fd = new FormData();
      fd.append("name", name);
      for (const f of files) fd.append("file", f);
      const data = await api("/api/upload_bg_anim", { method: "POST", form: fd });
      setOffBg((p) => p.filter((x) => x !== data.name));
      await loadAssets();
      return { ok: true, data };
    } catch (err) {
      return { ok: false, errors: [err.message] };
    } finally {
      setUploading(false);
    }
  }, [loadAssets]);

  const uploadBgVideo = useCallback(async (files, name) => {
    const errors = [];
    setUploading(true);
    try {
      for (const file of files) {
        const fd = new FormData();
        fd.append("file", file);
        fd.append("name", name);
        try {
          const data = await api("/api/upload_bg_video", { method: "POST", form: fd });
          setOffBgVideo((p) => p.filter((x) => x !== data.name));
        } catch (err) {
          errors.push(`${file.name}: ${err.message}`);
        }
      }
    } finally {
      await loadAssets();
      setUploading(false);
    }
    return errors;
  }, [loadAssets]);

  const deleteAsset = useCallback(async (type, name) => {
    const fd = new FormData();
    fd.append("type", type);
    fd.append("name", name);
    await api("/api/delete", { method: "POST", form: fd });
    await loadAssets();
  }, [loadAssets]);

  const uploadForScene = useCallback(async (file, type, name) => {
    setSceneUploading(type);
    try {
      const d = await uploadOne(file, type, name);
      if (type === "bg") setOffBg((p) => p.filter((x) => x !== d.name));
      await loadAssets();
      return d;
    } finally {
      setSceneUploading(null);
    }
  }, [uploadOne, loadAssets]);

  const restoreSelection = useCallback(async (selected) => {
    if (!selected || typeof selected !== "object") return;
    let data;
    try {
      data = await api("/api/assets");
    } catch (e) {
      console.error("Gagal memuat aset untuk memulihkan pilihan", e);
      return;
    }
    const bgs = data.backgrounds || [];
    const vids = data.bg_videos || [];
    if (Array.isArray(selected.bg_files) && selected.bg_files.length) {
      setOffBg(bgs.filter((n) => !selected.bg_files.includes(n)));
    }
    if (Array.isArray(selected.bg_videos) && selected.bg_videos.length) {
      setOffBgVideo(vids.filter((n) => !selected.bg_videos.includes(n)));
    }
  }, []);

  const useBg = useMemo(
    () => assets.backgrounds.filter((n) => !offBg.includes(n)),
    [assets.backgrounds, offBg],
  );
  const useBgVideo = useMemo(
    () => assets.bgVideos.filter((n) => !offBgVideo.includes(n)),
    [assets.bgVideos, offBgVideo],
  );
  const bgImagesOnly = useMemo(
    () => assets.backgrounds.filter((n) => !assets.bgVideos.includes(n)),
    [assets.backgrounds, assets.bgVideos],
  );

  return {
    assets, rev,
    uploading, sceneUploading,
    offBg, setOffBg, offBgVideo, setOffBgVideo,
    selTitle, setSelTitle,
    selSceneTitle, setSelSceneTitle,
    selTitleBgVideo, setSelTitleBgVideo,
    useBg, useBgVideo, bgImagesOnly,
    loadAssets, restoreSelection,
    uploadOne, uploadFiles,
    uploadBgAnim, uploadBgVideo,
    uploadForScene,
    deleteAsset,
    API_BASE,
  };
}
