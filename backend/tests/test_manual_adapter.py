from __future__ import annotations

from pathlib import Path

import pytest

from app.adapters.manual import build_metadata, read_text


def test_read_text_de_fixture(fixtures_dir: Path) -> None:
    text = read_text(fixtures_dir / "caption_01.txt")
    assert "pollo al limón" in text.lower()


def test_read_text_inexistente(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        read_text(tmp_path / "no-existe.txt")


def test_build_metadata_con_descripcion() -> None:
    metadata = build_metadata(
        url="https://tiktok.com/@chef/video/1",
        caption="2 pechugas de pollo",
        author="chef",
    )

    assert metadata.caption == "2 pechugas de pollo"
    assert metadata.author == "chef"
