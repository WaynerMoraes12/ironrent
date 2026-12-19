"""Arquivos de mídia reais e pequenos para os testes (gerados uma vez por sessão)."""

from __future__ import annotations

import functools
import subprocess
import tempfile
from pathlib import Path

import imageio_ffmpeg

GPS_TAG = "+12.3456-045.6789/"


@functools.cache
def tiny_video(with_gps: bool = False) -> bytes:
    """1 s de vídeo MPEG-4 64×48; com with_gps, leva a localização no container (como um celular)."""
    out = Path(tempfile.mkdtemp()) / "v.mp4"
    cmd = [imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=64x48:rate=5",
           "-t", "1", "-c:v", "mpeg4"]
    if with_gps:
        cmd += ["-metadata", f"location={GPS_TAG}", "-metadata", "comment=Feito no meu celular"]
    subprocess.run([*cmd, str(out)], check=True, capture_output=True)
    return out.read_bytes()
