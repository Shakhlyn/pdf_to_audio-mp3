#!/usr/bin/env python3
"""Create a free neural-sounding audiobook from a PDF using edge-tts."""

from __future__ import annotations

import argparse
import asyncio
import re
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

from pypdf import PdfReader

import kokoro_engine
import parts
import pdf_ocr

DEFAULT_VOICE = "en-US-GuyNeural"

PRIVACY_WARNING = """\
WARNING: online mode sends the text of your PDF to Microsoft's servers
for speech synthesis. Once sent, it is out of your control. Don't use
online mode for private or confidential documents.
Use --engine kokoro to convert entirely on this machine instead."""

BENGALI_REFUSAL = (
    "The offline engine (Kokoro) can't read Bengali. "
    "Run without --engine kokoro to use the online engine."
)


def ask_yes_no(question: str) -> bool:
    try:
        answer = input(f"{question} [y/N]: ")
    except (EOFError, KeyboardInterrupt):
        print()
        return False
    return answer.strip().lower() in {"y", "yes"}


def confirm_engine(engine: str, assume_yes: bool) -> str:
    """Show the privacy warning for online mode and return the engine to use, or exit."""
    if engine == "kokoro" or assume_yes:
        return engine

    if not sys.stdin.isatty():
        raise SystemExit(
            PRIVACY_WARNING
            + "\n\nNo terminal to confirm in. Pass --yes to accept online mode, "
            "or --engine kokoro to stay offline."
        )

    print(PRIVACY_WARNING)
    print()
    if ask_yes_no("I understand. Continue online?"):
        return "edge"
    if ask_yes_no("Run offline with Kokoro instead?"):
        return "kokoro"
    raise SystemExit("Cancelled. Nothing was sent.")


def bengali_requested(voice: str | None, ocr_lang: str) -> bool:
    return (voice or "").lower().startswith("bn-") or "ben" in ocr_lang.split("+")


def is_mostly_bengali(text: str) -> bool:
    letters = [char for char in text if char.isalpha()]
    if not letters:
        return False
    bengali = sum(1 for char in letters if "ঀ" <= char <= "৿")
    return bengali / len(letters) > 0.2


def resolve_kokoro_voice(voice: str | None) -> str:
    if voice is None:
        return kokoro_engine.DEFAULT_VOICE
    if not kokoro_engine.looks_like_kokoro_voice(voice):
        print(
            f"Note: {voice} is an online voice; using Kokoro voice "
            f"{kokoro_engine.DEFAULT_VOICE} instead."
        )
        return kokoro_engine.DEFAULT_VOICE
    return voice


def extract_text(
    pdf_path: Path,
    first_page: int | None,
    last_page: int | None,
    use_ocr: bool = True,
    ocr_lang: str = "eng",
    ocr_dpi: int = 300,
) -> str:
    reader = PdfReader(str(pdf_path))
    total_pages = len(reader.pages)
    start = 0 if first_page is None else max(first_page - 1, 0)
    stop = total_pages if last_page is None else min(last_page, total_pages)

    pages: list[str] = []
    for page_number in range(start, stop):
        text = reader.pages[page_number].extract_text() or ""
        text = clean_page_text(text)
        if not text and use_ocr:
            print(f"Page {page_number + 1} has no text layer, running OCR...")
            try:
                text = clean_page_text(pdf_ocr.ocr_page(pdf_path, page_number, ocr_lang, ocr_dpi))
            except pdf_ocr.OcrUnavailable as error:
                print(f"OCR unavailable, skipping remaining pages without a text layer: {error}")
                use_ocr = False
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
    sentences = re.split(r"(?<=[.!?।॥])\s+", paragraph)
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



def safe_filename(value: str) -> str:
    value = re.sub(r'[\\/:*?"<>|]+', "", value).strip()
    value = re.sub(r"\s+", "_", value)
    return value or "audiobook"



async def list_voices(locale_filter: str | None) -> None:
    try:
        import edge_tts
    except ModuleNotFoundError as error:
        raise SystemExit("Install edge-tts first: pip install edge-tts") from error

    voices = await edge_tts.list_voices()
    for voice in voices:
        short_name = voice.get("ShortName", "")
        locale = voice.get("Locale", "")
        gender = voice.get("Gender", "")
        if locale_filter and locale_filter.lower() not in locale.lower():
            continue
        print(f"{short_name}  ({locale}, {gender})")


async def synthesize_chunks(
    chunks: list[str],
    part_paths: list[Path],
    voice: str,
    rate: str,
    pitch: str,
    volume: str,
    overwrite: bool,
) -> None:
    try:
        import edge_tts
    except ModuleNotFoundError as error:
        raise SystemExit("Install edge-tts first: pip install edge-tts") from error

    for index, (chunk, part_path) in enumerate(zip(chunks, part_paths), start=1):
        if parts.is_done(part_path) and not overwrite:
            print(f"Skipping existing {part_path}")
            continue

        print(f"Generating {part_path.name} ({index}/{len(chunks)}, {len(chunk)} chars)")
        communicate = edge_tts.Communicate(
            text=chunk,
            voice=voice,
            rate=rate,
            pitch=pitch,
            volume=volume,
        )
        temp_path = parts.temp_path(part_path)
        try:
            await communicate.save(str(temp_path))
        except Exception as error:
            temp_path.unlink(missing_ok=True)
            raise SystemExit(
                f"Online TTS failed on {part_path.name}: {error}\n"
                "Finished parts are kept; rerun the same command to resume."
            ) from error
        parts.finish(part_path)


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


