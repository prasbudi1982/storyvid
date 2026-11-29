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
  const seenRunningRef = useRef(false);  // pernah lihat running:true dari backend?
  const startedRef = useRef(false);      // /api/generate sudah diterima backend (status tidak basi lagi)

  // Polling status selama loading.
  useEffect(() => {
    if (!loading) return undefined;
    timerRef.current = setInterval(async () => {
      if (!startedRef.current) return;
      try {
        const data = await api("/api/status");
        setStatus(data);

        if (data.running) {
          seenRunningRef.current = true;
          // Pastikan modal terbuka selama render aktif (mis. user refresh / tutup tak sengaja).
          setModalOpen((prev) => prev || true);
        }

        if (!data.running) {
          // Render sudah diterima backend dan sekarang selesai (sukses/gagal/dibatalkan).
          clearInterval(timerRef.current);
          timerRef.current = null;
          setLoading(false);
          // Jangan tutup modal saat error; user perlu lihat pesannya.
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

  // Cek status saat mount (refresh browser di tengah render).
  // Backend sudah reset running:false saat startup kalau tidak ada thread render,
  // jadi running:true di sini berarti render benar-benar aktif.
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
