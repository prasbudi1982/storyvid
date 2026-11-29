import React from "react";
import { dangerBtn } from "../../styles/theme";

export default function SceneList({ scenesApi, onPreview }) {
  const { scenes, edit, remove } = scenesApi;
  return (
    <div style={{ marginTop: 16 }}>
      <div style={{ fontSize: 13, fontWeight: 700, color: "#1F2937", marginBottom: 8 }}>
        Daftar Scene
      </div>
      <div style={{ maxHeight: 240, overflowY: "auto", border: "1px solid #E5E7EB", borderRadius: 12, padding: 8 }}>
        {scenes.length === 0 && (
          <div style={{ padding: 12, color: "#9CA3AF", fontSize: 13, textAlign: "center" }}>
            Belum ada scene
          </div>
        )}
        {scenes.map((s, i) => (
          <div key={i} style={{ display: "flex", gap: 6, padding: "8px 6px", borderBottom: "1px solid #F3F4F6", fontSize: 12 }}>
            <div style={{ flex: 1, minWidth: 0 }}>
              <strong>Scene {i + 1}</strong>{" | "}
              <span style={{ color: "#6B7280" }}>BG: {s.bg || "-"}</span>
              {s.title && <span style={{ color: "#1D4ED8", fontWeight: 600 }}> | {s.title.slice(0, 20)}</span>}
              {Array.isArray(s.ambience) && s.ambience.length > 0 && (
                <span style={{ color: "#047857" }}> | 🔊 {s.ambience.map((x) => x.name).join(" + ")}</span>
              )}
              <div style={{ color: "#374151", fontSize: 11 }}>
                {s.text.slice(0, 40)}{s.text.length > 40 ? "…" : ""}
              </div>
            </div>
            {onPreview && s.text.trim() && (
              <button type="button" onClick={() => onPreview(i)} style={{ ...dangerBtn, background: "#EEF2FF", color: "#4338CA" }}>Preview</button>
            )}
            <button type="button" onClick={() => edit(i)} style={dangerBtn}>Edit</button>
            <button type="button" onClick={() => { if (window.confirm(`Hapus Scene ${i + 1}?`)) remove(i); }} style={dangerBtn}>Hapus</button>
          </div>
        ))}
      </div>
    </div>
  );
}
