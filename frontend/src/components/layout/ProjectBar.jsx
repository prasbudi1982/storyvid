import React, { useCallback, useEffect, useState } from "react";
import { api } from "../../api/client";
import Select from "../common/Select";
import Button from "../common/Button";
import { askName } from "../common/NamePrompt";

/**
 * Pemilih projek. Setiap projek punya aset (bg, BGM), video, dan cerita sendiri.
 * Ganti projek = seluruh konten di bawahnya dimuat ulang (App memakai key={project}).
 */
export default function ProjectBar({ project, onChange }) {
  const [projects, setProjects] = useState([]);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const data = await api("/api/projects");
      const list = data.projects || [];
      setProjects(list);
      // Projek tersimpan sudah dihapus/tidak ada: kembali ke default.
      if (list.length && !list.some((p) => p.name === project)) onChange(data.default || "default");
    } catch (e) {
      console.error("Gagal memuat projek:", e);
    }
  }, [project, onChange]);

  useEffect(() => { load(); }, [load]);

  const create = async () => {
    const name = await askName("Nama projek", "", {
      title: "Projek Baru", placeholder: "mis. kisah_kopi", okLabel: "Buat",
      hint: "Huruf, angka, _ atau -", pattern: /^[A-Za-z0-9_-]+$/, patternMsg: "Hanya huruf, angka, _ dan -",
    });
    if (!name || !name.trim()) return;
    setBusy(true);
    try {
      const data = await api("/api/projects", { method: "POST", json: { name } });
      onChange(data.name);
    } catch (e) {
      alert("Gagal membuat projek: " + e.message);
    } finally {
      setBusy(false);
    }
  };

  const remove = async () => {
    if (project === "default") return;
    if (!window.confirm(`Hapus projek "${project}" beserta semua aset dan videonya? Tindakan ini tidak bisa dibatalkan.`)) return;
    setBusy(true);
    try {
      await api(`/api/projects/${encodeURIComponent(project)}`, { method: "DELETE" });
      onChange("default");
    } catch (e) {
      alert("Gagal menghapus projek: " + e.message);
    } finally {
      setBusy(false);
    }
  };

  const options = projects.length
    ? projects.map((p) => [p.name, `${p.name} (${p.videos} video)`])
    : [[project, project]];

  return (
    <div style={{ display: "flex", gap: 6, alignItems: "center", marginBottom: 12 }}>
      <span style={{ fontSize: 12, fontWeight: 700, color: "#6B7280" }}>Projek</span>
      <div style={{ flex: 1, minWidth: 0 }}>
        <Select value={project} onChange={onChange} options={options} disabled={busy} />
      </div>
      <Button variant="small" color="#6366F1" onClick={create} disabled={busy}>+ Baru</Button>
      <Button variant="small" color="#EF4444" onClick={remove} disabled={busy || project === "default"}>Hapus</Button>
    </div>
  );
}
