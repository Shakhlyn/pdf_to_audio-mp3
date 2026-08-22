# PDF to Audiobook

Create narrated MP3 audiobook files from a PDF you are allowed to convert for personal use.

Keep `pdf_to_audiobook_edge.py`. It is the only script this repo needs.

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

- `edge_output/parts/part_0001.mp3`, `part_0002.mp3`, etc.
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
