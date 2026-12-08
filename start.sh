#!/usr/bin/env bash
# Menjalankan backend (Flask, port 5050) dan frontend (Vite, port 5173) di latar belakang.
# Pemakaian: ./start.sh     (hentikan dengan ./stop.sh)
# Opsional: BACKEND_PORT=5050 FRONTEND_PORT=5173 ./start.sh
set -u

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RUN_DIR="$ROOT/.run"
BACKEND_PORT="${BACKEND_PORT:-5050}"
FRONTEND_PORT="${FRONTEND_PORT:-5173}"
mkdir -p "$RUN_DIR"

PY="$(command -v python3 || command -v python || true)"
[ -x "$ROOT/.venv/bin/python" ] && PY="$ROOT/.venv/bin/python"
if [ -z "$PY" ]; then
  echo "python tidak ditemukan." >&2
  exit 1
fi
if ! command -v npm >/dev/null 2>&1; then
  echo "npm tidak ditemukan." >&2
  exit 1
fi

is_running() {            # $1 = file pid
  [ -f "$1" ] && kill -0 "$(cat "$1")" 2>/dev/null
}

port_busy() {             # $1 = port
  if command -v ss >/dev/null 2>&1; then
    ss -ltn 2>/dev/null | awk '{print $4}' | grep -Eq "[:.]$1$"
  else
    (echo >/dev/tcp/127.0.0.1/"$1") >/dev/null 2>&1
  fi
}

start_bg() {              # $1 = nama, $2 = port, $3 = direktori, sisanya = perintah
  local name="$1" port="$2" dir="$3"; shift 3
  local pidfile="$RUN_DIR/$name.pid" logfile="$RUN_DIR/$name.log"
  if is_running "$pidfile"; then
    echo "$name sudah berjalan (pid $(cat "$pidfile"))."
    return 0
  fi
  if port_busy "$port"; then
    echo "$name: port $port sudah dipakai proses lain (bukan dari start.sh). Hentikan dulu proses itu atau ganti port." >&2
    return 1
  fi
  # setsid: proses jadi pemimpin grup sendiri, sehingga stop.sh bisa mematikan seluruh turunannya.
  # pid ditulis dari dalam proses itu sendiri (setsid bisa fork, sehingga $! tidak bisa dipercaya)
  (cd "$dir" && setsid bash -c 'echo $$ >"$0"; exec "$@"' "$pidfile" "$@" >"$logfile" 2>&1 &)
  sleep 0.3
  for _ in 1 2 3 4 5 6; do
    sleep 0.5
    is_running "$pidfile" || break
  done
  if is_running "$pidfile"; then
    echo "$name dimulai (pid $(cat "$pidfile")), log: $logfile"
  else
    echo "$name gagal dimulai. Lihat $logfile" >&2
    tail -n 15 "$logfile" >&2
    rm -f "$pidfile"
    return 1
  fi
}

# Frontend: pasang dependensi bila belum ada
if [ ! -x "$ROOT/node_modules/.bin/vite" ]; then
  echo "Memasang dependensi frontend (npm install)..."
  (cd "$ROOT" && npm install) || exit 1
fi

ok=0
BACKEND_PORT="$BACKEND_PORT" start_bg backend "$BACKEND_PORT" "$ROOT" "$PY" app.py || ok=1
start_bg frontend "$FRONTEND_PORT" "$ROOT/frontend" npm run dev -- --port "$FRONTEND_PORT" --strictPort || ok=1

echo
echo "Backend : http://127.0.0.1:$BACKEND_PORT"
echo "Frontend: http://localhost:$FRONTEND_PORT  (proxy /api -> backend)"
echo "Hentikan: ./stop.sh"
exit $ok
