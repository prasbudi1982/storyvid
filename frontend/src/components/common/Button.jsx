import React from "react";
import { primaryBtn, secondaryBtn, dangerBtn, smallBtn } from "../../styles/theme";

const VARIANTS = {
  primary: primaryBtn,
  secondary: secondaryBtn,
  danger: dangerBtn,
};

/**
 * Button dengan varian style konsisten.
 * variant: "primary" | "secondary" | "danger" | "small"
 * Untuk varian "small", kirim props color (mis. "#ef4444").
 */
export default function Button({
  variant = "primary",
  color,
  type = "button",
  style,
  children,
  ...rest
}) {
  const base =
    variant === "small" ? smallBtn(color || "#6366F1") : VARIANTS[variant] || primaryBtn;
  return (
    <button type={type} style={{ ...base, ...style }} {...rest}>
      {children}
    </button>
  );
}
