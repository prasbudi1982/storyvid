import React from "react";
import Select from "../common/Select";
import Slider from "../common/Slider";
import { CINE_KB_OPTS, CINE_GRADE_OPTS } from "../../constants";

const pct = (v) => `${Math.round(v * 100)}%`;

export default function CineControls({ val, patch, idp = "scene", showGlow = true }) {
  return (
    <div>
      <div style={{ fontSize: 11, color: "#6B7280", marginBottom: 4 }}>Gerak kamera</div>
      <Select value={val.kenburns || "none"} onChange={(v) => patch({ kenburns: v })} options={CINE_KB_OPTS} />
      {val.kenburns && val.kenburns !== "none" && (
        <Slider
          label="Kekuatan" value={val.kb_amount || 0.12}
          onChange={(v) => patch({ kb_amount: v })}
          min={0.04} max={0.3} step={0.01} format={pct}
        />
      )}

      <div style={{ fontSize: 11, color: "#6B7280", marginBottom: 4, marginTop: 8 }}>Color grading</div>
      <Select value={val.grade || "none"} onChange={(v) => patch({ grade: v })} options={CINE_GRADE_OPTS} />
      {val.grade && val.grade !== "none" && (
        <Slider
          label="Intensitas" value={val.grade_amount || 0.8}
          onChange={(v) => patch({ grade_amount: v })}
          min={0.1} max={1} step={0.05} format={pct}
        />
      )}

      <Slider label="Film grain" value={val.grain || 0} onChange={(v) => patch({ grain: v })} min={0} max={1} step={0.05} format={pct} />
      <Slider label="Letterbox" value={val.letterbox || 0} onChange={(v) => patch({ letterbox: v })} min={0} max={0.25} step={0.01} format={pct} />
      <Slider label="Bloom" value={val.bloom || 0} onChange={(v) => patch({ bloom: v })} min={0} max={1} step={0.05} format={pct} />

      <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 4 }}>
        <input
          id={`${idp}-fx-vignette`}
          type="checkbox"
          checked={(val.vignette || 0) > 0}
          onChange={(e) => patch({ vignette: e.target.checked ? 0.35 : 0 })}
        />
        <label htmlFor={`${idp}-fx-vignette`} style={{ fontSize: 13, color: "#374151", cursor: "pointer" }}>
          Vignette
        </label>
      </div>
      {(val.vignette || 0) > 0 && (
        <Slider label="Kekuatan" value={val.vignette || 0.35} onChange={(v) => patch({ vignette: v })} min={0.1} max={0.8} step={0.05} format={pct} />
      )}

      {showGlow && (
      <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
        <input
          id={`${idp}-fx-glow`}
          type="checkbox"
          checked={!!val.glow}
          onChange={(e) => patch({ glow: e.target.checked })}
        />
        <label htmlFor={`${idp}-fx-glow`} style={{ fontSize: 13, color: "#374151", cursor: "pointer" }}>
          Glow teks
        </label>
      </div>
      )}
    </div>
  );
}
