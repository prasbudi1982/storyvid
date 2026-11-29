import React from "react";

export default function Header() {
  return (
    <div style={{ textAlign: "center", marginBottom: 16 }}>
      <div style={{ fontSize: 28, marginBottom: 4 }}>🎬</div>
      <h1 style={{ margin: 0, fontSize: 22, fontWeight: 800, color: "#111827" }}>
        StoryVid AI
      </h1>
      <p style={{ margin: "4px 0 0", fontSize: 14, color: "#6B7280" }}>
        Buat video cerita dari teks dan gambar
      </p>
    </div>
  );
}
