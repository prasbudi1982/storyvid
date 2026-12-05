import React, { useState } from "react";
import AssetSection from "../assets/AssetSection";
import Button from "../common/Button";
import { mediaUrl } from "../../api/client";

const GROUPS = [
  ["character", "Karakter"],
  ["location", "Lokasi"],
  ["prop", "Properti"],
];

function Thumb({ file, stamp, onOpen }) {
  const [failed, setFailed] = useState(false);
  const box = {
    width: "100%", aspectRatio: "1 / 1", objectFit: "contain",
    background: "#e2e8f0", borderRadius: 4, boxSizing: "border-box",
    boxShadow: "0 1px 2px rgba(0,0,0,0.1)",
  };
  if (!file || failed) {
    return <div style={{ ...box, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 22, color: "#9CA3AF" }}>🖼</div>;
  }
  return (
    <img
      key={`${file}-${stamp}`}
      src={mediaUrl("/api/entity-image", { name: file, t: stamp })}
      alt={file}
      style={{ ...box, cursor: "zoom-in" }}
      onClick={onOpen}
      onError={() => setFailed(true)}
    />
  );
}

export default function EntityGallery({ entitiesApi, open, onToggleOpen }) {
  const { entities, generateEntity, deleteEntity } = entitiesApi;
  const [busy, setBusy] = useState(null);
  const [msg, setMsg] = useState({});
  const [stamps, setStamps] = useState({});
  const [preview, setPreview] = useState(null);

  const onGenerate = async (id) => {
    if (busy) return;
    setBusy(id);
    setMsg((m) => ({ ...m, [id]: null }));
    try {
      const d = await generateEntity(id, "");
      setStamps((s) => ({ ...s, [id]: Date.now() }));
      setMsg((m) => ({ ...m, [id]: { ok: true, text: "Tersimpan: " + d.file } }));
    } catch (err) {
      setMsg((m) => ({ ...m, [id]: { ok: false, text: err.message || "Gagal membuat gambar" } }));
    } finally {
      setBusy(null);
    }
  };

  const onDelete = (id) => {
    const e = entities.find((x) => x.id === id);
    if (!window.confirm(`Hapus aset "${e ? e.name : id}" dari cerita? (File gambar di folder aset tidak dihapus.)`)) return;
    deleteEntity(id);
  };

  return (
    <AssetSection icon="🧑‍🎨" title="Karakter, Lokasi, Properti" count={entities.length} open={open} onToggleOpen={onToggleOpen}>
      {entities.length === 0 && (
        <div style={{ fontSize: 12, color: "#9CA3AF", padding: 12, textAlign: "center" }}>
          Belum ada aset. Buat draft cerita dengan AI, aset karakter, lokasi, dan properti akan muncul di sini.
        </div>
      )}
      {GROUPS.map(([type, label]) => {
        const list = entities.filter((e) => e.type === type);
        if (!list.length) return null;
        return (
          <div key={type} style={{ marginBottom: 10 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 6 }}>
              <span style={{ fontWeight: 600, fontSize: 12, color: "#374151" }}>{label} ({list.length})</span>
              {list.filter((e) => e.file).length >= 2 && (
                <button
                  type="button"
                  onClick={() => setPreview({
                    name: `Lembar acuan ${label.toLowerCase()}`,
                    src: mediaUrl("/api/entity-sheet", {
                      type,
                      items: JSON.stringify(list.filter((e) => e.file).map((e) => ({ n: e.name, f: e.file }))),
                      t: Math.max(0, ...list.map((e) => stamps[e.id] || 0)),
                    }),
                  })}
                  style={{ padding: "2px 8px", fontSize: 11, background: "#EDE9FE", color: "#6D28D9", border: "none", borderRadius: 10, cursor: "pointer", fontWeight: 600 }}
                >
                  Lihat lembar
                </button>
              )}
            </div>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(96px, 1fr))", gap: 10 }}>
              {list.map((e) => {
                const m = msg[e.id];
                return (
                  <div key={e.id} style={{ fontSize: 11, textAlign: "center", display: "flex", flexDirection: "column", gap: 4, minWidth: 0 }}>
                    <Thumb file={e.file} stamp={stamps[e.id] || 0} onOpen={() => setPreview({ file: e.file, name: e.name, stamp: stamps[e.id] || 0 })} />
                    <div style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }} title={e.name}>{e.name}</div>
                    <Button variant="small" color="#6D28D9" onClick={() => onGenerate(e.id)} disabled={!!busy || !String(e.desc || "").trim()} style={{ padding: "4px 0", fontSize: 11, width: "100%" }}>
                      {busy === e.id ? "Membuat…" : e.file ? "Buat ulang" : "🎨 Buat"}
                    </Button>
                    <button
                      type="button"
                      onClick={() => onDelete(e.id)}
                      style={{ padding: "4px 0", fontSize: 11, width: "100%", background: "#ef4444", color: "#fff", border: "none", borderRadius: 10, cursor: "pointer", fontWeight: 600 }}
                    >
                      Hapus
                    </button>
                    {m && <div style={{ fontSize: 10, wordBreak: "break-word", color: m.ok ? "#047857" : "#B91C1C" }}>{m.text}</div>}
                  </div>
                );
              })}
            </div>
          </div>
        );
      })}
      {preview && (
        <div
          onClick={() => setPreview(null)}
          style={{ position: "fixed", inset: 0, background: "rgba(0,0,0,0.8)", zIndex: 1000, display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", padding: 16 }}
        >
          <img src={preview.src || mediaUrl("/api/entity-image", { name: preview.file, t: preview.stamp })} alt={preview.name} style={{ maxWidth: "100%", maxHeight: "80vh", borderRadius: 8, objectFit: "contain" }} />
          <div style={{ color: "#fff", fontSize: 13, marginTop: 10 }}>{preview.name} · ketuk untuk menutup</div>
        </div>
      )}
    </AssetSection>
  );
}
