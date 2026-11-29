import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "../api/client";
import { baseName } from "../constants";

/** State efek suara transisi: daftar, upload, hapus. Volume global diatur di tab Audio. */
export default function useSfx() {
  const [list, setList] = useState([]);         // file SFX global
  const [uploading, setUploading] = useState(false);

  const load = useCallback(async () => {
    try {
      const data = await api("/api/sfx");
      setList(data.sfx || []);
    } catch (e) {
      console.error("Gagal memuat efek suara", e);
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
          await api("/api/upload_sfx", { method: "POST", form: fd });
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
    await api("/api/delete_sfx", { method: "POST", form: fd });
    await load();
  }, [load]);

  // Pilihan dropdown [nilai, label]: efek suara global unggahan pengguna.
  const options = useMemo(() => list.map((n) => [n, n]), [list]);

  return { list, options, uploading, uploadFiles, remove, reload: load };
}
