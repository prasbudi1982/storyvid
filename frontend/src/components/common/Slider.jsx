import React from "react";

/**
 * Slider dengan label nilai. Menggantikan pola berulang:
 *   <label>...</label>
 *   <input type="range" ... style={{width:"100%", accentColor:"#6366F1"}} />
 */
export default function Slider({
  label, value, onChange, min = 0, max = 1, step = 0.05, format, disabled, id,
}) {
  const display = format ? format(value) : value;
  return (
    <div style={{ marginBottom: 8 }}>
      {label && (
        <label
          htmlFor={id}
          style={{ fontSize: 11, color: "#6B7280", display: "block", marginBottom: 2 }}
        >
          {label}: {display}
        </label>
      )}
      <input
        id={id}
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        disabled={disabled}
        onChange={(e) => onChange && onChange(Number(e.target.value), e)}
        style={{ width: "100%", accentColor: "#6366F1" }}
      />
    </div>
  );
}
