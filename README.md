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
python pdf_to_audiobook_edge.py "The_SPIN_Selling_Fieldbook_-_Neil_Rackham.pdf" --first-page 20 --last-page 25 --rate=-8% --overwrite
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

If the script says no extractable text was found, the PDF is probably scanned images and needs OCR first.
