#!/usr/bin/env python3
"""Naming and safe writing of the numbered audio parts, shared by both engines."""

from __future__ import annotations

import hashlib
from pathlib import Path


def plan_part_paths(chunks: list[str], output_dir: Path, settings: str) -> list[Path]:
    """Name each part after its text and voice settings, so a rerun only reuses identical audio.

    Changing the engine, voice, rate, page range, etc. gives new names instead of
    silently reusing parts made with different settings.
    """
    parts_dir = output_dir / "parts"
    parts_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for index, chunk in enumerate(chunks, start=1):
        digest = hashlib.sha256(f"{settings}\n{chunk}".encode("utf-8")).hexdigest()[:10]
        paths.append(parts_dir / f"part_{index:04d}_{digest}.mp3")
    return paths


def is_done(part_path: Path) -> bool:
    return part_path.exists() and part_path.stat().st_size > 0


def temp_path(part_path: Path) -> Path:
    """Audio is written here first, so a failed run never leaves a part that looks finished."""
    return part_path.with_name(part_path.name + ".tmp")


def finish(part_path: Path) -> None:
    temp = temp_path(part_path)
    if not temp.exists() or temp.stat().st_size == 0:
        temp.unlink(missing_ok=True)
        raise SystemExit(f"TTS produced no audio for {part_path.name}")
    temp.replace(part_path)