def parse_percent(value: str) -> str:
    if re.fullmatch(r"[+-]?\d+%", value):
        return value if value.startswith(("+", "-")) else f"+{value}"
    raise argparse.ArgumentTypeError("Expected a percentage like -10%, +0%, or +12%.")


def parse_hertz(value: str) -> str:
    if re.fullmatch(r"[+-]?\d+Hz", value):
        return value if value.startswith(("+", "-")) else f"+{value}"
    raise argparse.ArgumentTypeError("Expected a pitch value like -2Hz, +0Hz, or +4Hz.")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Convert a PDF into a free neural MP3 audiobook using edge-tts."
    )
    parser.add_argument("pdf", nargs="?", type=Path, help="Path to the PDF file.")
    parser.add_argument("-o", "--output-dir", type=Path, default=Path("edge_output"))
    parser.add_argument("--title", default="audiobook", help="Output audiobook title.")
    parser.add_argument(
        "--engine",
        choices=["edge", "kokoro"],
        default="edge",
        help="edge: online Microsoft voices (default, text is sent to Microsoft). "
        "kokoro: offline, nothing leaves this machine (English and a few other languages, no Bengali).",
    )
    parser.add_argument(
        "-y",
        "--yes",
        action="store_true",
        help="Skip the privacy prompt and accept that online mode sends the text to Microsoft.",
    )
    parser.add_argument(
        "--voice",
        help=f"Voice name. Default: {DEFAULT_VOICE} (edge) or {kokoro_engine.DEFAULT_VOICE} (kokoro).",
    )
    parser.add_argument("--rate", type=parse_percent, default="-5%", help="Use equals for negative values, e.g. --rate=-8%%.")
    parser.add_argument("--pitch", type=parse_hertz, default="+0Hz", help="Use equals for negative values, e.g. --pitch=-2Hz.")
    parser.add_argument("--volume", type=parse_percent, default="+0%", help="Use equals for negative values, e.g. --volume=-5%%.")
    parser.add_argument("--max-chars", type=int, default=1800)
    parser.add_argument("--first-page", type=int, help="1-based first page to include.")
    parser.add_argument("--last-page", type=int, help="1-based last page to include.")
    parser.add_argument(
        "--no-ocr",
        action="store_true",
        help="Don't OCR pages with no extractable text (OCR runs automatically otherwise; "
        "requires pytesseract, pdf2image, tesseract-ocr, poppler-utils).",
    )
    parser.add_argument("--ocr-lang", default="eng", help="Tesseract language code, e.g. eng, ben.")
    parser.add_argument("--ocr-dpi", type=int, default=300, help="DPI used to rasterize pages for OCR.")
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--list-voices", action="store_true")
    parser.add_argument("--locale", default="en-US", help="Locale filter for --list-voices.")
    parser.add_argument("--no-combine", action="store_true")
    return parser.parse_args()


async def async_main() -> None:
    args = parse_args()

    if args.list_voices:
        if args.engine == "kokoro":
            try:
                kokoro_engine.list_voices(args.locale)
            except kokoro_engine.KokoroUnavailable as error:
                raise SystemExit(str(error)) from error
        else:
            await list_voices(args.locale)
        return

    if not args.pdf:
        raise SystemExit("Pass a PDF path, or use --list-voices.")
    if not args.pdf.exists():
        raise SystemExit(f"PDF not found: {args.pdf}")

    engine = confirm_engine(args.engine, args.yes)

    if engine == "kokoro":
        if bengali_requested(args.voice, args.ocr_lang):
            raise SystemExit(BENGALI_REFUSAL)
        voice = resolve_kokoro_voice(args.voice)
        try:
            kokoro_engine.check_installed()
            kokoro_engine.check_voice(voice)
            speed = kokoro_engine.rate_to_speed(args.rate)
        except (kokoro_engine.KokoroUnavailable, ValueError) as error:
            raise SystemExit(str(error)) from error
        if args.pitch != "+0Hz" or args.volume != "+0%":
            print("Note: --pitch and --volume only apply to the online engine; ignoring them.")
        settings = f"kokoro|{kokoro_engine.MODEL_FILE}|{voice}|{speed}"
    else:
        voice = args.voice or DEFAULT_VOICE
        settings = f"edge|{voice}|{args.rate}|{args.pitch}|{args.volume}"

    args.output_dir.mkdir(parents=True, exist_ok=True)

    print("Extracting PDF text...")
    text = extract_text(
        args.pdf,
        args.first_page,
        args.last_page,
        use_ocr=not args.no_ocr,
        ocr_lang=args.ocr_lang,
        ocr_dpi=args.ocr_dpi,
    )
    if not text:
        raise SystemExit("No extractable text found, even after OCR.")

    text_path = args.output_dir / "extracted_text.txt"
    text_path.write_text(text, encoding="utf-8")

    if engine == "kokoro" and is_mostly_bengali(text):
        raise SystemExit(BENGALI_REFUSAL)

    chunks = split_into_chunks(text, args.max_chars)
    print(f"Prepared {len(chunks)} audio chunks.")

    part_paths = parts.plan_part_paths(chunks, args.output_dir, settings)
    if engine == "kokoro":
        try:
            kokoro_engine.synthesize_chunks(
                chunks=chunks,
                part_paths=part_paths,
                voice=voice,
                speed=speed,
                overwrite=args.overwrite,
            )
        except kokoro_engine.KokoroUnavailable as error:
            raise SystemExit(str(error)) from error
    else:
        await synthesize_chunks(
            chunks=chunks,
            part_paths=part_paths,
            voice=voice,
            rate=args.rate,
            pitch=args.pitch,
            volume=args.volume,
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


def main() -> None:
    asyncio.run(async_main())


if __name__ == "__main__":
    main()
