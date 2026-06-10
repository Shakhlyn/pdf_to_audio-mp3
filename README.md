# PDF to Audiobook

Create narrated MP3 audiobook files from a PDF you are allowed to convert for personal use.

There are two scripts:

- `pdf_to_audiobook.py`: higher quality OpenAI TTS, paid API usage.
- `pdf_to_audiobook_edge.py`: free neural TTS, no API key, internet required.
- `pdf_to_audiobook_free.py`: free offline TTS using your operating system's installed voices.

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

## Free Offline Run

On Linux, `pyttsx3` usually needs eSpeak installed:

```bash
sudo apt install espeak-ng ffmpeg
```

List available voices:

```bash
python pdf_to_audiobook_free.py --list-voices
```

Create the audiobook:

```bash
python pdf_to_audiobook_free.py "/path/to/book.pdf" --title "Book Title" --rate 160
```

Pick a voice by name/id substring:

```bash
python pdf_to_audiobook_free.py book.pdf --voice english --rate 155
```

The offline script writes WAV parts and, if `ffmpeg` is installed, one MP3. On Linux it prefers the `espeak-ng` command-line engine because it is more reliable for long batch conversions. You can force the Python engine with `--backend pyttsx3`.

The offline voice will sound mechanical. Use `pdf_to_audiobook_edge.py` for a much more natural free voice.

## OpenAI TTS Run

```bash
export OPENAI_API_KEY="your_api_key_here"
```

```bash
python pdf_to_audiobook.py "/path/to/book.pdf" --title "Book Title" --voice marin
```

The script writes:

- `output/parts/part_0001.mp3`, `part_0002.mp3`, etc.
- `output/audiobook.m3u`, a playlist for the parts.
- `output/Book_Title.mp3`, if `ffmpeg` is installed.

Useful options:

```bash
python pdf_to_audiobook.py book.pdf --first-page 10 --last-page 50
python pdf_to_audiobook.py book.pdf --voice cedar --no-combine
python pdf_to_audiobook.py book.pdf --instructions "Narrate like a calm nonfiction audiobook."
```

If the script says no extractable text was found, the PDF is probably scanned images and needs OCR first.
