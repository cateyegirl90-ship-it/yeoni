# 윈도우 PC 브릿지 (릴스 스튜디오 1단계 엔진)

폰/아이패드의 **릴스 스튜디오** 웹앱이 보낸 클립과 편집 스펙을 받아
이 PC의 **캡컷 자동화**(없으면 **ffmpeg**)로 9:16 mp4를 만들어 돌려주는 작은 서버입니다.

```
폰(PWA)  ──클립+spec──▶  PC 브릿지(FastAPI)  ──▶  캡컷 자동화 또는 ffmpeg  ──▶  output.mp4
   ▲                                                                              │
   └────────────────────────  진행률·로그·mp4 다운로드  ◀────────────────────────┘
```

## 30초 시작

1. 이 `bridge` 폴더를 PC에 복사(또는 저장소에서 sparse clone)
2. `start_bridge.bat` 더블클릭
3. 콘솔에 나오는 두 줄을 폰 앱의 **PC 연결** 탭에 붙여넣기

```
BRIDGE URL   : https://xxxx-xxxx.trycloudflare.com
BRIDGE TOKEN : 8xJ...
```

> 처음 실행하면 `.venv` 생성과 패키지 설치로 1~2분 걸립니다.
> `cloudflared` 가 없으면 설치 명령을 안내합니다: `winget install --id Cloudflare.cloudflared`

## 폴더 구성

| 파일 | 역할 |
|---|---|
| `server.py` | FastAPI 브릿지 서버 (인증·업로드·작업 큐·다운로드) |
| `capcut_worker.py` | 렌더 워커. 캡컷 어댑터 호출 + ffmpeg 폴백 |
| `capcut_adapter.example.py` | 기존 캡컷 자동화를 잇는 예시 (→ `capcut_adapter.py`) |
| `tunnel.py` | cloudflared 퀵 터널을 열고 https 주소·토큰을 크게 출력 |
| `start_bridge.bat` | 윈도우 원클릭 실행 (venv·패키지·서버·터널) |
| `requirements.txt` | `fastapi`, `uvicorn[standard]`, `python-multipart` |
| `CLAUDE_CODE_PROMPT.md` | 클로드코드에 붙여넣는 프롬프트 |
| `jobs/<id>/` | 작업별 클립·spec.json·output.mp4 (실행 후 자동 생성) |

## API

인증: `Authorization: Bearer <BRIDGE_TOKEN>` (다운로드만 `?token=` 도 허용)

| 메서드 | 경로 | 설명 |
|---|---|---|
| GET | `/health` | 상태·엔진·ffmpeg/캡컷 유무 (인증 불필요) |
| POST | `/api/jobs` | multipart: `spec`(JSON 문자열) + `clips`(파일 여러 개) → 202 |
| GET | `/api/jobs` | 최근 작업 목록 |
| GET | `/api/jobs/{id}` | 상태(`queued`/`running`/`done`/`failed`), `progress`(0~100), `logs` |
| GET | `/api/jobs/{id}/download` | 완성 mp4 |
| POST | `/api/jobs/{id}/rerun` | 같은 재료로 새 작업 |
| DELETE | `/api/jobs/{id}` | 작업 폴더 삭제 |

### spec 예시

```json
{
  "app": "reels-studio",
  "version": 1,
  "title": "속눈썹펌 3주 차",
  "script": "3주 차 후기…",
  "captions": ["속눈썹펌 3주 차", "아침 5분이 2분으로"],
  "style": { "preset": "ohora", "position": "top", "weight": 520, "stroke": false, "badge": false },
  "ratio": "9:16",
  "resolution": { "width": 1080, "height": 1920 },
  "captionDurationMs": 2500,
  "clips": [{ "index": 0, "name": "clip1", "kind": "video", "hasFile": true }]
}
```

`style.preset` 은 화면과 같은 세 가지: `ohora`(상단 흰 산세리프) · `bold`(굵은 흰색+검정 외곽선) · `lavender`(라벤더 뱃지).

## 엔진 선택 (`BRIDGE_MODE`)

| 값 | 동작 |
|---|---|
| `auto` (기본) | `capcut_adapter.py` 의 `make_reel` 이 있으면 캡컷, 없으면 ffmpeg, 둘 다 없으면 검사만 |
| `capcut` | 캡컷 어댑터만 사용 (실패하면 작업 실패로 기록) |
| `ffmpeg` | ffmpeg 로만 렌더 (캡컷 없이도 mp4 생성) |
| `validate` | 렌더 없이 입력 검사·안내만 |

`.env` 에서 바꿉니다: `BRIDGE_MODE=ffmpeg`

## 캡컷 자동화 연결

`capcut_adapter.example.py` 를 `capcut_adapter.py` 로 복사하고 `make_reel` 안에서
기존 스크립트를 호출하면 끝입니다.

```python
def make_reel(job_dir, spec, out_path, log=print):
    import capcut_auto                     # 이미 쓰던 자동화
    clips = sorted((job_dir / "clips").glob("*"))
    capcut_auto.build(clips=clips, captions=spec["captions"], out=str(out_path), log=log)
    return out_path
```

기존 코드가 없어도 됩니다. ffmpeg 가 있으면 브릿지가 직접 9:16으로 자르고 자막까지 구워서 mp4를 만듭니다.

## 문제 해결

| 증상 | 원인 / 해결 |
|---|---|
| 폰에서 "응답이 너무 늦어요" | PC 브릿지 창이 닫혔거나 터널이 끊김 → `start_bridge.bat` 다시 실행 |
| "토큰이 맞지 않아요"(401) | `.env` 의 `BRIDGE_TOKEN` 과 앱에 넣은 토큰이 다름. 앱에 다시 복사 |
| 앱에서 연결 자체가 안 됨 | 앱은 `https` 라서 `http://192.168…` 는 브라우저가 막습니다. **터널 https 주소**를 넣으세요 |
| 폰과 PC가 같은 와이파이 | PC를 `http://localhost:8787` 로 직접 열면 http 주소도 쓸 수 있습니다(개발용) |
| 작업이 `failed`, 로그에 `ffmpeg 를 찾지 못했습니다` | `winget install Gyan.FFmpeg` 후 `start_bridge.bat` 재실행 |
| 자막이 네모로 나옴 | 한글 폰트 없음 → `REELS_FONT=C:\Windows\Fonts\malgun.ttf` 지정 |
| 캡컷이 실행되다 멈춤 | 캡컷이 이미 떠 있으면 자동화가 실패할 수 있습니다. 캡컷을 닫고 다시 실행 |
| 첫 요청이 느림 | 첫 실행 시 venv 패키지 설치 + 캡컷 기동 때문. 두 번째부터 빠릅니다 |

## 보안

- `BRIDGE_TOKEN` 은 `.env` 에만 있습니다. **저장소에 올리지 마세요**(`.gitignore` 에 포함).
- 터널 주소는 켤 때마다 바뀝니다. 주소를 아는 사람 + 토큰을 아는 사람만 접근할 수 있습니다.
- 이 브릿지는 이 PC의 캡컷을 실행할 수 있습니다. 토큰을 남에게 주지 마세요.
- 필요 없을 때는 브릿지 창을 닫아 두세요. `jobs/` 폴더는 주기적으로 비워도 됩니다.
