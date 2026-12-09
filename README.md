# PDF to Audiobook

Create narrated MP3 audiobook files from a PDF you are allowed to convert for personal use.

Run `pdf_to_audiobook_edge.py`. `pdf_ocr.py` and `kokoro_engine.py` are helpers it imports.

## Online or offline

| | Online (default) | Offline (`--engine kokoro`) |
|---|---|---|
| Voices | Microsoft Edge neural voices | Kokoro, runs on your CPU |
| Privacy | **Your PDF text is sent to Microsoft** | Nothing leaves your machine |
| Languages | Many, including Bengali | English (US/UK) plus es, fr, hi, it, ja, pt-br, zh. **No Bengali** |
| Needs | Internet | One-time ~115 MB model download |

Before an online run, the script warns that the text will go to Microsoft and asks you to confirm. If you say no, it offers to run offline instead. If you say no again, it exits without sending anything. Pass `--yes` (`-y`) to skip the prompt, for example in scripts. Without a terminal and without `--yes`, it exits instead of waiting for an answer.

Offline setup:

```bash
pip install kokoro-onnx soundfile
python pdf_to_audiobook_edge.py --engine kokoro --list-voices --locale ''
python pdf_to_audiobook_edge.py book.pdf --engine kokoro --voice bf_emma --rate=-5%
```

With Kokoro, `--rate` becomes a speed multiplier (`-5%` gives 0.95; allowed range -50% to +100%). `--pitch` and `--volume` are ignored. The default voice is `af_heart`. If you pass an online voice name such as `en-US-GuyNeural`, the script switches to `af_heart` and tells you. Bengali books are refused before any audio is generated.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Optional, for one combined MP3:

```bash
sudo apt install ffmpeg
```

## Better Free Neural Run

Use this first if you want understandable, less mechanical narration without an API key. It requires internet.

List voices:

```bash
python pdf_to_audiobook_edge.py --list-voices --locale en-US
```

Create the audiobook:

```bash
python pdf_to_audiobook_edge.py "/path/to/book.pdf" --title "Book Title" --voice en-US-GuyNeural --rate=-5%
```

Other voices worth trying:

```bash
python pdf_to_audiobook_edge.py book.pdf --voice en-US-JennyNeural --rate=-8%
python pdf_to_audiobook_edge.py book.pdf --voice en-US-AriaNeural --rate=-8%
```

For pitch, use Hertz instead of percent:

```bash
python pdf_to_audiobook_edge.py book.pdf --voice en-US-GuyNeural --rate=-8% --pitch=-2Hz
```

For your test pages:

```bash
python pdf_to_audiobook_edge.py "/path/to/book.pdf" --first-page 20 --last-page 25 --rate=-8% --overwrite
```

The script writes:

- `edge_output/parts/part_0001_<id>.mp3`, `part_0002_<id>.mp3`, etc. The `<id>` comes from the part's text and voice settings, so rerunning the same command resumes where it stopped, while changing the engine, voice, rate or page range makes new parts instead of reusing mismatched ones.
- `edge_output/audiobook.m3u`, a playlist for the parts.
- `edge_output/Book_Title.mp3`, if `ffmpeg` is installed.

Useful options:

```bash
python pdf_to_audiobook_edge.py book.pdf --first-page 10 --last-page 50
python pdf_to_audiobook_edge.py book.pdf --voice en-US-AriaNeural --no-combine
python pdf_to_audiobook_edge.py book.pdf --instructions "Narrate like a calm nonfiction audiobook."
```

### Scanned PDFs (OCR)

If a page has no text layer (scanned pages/images), the script automatically OCRs it via `pdf_ocr.py` — no flag needed. This requires:

```bash
sudo apt install tesseract-ocr poppler-utils
pip install pytesseract pdf2image
```

If those aren't installed, the script prints a warning and falls back to skipping pages with no text layer, instead of failing the whole run.

OCR defaults to English (`--ocr-lang eng`). For Bengali scans, install the language pack and pass `--ocr-lang ben`:

```bash
sudo apt install tesseract-ocr-ben
python pdf_to_audiobook_edge.py "/path/to/boi.pdf" --ocr-lang ben
```

`--ocr-dpi` (default `300`) controls the rasterization resolution used before OCR; raise it if recognition quality is poor on small text. OCR only runs on pages where `pypdf` finds no text, so mixed PDFs (some real text pages, some scanned) work without OCR-ing every page. Pass `--no-ocr` to disable OCR entirely.

## Bengali Books

List Bengali voices (both regional variants):

```bash
python pdf_to_audiobook_edge.py --list-voices --locale bn
```

You should see options such as:

- `bn-BD-NabanitaNeural` (bn-BD, Female)
- `bn-BD-PradeepNeural` (bn-BD, Male)
- `bn-IN-TanishaaNeural` (bn-IN, Female)
- `bn-IN-BashkarNeural` (bn-IN, Male)

`bn-BD` voices use Bangladeshi pronunciation, `bn-IN` voices use West Bengal/Indian pronunciation. Pick whichever matches the book.

Create the audiobook:

```bash
python pdf_to_audiobook_edge.py "/path/to/boi.pdf" --title "বই এর নাম" --voice bn-BD-NabanitaNeural --rate=-5%
```

Test a few pages first, the same way as with English:

```bash
python pdf_to_audiobook_edge.py "/path/to/boi.pdf" --first-page 5 --last-page 10 --voice bn-BD-PradeepNeural --overwrite
```

### Things to watch for with Bengali PDFs

- **No extractable text / gibberish output.** Many Bengali PDFs, especially older or scanned ones, embed text using custom glyph-mapped fonts instead of proper Unicode. `extract_text` in `pdf_to_audiobook_edge.py` relies on `pypdf`'s text layer, so a page with no real Unicode text layer falls back to [OCR](#scanned-pdfs-ocr) automatically. Pass `--ocr-lang ben` (and install the `ben` Tesseract language pack) so OCR recognizes Bengali correctly. If the page has a Unicode text layer but it's just wrong (glyph-mapped fonts decoding to mojibake), OCR won't fix that — you'll still get gibberish, since `pypdf` did technically extract "text".
- **Check `edge_output/extracted_text.txt` before generating audio.** Since Bengali PDFs are more prone to broken text extraction than English ones, open this file first to confirm the extracted text actually reads as correct Bengali before spending time on TTS generation.
- **Sentence breaks use `।` (dari), not periods.** The script splits long paragraphs on `.`, `!`, `?`, `।`, and `॥`, so natural Bengali sentence endings are respected when chunking text for narration.
- **Mixed-script text (Bengali + English/numbers)** in the same PDF is fine; edge-tts's Bengali voices generally handle embedded English words and digits reasonably well, but pronunciation quality can vary.
- **Titles in Bengali script** are preserved in the combined output filename (e.g. `বই_এর_নাম.mp3`), since only filesystem-unsafe characters are stripped from `--title`.
