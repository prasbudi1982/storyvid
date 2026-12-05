import { useCallback, useState } from "react";
import { api } from "../api/client";

export const EMPTY_ENTITY = {
  id: "",
  type: "character",
  name: "",
  desc: "",
  file: "",
};

const slugify = (s) => String(s || "").toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "").slice(0, 40);

const makeId = (name, existing) => {
  const base = slugify(name) || "aset";
  const used = new Set((existing || []).map((e) => e.id));
  if (!used.has(base)) return base;
  let n = 2;
  while (used.has(`${base}_${n}`)) n += 1;
  return `${base}_${n}`;
};

export default function useEntities({ storyEntities, setStoryEntities }) {
  const [editingId, setEditingId] = useState(null);
  const [entityForm, setEntityForm] = useState(EMPTY_ENTITY);

  const entities = storyEntities || [];

  const addOrUpdate = useCallback(() => {
    if (!entityForm.name.trim()) {
      alert("Nama entitas wajib diisi.");
      return false;
    }
    const name = entityForm.name.trim();
    setStoryEntities((prev) => {
      const list = prev || [];
      const entry = { ...entityForm, name, id: entityForm.id || makeId(name, list) };
      const idx = list.findIndex((e) => e.id === entry.id);
      if (idx >= 0) {
        const next = [...list];
        next[idx] = entry;
        return next;
      }
      return [...list, entry];
    });
    setEditingId(null);
    setEntityForm(EMPTY_ENTITY);
    return true;
  }, [entityForm, editingId, setStoryEntities]);

  const edit = useCallback((id) => {
    const e = entities.find((x) => x.id === id);
    if (!e) return;
    setEditingId(id);
    setEntityForm({ ...e });
  }, [entities]);

  const remove = useCallback((id) => {
    setStoryEntities((prev) => (prev || []).filter((e) => e.id !== id));
    if (editingId === id) {
      setEditingId(null);
      setEntityForm(EMPTY_ENTITY);
    }
  }, [editingId, setStoryEntities]);

  const reset = useCallback(() => {
    setEditingId(null);
    setEntityForm(EMPTY_ENTITY);
  }, []);

  const replaceAll = useCallback((list) => {
    setStoryEntities(Array.isArray(list) ? list.map((e) => ({ ...EMPTY_ENTITY, ...e })) : []);
    setEditingId(null);
    setEntityForm(EMPTY_ENTITY);
  }, [setStoryEntities]);

  const generateEntity = useCallback(async (id, style) => {
    const e = entities.find((x) => x.id === id);
    if (!e) throw new Error("Aset tidak ditemukan");
    if (!String(e.desc || "").trim()) throw new Error("Isi deskripsi aset dulu");
    const d = await api("/api/generate-entity", {
      method: "POST",
      json: { id: e.id, type: e.type, name: e.name, desc: e.desc, style: style || "", overwrite: true },
    });
    if (d && d.file) {
      setStoryEntities((prev) => (prev || []).map((x) => (x.id === id ? { ...x, file: d.file } : x)));
    }
    return d;
  }, [entities, setStoryEntities]);

  const deleteEntity = useCallback((id) => remove(id), [remove]);

  return {
    entities,
    editingId,
    entityForm, setEntityForm,
    addOrUpdate, edit, remove, reset, replaceAll,
    generateEntity, deleteEntity,
  };
}
