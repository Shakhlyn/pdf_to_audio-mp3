#!/usr/bin/env python3
"""Create a narrated audiobook from a PDF you are allowed to convert."""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import textwrap
from pathlib import Path

from openai import OpenAI
from pypdf import PdfReader


DEFAULT_INSTRUCTIONS = """
Narrate this book excerpt in an engaging audiobook style. Keep a natural,
measured pace with clear articulation. Use warm intonation, subtle emotional
range, and short pauses around section breaks. Do not add, remove, summarize,
or comment on the text.
""".strip()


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


def synthesize_chunks(
    chunks: list[str],
    output_dir: Path,
    model: str,
    voice: str,
    instructions: str,
    overwrite: bool,
) -> list[Path]:
    client = OpenAI()
    parts_dir = output_dir / "parts"
    parts_dir.mkdir(parents=True, exist_ok=True)
    part_paths: list[Path] = []

    for index, chunk in enumerate(chunks, start=1):
        part_path = parts_dir / f"part_{index:04d}.mp3"
        part_paths.append(part_path)

        if part_path.exists() and not overwrite:
            print(f"Skipping existing {part_path}")
            continue

        print(f"Generating {part_path.name} ({index}/{len(chunks)}, {len(chunk)} chars)")
        with client.audio.speech.with_streaming_response.create(
            model=model,
            voice=voice,
            input=chunk,
            instructions=instructions,
            response_format="mp3",
        ) as response:
            response.stream_to_file(part_path)

    return part_paths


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
            "-c",
            "copy",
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
        description="Convert a PDF into narrated MP3 audiobook parts using OpenAI TTS."
    )
    parser.add_argument("pdf", type=Path, help="Path to the PDF file.")
    parser.add_argument("-o", "--output-dir", type=Path, default=Path("output"))
    parser.add_argument("--title", default="audiobook", help="Output audiobook title.")
    parser.add_argument("--voice", default="marin", help="Voice name, e.g. marin, cedar, coral.")
    parser.add_argument("--model", default="gpt-4o-mini-tts")
    parser.add_argument("--max-chars", type=int, default=3500)
    parser.add_argument("--first-page", type=int, help="1-based first page to include.")
    parser.add_argument("--last-page", type=int, help="1-based last page to include.")
    parser.add_argument("--instructions", default=DEFAULT_INSTRUCTIONS)
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument(
        "--no-combine",
        action="store_true",
        help="Only create numbered MP3 parts and an M3U playlist.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    if not os.environ.get("OPENAI_API_KEY"):
        raise SystemExit("Set OPENAI_API_KEY before running this script.")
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
        model=args.model,
        voice=args.voice,
        instructions=args.instructions,
        overwrite=args.overwrite,
    )

    playlist_path = write_playlist(part_paths, args.output_dir)
    print(f"Wrote playlist: {playlist_path}")

    if not args.no_combine:
        combined = combine_with_ffmpeg(part_paths, args.output_dir, args.title)
        if combined:
            print(f"Wrote combined audiobook: {combined}")
        else:
            print("ffmpeg not found; keep the numbered MP3 parts or install ffmpeg to combine them.")

    print("Done. Keep this output for personal use unless you have redistribution rights.")


if __name__ == "__main__":
    main()
