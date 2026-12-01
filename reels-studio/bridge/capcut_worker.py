"""
릴스 스튜디오 · 캡컷 어댑터 / 렌더 워커
=====================================
브릿지 서버가 받은 작업 폴더(jobs/<id>/)를 실제 mp4로 만드는 곳입니다.

    run_capcut_job(job_dir, spec, log_cb, progress_cb=None) -> dict

세 가지 엔진을 순서대로 시도합니다(BRIDGE_MODE).
    capcut   : 이 PC의 기존 캡컷 자동화(capcut_adapter.py)로 렌더
    ffmpeg   : ffmpeg 로 9:16 렌더 + 자막 굽기 (기본 폴백)
    validate : 렌더 없이 입력만 검사하고 안내 (ffmpeg·캡컷이 모두 없을 때)

캡컷 자동화 연결 방법
--------------------
이 파일과 같은 폴더에 `capcut_adapter.py` 를 만들고 아래 함수를 정의하세요.

    def make_reel(job_dir, spec, out_path, log):
        ...  # 기존 캡컷 자동화 호출
        return out_path

`job_dir/clips/` 에 세로 클립이, `job_dir/spec.json` 에 자막·스타일 스펙이 있습니다.
완성 파일은 `out_path`(job_dir/output.mp4)로 저장하면 됩니다.
클로드코드가 기존 스크립트를 찾아 이 어댑터를 자동으로 채워 줍니다.
"""
from __future__ import annotations

import importlib.util
import json
import math
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

ROOT = Path(__file__).resolve().parent
LogCB = Callable[[str], None]
ProgressCB = Callable[[int], None]

VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".webm", ".avi", ".mkv"}
NO_WINDOW = 0x08000000 if os.name == "nt" else 0

FONT_CANDIDATES = [
    os.environ.get("REELS_FONT", ""),
    "C:/Windows/Fonts/malgun.ttf",       # 맑은 고딕 (윈도우 기본)
    "C:/Windows/Fonts/malgunsl.ttf",
    "C:/Windows/Fonts/NanumGothic.ttf",
    "C:/Windows/Fonts/arial.ttf",
    "/System/Library/Fonts/AppleSDGothicNeo.ttc",
    "/usr/share/fonts/truetype/nanum/NanumGothic.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.otf",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    str(ROOT / "assets" / "NotoSansKR-Regular.ttf"),
    str(ROOT / "assets" / "NotoSansKR-Bold.ttf"),
]

BOLD_FONT_CANDIDATES = [
    os.environ.get("REELS_FONT_BOLD", ""),
    "C:/Windows/Fonts/malgunbd.ttf",     # 맑은 고딕 Bold
    "C:/Windows/Fonts/NanumGothicBold.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Bold.otf",
    str(ROOT / "assets" / "NotoSansKR-Bold.ttf"),
] + FONT_CANDIDATES

STYLE_LAYOUT = {
    # preset: (fontsize, y 표현식, 정렬, box)
    "ohora":    {"size": 52, "align": "left",   "y": "h*0.095",          "box": False, "stroke": 0, "line": 12},
    "bold":     {"size": 66, "align": "center", "y": "h-h*0.15-text_h",  "box": False, "stroke": 5, "line": 8},
    "lavender": {"size": 48, "align": "center", "y": "h-h*0.115-text_h", "box": True,  "stroke": 0, "line": 10},
}
LAVENDER = "0x7C5CFC"


# ────────────────────────────────────────────────────────────
# 도구 찾기
# ────────────────────────────────────────────────────────────
def _first_existing(paths: List[Optional[str]]) -> Optional[str]:
    for p in paths:
        if not p:
            continue
        p = str(p)
        if os.path.isfile(p):
            return p
    return None


def ffmpeg_path() -> Optional[str]:
    """ffmpeg 실행 파일 경로. 없으면 None."""
    env = os.environ.get("FFMPEG_PATH")
    if env and os.path.isfile(env):
        return env
    found = shutil.which("ffmpeg")
    if found:
        return found
    local = ROOT / "tools"
    for name in ("ffmpeg.exe", "ffmpeg"):
        p = local / name
        if p.is_file():
            return str(p)
    for p in (
        r"C:\ffmpeg\bin\ffmpeg.exe",
        r"C:\Program Files\ffmpeg\bin\ffmpeg.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Links\ffmpeg.exe"),
        "/opt/homebrew/bin/ffmpeg",
        "/usr/local/bin/ffmpeg",
        "/usr/bin/ffmpeg",
    ):
        if os.path.isfile(p):
            return p
    return None


def ffprobe_path() -> Optional[str]:
    ff = ffmpeg_path()
    if not ff:
        return None
    cand = Path(ff).with_name("ffprobe.exe" if os.name == "nt" else "ffprobe")
    if cand.is_file():
        return str(cand)
    return shutil.which("ffprobe")


