import React from "react";
import { inputStyle } from "../../styles/theme";

/**
 * Select dengan style konsisten.
 * @param {Array<[value, label] | {value, label}>} options
 *   - array pasangan [value, label], atau
 *   - array objek { value, label }
 * @param {string} [placeholder] opsi kosong di atas (opsional)
 */
export default function Select({
  value, onChange, options = [], placeholder, style, id, name, disabled,
}) {
  const norm = options.map((o) =>
    Array.isArray(o) ? { value: o[0], label: o[1] } : o
  );
  return (
    <select
      id={id}
      name={name}
      disabled={disabled}
      value={value ?? ""}
      onChange={(e) => onChange && onChange(e.target.value, e)}
      style={{ ...inputStyle, width: "100%", ...style }}
    >
      {placeholder !== undefined && <option value="">{placeholder}</option>}
      {norm.map((o) => (
        <option key={o.value} value={o.value}>
          {o.label}
        </option>
      ))}
    </select>
  );
}
