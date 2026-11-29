import subprocess


class FFmpegWriter:
    """Terima frame RGB mentah lewat pipe, tanpa file gambar sementara."""

    def __init__(self, out, w, h, fps, audio):
        cmd = ["ffmpeg", "-y", "-loglevel", "error",
               "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}",
               "-r", str(fps), "-i", "-", "-i", audio,
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
               "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k",
               "-movflags", "+faststart", "-shortest", out]
        self.p = subprocess.Popen(cmd, stdin=subprocess.PIPE)

    def write(self, data):
        try:
            self.p.stdin.write(data)
        except BrokenPipeError as e:  # ffmpeg mati di tengah jalan
            self.p.wait()
            raise RuntimeError("ffmpeg berhenti tiba-tiba (cek pesan error di atas)") from e

    def close(self):
        try:
            self.p.stdin.close()
        except BrokenPipeError:
            pass
        if self.p.wait() != 0:
            raise RuntimeError("ffmpeg gagal")