def font_path(bold: bool = False) -> Optional[str]:
    if bold:
        found = _first_existing(BOLD_FONT_CANDIDATES)
        if found:
            return found
    return _first_existing(FONT_CANDIDATES)


def _adapter():
    """capcut_adapter.py 가 있으면 불러옵니다(사용자의 기존 캡컷 자동화 연결부)."""
    path = ROOT / "capcut_adapter.py"
    if not path.exists():
        return None
    try:
        spec = importlib.util.spec_from_file_location("capcut_adapter", str(path))
        mod = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
        spec.loader.exec_module(mod)  # type: ignore[union-attr]
        return mod
    except Exception as exc:  # noqa: BLE001
        print(f"[worker] capcut_adapter.py 를 불러오지 못했습니다: {exc}")
        return None


def capcut_available() -> bool:
    mod = _adapter()
    return bool(mod and callable(getattr(mod, "make_reel", None)))


def choose_engine(mode: str = "auto") -> str:
    mode = (mode or "auto").lower()
    if mode in ("capcut", "ffmpeg", "validate"):
        return mode
    if capcut_available():
        return "capcut"
    if ffmpeg_path():
        return "ffmpeg"
    return "validate"


# ────────────────────────────────────────────────────────────
# 입력 검사
# ────────────────────────────────────────────────────────────
def load_job(job_dir: Path, spec: Dict[str, Any]) -> Dict[str, Any]:
    """spec.json 을 남기고 기본값을 채운 스펙을 돌려줍니다."""
    job_dir = Path(job_dir)
    spec = dict(spec or {})
    captions = spec.get("captions") or []
    if not isinstance(captions, list) or not captions:
        raise ValueError("자막(captions)이 비어 있습니다.")
    spec["captions"] = [str(c).strip() for c in captions if str(c).strip()]
    if not spec["captions"]:
        raise ValueError("자막이 모두 비어 있습니다.")
    style = spec.get("style") or {}
    if isinstance(style, str):
        style = {"preset": style}
    if style.get("preset") not in STYLE_LAYOUT and style.get("name"):
        style["preset"] = _preset_from_name(style.get("name", ""))
    style.setdefault("preset", "ohora")
    spec["style"] = style
    spec.setdefault("ratio", "9:16")
    spec.setdefault("resolution", {"width": 1080, "height": 1920})
    if not isinstance(spec["resolution"], dict):
        spec["resolution"] = {"width": 1080, "height": 1920}

    clips = sorted(
        [p for p in (job_dir / "clips").glob("*") if p.suffix.lower() in VIDEO_EXTS and p.is_file()]
    ) if (job_dir / "clips").exists() else []
    spec["_clipFiles"] = [str(p) for p in clips]

    (job_dir / "spec.json").write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")
    return spec


def _preset_from_name(name: str) -> str:
    if "볼드" in name or "bold" in name.lower():
        return "bold"
    if "라벤더" in name or "lavender" in name.lower():
        return "lavender"
    return "ohora"


# ────────────────────────────────────────────────────────────
# 실행 진입점
# ────────────────────────────────────────────────────────────
def run_capcut_job(
    job_dir: Path,
    spec: Dict[str, Any],
    log_cb: Optional[LogCB] = None,
    progress_cb: Optional[ProgressCB] = None,
) -> Dict[str, Any]:
    job_dir = Path(job_dir)
    log: LogCB = log_cb or (lambda m: None)
    prog: ProgressCB = progress_cb or (lambda p: None)

    log(f"스펙 확인 · 자막 {len(spec.get('captions') or [])}컷 · 스타일 {(spec.get('style') or {}).get('preset', '?')}")
    clips = [Path(p) for p in spec.get("_clipFiles") or []]
    if clips:
        total_mb = sum(p.stat().st_size for p in clips) / 1024 / 1024
        log(f"클립 {len(clips)}개 · {total_mb:.1f}MB")
    else:
        log("업로드된 클립이 없어 샘플 배경으로 만듭니다.")
    prog(5)

    engine = choose_engine(os.environ.get("BRIDGE_MODE", "auto"))
    log(f"엔진 선택: {engine}")

    if engine == "capcut":
        mod = _adapter()
        if mod is None or not callable(getattr(mod, "make_reel", None)):
            raise RuntimeError("BRIDGE_MODE=capcut 이지만 capcut_adapter.py 의 make_reel 을 찾지 못했습니다.")
        out = job_dir / "output.mp4"
        log("캡컷 자동화 어댑터를 호출합니다…")
        result = mod.make_reel(job_dir=job_dir, spec=spec, out_path=out, log=log)
        out = Path(result or out)
        prog(100)
        log("캡컷 경로로 완성했습니다.")
        return {"status": "done", "output": str(out) if out.exists() else None, "engine": "capcut",
                "message": "캡컷 자동화로 렌더 완료"}

    if engine == "ffmpeg":
        if not ffmpeg_path():
            raise RuntimeError("ffmpeg 를 찾지 못했습니다. `winget install Gyan.FFmpeg` 후 다시 실행하거나 start_bridge.bat 을 다시 켜 주세요.")
        out = _render_with_ffmpeg(job_dir, spec, log, prog)
        return {"status": "done", "output": str(out), "engine": "ffmpeg", "message": "ffmpeg 로 렌더 완료"}

    # validate: 도구가 하나도 없을 때
    log("렌더 도구가 없어 입력 검사만 했습니다.")
    log("· 캡컷 자동화: capcut_adapter.py 의 make_reel(job_dir, spec, out_path, log)")
    log("· 또는 ffmpeg 설치: winget install Gyan.FFmpeg")
    prog(100)
    return {
        "status": "validated",
        "output": None,
        "engine": "validate",
        "message": "입력 검사만 완료했습니다. 캡컷 어댑터를 연결하거나 ffmpeg 를 설치하면 mp4가 만들어집니다.",
    }


