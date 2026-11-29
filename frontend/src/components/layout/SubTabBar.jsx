import React from "react";
import { subTabStyle } from "../../styles/theme";

/**
 * Baris sub-tab horizontal (dipakai di form Generate).
 * tabs: [{key, icon, label}]
 */
export default function SubTabBar({ tabs, active, onChange, extra }) {
  return (
    <div
      style={{
        display: "flex", gap: 6, overflowX: "auto", marginBottom: 12,
        paddingBottom: 4, position: "sticky", top: 0, zIndex: 5,
        background: "#F3F4F6",
      }}
    >
      {tabs.map((t) => (
        <button
          key={t.key}
          type="button"
          onClick={() => onChange(t.key)}
          style={subTabStyle(active, t.key)}
        >
          {t.icon} {t.label}
          {extra && extra(t)}
        </button>
      ))}
    </div>
  );
}
