#!/usr/bin/env python3
"""Create a free, offline audiobook from a PDF using the local OS TTS engine."""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import tempfile
import textwrap
from typing import Any
from pathlib import Path

from pypdf import PdfReader


def extract_text(pdf_path: Path, first_page: int | None, last_page: int | None) -> str:
    reader = PdfReader(str(pdf_path))
    total_pages = len(reader.pages)
    start = 0 if first_page is None else max(first_page - 1, 0)
    stop = total_pages if last_page is None else min(last_page, total_pages)

    pages: list[str] = []
    for page_number in range(start, stop):
        text = reader.pages[page_number].extract_text() or ""
        text = clean_page_text(text)
        if text:
            pages.append(text)

    return "\n\n".join(pages)


def clean_page_text(text: str) -> str:
    text = text.replace("\x00", "")
    text = re.sub(r"-\n(?=[a-z])", "", text)
    text = re.sub(r"(?<![.!?:;])\n(?!\n)", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()


def split_into_chunks(text: str, max_chars: int) -> list[str]:
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks: list[str] = []
    current = ""

    for paragraph in paragraphs:
        if len(paragraph) > max_chars:
            if current:
                chunks.append(current.strip())
                current = ""
            chunks.extend(split_long_paragraph(paragraph, max_chars))
            continue

        candidate = f"{current}\n\n{paragraph}".strip() if current else paragraph
        if len(candidate) <= max_chars:
            current = candidate
        else:
            chunks.append(current.strip())
            current = paragraph

    if current:
        chunks.append(current.strip())

    return chunks


def split_long_paragraph(paragraph: str, max_chars: int) -> list[str]:
    sentences = re.split(r"(?<=[.!?])\s+", paragraph)
    chunks: list[str] = []
    current = ""

    for sentence in sentences:
        if len(sentence) > max_chars:
            if current:
                chunks.append(current.strip())
                current = ""
            chunks.extend(textwrap.wrap(sentence, width=max_chars, break_long_words=False))
            continue

        candidate = f"{current} {sentence}".strip() if current else sentence
        if len(candidate) <= max_chars:
            current = candidate
        else:
            chunks.append(current.strip())
            current = sentence

    if current:
        chunks.append(current.strip())

    return chunks


def configure_engine(rate: int, volume: float, voice_query: str | None) -> Any:
    try:
        import pyttsx3
    except ModuleNotFoundError as error:
        raise SystemExit(
            "pyttsx3 is not installed. Install it with `pip install pyttsx3`, "
            "or install espeak-ng and use `--backend espeak-ng`."
        ) from error

    engine = pyttsx3.init()
    engine.setProperty("rate", rate)
    engine.setProperty("volume", volume)

    if voice_query:
        voices = engine.getProperty("voices")
        match = next(
            (
                voice
                for voice in voices
                if voice_query.lower() in voice.id.lower()
                or voice_query.lower() in voice.name.lower()
            ),
            None,
        )
        if not match:
            available = ", ".join(voice.name for voice in voices[:10])
            raise SystemExit(f"No voice matched {voice_query!r}. Available examples: {available}")
        engine.setProperty("voice", match.id)

    return engine


def synthesize_chunks(
    chunks: list[str],
    output_dir: Path,
    rate: int,
    volume: float,
    voice_query: str | None,
    backend: str,
    overwrite: bool,
) -> list[Path]:
    parts_dir = output_dir / "parts"
    parts_dir.mkdir(parents=True, exist_ok=True)
    part_paths: list[Path] = []

    resolved_backend = resolve_backend(backend)
    print(f"Using TTS backend: {resolved_backend}")

    for index, chunk in enumerate(chunks, start=1):
        part_path = parts_dir / f"part_{index:04d}.wav"
        part_paths.append(part_path)

        if part_path.exists() and not overwrite:
            print(f"Skipping existing {part_path}")
            continue

        print(f"Generating {part_path.name} ({index}/{len(chunks)}, {len(chunk)} chars)")
        if resolved_backend == "espeak-ng":
            synthesize_with_espeak_ng(chunk, part_path, rate, volume, voice_query)
        else:
            synthesize_with_pyttsx3(chunk, part_path, rate, volume, voice_query)

        if not part_path.exists() or part_path.stat().st_size == 0:
            raise SystemExit(f"TTS failed to write audio: {part_path}")

    return part_paths


def resolve_backend(backend: str) -> str:
    if backend != "auto":
        return backend
    if shutil.which("espeak-ng"):
        return "espeak-ng"
    return "pyttsx3"


def synthesize_with_espeak_ng(
    text: str,
    part_path: Path,
    rate: int,
    volume: float,
    voice_query: str | None,
) -> None:
    amplitude = max(0, min(round(volume * 100), 200))
    command = [
        "espeak-ng",
        "-s",
        str(rate),
        "-a",
        str(amplitude),
        "-w",
        str(part_path),
    ]
    if voice_query:
        command.extend(["-v", voice_query])

    with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".txt") as text_file:
        text_file.write(text)
        text_file.flush()
        subprocess.run([*command, "-f", text_file.name], check=True)


