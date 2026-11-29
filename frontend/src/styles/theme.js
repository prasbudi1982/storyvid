// Style objek bersama. Pindahan dari App.jsx tanpa perubahan nilai.

export const inputStyle = {
  padding: 12,
  fontSize: 14,
  borderRadius: 10,
  border: "1px solid #CCCCCC",
  background: "#FFFFFF",
  color: "#000000",
  boxSizing: "border-box",
  WebkitAppearance: "none",
};

export const smallBtn = (bg) => ({
  padding: "8px 16px",
  background: bg,
  color: "#fff",
  border: "none",
  borderRadius: 10,
  fontSize: 13,
  fontWeight: 600,
  cursor: "pointer",
  boxShadow: "0 2px 4px rgba(0,0,0,0.15)",
});

export const screenStyle = {
  minHeight: "100vh",
  background: "#F3F4F6",
  fontFamily: "'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif",
  padding: 16,
  boxSizing: "border-box",
};

export const cardStyle = {
  background: "#FFFFFF",
  borderRadius: 16,
  padding: 16,
  marginBottom: 16,
  boxShadow: "0 2px 8px rgba(0,0,0,0.08)",
  border: "1px solid #EEEEEE",
};

export const sectionTitle = {
  fontSize: 16,
  fontWeight: 700,
  color: "#1F2937",
  margin: "0 0 12px 0",
  letterSpacing: 0.2,
};

export const fieldLabel = {
  display: "block",
  fontSize: 13,
  fontWeight: 600,
  color: "#374151",
  marginBottom: 6,
};

export const primaryBtn = {
  background: "#6366F1",
  color: "#FFFFFF",
  border: "none",
  borderRadius: 12,
  padding: 14,
  fontSize: 15,
  fontWeight: 700,
  cursor: "pointer",
  width: "100%",
  boxShadow: "0 4px 6px rgba(99, 102, 241, 0.3)",
};

export const secondaryBtn = {
  background: "#FFFFFF",
  color: "#6366F1",
  border: "1px solid #E5E7EB",
  borderRadius: 10,
  padding: "8px 14px",
  fontSize: 13,
  fontWeight: 600,
  cursor: "pointer",
  marginRight: 8,
};

export const dangerBtn = {
  background: "#FEE2E2",
  color: "#DC2626",
  border: "1px solid #FECACA",
  borderRadius: 8,
  padding: "4px 8px",
  fontSize: 11,
  fontWeight: 600,
  cursor: "pointer",
};

export const tabStyle = (active, key) => ({
  flex: 1,
  padding: 10,
  background: active === key ? "#EEF2FF" : "transparent",
  color: active === key ? "#4F46E5" : "#6B7280",
  fontWeight: 700,
  fontSize: 13,
  textAlign: "center",
  cursor: "pointer",
  borderRadius: "8px 8px 0 0",
  border: "1px solid #E5E7EB",
  borderBottom: `3px solid ${active === key ? "#6366F1" : "transparent"}`,
  marginRight: 4,
});

export const subTabStyle = (active, key) => ({
  flex: "0 0 auto",
  padding: "8px 14px",
  borderRadius: 999,
  border: `1px solid ${active === key ? "#6366F1" : "#D1D5DB"}`,
  background: active === key ? "#6366F1" : "#FFFFFF",
  color: active === key ? "#FFFFFF" : "#374151",
  fontWeight: 600,
  fontSize: 13,
  cursor: "pointer",
  whiteSpace: "nowrap",
});
