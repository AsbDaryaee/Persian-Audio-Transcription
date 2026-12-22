# گفتارنوشت | Persian Audio Transcription

A small, password-protected web app for transcribing Persian audio. It runs the `persian-lombalo` speech recognition model locally on the server, then lets you copy or download the transcript from a Persian, right-to-left interface.

## Deploy the web app with Docker

The easiest deployment is a Linux server with Docker Engine and the Docker Compose plugin. The Docker image includes FFmpeg, the Rust transcription engine, and the speech models. The first image build downloads the model and compiles the engine, so it needs internet access and may take several minutes. Transcription runs locally after deployment.

1. Copy this project to the server.
2. Create the private environment file and set a strong password and session secret:

   ```bash
   cp .env.example .env
   ```

   Edit `.env` and replace `STT_PASSWORD` with a private password of at least 12 characters. Set `SESSION_SECRET` to a random value of at least 32 characters. For example, generate one with `openssl rand -hex 32`. Keep `.env` private and do not commit it.
3. Build and start the service:

   ```bash
   docker compose up -d --build
   ```
4. Put the service behind an HTTPS reverse proxy before exposing it publicly. Set `MAX_UPLOAD_MB` in `.env` to the desired positive whole number (default: `500`). Configure the reverse proxy to allow request bodies at least that large and long uploads; the app listens on port 8000 by default. `COOKIE_SECURE=true` is the default and requires HTTPS; for trusted local HTTP testing only, set `COOKIE_SECURE=false` in `.env` and restart the service.

The first successful login opens the upload page. Anyone with the configured shared password can use the app. To change it, update `.env` and restart the service. Sessions last up to 12 hours.

## Using the web app

Choose an audio file, then select **شروع پیاده‌سازی**. The page shows whether the job is queued or processing. When it finishes, copy the transcript or download it as a UTF-8 text file.

Supported filename formats are MP3, WAV, M4A, AAC, OGG, OPUS, FLAC, MP4, WEBM, and WMA. Uploads are limited by `MAX_UPLOAD_MB` in `.env` (500 MB by default). Jobs run one at a time; additional uploads wait in the queue.

Uploaded audio is deleted when processing finishes or fails. Completed transcript text stays in server memory for up to one hour and is then removed; it is not saved as a file or history. Jobs and sessions are held in memory, so restarting the container clears them. For public deployment, use HTTPS and restrict access to trusted users.

## Run locally without Docker

To run the web app directly on Linux, install Python 3.9+, FFmpeg, Rust/Cargo 1.89+, and a native compiler. On Ubuntu or Debian:

```bash
sudo apt update
sudo apt install python3 python3-venv ffmpeg build-essential
```

Create a virtual environment and install the web dependencies:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Set a private password, session secret, and local HTTP cookie setting in the current terminal. The password must be at least 12 characters and the session secret at least 32 characters:

```bash
export STT_PASSWORD='your-private-password-of-at-least-12-characters'
export SESSION_SECRET="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
export COOKIE_SECURE=false
export MAX_UPLOAD_MB=500
```

Run the one-time model and engine setup, then start the web server:

```bash
python3 stt.py setup
uvicorn app:app --host 127.0.0.1 --port 8000
```

Open <http://localhost:8000> and sign in with the password you set. The setup step downloads the model files and compiles the Rust engine, so it needs internet access and may take several minutes. These environment variables apply only to the current terminal session; set them again in a new terminal before starting the app.

The original command-line tool remains available. It can use the same setup, then transcribe an audio file:

```bash
python3 stt.py transcribe "class.mp3"
```

The transcript is saved next to the audio file with a `.txt` extension. Use `-o` to choose another output path or `--chunk-seconds` to change the segment length. Run `python3 stt.py --help` for all options.

## Architecture and privacy

The web backend uses FastAPI and invokes the existing Python CLI, which converts audio with FFmpeg and calls the Rust engine. Audio is processed on the server. The Docker image build downloads public dependencies and model files from GitHub, Hugging Face, and Rust package sources. Temporary decoded audio and uploads use temporary disk space during a job; completed transcript text is held in memory for up to one hour.

Recognition and punctuation can contain errors, especially with background noise, technical vocabulary, mixed languages, or words near segment boundaries. Review the transcript before relying on it.

The tinyasr engine and model are distributed under GPL-3.0-or-later. Review their licenses and those of their dependencies before redistributing the Docker image.