def synthesize_with_pyttsx3(
    text: str,
    part_path: Path,
    rate: int,
    volume: float,
    voice_query: str | None,
) -> None:
    engine = configure_engine(rate=rate, volume=volume, voice_query=voice_query)
    try:
        engine.save_to_file(text, str(part_path))
        engine.runAndWait()
    finally:
        engine.stop()


def list_voices() -> None:
    if shutil.which("espeak-ng"):
        subprocess.run(["espeak-ng", "--voices"], check=True)
        return

    try:
        import pyttsx3
    except ModuleNotFoundError as error:
        raise SystemExit(
            "No espeak-ng command found and pyttsx3 is not installed. "
            "Install espeak-ng or run `pip install pyttsx3`."
        ) from error

    engine = pyttsx3.init()
    for voice in engine.getProperty("voices"):
        print(f"{voice.name}\n  id: {voice.id}")
    engine.stop()


def write_playlist(part_paths: list[Path], output_dir: Path) -> Path:
    playlist_path = output_dir / "audiobook.m3u"
    playlist_path.write_text(
        "\n".join(str(path.relative_to(output_dir)) for path in part_paths) + "\n",
        encoding="utf-8",
    )
    return playlist_path


def combine_with_ffmpeg(part_paths: list[Path], output_dir: Path, title: str) -> Path | None:
    if not shutil.which("ffmpeg"):
        return None

    concat_file = output_dir / "ffmpeg_parts.txt"
    concat_file.write_text(
        "".join(f"file '{escape_ffmpeg_concat_path(path.resolve())}'\n" for path in part_paths),
        encoding="utf-8",
    )

    output_file = output_dir / f"{safe_filename(title)}.mp3"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(concat_file),
            "-codec:a",
            "libmp3lame",
            "-qscale:a",
            "4",
            str(output_file),
        ],
        check=True,
    )
    return output_file


def escape_ffmpeg_concat_path(path: Path) -> str:
    return str(path).replace("'", r"'\''")


def safe_filename(value: str) -> str:
    value = re.sub(r"[^A-Za-z0-9._ -]+", "", value).strip()
    value = re.sub(r"\s+", "_", value)
    return value or "audiobook"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Convert a PDF into free offline audiobook WAV parts using local TTS."
    )
    parser.add_argument("pdf", nargs="?", type=Path, help="Path to the PDF file.")
    parser.add_argument("-o", "--output-dir", type=Path, default=Path("free_output"))
    parser.add_argument("--title", default="audiobook", help="Output audiobook title.")
    parser.add_argument("--voice", help="Substring of voice id/name. Use --list-voices first.")
    parser.add_argument("--rate", type=int, default=165, help="Words per minute-ish. Try 145-180.")
    parser.add_argument("--volume", type=float, default=1.0, help="0.0 to 1.0.")
    parser.add_argument(
        "--backend",
        choices=["auto", "espeak-ng", "pyttsx3"],
        default="auto",
        help="TTS engine. auto uses espeak-ng when installed.",
    )
    parser.add_argument("--max-chars", type=int, default=2500)
    parser.add_argument("--first-page", type=int, help="1-based first page to include.")
    parser.add_argument("--last-page", type=int, help="1-based last page to include.")
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--list-voices", action="store_true")
    parser.add_argument("--no-combine", action="store_true")
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    if args.list_voices:
        list_voices()
        return

    if not args.pdf:
        raise SystemExit("Pass a PDF path, or use --list-voices.")
    if not args.pdf.exists():
        raise SystemExit(f"PDF not found: {args.pdf}")

    args.output_dir.mkdir(parents=True, exist_ok=True)

    print("Extracting PDF text...")
    text = extract_text(args.pdf, args.first_page, args.last_page)
    if not text:
        raise SystemExit("No extractable text found. This PDF may need OCR first.")

    text_path = args.output_dir / "extracted_text.txt"
    text_path.write_text(text, encoding="utf-8")

    chunks = split_into_chunks(text, args.max_chars)
    print(f"Prepared {len(chunks)} audio chunks.")

    part_paths = synthesize_chunks(
        chunks=chunks,
        output_dir=args.output_dir,
        rate=args.rate,
        volume=args.volume,
        voice_query=args.voice,
        backend=args.backend,
        overwrite=args.overwrite,
    )

    playlist_path = write_playlist(part_paths, args.output_dir)
    print(f"Wrote playlist: {playlist_path}")

    if not args.no_combine:
        combined = combine_with_ffmpeg(part_paths, args.output_dir, args.title)
        if combined:
            print(f"Wrote combined audiobook: {combined}")
        else:
            print("ffmpeg not found; keep the WAV parts or install ffmpeg to combine them.")

    print("Done. Keep this output for personal use unless you have redistribution rights.")


if __name__ == "__main__":
    main()
