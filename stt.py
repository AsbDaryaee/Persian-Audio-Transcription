#!/usr/bin/env python3
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "models"
MODEL = DATA / "en-fa.tzf"
VAD = DATA / "silero_vad.onnx"
ENGINE = ROOT / "target" / "release" / ("persian-stt-engine.exe" if os.name == "nt" else "persian-stt-engine")
SOURCE = ROOT / ".tinyasr"
SOURCE_URL = "https://codeload.github.com/dkaraush/tinyasr/tar.gz/074a32767c4e9a1088355399156372b38ee09354"
DOWNLOADS = {
    MODEL: "https://huggingface.co/lombalo/persian-lombalo/resolve/main/en-fa.tzf",
    VAD: "https://huggingface.co/Reza2kn/Shenava-Rizeh-v1.5/resolve/1ffa079afe0f093ce9074f1a5cebf8b7101d9813/silero_vad.onnx",
}


def setup():
    local_cargo = ROOT / ".cargo" / "bin" / ("cargo.exe" if os.name == "nt" else "cargo")
    cargo = str(local_cargo) if local_cargo.is_file() else shutil.which("cargo")
    if not cargo:
        raise RuntimeError("Cargo was not found; install Rust and Cargo 1.85 or newer.")
    if not (SOURCE / "Cargo.toml").is_file():
        print("Downloading tinyasr source...", file=sys.stderr)
        with tempfile.TemporaryDirectory(dir=ROOT) as temporary:
            archive = Path(temporary) / "source.tar.gz"
            urllib.request.urlretrieve(SOURCE_URL, archive)
            with tarfile.open(archive, "r:gz") as tar:
                for member in tar.getmembers():
                    parts = Path(member.name).parts
                    if not parts or ".." in parts or Path(member.name).is_absolute() or not (member.isfile() or member.isdir()):
                        raise RuntimeError("The downloaded engine archive is invalid.")
                tar.extractall(temporary)
            directories = [path for path in Path(temporary).iterdir() if path.is_dir()]
            if len(directories) != 1 or not (directories[0] / "Cargo.toml").is_file():
                raise RuntimeError("The downloaded engine source is invalid.")
            directories[0].rename(SOURCE)
    DATA.mkdir(exist_ok=True)
    for path, url in DOWNLOADS.items():
        if path.is_file() and path.stat().st_size:
            print(f"Already available: {path.name}", file=sys.stderr)
            continue
        print(f"Downloading {path.name}...", file=sys.stderr)
        temporary = path.with_suffix(path.suffix + ".download")
        try:
            urllib.request.urlretrieve(url, temporary)
            if not temporary.stat().st_size:
                raise RuntimeError(f"Downloaded file is empty: {path.name}")
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)
    print("Building the engine; the first build may take several minutes...", file=sys.stderr)
    environment = os.environ.copy()
    if local_cargo.is_file():
        environment["CARGO_HOME"] = str(ROOT / ".cargo")
        environment["RUSTUP_HOME"] = str(ROOT / ".rustup")
        environment["PATH"] = str(local_cargo.parent) + os.pathsep + environment.get("PATH", "")
    subprocess.run([cargo, "build", "--release", "--manifest-path", str(ROOT / "Cargo.toml")], check=True, env=environment)
    print("Setup complete.", file=sys.stderr)


def transcribe(audio, output, chunk_seconds):
    if not audio.is_file():
        raise RuntimeError(f"Audio file not found: {audio}")
    if audio.resolve() == output.resolve():
        raise RuntimeError("The output path must differ from the audio file path.")
    if not shutil.which("ffmpeg"):
        raise RuntimeError("FFmpeg was not found; install it and add it to PATH.")
    if not all(path.is_file() for path in (MODEL, VAD, ENGINE)):
        raise RuntimeError("The model or engine is not ready; first run python3 stt.py setup.")
    if output.exists():
        raise RuntimeError(f"Output file already exists: {output}; choose another path.")
    with tempfile.TemporaryDirectory(prefix="persian-stt-") as temporary:
        directory = Path(temporary)
        subprocess.run([
            "ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-i", str(audio),
            "-map", "0:a:0", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le",
            "-f", "segment", "-segment_time", str(chunk_seconds), "-reset_timestamps", "1",
            str(directory / "part-%06d.wav"),
        ], check=True)
        parts = sorted(directory.glob("part-*.wav"))
        if not parts:
            raise RuntimeError("No audio was found in the file.")
        manifest = directory / "manifest.tsv"
        manifest.write_text("".join(f"{index}\t{part}\n" for index, part in enumerate(parts)), encoding="utf-8")
        print(f"Transcribing {len(parts)} audio segment(s)...", file=sys.stderr)
        result = subprocess.run([str(ENGINE), str(MODEL), str(VAD), str(manifest)], check=True, capture_output=True, text=True, encoding="utf-8")
        lines = result.stdout.splitlines()
        if len(lines) != len(parts):
            raise RuntimeError("Engine output is incomplete; the transcript was not saved.")
        texts = []
        for index, line in enumerate(lines):
            identifier, separator, text = line.partition("\t")
            if not separator or identifier != str(index):
                raise RuntimeError("Engine output is invalid; the transcript was not saved.")
            if text.strip():
                texts.append(text.strip())
        with output.open("x", encoding="utf-8") as file:
            file.write("\n\n".join(texts) + "\n")
    print(f"Transcript saved: {output}")


def main():
    parser = argparse.ArgumentParser(description="Transcribe Persian audio with the persian-lombalo model")
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("setup", help="download the model and build the engine")
    convert = subparsers.add_parser("transcribe", help="transcribe an audio file")
    convert.add_argument("audio", type=Path, help="path to the audio file")
    convert.add_argument("-o", "--output", type=Path, help="output text file path")
    convert.add_argument("--chunk-seconds", type=int, default=60, help="segment length in seconds (default: 60)")
    arguments = parser.parse_args()
    try:
        if arguments.command == "setup":
            setup()
        else:
            if arguments.chunk_seconds <= 0:
                parser.error("segment length must be a positive integer")
            transcribe(arguments.audio, arguments.output or arguments.audio.with_suffix(".txt"), arguments.chunk_seconds)
    except subprocess.CalledProcessError as error:
        detail = error.stderr.strip() if error.stderr else str(error)
        print(f"Command failed: {detail}", file=sys.stderr)
        return 1
    except (OSError, RuntimeError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
