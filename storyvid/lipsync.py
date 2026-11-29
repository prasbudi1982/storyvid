"""Lipsync untuk background animasi: frame dipilih dari level suara, bukan dari waktu."""

LIP_CLOSED = 0.12  # di bawah ambang ini mulut/gambar dianggap diam (frame 0)


def lip_index(level, n):
    """Pilih indeks frame dari level suara 0..1 untuk n frame yang diurutkan diam -> paling aktif.

    Frame 0 = diam, frame terakhir = paling aktif. n=1 selalu 0."""
    if n <= 1 or level < LIP_CLOSED:
        return 0
    frac = (min(1.0, level) - LIP_CLOSED) / (1.0 - LIP_CLOSED)
    return min(n - 1, 1 + int(frac * (n - 1)))


def smooth_env(env):
    """Haluskan envelope suara (rata-rata 3 titik) supaya frame lipsync tidak berkedip."""
    if len(env) < 3:
        return list(env)
    out = [env[0] * 0.75 + env[1] * 0.25]
    for i in range(1, len(env) - 1):
        out.append(env[i - 1] * 0.25 + env[i] * 0.5 + env[i + 1] * 0.25)
    out.append(env[-1] * 0.75 + env[-2] * 0.25)
    return out
