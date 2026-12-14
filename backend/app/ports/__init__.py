"""Interfaces de entrada del sistema (hexagonal: el dominio no conoce adaptadores)."""

from __future__ import annotations

from typing import Protocol

from app.domain.content import VideoMetadata


class VideoExtractor(Protocol):
    """RF-05: cambiar yt-dlp por otro extractor sin tocar el resto."""

    async def get_metadata(self, url: str) -> VideoMetadata: ...
