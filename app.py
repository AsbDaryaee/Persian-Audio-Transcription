#!/usr/bin/env python3
"""Small password-protected web interface for the local Persian STT pipeline."""
import asyncio
import hmac
import os
import shutil
import subprocess
import tempfile
import time
import uuid
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web"
def max_upload_bytes() -> int:
    try:
        megabytes = int(os.environ.get("MAX_UPLOAD_MB", "500"))
    except ValueError as exc:
        raise RuntimeError("MAX_UPLOAD_MB must be a positive whole number.") from exc
    if megabytes < 1:
        raise RuntimeError("MAX_UPLOAD_MB must be a positive whole number.")
    return megabytes * 1024 * 1024


MAX_UPLOAD = max_upload_bytes()
JOB_TTL = 60 * 60
ALLOWED_EXTENSIONS = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".opus", ".flac", ".mp4", ".webm", ".wma"}
JOBS: dict[str, dict] = {}
QUEUE: asyncio.Queue[str] = asyncio.Queue()


def require_config() -> tuple[str, str]:
    password = os.environ.get("STT_PASSWORD", "")
    secret = os.environ.get("SESSION_SECRET", "")
    if len(password) < 12:
        raise RuntimeError("STT_PASSWORD must be set to at least 12 characters.")
    if len(secret) < 32:
        raise RuntimeError("SESSION_SECRET must be set to at least 32 characters.")
    return password, secret


async def run_transcription(job_id: str) -> None:
    job = JOBS[job_id]
    job["status"] = "processing"
    temp_dir = Path(job["temp_dir"])
    audio_path = Path(job["audio_path"])
    output_path = temp_dir / "transcript.txt"
    try:
        def execute() -> subprocess.CompletedProcess:
            return subprocess.run(
                ["python3", str(ROOT / "stt.py"), "transcribe", str(audio_path), "-o", str(output_path)],
                cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=None,
            )

        result = await asyncio.to_thread(execute)
        if result.returncode:
            detail = (result.stderr or "خطایی در پردازش فایل رخ داد.").strip()
            job["error"] = detail[-1200:]
            job["status"] = "failed"
        else:
            job["text"] = output_path.read_text(encoding="utf-8")
            job["status"] = "complete"
    except Exception as exc:
        job["error"] = str(exc)[:1200]
        job["status"] = "failed"
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)
        job["finished_at"] = time.time()
        QUEUE.task_done()


async def worker() -> None:
    while True:
        job_id = await QUEUE.get()
        try:
            if job_id in JOBS:
                await run_transcription(job_id)
        except asyncio.CancelledError:
            raise
        except Exception:
            pass


async def expire_jobs() -> None:
    while True:
        await asyncio.sleep(60)
        cutoff = time.time() - JOB_TTL
        for job_id, job in list(JOBS.items()):
            if job.get("finished_at", float("inf")) < cutoff:
                JOBS.pop(job_id, None)


@asynccontextmanager
async def lifespan(app: FastAPI):
    require_config()
    worker_task = asyncio.create_task(worker())
    expiry_task = asyncio.create_task(expire_jobs())
    yield
    worker_task.cancel()
    expiry_task.cancel()
    with suppress(asyncio.CancelledError):
        await worker_task
    with suppress(asyncio.CancelledError):
        await expiry_task


app = FastAPI(title="گفتارنوشت", lifespan=lifespan)
_, _session_secret = require_config()
app.add_middleware(
    SessionMiddleware,
    secret_key=_session_secret,
    session_cookie="stt_session",
    max_age=60 * 60 * 12,
    same_site="lax",
    https_only=os.environ.get("COOKIE_SECURE", "true").lower() == "true",
)


async def authenticated(request: Request) -> None:
    if not request.session.get("authenticated"):
        raise HTTPException(status_code=401, detail="ابتدا وارد شوید.")


@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    if request.session.get("authenticated"):
        return RedirectResponse("/", status_code=303)
    return HTMLResponse((WEB / "login.html").read_text(encoding="utf-8"))


@app.post("/login")
async def login(request: Request, password: str = Form(...)):
    expected, _ = require_config()
    if not hmac.compare_digest(password.encode(), expected.encode()):
        return HTMLResponse((WEB / "login.html").read_text(encoding="utf-8").replace(
            "<!-- error -->", '<p class="error" role="alert">گذرواژه نادرست است.</p>'
        ), status_code=401)
    request.session.clear()
    request.session["authenticated"] = True
    return RedirectResponse("/", status_code=303)


@app.post("/logout")
async def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/login", status_code=303)


@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    if not request.session.get("authenticated"):
        return RedirectResponse("/login", status_code=303)
    return HTMLResponse((WEB / "index.html").read_text(encoding="utf-8"))


@app.post("/api/jobs", dependencies=[Depends(authenticated)])
async def create_job(file: UploadFile = File(...)):
    filename = Path(file.filename or "audio").name
    extension = Path(filename).suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(400, "این قالب صوتی پشتیبانی نمی‌شود.")
    temp_dir = Path(tempfile.mkdtemp(prefix="persian-stt-web-"))
    audio_path = temp_dir / ("upload" + extension)
    size = 0
    try:
        with audio_path.open("wb") as destination:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_UPLOAD:
                    raise HTTPException(413, f"حداکثر حجم فایل {MAX_UPLOAD // (1024 * 1024)} مگابایت است.")
                destination.write(chunk)
        if not size:
            raise HTTPException(400, "فایل خالی است.")
    except Exception:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise
    finally:
        await file.close()
    job_id = uuid.uuid4().hex
    JOBS[job_id] = {
        "status": "queued", "text": "", "error": "", "created_at": time.time(),
        "filename": filename, "extension": extension, "temp_dir": str(temp_dir),
        "audio_path": str(audio_path),
    }
    await QUEUE.put(job_id)
    return {"id": job_id}


@app.get("/api/jobs/{job_id}", dependencies=[Depends(authenticated)])
async def job_status(job_id: str):
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(404, "این درخواست پیدا نشد یا زمان نگهداری آن تمام شده است.")
    return {key: job[key] for key in ("status", "text", "error", "filename") if key in job}


@app.get("/api/jobs/{job_id}/download", dependencies=[Depends(authenticated)])
async def download_transcript(job_id: str):
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(404, "این درخواست پیدا نشد یا زمان نگهداری آن تمام شده است.")
    if job["status"] != "complete":
        raise HTTPException(409, "رونوشت هنوز آماده نیست.")
    name = Path(job["filename"]).stem + ".txt"
    return PlainTextResponse(job["text"], headers={"Content-Disposition": f'attachment; filename="{name}"'})


app.mount("/assets", StaticFiles(directory=WEB), name="assets")
