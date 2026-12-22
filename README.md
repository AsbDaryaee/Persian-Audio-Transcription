# Persian Audio Transcription

A command-line tool for transcribing Persian recordings into plain text. It accepts MP3 files and other audio formats supported by FFmpeg, and runs the [persian-lombalo](https://huggingface.co/lombalo/persian-lombalo) speech recognition model locally using the [tinyasr](https://github.com/dkaraush/tinyasr) engine.

Audio is processed on your computer. An internet connection is needed for initial setup, but not for transcription once setup has completed.

## Web interface

A separate branch provides a password-protected Persian web app with Docker deployment instructions. See the [`web-gui` branch](https://github.com/AsbDaryaee/Persian-Audio-Transcription/tree/web-gui) to deploy and use it.

## Requirements

- Python 3.8 or newer.
- FFmpeg, available on your `PATH`.
- Rust and Cargo 1.85 or newer, plus a working native compiler, to build the engine.
- Internet access and free disk space for the model, tinyasr source, Rust dependencies, and build files. The speech model alone is approximately 35 MB; the full setup requires additional space.

On Ubuntu or Debian, install Python, FFmpeg, and build tools with:

```bash
sudo apt update
sudo apt install python3 ffmpeg build-essential
```

Install Rust and Cargo using the instructions at [rustup.rs](https://rustup.rs/), then open a new terminal or follow the installer's instructions to update your `PATH`.

Check the installed tools:

```bash
python3 --version
ffmpeg -version
cargo --version
```

On this machine, a project-local Rust installation has already been downloaded to `.cargo/` and `.rustup/`. The setup command detects it automatically; it does not need to be added to your shell's `PATH`. FFmpeg and Python were already available. Installation of the transcription engine was interrupted and must still be completed.

## Initial setup

Open a terminal in the project directory and run:

```bash
cd /home/amirhosein/Desktop/STT
python3 stt.py setup
```

Setup downloads the pinned tinyasr source, the Persian model, and the Silero voice activity detection model, then builds the Rust engine in release mode. It reuses model files that are already present. The source archive and build dependencies can take some time to download and compile.

## Transcribe an MP3 file

```bash
python3 stt.py transcribe "class.mp3"
```

The transcript is saved as UTF-8 text next to the input, with the same name and a `.txt` extension. For example, `class.mp3` produces `class.txt`.

Choose a different output path with `-o`:

```bash
python3 stt.py transcribe "class.mp3" -o "notes.txt"
```

Paths with spaces should be enclosed in quotes. The output directory must already exist. Existing output files are never overwritten; choose another output name if one already exists.

## Long recordings and options

The tool converts audio to mono 16 kHz WAV and splits it into 60-second sections before transcription. Change the section length in seconds with `--chunk-seconds`:

```bash
python3 stt.py transcribe "lecture.mp3" --chunk-seconds 120 -o "lecture.txt"
```

The value must be a positive integer. Words near section boundaries may be cut off or missed. Temporary audio files are removed when the program finishes normally.

Show available commands and options:

```bash
python3 stt.py --help
python3 stt.py transcribe --help
```

## Architecture

The application has a Python command-line layer and a Rust inference engine. Setup downloads a pinned tinyasr source revision and the model files, then compiles the engine. Transcription follows this pipeline:

```text
Audio file → FFmpeg → WAV segments → Rust engine → UTF-8 transcript
                         ↑               ↑
                   Python CLI       tinyasr + models
```

1. `stt.py` validates the input, output, and installed dependencies, then runs FFmpeg to decode the first audio stream into temporary mono, 16 kHz, 16-bit WAV segments.
2. The Python layer writes an ordered TSV manifest containing each segment's identifier and path, then starts the Rust engine once for the complete manifest.
3. `src/main.rs` loads the `persian-lombalo` TZF speech model and Silero VAD model through tinyasr. It reads each WAV segment, transcribes it with the Persian language code, and emits an identifier and text for each segment.
4. The Python layer validates the returned identifiers and writes the segment texts in order to the output file. Temporary files are removed afterward.

The model and engine are loaded locally and use CPU inference. The system does not include a summarization or document-generation component.

## Troubleshooting

- **Cargo is missing:** install Rust and Cargo, open a new terminal, and rerun `python3 stt.py setup`. A project-local installation in `.cargo/` and `.rustup/` is also supported.
- **FFmpeg is missing:** install FFmpeg and make sure `ffmpeg -version` works in the same terminal.
- **The model or engine is not ready:** rerun `python3 stt.py setup` and check for download or compilation errors. Setup needs internet access.
- **The output already exists:** specify a different path with `-o`.
- **The audio cannot be read:** check the file path and ensure FFmpeg supports the input. The first audio stream is used.
- **The transcript is inaccurate:** check the recording quality and review names, numbers, technical terms, and words at section boundaries against the original audio.

## Limitations and privacy

This tool produces a transcript, not a summary or automatically organized lecture notes. Recognition and punctuation can contain errors, especially with background noise, technical vocabulary, mixed languages, or spontaneous speech. Review the text before relying on it.

The audio is processed locally; setup downloads public dependencies and model files from GitHub, Hugging Face, and Rust package sources. Temporary decoded audio is written to the operating system's temporary directory during transcription.

## Project files

- `stt.py`: setup, audio conversion, and command-line interface.
- `src/main.rs`: tinyasr transcription engine wrapper.
- `Cargo.toml`: Rust project and engine dependencies.
- `models/`: downloaded model and voice activity detection files.
- `.tinyasr/`: downloaded tinyasr source.
- `target/`: compiled engine and Rust build files.

The model and tinyasr are distributed under GPL-3.0-or-later. Review their licenses and those of their dependencies before redistributing them.
