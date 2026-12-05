import React, { useCallback, useState } from "react";
import Header from "./components/layout/Header";
import TabBar from "./components/layout/TabBar";
import ProjectBar from "./components/layout/ProjectBar";
import { getProject, setProject } from "./api/client";
import GenerateForm from "./components/generate/GenerateForm";
import AssetsTab from "./components/assets-tab/AssetsTab";
import GalleryTab from "./components/gallery/GalleryTab";
import useEntities from "./hooks/useEntities";
import RenderProgressModal from "./components/modals/RenderProgressModal";
import NamePromptHost from "./components/common/NamePrompt";
import { screenStyle } from "./styles/theme";
import useRender from "./hooks/useRender";

export default function App() {
  const [activeTab, setActiveTab] = useState("generate");
  const render = useRender();
  const [project, setProjectState] = useState(getProject());
  const [storyEntities, setStoryEntities] = useState([]);
  const entitiesApi = useEntities({ storyEntities, setStoryEntities });
  const changeProject = useCallback((name) => {
    setProject(name);
    setProjectState(getProject());
    setStoryEntities([]);
  }, []);

  return (
    <div style={screenStyle}>
      <div style={{ maxWidth: 480, margin: "0 auto" }}>
        <Header />
        <ProjectBar project={project} onChange={changeProject} />
        <TabBar active={activeTab} onChange={setActiveTab} />
        <div key={project}>
          <div style={{ display: activeTab === "generate" ? "block" : "none" }}>
            <GenerateForm render={render} active={activeTab === "generate"} entitiesApi={entitiesApi} />
          </div>
          {activeTab === "assets" && <AssetsTab entitiesApi={entitiesApi} />}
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
