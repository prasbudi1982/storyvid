import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api/client";

const INITIAL_STATUS = {
  running: false,
  message: "Idle",
  progress: 0,
  error: null,
  output: null,
};

export default function useRender() {
  const [status, setStatus] = useState(INITIAL_STATUS);
  const [loading, setLoading] = useState(false);
  const [modalOpen, setModalOpen] = useState(false);
  const timerRef = useRef(null);
  const seenRunningRef = useRef(false);
  const startedRef = useRef(false);

  useEffect(() => {
    if (!loading) return undefined;
    timerRef.current = setInterval(async () => {
      if (!startedRef.current) return;
      try {
        const data = await api("/api/status");
        setStatus(data);

        if (data.running) {
          seenRunningRef.current = true;
          setModalOpen((prev) => prev || true);
        }

        if (!data.running) {
          clearInterval(timerRef.current);
          timerRef.current = null;
          setLoading(false);
          if (!data.error) setModalOpen(false);
        }
      } catch (e) {
        console.error("Gagal mengambil status render", e);
      }
    }, 1000);
    return () => {
      if (timerRef.current) {
        clearInterval(timerRef.current);
        timerRef.current = null;
      }
    };
  }, [loading]);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const data = await api("/api/status");
        if (cancelled) return;
        setStatus(data);
        if (data.running === true) {
          seenRunningRef.current = true;
          startedRef.current = true;
          setLoading(true);
          setModalOpen(true);
        }
      } catch (e) {
        console.error("Gagal cek status awal", e);
      }
    })();
    return () => { cancelled = true; };
  }, []);

  const start = useCallback(async (payload) => {
    seenRunningRef.current = false;
    startedRef.current = false;
    setLoading(true);
    setModalOpen(true);
    setStatus({
      running: true,
      message: "Mengirim permintaan...",
      progress: 0,
      error: null,
      output: null,
    });
    try {
      await api("/api/generate", { method: "POST", json: payload });
      startedRef.current = true;
    } catch (err) {
      setLoading(false);
      setModalOpen(false);
      setStatus({ ...INITIAL_STATUS, error: err.message });
      throw err;
    }
  }, []);

  const closeModal = useCallback(() => setModalOpen(false), []);

  const cancel = useCallback(async () => {
    try {
      await api("/api/cancel", { method: "POST" });
    } catch (err) {
      console.error("Gagal membatalkan render", err);
      throw err;
    }
  }, []);

  return {
    status,
    loading,
    modalOpen,
    start,
    cancel,
    closeModal,
    setModalOpen,
  };
}
