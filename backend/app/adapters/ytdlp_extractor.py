"""Lectura de metadatos y descripción de un video con yt-dlp (RF-02, RF-05).

Solo se leen metadatos: no se descarga el video ni el audio. Incluye una
comprobación básica de SSRF (RNF-05): la URL debe estar en la lista de dominios
permitidos y resolver a una IP pública.
"""

from __future__ import annotations

import asyncio
import ipaddress
import socket
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from app.config import ConfigError
from app.domain.content import VideoMetadata
from app.domain.urls import normalize_tiktok_url


class VideoDownloadError(RuntimeError):
    """No se pudo leer el video: privado, bloqueado, red o formato."""


def _assert_public_host(url: str) -> None:
    host = urlparse(url).hostname
    if not host:
        raise VideoDownloadError(f"URL sin host: {url}")

    try:
        addresses = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise VideoDownloadError(f"no se pudo resolver el host {host}: {exc}") from exc

    for family, _, _, _, sockaddr in addresses:
        if family not in {socket.AF_INET, socket.AF_INET6}:
            continue
        ip = ipaddress.ip_address(sockaddr[0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
            raise VideoDownloadError(f"la URL resuelve a una IP interna ({ip}): posible SSRF")


class YtDlpExtractor:
    def __init__(self, *, tmp_dir: Path | None = None) -> None:
        # Se conserva por compatibilidad con la configuración; leer metadatos no
        # necesita escribir archivos temporales.
        self._tmp_dir = tmp_dir

    async def get_metadata(self, url: str) -> VideoMetadata:
        normalized = normalize_tiktok_url(url)
        return await asyncio.to_thread(self._get_metadata_sync, normalized)

    # ------------------------------------------------------------------ #

    def _get_metadata_sync(self, url: str) -> VideoMetadata:
        _assert_public_host(url)
        info = self._run_ydl(
            url,
            {
                "quiet": True,
                "no_warnings": True,
                "skip_download": True,
                "noplaylist": True,
                "extract_flat": False,
            },
        )

        duration = info.get("duration")
        description = (info.get("description") or "").strip()
        title = (info.get("title") or "").strip()
        caption = description or title

        return VideoMetadata(
            url=url,
            canonical_url=info.get("webpage_url") or url,
            author=info.get("uploader") or info.get("channel"),
            caption=caption,
            duration_s=float(duration) if duration else None,
            hashtags=tuple(info.get("tags") or ()),
        )

    @staticmethod
    def _run_ydl(url: str, options: dict[str, Any]) -> dict[str, Any]:
        try:
            from yt_dlp import YoutubeDL
        except ModuleNotFoundError as exc:
            raise ConfigError('falta yt-dlp: pip install -e "backend"') from exc

        try:
            with YoutubeDL(options) as ydl:
                info = ydl.extract_info(url, download=False)
        except Exception as exc:  # yt-dlp lanza su propia jerarquía de errores
            raise VideoDownloadError(f"no se pudo leer {url}: {exc}") from exc

        if not isinstance(info, dict):
            raise VideoDownloadError(f"yt-dlp no devolvió metadatos para {url}")

        return info
