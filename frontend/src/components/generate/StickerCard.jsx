import React from "react";
import Card from "../common/Card";
import Field from "../common/Field";
import Select from "../common/Select";
import { mediaUrl } from "../../api/client";
import {
  STICKER_DEFAULT, STICKER_MODE_OPTIONS, STICKER_DENSITY_OPTIONS, STICKER_STYLE_OPTIONS,
  STICKER_ENTER_OPTIONS, STICKER_MOTION_OPTIONS, MASCOT_VARIANT_OPTIONS, MASCOT_SKIN_OPTIONS, MASCOT_SIZE_OPTIONS,
} from "../../constants";

const checkRow = { display: "flex", alignItems: "center", gap: 8, fontSize: 13, color: "#374151", cursor: "pointer", marginBottom: 6 };

// Kartu "Stiker hidup": emoji + ikon vektor yang muncul saat kata pemicunya diucapkan, dan maskot (karakter vektor
// di pojok layar) yang berekspresi per kalimat serta mulutnya mengikuti suara. Nilai sama dengan storyvid/stickers.py.
export default function StickerCard({ stickers, setStickers }) {
  const st = { ...STICKER_DEFAULT, ...stickers };
  const m = { ...STICKER_DEFAULT.mascot, ...(stickers.mascot || {}) };
  const patch = (p) => setStickers((prev) => ({ ...prev, ...p }));
  const patchMascot = (p) => setStickers((prev) => ({ ...prev, mascot: { ...STICKER_DEFAULT.mascot, ...(prev.mascot || {}), ...p } }));
  const kinds = Array.isArray(st.kinds) ? st.kinds : STICKER_DEFAULT.kinds;
  const toggleKind = (k) => {
    const has = kinds.includes(k);
    const next = has ? kinds.filter((x) => x !== k) : [...kinds, k];
    patch({ kinds: next.length ? next : kinds });      // minimal satu jenis tetap aktif
  };
  const off = st.mode === "off";

  return (
    <Card title="Stiker hidup">
      <div style={{ fontSize: 11, color: "#6B7280", marginBottom: 10 }}>
        Emoji dan ikon vektor muncul saat kata pemicunya diucapkan; maskot berdiri di pojok layar, berekspresi per kalimat,
        dan mulutnya mengikuti suara. Semua digambar kode (tanpa file gambar) dan ditempatkan di luar area teks narasi.
      </div>
      <Field label="Mode" hint={st.mode === "manual" ? "Stiker hanya dari isian \"stickers\" di JSON scene; maskot tetap mengikuti pengaturan di bawah." : undefined}>
        <Select value={st.mode} onChange={(v) => patch({ mode: v })} options={STICKER_MODE_OPTIONS} />
      </Field>

      {!off && (
        <>
          <Field label="Jenis stiker">
            <label style={checkRow}>
              <input type="checkbox" checked={kinds.includes("emoji")} onChange={() => toggleKind("emoji")} /> Emoji berwarna
            </label>
            <label style={checkRow}>
              <input type="checkbox" checked={kinds.includes("icon")} onChange={() => toggleKind("icon")} /> Ikon vektor (ceklis, bohlam, grafik, roket, ...)
            </label>
          </Field>
          <Field label="Jumlah stiker">
            <Select value={st.density} onChange={(v) => patch({ density: v })} options={STICKER_DENSITY_OPTIONS} />
          </Field>
          <Field label="Gaya">
            <Select value={st.style} onChange={(v) => patch({ style: v })} options={STICKER_STYLE_OPTIONS} />
          </Field>
          <Field label="Gaya masuk" hint="Menimpa pilihan AI untuk stiker otomatis">
            <Select value={st.enter} onChange={(v) => patch({ enter: v })} options={STICKER_ENTER_OPTIONS} />
          </Field>
          <Field label="Gerak">
            <Select value={st.motion} onChange={(v) => patch({ motion: v })} options={STICKER_MOTION_OPTIONS} />
          </Field>
        </>
      )}

      <div style={{ borderTop: "1px solid #E5E7EB", margin: "6px 0 12px" }} />
      <label style={{ ...checkRow, fontWeight: 600 }}>
        <input
          type="checkbox" checked={!!m.on}
          onChange={(e) => {
            const on = e.target.checked;
            setStickers((prev) => ({
              ...prev, mode: on && (prev.mode || "off") === "off" ? "auto" : prev.mode,
              mascot: { ...STICKER_DEFAULT.mascot, ...(prev.mascot || {}), on },
            }));
          }}
        />
        Maskot di pojok layar
      </label>

      {m.on && (
        <>
          <Field label="Karakter">
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(72px, 1fr))", gap: 8 }}>
              {MASCOT_VARIANT_OPTIONS.map(([v, label]) => (
                <button
                  type="button" key={v} onClick={() => patchMascot({ variant: v })} title={label}
                  style={{
                    display: "flex", flexDirection: "column", alignItems: "center", gap: 2, padding: 6, borderRadius: 10, cursor: "pointer",
                    background: m.variant === v ? "#EEF2FF" : "#FFFFFF", border: `2px solid ${m.variant === v ? "#6366F1" : "#E5E7EB"}`,
                  }}
                >
                  <img
                    src={mediaUrl("/api/stickers/preview", { kind: "mascot", name: v, px: 96 })} alt={label} loading="lazy"
                    style={{ width: 52, height: 64, objectFit: "contain" }}
                  />
                  <span style={{ fontSize: 11, color: "#374151" }}>{label}</span>
                </button>
              ))}
            </div>
          </Field>
          <Field label="Posisi">
            <Select value={m.pos} onChange={(v) => patchMascot({ pos: v })} options={[["right", "Kanan"], ["left", "Kiri"]]} />
          </Field>
          <Field label="Ukuran">
            <Select value={m.size} onChange={(v) => patchMascot({ size: v })} options={MASCOT_SIZE_OPTIONS} />
          </Field>
          {m.variant !== "robot" && (
            <Field label="Warna kulit">
              <Select value={m.skin} onChange={(v) => patchMascot({ skin: v })} options={MASCOT_SKIN_OPTIONS} />
            </Field>
          )}
          <label style={checkRow}>
            <input type="checkbox" checked={m.talk !== false} onChange={(e) => patchMascot({ talk: e.target.checked })} />
            Mulut bergerak mengikuti suara
          </label>
        </>
      )}
    </Card>
  );
}
