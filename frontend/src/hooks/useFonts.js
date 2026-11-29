import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";

/**
 * State font: file font (.ttf/.otf) + style font typewriter + style highlight.
 */
export default function useFonts() {
  const [fonts, setFonts] = useState([]);              // [{id,label}]
  const [fontStyles, setFontStyles] = useState([]);    // style typewriter
  const [highlightStyles, setHighlightStyles] = useState([]);

  const [narasiFont, setNarasiFont] = useState("");
  const [introFont, setIntroFont] = useState("");

  const [loadingStyles, setLoadingStyles] = useState(false);

  const loadFonts = useCallback(async () => {
    try {
      const data = await api("/api/fonts");
      setFonts(data.fonts || []);
      setNarasiFont((p) => p || (data.fonts?.[0]?.id ?? ""));
    } catch (e) {
      console.error("Gagal memuat daftar font", e);
    }
  }, []);

  const loadFontStyles = useCallback(async () => {
    setLoadingStyles(true);
    try {
      const data = await api("/api/font-styles");
      setFontStyles(data.styles || []);
    } catch (e) {
      console.error("Gagal memuat font styles", e);
    } finally {
      setLoadingStyles(false);
    }
  }, []);

  const loadHighlightStyles = useCallback(async () => {
    try {
      const data = await api("/api/highlight-styles");
      setHighlightStyles(data.styles || []);
    } catch (e) {
      console.error("Gagal memuat highlight styles", e);
    }
  }, []);

  useEffect(() => {
    loadFonts();
    loadFontStyles();
    loadHighlightStyles();
  }, [loadFonts, loadFontStyles, loadHighlightStyles]);

  return {
    fonts, fontStyles, highlightStyles,
    loadingStyles,
    narasiFont, setNarasiFont,
    introFont, setIntroFont,
    reloadFonts: loadFonts,
    reloadFontStyles: loadFontStyles,
    reloadHighlightStyles: loadHighlightStyles,
  };
}
