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
import struct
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

# ── 레퍼런스 3종 템플릿의 본문 자막 레이아웃 ──────────────────
# 제미나이 영상 분석값: 화면 76% 라인 · 64px(1080 기준) · 한 줄 11자 · 흰색+외곽선
TEMPLATE_CAPTION = {
    "title_hook": {
        "size": 62, "align": "center", "y": "(h*0.56)-text_h/2",
        "box": False, "stroke": 6, "ring": None, "line": 10, "wrap": 13,
        "font_color": "white",
    },
    "kitsch_rec": {
        "size": 66, "align": "center", "y": "(h*0.70)-text_h/2",
        "box": False, "stroke": 0, "ring": (16, 9), "line": 10, "wrap": 12,
        "font_color": "0xD8C9FF",
    },
    "split_compare": {
        "size": 50, "align": "center", "y": "h-h*0.20-text_h",
        "box": True, "box_color": "black@0.82", "stroke": 0, "ring": None, "line": 8, "wrap": 14,
        "font_color": "0xD8C9FF",
    },
}
TEMPLATES = tuple(TEMPLATE_CAPTION.keys())
DEFAULT_ACCENT = "#FFA726"


def _ass_color(color: str) -> str:
    """#RRGGBB → ASS &H00BBGGRR."""
    c = re.sub(r"[^0-9a-fA-F]", "", str(color or ""))
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    if len(c) != 6:
        c = "FFA726"
    return "&H00" + (c[4:6] + c[2:4] + c[0:2]).upper()


def font_family(path: Optional[str]) -> Optional[str]:
    """TTF/OTF 의 name 테이블에서 폰트 패밀리 이름을 읽습니다.

    libass 는 파일 경로가 아니라 패밀리 이름으로 폰트를 찾기 때문에,
    윈도우(맑은 고딕)와 리눅스(Noto) 어디서든 같은 코드로 훅 타이틀을 그리려면
    실제 패밀리 이름이 필요합니다.
    """
    if not path:
        return None
    try:
        data = Path(path).read_bytes()
    except Exception:  # noqa: BLE001
        return None
    try:
        tag = data[:4]
        if tag not in (b"\x00\x01\x00\x00", b"OTTO", b"true"):
            return None
        num_tables = struct.unpack(">H", data[4:6])[0]
        name_off = name_len = None
        for i in range(num_tables):
            off = 12 + i * 16
            if data[off:off + 4] == b"name":
                name_off = struct.unpack(">I", data[off + 8:off + 12])[0]
                name_len = struct.unpack(">I", data[off + 12:off + 16])[0]
                break
        if name_off is None:
            return None
        table = data[name_off:name_off + (name_len or 0)]
        count = struct.unpack(">H", table[2:4])[0]
        str_off = struct.unpack(">H", table[4:6])[0]
        best: Dict[str, Any] = {"score": -1, "name": None}
        for i in range(count):
            p = 6 + i * 12
            if p + 12 > len(table):
                break
            pid, _eid, lid, nid, ln, of = struct.unpack(">HHHHHH", table[p:p + 12])
            if nid not in (1, 16):
                continue
            raw = table[str_off + of:str_off + of + ln]
            try:
                text = raw.decode("utf-16-be") if pid == 3 else raw.decode("mac-roman", "ignore")
            except Exception:  # noqa: BLE001
                continue
            text = text.strip("\x00").strip()
            if not text:
                continue
            score = 3 if pid == 3 else 1
            score += 1 if nid == 1 else 0
            score += 1 if lid in (0x0409, 0x0412) else 0
            if score > best["score"]:
                best = {"score": score, "name": text}
        return best["name"]
    except Exception:  # noqa: BLE001
        return None


def _ass_escape(text: str) -> str:
    return (str(text).replace("\\", "")
            .replace("{", "(").replace("}", ")")
            .replace("\r", "").replace("\n", "\\N"))


