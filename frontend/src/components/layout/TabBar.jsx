import React from "react";
import { tabStyle } from "../../styles/theme";

const TABS = [
  { key: "generate", label: "Generate Video" },
  { key: "assets", label: "Aset" },
  { key: "gallery", label: "Gallery Video" },
];

export default function TabBar({ active, onChange }) {
  return (
    <div
      style={{
        display: "flex", gap: 2, marginBottom: 16,
        borderBottom: "1px solid #E5E7EB",
      }}
    >
      {TABS.map((t) => (
        <div key={t.key} style={tabStyle(active, t.key)} onClick={() => onChange(t.key)}>
          {t.label}
        </div>
      ))}
    </div>
  );
}
