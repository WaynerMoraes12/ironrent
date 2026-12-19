"""Vídeo de prova: regravado sem metadados (GPS, aparelho, datas) antes de ficar público.

Só troca o "envelope" (-c copy): imagem e som ficam idênticos e é rápido mesmo com 200 MB.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import imageio_ffmpeg


class VideoRejected(Exception):
    """O arquivo não é um vídeo legível."""


_MP4_LIKE = {".mp4", ".m4v", ".mov"}


def strip_metadata(src: Path, dst: Path) -> None:
    cmd = [
        imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-nostdin", "-y", "-i", str(src),
        "-map", "0:v", "-map", "0:a?",  # só imagem e som (nada de faixas de dados/legendas)
        "-map_metadata", "-1", "-map_metadata:s", "-1", "-map_chapters", "-1",
        "-c", "copy", "-fflags", "+bitexact", "-flags:v", "+bitexact", "-flags:a", "+bitexact",
    ]
    if dst.suffix.lower() in _MP4_LIKE:
        cmd += ["-movflags", "+faststart"]
    try:
        result = subprocess.run([*cmd, str(dst)], capture_output=True, timeout=300)
    except subprocess.TimeoutExpired as exc:
        dst.unlink(missing_ok=True)
        raise VideoRejected("O vídeo demorou demais para ser processado. Envie um vídeo mais curto.") from exc
    if result.returncode != 0 or not dst.exists() or dst.stat().st_size == 0:
        dst.unlink(missing_ok=True)
        raise VideoRejected("Não conseguimos ler este vídeo. Grave de novo pela câmera do celular (MP4 ou MOV).")