def _ass_time(sec: float) -> str:
    sec = max(0.0, float(sec))
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = sec % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def _hook_rich_title(title: str, accent: str) -> str:
    """`*단어*` 를 강조 컬러로 바꿉니다."""
    white = "&H00FFFFFF"
    out = []
    for part in re.split(r"(\*[^*]+\*)", title):
        if not part:
            continue
        if len(part) >= 2 and part.startswith("*") and part.endswith("*"):
            out.append("{\\c" + accent + "&}" + _ass_escape(part[1:-1]) + "{\\c" + white + "&}")
        else:
            out.append(_ass_escape(part))
    return "".join(out)


def _write_hook_ass(work: Path, spec: Dict[str, Any], W: int, H: int, total: float,
                    bold_font: Optional[str], plain_font: Optional[str]) -> Optional[str]:
    """훅 타이틀(뱃지 + 2줄, 단어별 강조색)을 ASS 한 장으로 씁니다.

    drawtext 로는 한 줄 안에서 단어만 색을 바꾸기 어려워서(위치 계산 필요),
    훅 타이틀만 libass 로 그립니다. 본문 자막은 기존 drawtext 를 그대로 씁니다.
    """
    if spec.get("template") != "title_hook":
        return None
    hook = spec.get("hook") or {}
    badge = str(hook.get("badge") or "").strip()
    title = str(hook.get("title") or "").strip()
    if not badge and not title:
        return None

    fam_bold = font_family(bold_font) or font_family(plain_font)
    fam_plain = font_family(plain_font) or fam_bold
    if not fam_bold:
        return None
    accent = _ass_color(hook.get("highlightColor") or DEFAULT_ACCENT)
    hold = float((spec.get("timing") or {}).get("hookDurationMs") or 0) / 1000.0
    if hold <= 0 or hold > total:
        hold = total

    title_size = max(48, int(W * 0.089))
    badge_size = max(26, int(W * 0.043))
    lines = [l.strip() for l in title.split("\n") if l.strip()][:2]
    rich = "\\N".join(_hook_rich_title(l, accent) for l in lines) if lines else ""

    badge_y = int(H * 0.055)
    title_y = badge_y + (int(badge_size * 1.9) if badge else 0)

    body = [
        "[Script Info]",
        "ScriptType: v4.00+",
        f"PlayResX: {W}",
        f"PlayResY: {H}",
        "WrapStyle: 2",
        "ScaledBorderAndShadow: yes",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour,"
        " Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline,"
        " Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Hook,{fam_bold},{title_size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,"
        "-1,0,0,0,100,100,0,0,1,9,3,8,0,0,0,1",
        f"Style: HookBadge,{fam_plain or fam_bold},{badge_size},{_ass_color('#17120F')},"
        f"{_ass_color('#17120F')},{accent},{accent},-1,0,0,0,100,100,0,0,3,14,0,7,0,0,0,1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    end = _ass_time(hold)
    if badge:
        body.append(
            f"Dialogue: 0,{_ass_time(0)},{end},HookBadge,,0,0,0,,{{\\an8\\pos({W//2},{badge_y})}}{_ass_escape(badge)}"
        )
    if rich:
        body.append(
            f"Dialogue: 0,{_ass_time(0)},{end},Hook,,0,0,0,,{{\\an8\\pos({W//2},{title_y})}}{rich}"
        )
    path = work / "hook.ass"
    path.write_text("\n".join(body) + "\n", encoding="utf-8")
    return path.name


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

    # ── v1.2 템플릿 스펙 정규화 ──
    template = spec.get("template")
    if template not in TEMPLATES:
        if template:
            print(f"[worker] 알 수 없는 template '{template}' → title_hook 로 처리합니다.")
        template = "title_hook" if spec.get("hook") else ""
    spec["template"] = template
    hook = spec.get("hook") or {}
    if not isinstance(hook, dict):
        hook = {}
    spec["hook"] = {
        "badge": str(hook.get("badge") or "").strip()[:24],
        "title": str(hook.get("title") or "").strip()[:80],
        "highlightColor": str(hook.get("highlightColor") or DEFAULT_ACCENT),
    }
    labels = spec.get("splitLabels") or {}
    if not isinstance(labels, dict):
        labels = {}
    spec["splitLabels"] = {
        "left": str(labels.get("left") or "BEFORE").strip()[:14],
        "right": str(labels.get("right") or "AFTER").strip()[:14],
    }
    timing = spec.get("timing") or {}
    if not isinstance(timing, dict):
        timing = {}
    timing.setdefault("captionDurationMs", spec.get("captionDurationMs") or 1800)
    timing.setdefault("hookDurationMs", 3500)
    timing.setdefault("zoomPercent", 100)
    timing.setdefault("speed", 1.0)
    spec["timing"] = timing
    spec.setdefault("captionDurationMs", timing.get("captionDurationMs"))
    if not isinstance(spec.get("mix"), dict):
        spec["mix"] = {"bgmVolumeDb": -20, "sfxCount": 14, "outroSec": 4}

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
    job_dir = Path(job_dir).resolve()
    log: LogCB = log_cb or (lambda m: None)
    prog: ProgressCB = progress_cb or (lambda p: None)

    log(f"스펙 확인 · 자막 {len(spec.get('captions') or [])}컷 · 스타일 {(spec.get('style') or {}).get('preset', '?')}")
    tpl = spec.get("template") or "(v1.1 스타일)"
    hook = spec.get("hook") or {}
    if spec.get("template"):
        log(f"포맷 {tpl} · 뱃지 '{hook.get('badge', '')}' · 훅 '{str(hook.get('title', '')).replace(chr(10), ' / ')}' "
            f"· 강조 색 {hook.get('highlightColor', '')}")
    timing = spec.get("timing") or {}
    if spec.get("template"):
        log(f"템포 · 컷당 {timing.get('captionDurationMs')}ms · 훅 유지 {timing.get('hookDurationMs')}ms "
            f"· 줌 {timing.get('zoomPercent')}% · 배속 {timing.get('speed')}x")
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


def _wrap_balanced(text: str, limit: int) -> str:
    """한 줄 길이 limit 을 넘지 않게, 줄끼리 길이를 맞춰 나눕니다(자막용)."""
    text = re.sub(r"\s+", " ", str(text)).strip()
    if len(text) <= limit:
        return text
    words = text.split(" ")
    if len(words) < 2:
        return "\n".join(text[i:i + limit] for i in range(0, len(text), limit))[:120]
    k = max(2, min(3, math.ceil(len(text) / limit)))
    target = len(text) / k
    lines: List[str] = []
    cur = ""
    for idx, word in enumerate(words):
        cand = (cur + " " + word).strip()
        remaining_words = len(words) - idx
        remaining_lines = k - len(lines)
        if cur and (len(cand) > target + 1 or remaining_words < remaining_lines):
            lines.append(cur)
            cur = word
        else:
            cur = cand
    if cur:
        lines.append(cur)
    out: List[str] = []
    for line in lines:
        while len(line) > limit + 4:
            out.append(line[:limit + 4])
            line = line[limit + 4:]
        out.append(line)
    return "\n".join(out[:4])


def _wrap_caption(text: str, preset: str) -> str:
    """drawtext 는 자동 줄바꿈이 없어서 스타일별 글자 수로 줄을 나눕니다.

    템플릿(title_hook / kitsch_rec / split_compare)은 제미나이 분석값인
    '한 줄 11자 안팎 · 최대 2줄'을 지키도록 줄을 균형있게 나눕니다.
    """
    limits = {"ohora": 17, "bold": 13, "lavender": 15,
              "title_hook": 13, "kitsch_rec": 12, "split_compare": 14}
    if preset in TEMPLATE_CAPTION:
        return _wrap_balanced(text, limits.get(preset, 13))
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


def _caption_filters(index: int, start: float, end: float, spec: Dict[str, Any],
                    font: Optional[str]) -> List[str]:
    """자막 한 컷의 drawtext 필터 목록을 만듭니다.

    spec.template 이 있으면 템플릿 레이아웃(TEMPLATE_CAPTION), 없으면 v1.1 의
    스타일 프리셋(STYLE_LAYOUT)을 그대로 씁니다.
    kitsch_rec 자막은 흰 테두리 + 검은 테두리 + 라벤더 글씨를 겹쳐 그립니다.
    """
    style = spec.get("style") or {}
    template = spec.get("template")
    if template in TEMPLATE_CAPTION:
        layout = TEMPLATE_CAPTION[template]
    else:
        preset = style.get("preset") if style.get("preset") in STYLE_LAYOUT else "ohora"
        layout = STYLE_LAYOUT[preset]

    parts = [f"textfile=captions/cap_{index:02d}.txt"]
    if font:
        parts.append(f"fontfile='{_esc_filter_path(font)}'")
    parts += [
        f"fontsize={layout['size']}",
        f"line_spacing={layout['line']}",
    ]
    if layout["align"] == "center":
        parts.append("x=(w-text_w)/2")
    else:
        parts.append("x=w*0.07")
    parts.append(f"y={layout['y']}")
    enable = f"enable='between(t,{start:.3f},{end:.3f})'"

    out: List[str] = []
    ring = layout.get("ring")
    if ring:
        out.append("drawtext=" + ":".join(parts + ["fontcolor=white",
                                                    f"borderw={ring[0]}", "bordercolor=white", enable]))
        out.append("drawtext=" + ":".join(parts + ["fontcolor=black",
                                                    f"borderw={ring[1]}", "bordercolor=black", enable]))
        out.append("drawtext=" + ":".join(parts + [f"fontcolor={layout.get('font_color', 'white')}", enable]))
        return out

    extra = [f"fontcolor={layout.get('font_color', 'white')}"]
    if layout["box"]:
        extra += ["box=1", f"boxcolor={layout.get('box_color', LAVENDER + '@0.95')}", "boxborderw=20"]
    if layout["stroke"]:
        extra += ["borderw=%d" % layout["stroke"], "bordercolor=black@0.92"]
    else:
        extra += ["shadowcolor=black@0.45", "shadowx=0", "shadowy=3"]
    out.append("drawtext=" + ":".join(parts + extra + [enable]))
    return out


def _rec_filters(W: int, H: int, font: Optional[str], intro_sec: float = 1.6) -> List[str]:
    """키치 REC 캠코더 프레임: 네 모서리 브래킷 + REC 알약 + 타임코드.

    레퍼런스처럼 인트로 첫 1.5~2초만 보이고 이후엔 사라집니다.
    """
    en = f"enable='lt(t,{intro_sec:.2f})'"
    pad = int(W * 0.05)
    bw = max(4, int(W * 0.0065))
    ax = int(W * 0.175)
    ay = int(H * 0.078)
    by = H - int(H * 0.072)
    boxes = [
        (pad, pad, ax, bw), (pad, pad, bw, ay),
        (W - pad - ax, pad, ax, bw), (W - pad - bw, pad, bw, ay),
        (pad, by, ax, bw), (pad, by - ay, bw, ay),
        (W - pad - ax, by, ax, bw), (W - pad - bw, by - ay, bw, ay),
    ]
    out = ["drawbox=x=%d:y=%d:w=%d:h=%d:color=white@0.95:t=fill:%s" % (b + (en,)) for b in boxes]

    tx = pad + int(W * 0.035)
    ty = pad + int(H * 0.016)
    pill = ["text=REC", f"fontsize={max(20, int(W * 0.04))}", "fontcolor=0x12101A",
            "box=1", "boxcolor=0xCDBAFF@0.96", f"boxborderw={max(8, int(W * 0.016))}",
            f"x={tx}:y={ty}"]
    if font:
        pill.insert(1, f"fontfile='{_esc_filter_path(font)}'")
    out.append("drawtext=" + ":".join(pill + [en]))
    out.append("drawbox=x=%d:y=%d:w=%d:h=%d:color=0xE5352B:t=fill:%s" %
               (tx - int(W * 0.014), ty + int(H * 0.008), max(8, int(W * 0.016)), max(8, int(W * 0.016)), en))

    tc = ["timecode='00\\:00\\:00\\:00'", "rate=30", f"fontsize={max(20, int(W * 0.036))}",
          "fontcolor=0x12101A", "box=1", "boxcolor=white@0.95",
          f"boxborderw={max(8, int(W * 0.014))}", f"x=w-tw-{pad + int(W * 0.058)}:y={ty}"]
    if font:
        tc.insert(1, f"fontfile='{_esc_filter_path(font)}'")
    out.append("drawtext=" + ":".join(tc + [en]))
    return out


def _normalize_filter(W: int, H: int, zoom_pct: Any, speed: Any) -> str:
    """9:16 정규화 + 컷당 퓨인(기본 108%) + 배속(기본 1.15x)."""
    try:
        zoom = max(1.0, float(zoom_pct or 100) / 100.0)
    except (TypeError, ValueError):
        zoom = 1.0
    try:
        sp = float(speed or 1.0)
        if sp <= 0.2 or sp > 4:
            sp = 1.0
    except (TypeError, ValueError):
        sp = 1.0
    cw = max(2, int(round(W * zoom / 2)) * 2)
    ch = max(2, int(round(H * zoom / 2)) * 2)
    chain = (f"scale={cw}:{ch}:force_original_aspect_ratio=increase,crop={cw}:{ch},"
             f"scale={W}:{H}:flags=lanczos,fps=30,setsar=1")
    if abs(sp - 1.0) > 0.001:
        chain += f",setpts=PTS/{sp:.3f}"
    return chain


def _render_split_segments(ff: str, spec: Dict[str, Any], captions: List[str], work: Path,
                           log: LogCB, prog: ProgressCB, W: int, H: int) -> List[Path]:
    """2분할 비교 포맷: 다크 도트 배경 + 좌우 카드(왼쪽=홀수 클립, 오른쪽=짝수 클립)."""
    clips = [Path(p) for p in spec.get("_clipFiles") or []]
    timing = spec.get("timing") or {}
    per = max(0.8, float(timing.get("captionDurationMs") or 1800) / 1000.0)
    labels = spec.get("splitLabels") or {}
    font_b = font_path(bold=True)
    font_r = font_path(bold=False) or font_b

    lab_dir = work / "labels"
    lab_dir.mkdir(parents=True, exist_ok=True)
    (lab_dir / "left.txt").write_text(labels.get("left") or "BEFORE", encoding="utf-8")
    (lab_dir / "right.txt").write_text(labels.get("right") or "AFTER", encoding="utf-8")

    cw, ch = 466, 1032          # 카드 안 클립 크기
    lx, rx, cy = 57, 561, 303   # 좌/우 카드 위치

    dots = []
    step = 128
    for yy in range(step // 2, H, step):
        for xx in range(step // 2, W, step):
            dots.append(f"drawbox=x={xx}:y={yy}:w=5:h=5:color=white@0.10:t=fill")
    dot_chain = ",".join(dots) if dots else "null"

    segs: List[Path] = []
    for i in range(len(captions)):
        li = i * 2 if i * 2 < len(clips) else (0 if clips else -1)
        ri = i * 2 + 1 if i * 2 + 1 < len(clips) else li
        dst = work / "clips" / f"split_{i:02d}.mp4"
        cmd = [ff, "-y", "-f", "lavfi", "-i", f"color=c=0x15151A:s={W}x{H}:d={per:.2f}:r=30"]
        for idx in (li, ri):
            if idx >= 0:
                cmd += ["-i", str(clips[idx])]
            else:
                cmd += ["-f", "lavfi", "-i", f"color=c=0x221E33:s={cw}x{ch}:d={per:.2f}:r=30"]
        cmd += ["-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000"]

        fc = [
            f"[1:v]scale={cw}:{ch}:force_original_aspect_ratio=increase,crop={cw}:{ch},fps=30,setsar=1[l]",
            f"[2:v]scale={cw}:{ch}:force_original_aspect_ratio=increase,crop={cw}:{ch},fps=30,setsar=1[r]",
            f"[0:v]{dot_chain}[bg]",
            f"[bg][l]overlay={lx}:{cy}[a]",
            f"[a][r]overlay={rx}:{cy}[b]",
        ]
        deco = [
            f"drawbox=x={lx - 7}:y={cy - 7}:w={cw + 14}:h={ch + 14}:color=white@0.92:t=6",
            f"drawbox=x={rx - 7}:y={cy - 7}:w={cw + 14}:h={ch + 14}:color=white@0.92:t=6",
        ]
        for name, cx in (("left", lx), ("right", rx)):
            part = [f"textfile=labels/{name}.txt", "fontcolor=white",
                    f"fontsize={max(24, int(W * 0.032))}",
                    "box=1", "boxcolor=0x12101A@0.95", f"boxborderw={max(8, int(W * 0.014))}",
                    f"x={cx + cw // 2}-text_w/2", f"y={cy - int(H * 0.042)}"]
            if font_b:
                part.insert(1, f"fontfile='{_esc_filter_path(font_b)}'")
            deco.append("drawtext=" + ":".join(part))
        fc.append("[b]" + ",".join(deco) + "[o]")

        cmd += ["-filter_complex", ";".join(fc), "-map", "[o]", "-map", "3:a", "-t", f"{per:.3f}",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(dst)]
        _run(cmd, log, cwd=work, timeout=600)
        segs.append(dst)
        prog(10 + int(48 * (i + 1) / max(1, len(captions))))
        log(f"  2분할 컷 {i + 1}/{len(captions)} 완료")
    return segs


def _font_filters_has(ff: str, name: str) -> bool:
    """ffmpeg 빌드에 해당 필터(ass 등)가 있는지 확인합니다."""
    try:
        proc = subprocess.run([ff, "-hide_banner", "-filters"],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              timeout=30, creationflags=NO_WINDOW)
        return re.search(r"\b%s\b" % re.escape(name), (proc.stdout or b"").decode("utf-8", "ignore")) is not None
    except Exception:  # noqa: BLE001
        return False


def _hook_drawtext_filters(work: Path, spec: Dict[str, Any], W: int, H: int, hold: float,
                           font_b: Optional[str], font_r: Optional[str]) -> List[str]:
    """libass 가 없을 때 훅 타이틀을 drawtext 로 그리는 보조 경로.

    drawtext 로는 한 줄 안에서 단어만 색을 바꿀 수 없어서, 이 경우는 줄 전체를
    강조색으로 그립니다(* 표시는 지움).
    """
    hook = spec.get("hook") or {}
    badge = re.sub(r"\*", "", str(hook.get("badge") or "")).strip()
    title = str(hook.get("title") or "")
    lines = [re.sub(r"\*", "", l).strip() for l in title.split("\n") if l.strip()][:2]
    if not badge and not lines:
        return []
    accent = hook.get("highlightColor") or DEFAULT_ACCENT
    accent = accent if re.fullmatch(r"#[0-9a-fA-F]{6}", accent) else DEFAULT_ACCENT
    accent = "0x" + accent[1:]
    folder = work / "hook"
    folder.mkdir(parents=True, exist_ok=True)
    en = f"enable='between(t,0,{hold:.2f})'"
    out: List[str] = []
    size = max(40, int(W * 0.085))
    y = int(H * 0.055)

    def base(textfile: str, f: Optional[str], fsize: int, yy: int) -> List[str]:
        parts = [f"textfile=hook/{textfile}"]
        if f:
            parts.append(f"fontfile='{_esc_filter_path(f)}'")
        parts += [f"fontsize={fsize}", "x=(w-text_w)/2", f"y={yy}"]
        return parts

    if badge:
        (folder / "badge.txt").write_text(badge, encoding="utf-8")
        out.append("drawtext=" + ":".join(
            base("badge.txt", font_r, max(24, int(W * 0.04)), y)
            + ["fontcolor=0x17120F", "box=1", f"boxcolor={accent}@0.96",
               f"boxborderw={max(8, int(W * 0.014))}", en]))
        y += int(H * 0.032)
    for i, line in enumerate(lines):
        (folder / f"line{i}.txt").write_text(line, encoding="utf-8")
        out.append("drawtext=" + ":".join(
            base(f"line{i}.txt", font_b, size, y + i * int(size * 1.16))
            + ["fontcolor=white", "borderw=9", "bordercolor=black@0.92",
               "shadowcolor=black@0.4", "shadowx=0", "shadowy=4", en]))
    return out


def _render_with_ffmpeg(job_dir: Path, spec: Dict[str, Any], log: LogCB, prog: ProgressCB) -> Path:
    ff = ffmpeg_path()
    assert ff is not None
    work = job_dir / "work"
    clips_out = work / "clips"
    caps_dir = work / "captions"
    for d in (work, clips_out, caps_dir):
        d.mkdir(parents=True, exist_ok=True)

    captions = [str(c) for c in spec["captions"]]
    template = spec.get("template") if spec.get("template") in TEMPLATES else ""
    preset_now = (spec.get("style") or {}).get("preset", "ohora")
    wrap_key = template or preset_now
    timing = spec.get("timing") or {}
    for i, cap in enumerate(captions):
        (caps_dir / f"cap_{i:02d}.txt").write_text(_wrap_caption(cap, wrap_key), encoding="utf-8")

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
            f"[0:v]{_normalize_filter(W, H, timing.get('zoomPercent'), timing.get('speed'))}[v]",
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

    # 2분할 비교는 클립을 좌우 카드로 합성해 base 를 따로 만듭니다.
    if template == "split_compare":
        log("2분할 비교 레이아웃으로 컷을 만듭니다…")
        split_segs = _render_split_segments(ff, spec, captions, work, log, prog, W, H)
        if split_segs:
            list_file.write_text(
                "\n".join(f"file 'clips/{p.name}'" for p in split_segs) + "\n", encoding="utf-8"
            )
            _run([ff, "-y", "-f", "concat", "-safe", "0", "-i", "concat.txt", "-c", "copy", str(base)], log, cwd=work)
            prog(62)

    total = _probe_duration(base)
    if not total or total <= 0:
        total = max(1.0, len(captions) * 2.5)
    log(f"전체 길이 {total:.1f}초 · 자막 {len(captions)}컷")

    # 자막
    font_b = font_path(bold=True)
    font_r = font_path(bold=False) or font_b
    if not font_r:
        log("한글 폰트를 찾지 못해 자막 없이 렌더합니다. REELS_FONT 환경변수로 폰트 경로를 지정할 수 있어요.")
    seg = total / len(captions)
    filters: List[str] = []
    if template == "title_hook":
        hold = float(timing.get("hookDurationMs") or 0) / 1000.0
        if hold <= 0 or hold > total:
            hold = total
        hook_ass = None
        if _font_filters_has(ff, "ass"):
            hook_ass = _write_hook_ass(work, spec, W, H, total, font_b, font_r)
        else:
            log("이 ffmpeg 빌드에는 libass(ass 필터)가 없어 훅 타이틀을 drawtext 로 대신 그립니다.")
        if hook_ass:
            log(f"훅 타이틀(뱃지 + 2줄 · 강조 단어 컬러) 굽기: {hook_ass}")
            filters.append("ass=" + hook_ass)
        else:
            fallback = _hook_drawtext_filters(work, spec, W, H, hold, font_b, font_r)
            if fallback:
                filters.extend(fallback)
                log("훅 타이틀을 drawtext 로 그렸습니다(단어별 색 강조는 ASS 전용).")
            else:
                log("훅 타이틀이 비어 있어 본문 자막만 굽습니다.")
    if template == "kitsch_rec":
        filters.extend(_rec_filters(W, H, font_b))
    for i in range(len(captions)):
        start = i * seg
        end = (i + 1) * seg
        filters.extend(_caption_filters(i, start, end, spec, font_r))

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
