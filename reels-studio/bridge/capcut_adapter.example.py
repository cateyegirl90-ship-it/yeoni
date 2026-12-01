"""
캡컷 자동화 연결 예시 (capcut_adapter.example.py)
================================================
이 파일을 `capcut_adapter.py` 로 이름을 바꾸고 `make_reel` 안에서
이 PC에 이미 있는 캡컷 자동화를 호출하세요.

브릿지는 아래 규약만 알면 됩니다.

    make_reel(job_dir, spec, out_path, log) -> Path | None
        job_dir   : 작업 폴더. job_dir/clips/ 에 세로 클립들, spec.json 에 스펙
        spec      : dict — captions(자막 배열), style(프리셋/속성), ratio, resolution
        out_path  : 완성 mp4를 저장할 경로 (job_dir/output.mp4)
        log       : 진행 로그를 남기는 함수 log("메시지")

클로드코드에 프롬프트를 붙여넣으면 이 파일을 자동으로 채워 줍니다.
"""
from __future__ import annotations

import json
from pathlib import Path


def make_reel(job_dir, spec, out_path, log=print):
    job_dir = Path(job_dir)
    out_path = Path(out_path)
    clips = sorted(p for p in (job_dir / "clips").glob("*") if p.is_file())
    captions = [str(c) for c in (spec.get("captions") or [])]
    style = spec.get("style") or {}

    log(f"어댑터 진입 · 클립 {len(clips)}개 · 자막 {len(captions)}컷 · 스타일 {style.get('preset')}")

    # ── 여기서부터 내 PC의 캡컷 자동화를 호출하세요 ──────────────────
    #
    # 예시 A) 캡컷 드래프트를 만들어 캡컷으로 내보내기
    #   import pyJianYingDraft as draft
    #   script = draft.ScriptFile(1080, 1920)
    #   video_track = script.add_track(draft.TrackType.video)
    #   for i, clip in enumerate(clips):
    #       video_track.add_segment(draft.VideoSegment(str(clip), draft.trange(f"{i*2500}ms", "2500ms")))
    #   text_track = script.add_track(draft.TrackType.text)
    #   for i, cap in enumerate(captions):
    #       text_track.add_segment(draft.TextSegment(cap, draft.trange(f"{i*2500}ms", "2500ms")))
    #   script.dump(str(job_dir / "draft"))
    #   export_with_capcut(job_dir / "draft", out_path, log)   # uiautomation 등
    #
    # 예시 B) 이미 만들어 둔 자동화 스크립트 호출
    #   import capcut_auto
    #   capcut_auto.build(clips=clips, captions=captions, style=style,
    #                     out=str(out_path), log=log)
    #
    # 어떤 방식이든 out_path 에 mp4가 생기면 됩니다.

    raise NotImplementedError(
        "capcut_adapter.py 의 make_reel 을 구현하세요. "
        "구현이 없으면 BRIDGE_MODE=auto 가 ffmpeg 폴백으로 렌더합니다."
    )
