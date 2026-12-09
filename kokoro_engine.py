#!/usr/bin/env python3
"""Offline text-to-speech with Kokoro (kokoro-onnx). Text never leaves this machine."""

from __future__ import annotations

import re
import urllib.request
from pathlib import Path

import parts

DEFAULT_VOICE = "af_heart"
MIN_SPEED = 0.5
MAX_SPEED = 2.0

MODEL_BASE_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
MODEL_FILE = "kokoro-v1.0.int8.onnx"  # ~88 MB, quantized for CPU
VOICES_FILE = "voices-v1.0.bin"  # ~27 MB
CACHE_DIR = Path.home() / ".cache" / "kokoro-onnx"

# The first letter of a Kokoro voice name is its language, e.g. "af_heart" -> a -> en-us.
VOICE_LANGUAGES = {
    "a": "en-us",
    "b": "en-gb",
    "e": "es",
    "f": "fr-fr",
    "h": "hi",
    "i": "it",
    "j": "ja",
    "p": "pt-br",
    "z": "cmn",
}

KOKORO_VOICE_PATTERN = re.compile(r"^[a-z]{2}_[a-z0-9]+$")


class KokoroUnavailable(Exception):
    """Raised when the offline engine can't run because a dependency is missing."""


def looks_like_kokoro_voice(voice: str) -> bool:
    return bool(KOKORO_VOICE_PATTERN.match(voice))


def voice_language(voice: str) -> str:
    return VOICE_LANGUAGES.get(voice[:1], "en-us")


def rate_to_speed(rate: str) -> float:
    """Convert an edge-tts style rate like "-5%" into a Kokoro speed like 0.95."""
    speed = round(1 + int(rate.rstrip("%")) / 100, 2)
    if not MIN_SPEED <= speed <= MAX_SPEED:
        raise ValueError(
            f"--rate={rate} gives Kokoro speed {speed}; "
            f"use a rate between -50% and +100% with --engine kokoro."
        )
    return speed


def ensure_models() -> tuple[Path, Path]:
    """Download the model files once to ~/.cache/kokoro-onnx/. Only model files are downloaded."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    paths = []
    for filename in (MODEL_FILE, VOICES_FILE):
        destination = CACHE_DIR / filename
        if not destination.exists():
            print(f"Downloading Kokoro model file {filename} (one time only)...")
            partial = destination.with_suffix(destination.suffix + ".part")
            urllib.request.urlretrieve(MODEL_BASE_URL + filename, partial)
            partial.rename(destination)
        paths.append(destination)
    return paths[0], paths[1]


def check_installed() -> None:
    try:
        import kokoro_onnx  # noqa: F401
        import soundfile  # noqa: F401
    except ModuleNotFoundError as error:
        raise KokoroUnavailable(
            "The offline engine needs kokoro-onnx and soundfile: pip install kokoro-onnx soundfile"
        ) from error


def load_kokoro():
    check_installed()
    from kokoro_onnx import Kokoro

    model_path, voices_path = ensure_models()
    return Kokoro(str(model_path), str(voices_path))


def list_voices(locale_filter: str | None) -> None:
    kokoro = load_kokoro()
    for voice in kokoro.get_voices():
        language = voice_language(voice)
        if locale_filter and locale_filter.lower() not in language:
            continue
        print(f"{voice}  ({language})")


def check_voice(voice: str) -> None:
    """Fail fast on a mistyped voice, before any PDF work. Reads only the small voices file."""
    import numpy

    _, voices_path = ensure_models()
    with numpy.load(voices_path) as voices:
        known = set(voices.files)
    if voice not in known:
        close = sorted(name for name in known if name[:2] == voice[:2]) or sorted(known)
        raise ValueError(
            f"Unknown Kokoro voice: {voice}. Some options: {', '.join(close[:8])}. "
            "See all with: --engine kokoro --list-voices --locale ''"
        )


def synthesize_chunks(
    chunks: list[str],
    part_paths: list[Path],
    voice: str,
    speed: float,
    overwrite: bool,
) -> None:
    import soundfile

    kokoro = load_kokoro()
    language = voice_language(voice)

    for index, (chunk, part_path) in enumerate(zip(chunks, part_paths), start=1):
        if parts.is_done(part_path) and not overwrite:
            print(f"Skipping existing {part_path}")
            continue

        print(f"Generating {part_path.name} offline ({index}/{len(chunks)}, {len(chunk)} chars)")
        samples, sample_rate = kokoro.create(chunk, voice=voice, speed=speed, lang=language)
        temp_path = parts.temp_path(part_path)
        try:
            soundfile.write(str(temp_path), samples, sample_rate, format="MP3")
        except Exception:
            temp_path.unlink(missing_ok=True)
            raise
        parts.finish(part_path)