# ────────────────────────────────────────────────────────────
# ffmpeg 렌더
# ────────────────────────────────────────────────────────────
def _run(cmd: List[str], log: LogCB, cwd: Optional[Path] = None, timeout: int = 900) -> subprocess.CompletedProcess:
    log("$ " + " ".join(str(c) for c in cmd[:6]) + (" …" if len(cmd) > 6 else ""))
    proc = subprocess.run(
        [str(c) for c in cmd],
        cwd=str(cwd) if cwd else None,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout,
        creationflags=NO_WINDOW,
    )
    if proc.returncode != 0:
        err = (proc.stderr or b"").decode("utf-8", "ignore").strip().splitlines()
        tail = "\n".join(err[-12:])
        raise RuntimeError(f"ffmpeg 실패(코드 {proc.returncode}): {tail}")
    return proc


def _probe_duration(path: Path) -> float:
    ffp = ffprobe_path()
    if not ffp:
        return 0.0
    proc = subprocess.run(
        [ffp, "-v", "error", "-show_entries", "format=duration", "-of",
         "default=noprint_wrappers=1:nokey=1", str(path)],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60, creationflags=NO_WINDOW,
    )
    try:
        return float((proc.stdout or b"0").decode().strip() or 0)
    except ValueError:
        return 0.0


def _esc_filter_path(p: str) -> str:
    """ffmpeg 필터 인자 안의 경로 이스케이프(윈도우 C: → C\\:)."""
    return p.replace("\\", "/").replace(":", "\\:")


def _wrap_caption(text: str, preset: str) -> str:
    """drawtext 는 자동 줄바꿈이 없어서 스타일별 글자 수로 줄을 나눕니다."""
    limits = {"ohora": 17, "bold": 13, "lavender": 15}
    limit = limits.get(preset, 17)
    text = re.sub(r"\s+", " ", str(text)).strip()
    words = text.split(" ")
    lines: List[str] = []
    cur = ""
    for word in words:
        while len(word) > limit:
            if cur:
                lines.append(cur)
                cur = ""
            lines.append(word[:limit])
            word = word[limit:]
        if not cur:
            cur = word
        elif len(cur) + 1 + len(word) <= limit:
            cur += " " + word
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return "\n".join(lines[:4])


def _caption_filter(index: int, start: float, end: float, style: Dict[str, Any], font: Optional[str]) -> str:
    preset = style.get("preset") if style.get("preset") in STYLE_LAYOUT else "ohora"
    layout = STYLE_LAYOUT[preset]
    parts = [f"textfile=captions/cap_{index:02d}.txt"]
    if font:
        parts.append(f"fontfile='{_esc_filter_path(font)}'")
    parts += [
        "fontcolor=white",
        f"fontsize={layout['size']}",
        f"line_spacing={layout['line']}",
    ]
    if layout["align"] == "center":
        parts.append("x=(w-text_w)/2")
    else:
        parts.append("x=w*0.07")
    parts.append(f"y={layout['y']}")
    if layout["box"]:
        parts += [
            "box=1",
            f"boxcolor={LAVENDER}@0.95",
            "boxborderw=20",
        ]
    if layout["stroke"]:
        parts += ["borderw=%d" % layout["stroke"], "bordercolor=black@0.92"]
    else:
        parts += ["shadowcolor=black@0.45", "shadowx=0", "shadowy=3"]
    parts.append(f"enable='between(t,{start:.3f},{end:.3f})'")
    return "drawtext=" + ":".join(parts)


