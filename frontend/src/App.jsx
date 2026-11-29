import React, { useCallback, useState } from "react";
import Header from "./components/layout/Header";
import TabBar from "./components/layout/TabBar";
import ProjectBar from "./components/layout/ProjectBar";
import { getProject, setProject } from "./api/client";
import GenerateForm from "./components/generate/GenerateForm";
import AssetsTab from "./components/assets-tab/AssetsTab";
import GalleryTab from "./components/gallery/GalleryTab";
import RenderProgressModal from "./components/modals/RenderProgressModal";
import NamePromptHost from "./components/common/NamePrompt";
import { screenStyle } from "./styles/theme";

// Untuk modal render: ambil dari hook useRender di GenerateForm.
// Agar modal tetap muncul meski user pindah tab, kita simpan state render di App.
// Solusi: angkat useRender ke App, lalu pass ke GenerateForm lewat prop.
import useRender from "./hooks/useRender";

export default function App() {
  const [activeTab, setActiveTab] = useState("generate");
  const render = useRender();
  const [project, setProjectState] = useState(getProject());
  // Ganti projek: simpan dulu di klien API (dipakai semua request), lalu muat ulang konten via key.
  const changeProject = useCallback((name) => {
    setProject(name);
    setProjectState(getProject());
  }, []);

  return (
    <div style={screenStyle}>
      <div style={{ maxWidth: 480, margin: "0 auto" }}>
        <Header />
        <ProjectBar project={project} onChange={changeProject} />
        <TabBar active={activeTab} onChange={setActiveTab} />
        <div key={project}>
          <div style={{ display: activeTab === "generate" ? "block" : "none" }}>
            <GenerateForm render={render} active={activeTab === "generate"} />
          </div>
          {activeTab === "assets" && <AssetsTab />}
          {activeTab === "gallery" && <GalleryTab />}
        </div>
        <NamePromptHost />
        <RenderProgressModal
          open={render.modalOpen}
          status={render.status}
          onClose={render.closeModal}
          onCancel={render.cancel}
        />
      </div>
    </div>
  );
}
