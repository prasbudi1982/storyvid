#!/usr/bin/env bash
# Menghentikan backend dan frontend yang dimulai oleh start.sh.
set -u

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RUN_DIR="$ROOT/.run"

stop_one() {              # $1 = nama
  local name="$1" pidfile="$RUN_DIR/$1.pid"
  if [ ! -f "$pidfile" ]; then
    echo "$name: tidak ada pid tersimpan (tidak berjalan)."
    return 0
  fi
  local pid; pid="$(cat "$pidfile")"
  if ! kill -0 "$pid" 2>/dev/null; then
    echo "$name: proses $pid sudah tidak ada."
    rm -f "$pidfile"
    return 0
  fi
  # matikan seluruh grup proses (npm -> node/vite, python), TERM dulu lalu KILL bila membandel
  kill -TERM -- "-$pid" 2>/dev/null || kill -TERM "$pid" 2>/dev/null
  for _ in 1 2 3 4 5 6 7 8 9 10; do
    kill -0 "$pid" 2>/dev/null || break
    sleep 0.5
  done
  if kill -0 "$pid" 2>/dev/null; then
    kill -KILL -- "-$pid" 2>/dev/null || kill -KILL "$pid" 2>/dev/null
  fi
  rm -f "$pidfile"
  echo "$name dihentikan."
}

stop_one frontend
stop_one backend
