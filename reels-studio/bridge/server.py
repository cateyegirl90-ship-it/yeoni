"""
릴스 스튜디오 · 윈도우 PC 브릿지 서버
=====================================
폰/아이패드의 릴스 스튜디오 웹앱이 보낸 클립 + 편집 스펙(spec)을 받아
이 PC의 캡컷 자동화(또는 ffmpeg 폴백)로 9:16 mp4를 만들어 돌려줍니다.

실행
----
    start_bridge.bat            (권장 · 가상환경/토큰/터널까지 안내)
    또는
    uvicorn server:app --host 0.0.0.0 --port 8787

엔드포인트
----------
    GET  /health                      상태 확인 (인증 불필요)
    POST /api/jobs                    클립 + spec 업로드 → 작업 생성
    GET  /api/jobs                    최근 작업 목록
    GET  /api/jobs/{id}               작업 상태/로그
    GET  /api/jobs/{id}/download      완성된 mp4
    POST /api/jobs/{id}/rerun         같은 재료로 다시 실행
    DELETE /api/jobs/{id}             작업 폴더 삭제

보안
----
모든 /api 요청은 `Authorization: Bearer <BRIDGE_TOKEN>` 또는
`?token=<BRIDGE_TOKEN>` 이 필요합니다. 토큰은 .env 에 자동 생성됩니다.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import platform
import re
import secrets
import shutil
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
import uvicorn

APP_NAME = "reels-studio-bridge"
APP_VERSION = "1.0.0"
ROOT = Path(__file__).resolve().parent
JOBS_DIR = ROOT / "jobs"
JOB_FILE = "job.json"
MAX_UPLOAD_BYTES = int(os.environ.get("MAX_UPLOAD_MB", "300")) * 1024 * 1024
ALLOWED_ORIGINS = os.environ.get(
    "ALLOWED_ORIGINS",
    "*",
)

import capcut_worker  # noqa: E402  (같은 폴더)


# ────────────────────────────────────────────────────────────
# .env / 토큰
# ────────────────────────────────────────────────────────────
def _read_env_file() -> None:
    """같은 폴더의 .env 를 읽어 환경변수로 올립니다(외부 패키지 없이)."""
    env_path = ROOT / ".env"
    if not env_path.exists():
        return
    for raw in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def _ensure_token() -> str:
    token = (os.environ.get("BRIDGE_TOKEN") or "").strip()
    if token:
        return token
    token = secrets.token_urlsafe(24)
    env_path = ROOT / ".env"
    try:
        env_path.write_text(
            "# 릴스 스튜디오 브릿지 설정 (이 파일은 공유하지 마세요)\n"
            f"BRIDGE_TOKEN={token}\n"
            "BRIDGE_MODE=auto\n"
            f"PORT={os.environ.get('PORT', '8787')}\n",
            encoding="utf-8",
        )
        os.environ["BRIDGE_TOKEN"] = token
        print(f"[bridge] 새 보안 토큰을 .env 에 만들었습니다: {token}")
    except Exception as exc:  # pragma: no cover
        print(f"[bridge] .env 를 쓰지 못했습니다({exc}). 이번 실행에만 토큰을 씁니다: {token}")
        os.environ["BRIDGE_TOKEN"] = token
    return token


_read_env_file()
BRIDGE_TOKEN = _ensure_token()
MODE = (os.environ.get("BRIDGE_MODE") or "auto").lower()
STARTED_AT = time.time()

JOBS_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="릴스 스튜디오 브릿지", version=APP_VERSION)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in ALLOWED_ORIGINS.split(",")] or ["*"],
    allow_origin_regex=r"https?://(localhost|127\.0\.0\.1)(:\d+)?|https://[a-z0-9-]+\.github\.io|https://[a-z0-9-]+\.trycloudflare\.com",
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
    max_age=86400,
)

JOBS: Dict[str, Dict[str, Any]] = {}
_LOCK = threading.Lock()
_SEM = threading.Semaphore(int(os.environ.get("BRIDGE_CONCURRENCY", "1")))


# ────────────────────────────────────────────────────────────
# 인증
# ────────────────────────────────────────────────────────────
def require_token(request: Request, token: Optional[str] = Query(default=None, include_in_schema=False)) -> None:
    provided = (token or "").strip()
    if not provided:
        auth = request.headers.get("authorization", "")
        if auth.lower().startswith("bearer "):
            provided = auth[7:].strip()
    if not BRIDGE_TOKEN:
        raise HTTPException(status_code=503, detail="BRIDGE_TOKEN 이 설정되지 않았습니다.")
    if not provided or not secrets.compare_digest(provided, BRIDGE_TOKEN):
        raise HTTPException(status_code=401, detail="보안 토큰이 올바르지 않습니다. PC의 .env BRIDGE_TOKEN 값을 확인하세요.")


# ────────────────────────────────────────────────────────────
# 작업 저장/조회
# ────────────────────────────────────────────────────────────
def _now() -> str:
    return _dt.datetime.now().astimezone().isoformat(timespec="seconds")


def _job_dir(job_id: str) -> Path:
    if not re.fullmatch(r"[0-9a-f\-]{8,40}", job_id or ""):
        raise HTTPException(status_code=400, detail="작업 번호 형식이 올바르지 않습니다.")
    return JOBS_DIR / job_id


def _save(job: Dict[str, Any]) -> None:
    job["updatedAt"] = _now()
    path = _job_dir(job["id"]) / JOB_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(job, ensure_ascii=False, indent=2), encoding="utf-8")


def _summary(job: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "id": job["id"],
        "status": job.get("status", "queued"),
        "progress": job.get("progress", 0),
        "logs": job.get("logs", [])[-60:],
        "error": job.get("error"),
        "title": (job.get("spec") or {}).get("title", ""),
        "cuts": len((job.get("spec") or {}).get("captions") or []),
        "style": ((job.get("spec") or {}).get("style") or {}).get("name", ""),
        "engine": job.get("engineUsed", ""),
        "createdAt": job.get("createdAt"),
        "updatedAt": job.get("updatedAt"),
        "hasOutput": bool(job.get("output")),
        "note": job.get("note", ""),
        "downloadUrl": f"/api/jobs/{job['id']}/download" if job.get("output") else None,
        "sizeBytes": job.get("sizeBytes", 0),
    }


def _log(job: Dict[str, Any], msg: str) -> None:
    line = f"[{_dt.datetime.now().strftime('%H:%M:%S')}] {msg}"
    with _LOCK:
        job.setdefault("logs", []).append(line)
        job["logs"] = job["logs"][-400:]
    print(f"[job {job['id'][:8]}] {msg}")


def _progress(job: Dict[str, Any], pct: int) -> None:
    with _LOCK:
        job["progress"] = max(0, min(99, int(pct)))


def _run_job(job: Dict[str, Any]) -> None:
    job_dir = _job_dir(job["id"])
    with _SEM:
        _log(job, "작업을 시작합니다.")
        job["status"] = "running"
        job["progress"] = 2
        _save(job)
        try:
            project = capcut_worker.load_job(job_dir, job["spec"])
            engine = capcut_worker.choose_engine(MODE)
            job["engineUsed"] = engine
            _log(job, f"엔진: {engine} (모드 {MODE})")
            _save(job)
            result = capcut_worker.run_capcut_job(
                job_dir,
                job["spec"],
                lambda m: _log(job, m),
                progress_cb=lambda p: _progress(job, p),
            )
            job["engineUsed"] = result.get("engine") or job.get("engineUsed", "")
            out = Path(result["output"]) if result.get("output") else None
            if out is None or not out.exists():
                # validate 모드: 렌더 도구가 없어 입력 검사만 한 경우
                job["status"] = "done"
                job["progress"] = 100
                job["note"] = result.get("message") or "입력 검사만 완료했습니다."
                _log(job, job["note"])
                return
            job["output"] = str(out)
            job["sizeBytes"] = out.stat().st_size
            job["status"] = "done"
            job["progress"] = 100
            job["note"] = result.get("message") or ""
            _log(job, f"완료 · {out.name} ({job['sizeBytes'] / 1024 / 1024:.1f}MB)")
        except Exception as exc:  # noqa: BLE001
            job["status"] = "failed"
            job["error"] = str(exc)
            _log(job, f"실패: {exc}")
            print(f"[job {job['id'][:8]}] 실패:", repr(exc))
        finally:
            _save(job)


def _start_thread(job: Dict[str, Any]) -> None:
    t = threading.Thread(target=_run_job, args=(job,), daemon=True, name=f"job-{job['id'][:8]}")
    t.start()


# ────────────────────────────────────────────────────────────
# 라우트
# ────────────────────────────────────────────────────────────
@app.get("/", response_class=PlainTextResponse)
def index() -> str:
    return (
        "릴스 스튜디오 브릿지가 실행 중입니다.\n"
        "GET /health 로 상태를 확인하세요.\n"
        "이 주소를 폰 앱의 'PC 브릿지 주소'에 넣고 토큰을 함께 입력하세요.\n"
    )


@app.get("/health")
def health() -> Dict[str, Any]:
    with _LOCK:
        counts = {"queued": 0, "running": 0, "done": 0, "failed": 0}
        for j in JOBS.values():
            counts[j.get("status", "queued")] = counts.get(j.get("status", "queued"), 0) + 1
    engine = capcut_worker.choose_engine(MODE)
    return {
        "ok": True,
        "app": APP_NAME,
        "version": APP_VERSION,
        "engine": engine,
        "mode": MODE,
        "capcut": capcut_worker.capcut_available(),
        "ffmpeg": capcut_worker.ffmpeg_path() is not None,
        "jobs": counts,
        "uptimeSec": int(time.time() - STARTED_AT),
        "host": platform.node(),
    }


@app.post("/api/jobs", status_code=202, dependencies=[Depends(require_token)])
async def create_job(
    spec: str = Form(...),
    clips: List[UploadFile] = File(default=[]),
) -> JSONResponse:
    try:
        spec_obj = json.loads(spec)
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="spec 이 JSON 형식이 아닙니다.")
    if not isinstance(spec_obj, dict):
        raise HTTPException(status_code=400, detail="spec 은 JSON 객체여야 합니다.")

    captions = spec_obj.get("captions") or []
    if not isinstance(captions, list) or not captions:
        raise HTTPException(status_code=400, detail="자막(captions)이 비어 있습니다.")
    if len(captions) > 40:
        raise HTTPException(status_code=400, detail="자막은 40컷까지 지원합니다.")

    job_id = uuid.uuid4().hex[:12]
    job_dir = JOBS_DIR / job_id
    clip_dir = job_dir / "clips"
    clip_dir.mkdir(parents=True, exist_ok=True)

    total = 0
    saved = []
    for idx, up in enumerate(clips):
        if not up.filename:
            continue
        suffix = Path(up.filename).suffix.lower()
        if suffix not in (".mp4", ".mov", ".m4v", ".webm", ".avi", ".mkv"):
            suffix = ".mp4"
        target = clip_dir / f"clip_{idx:02d}{suffix}"
        with target.open("wb") as fh:
            while True:
                chunk = await up.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_UPLOAD_BYTES:
                    shutil.rmtree(job_dir, ignore_errors=True)
                    raise HTTPException(status_code=413, detail=f"업로드가 너무 큽니다(최대 {MAX_UPLOAD_BYTES // 1024 // 1024}MB).")
                fh.write(chunk)
        saved.append(target.name)
        await up.close()

    # 스펙에 기록된 클립 순서를 파일과 맞춥니다.
    spec_clips = spec_obj.get("clips") or []
    for i, c in enumerate(spec_clips):
        if i < len(saved):
            c["fileName"] = saved[i]

    job: Dict[str, Any] = {
        "id": job_id,
        "status": "queued",
        "progress": 0,
        "logs": [],
        "spec": spec_obj,
        "clips": saved,
        "createdAt": _now(),
        "updatedAt": _now(),
        "engineUsed": "",
    }
    with _LOCK:
        JOBS[job_id] = job
    _save(job)
    _log(job, f"작업 접수 · 클립 {len(saved)}개 · 자막 {len(captions)}컷 · 스타일 {(spec_obj.get('style') or {}).get('name', '')}")
    _start_thread(job)
    return JSONResponse(_summary(job), status_code=202)


@app.get("/api/jobs", dependencies=[Depends(require_token)])
def list_jobs(limit: int = Query(default=20, ge=1, le=100)) -> Dict[str, Any]:
    with _LOCK:
        items = sorted(JOBS.values(), key=lambda j: j.get("createdAt", ""), reverse=True)[:limit]
        return {"jobs": [_summary(j) for j in items]}


@app.get("/api/jobs/{job_id}", dependencies=[Depends(require_token)])
def get_job(job_id: str) -> Dict[str, Any]:
    job = JOBS.get(job_id)
    if job is None:
        path = JOBS_DIR / job_id / JOB_FILE
        if path.exists():
            job = json.loads(path.read_text(encoding="utf-8"))
            with _LOCK:
                JOBS[job_id] = job
    if job is None:
        raise HTTPException(status_code=404, detail="그런 작업이 없습니다.")
    return _summary(job)


@app.get("/api/jobs/{job_id}/download", dependencies=[Depends(require_token)])
def download(job_id: str) -> FileResponse:
    job = JOBS.get(job_id)
    if job is None:
        path = JOBS_DIR / job_id / JOB_FILE
        if not path.exists():
            raise HTTPException(status_code=404, detail="그런 작업이 없습니다.")
        job = json.loads(path.read_text(encoding="utf-8"))
    if job.get("status") != "done" or not job.get("output"):
        raise HTTPException(status_code=409, detail="아직 완성되지 않은 작업입니다.")
    out = Path(job["output"])
    if not out.exists():
        raise HTTPException(status_code=410, detail="출력 파일이 지워졌습니다. 다시 실행해 주세요.")
    return FileResponse(out, media_type="video/mp4", filename=f"reels-{job_id[:8]}.mp4")


@app.post("/api/jobs/{job_id}/rerun", status_code=202, dependencies=[Depends(require_token)])
def rerun(job_id: str) -> JSONResponse:
    src = _job_dir(job_id)
    meta = src / JOB_FILE
    if not meta.exists():
        raise HTTPException(status_code=404, detail="그런 작업이 없습니다.")
    old = json.loads(meta.read_text(encoding="utf-8"))

    new_id = uuid.uuid4().hex[:12]
    dst = JOBS_DIR / new_id
    dst.mkdir(parents=True, exist_ok=True)
    if (src / "clips").exists():
        shutil.copytree(src / "clips", dst / "clips")

    job: Dict[str, Any] = {
        "id": new_id,
        "status": "queued",
        "progress": 0,
        "logs": [],
        "spec": old.get("spec") or {},
        "clips": old.get("clips") or [],
        "createdAt": _now(),
        "updatedAt": _now(),
        "engineUsed": "",
    }
    with _LOCK:
        JOBS[new_id] = job
    _save(job)
    _log(job, f"재실행 접수 (원본 {job_id})")
    _start_thread(job)
    return JSONResponse(_summary(job), status_code=202)


@app.delete("/api/jobs/{job_id}", dependencies=[Depends(require_token)])
def delete_job(job_id: str) -> Dict[str, Any]:
    with _LOCK:
        JOBS.pop(job_id, None)
    shutil.rmtree(_job_dir(job_id), ignore_errors=True)
    return {"ok": True, "deleted": job_id}


def main() -> None:
    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", "8787"))
    print("─" * 62)
    print(" 릴스 스튜디오 브릿지")
    print(f" 엔진 모드 : {MODE} → {capcut_worker.choose_engine(MODE)}")
    print(f" 캡컷 어댑터: {'있음' if capcut_worker.capcut_available() else '없음(ffmpeg 폴백)'}")
    print(f" ffmpeg     : {capcut_worker.ffmpeg_path() or '없음'}")
    print(f" 주소       : http://localhost:{port}  (같은 와이파이면 http://<PC IP>:{port})")
    print(f" 토큰       : {BRIDGE_TOKEN}")
    print(" 이 창을 닫으면 브릿지가 꺼집니다.")
    print("─" * 62)
    uvicorn.run(app, host=host, port=port, log_level="info")


if __name__ == "__main__":
    main()