def _render_with_ffmpeg(job_dir: Path, spec: Dict[str, Any], log: LogCB, prog: ProgressCB) -> Path:
    ff = ffmpeg_path()
    assert ff is not None
    work = job_dir / "work"
    clips_out = work / "clips"
    caps_dir = work / "captions"
    for d in (work, clips_out, caps_dir):
        d.mkdir(parents=True, exist_ok=True)

    captions = [str(c) for c in spec["captions"]]
    preset_now = (spec.get("style") or {}).get("preset", "ohora")
    for i, cap in enumerate(captions):
        (caps_dir / f"cap_{i:02d}.txt").write_text(_wrap_caption(cap, preset_now), encoding="utf-8")

    src_clips = [Path(p) for p in spec.get("_clipFiles") or []]
    res = spec.get("resolution") or {}
    W = int(res.get("width") or 1080)
    H = int(res.get("height") or 1920)

    segments: List[Path] = []
    log("클립을 9:16 · 30fps 로 정규화합니다…")
    for i, src in enumerate(src_clips):
        dst = clips_out / f"norm_{i:02d}.mp4"
        _run([
            ff, "-y", "-i", str(src),
            "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000",
            "-filter_complex",
            f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps=30,setsar=1[v]",
            "-map", "[v]", "-map", "1:a",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart",
            str(dst),
        ], log, timeout=600)
        segments.append(dst)
        prog(8 + int(47 * (i + 1) / max(1, len(src_clips))))
        log(f"  컷 {i + 1}/{len(src_clips)} 정규화 완료")

    if not segments:
        # 클립이 없으면 자막 수만큼 색 배경 컷을 만듭니다(샘플 테스트).
        palette = ["0x2B2350", "0x1F4E74", "0x7A4677", "0x423072", "0x3E5677"]
        per = max(1.5, 2.5)
        for i in range(len(captions)):
            dst = clips_out / f"norm_{i:02d}.mp4"
            color = palette[i % len(palette)]
            _run([
                ff, "-y",
                "-f", "lavfi", "-i", f"gradients=s={W}x{H}:c0=0x101828:c1={color}:duration={per:.2f}:speed=0.04:r=30",
                "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000",
                "-map", "0:v", "-map", "1:a", "-t", f"{per:.2f}",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart",
                str(dst),
            ], log, timeout=300)
            segments.append(dst)
            prog(8 + int(47 * (i + 1) / len(captions)))

    # 이어 붙이기
    list_file = work / "concat.txt"
    list_file.write_text(
        "\n".join(f"file 'clips/{p.name}'" for p in segments) + "\n", encoding="utf-8"
    )
    base = work / "base.mp4"
    log("클립을 이어 붙입니다…")
    _run([ff, "-y", "-f", "concat", "-safe", "0", "-i", "concat.txt", "-c", "copy", str(base)], log, cwd=work)
    prog(62)

    total = _probe_duration(base)
    if not total or total <= 0:
        total = max(1.0, len(captions) * 2.5)
    log(f"전체 길이 {total:.1f}초 · 자막 {len(captions)}컷")

    # 자막
    font = font_path(bold=(spec.get("style") or {}).get("preset") in ("bold", "lavender"))
    if not font:
        log("한글 폰트를 찾지 못해 자막 없이 렌더합니다. REELS_FONT 환경변수로 폰트 경로를 지정할 수 있어요.")
    seg = total / len(captions)
    filters = []
    for i in range(len(captions)):
        start = i * seg
        end = (i + 1) * seg
        filters.append(_caption_filter(i, start, end, spec.get("style") or {}, font))

    out = job_dir / "output.mp4"
    log("자막을 굽고 mp4를 만듭니다…")
    if filters:
        _run([
            ff, "-y", "-i", str(base),
            "-vf", ",".join(filters),
            "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart",
            str(out),
        ], log, cwd=work, timeout=1200)
    else:
        _run([ff, "-y", "-i", str(base), "-c", "copy", "-movflags", "+faststart", str(out)], log, timeout=600)

    prog(100)
    log(f"출력: {out.name} ({out.stat().st_size / 1024 / 1024:.1f}MB)")
    return out


# ────────────────────────────────────────────────────────────
# 직접 실행(테스트)
# ────────────────────────────────────────────────────────────
if __name__ == "__main__":
    print("릴스 스튜디오 워커 상태")
    print("  캡컷 어댑터:", "연결됨" if capcut_available() else "없음 (capcut_adapter.py)")
    print("  ffmpeg      :", ffmpeg_path() or "없음")
    print("  선택 엔진   :", choose_engine(os.environ.get("BRIDGE_MODE", "auto")))
    print("  한글 폰트   :", font_path() or "없음")
    if len(sys.argv) > 1:
        jd = Path(sys.argv[1]).resolve()
        spec = load_job(jd, json.loads((jd / "spec.json").read_text(encoding="utf-8")))
        print(run_capcut_job(jd, spec, print, lambda p: print(f"  … {p}%")))
