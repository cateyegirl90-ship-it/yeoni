# 클로드코드에 붙여넣는 프롬프트 (윈도우 PC)

폰의 릴스 스튜디오 → **PC 연결** 탭의 `📋 클로드코드 프롬프트 복사` 버튼을 누르면
아래 내용이 그대로 복사됩니다. 윈도우 PC의 클로드코드(또는 터미널)에 붙여넣으면
브릿지 설치 → 기존 캡컷 자동화 연결 → 터널 실행까지 진행합니다.

> 이 파일의 프롬프트 블록은 `assets/app.js` 의 `PROMPT` 배열에서 자동으로 뽑아 씁니다.
> 문구를 고칠 때는 `assets/app.js` 를 먼저 고치고 이 파일을 다시 생성하세요.
> (v1.2 · 2026-12-02 · 레퍼런스 릴스 3편 제미나이 분석 반영)

```text
지금 내 윈도우 PC에서 작업해 줘. 목표는 폰의 "릴스 스튜디오" 웹앱에서 보낸 편집 요청을, 이 PC에 설치된 캡컷(CapCut)으로 실행해서 mp4로 돌려주는 브릿지 서버를 켜는 거야.

## 1. 브릿지 내려받기
- 작업 폴더를 하나 정해(예: C:\Users\<내계정>\reels-bridge).
- 공개 저장소 https://github.com/cateyegirl90-ship-it/yeoni 에서 reels-studio/bridge/ 폴더만 받아 와.
  (git clone --depth 1 --filter=blob:none --sparse https://github.com/cateyegirl90-ship-it/yeoni.git  후  git sparse-checkout set reels-studio/bridge)
- 필요한 파일: server.py, capcut_worker.py, requirements.txt, start_bridge.bat, README.md

## 2. 이 PC의 기존 캡컷 자동화 찾기
- 사용자 폴더 아래에서 캡컷 자동화 코드를 찾아줘. 검색 대상: *.py *.pyw *.ps1 *.bat *.ahk
  키워드: capcut, 캡컷, jianying, pyJianYingDraft, uiautomation, draft_content, CapCut
- 찾은 스크립트가 있으면 bridge/capcut_worker.py 의 CAPCUT 어댑터 부분에 연결해 줘.
  호출 규약은 run_capcut_job(job_dir, spec, log_cb) 하나야.
  - job_dir 안에 clips/ (업로드된 세로 클립들) 와 spec.json 이 있어.
  - spec 에는 captions(컷별 자막 배열), style(프리셋 이름 ohora|bold|lavender + position/weight/stroke/badge), template(title_hook|kitsch_rec|split_compare), hook({badge,title,highlightColor}), splitLabels({left,right}), timing({captionDurationMs,hookDurationMs,zoomPercent,speed}), mix({bgmVolumeDb,sfxCount,outroSec}), ratio "9:16", resolution 1080x1920 이 들어 있어.
  - 완성된 mp4는 job_dir/output.mp4 로 저장해 줘.
- 기존 스크립트를 고칠 때는 원본을 먼저 백업하고, 내 프로젝트 파일은 지우지 마.
- 연결할 스크립트가 없으면 그대로 두고, 브릿지가 ffmpeg 폴백으로 렌더링하게 해 둬(자동 선택).

## 3. 편집 공식 (레퍼런스 릴스 3편 분석값 · 캡컷 초안에 그대로 적용)
- spec.template 로 인트로/화면 구성을 나눠.
  · title_hook: 상단에 작은 뱃지(hook.badge) + 2줄 훅 타이틀(hook.title, hook.highlightColor 로 *강조* 단어만 색) — spec.timing.hookDurationMs(기본 3.5초) 동안 유지하고 그 뒤엔 페이드아웃. 본문 자막은 화면 중앙 56% 지점.
  · kitsch_rec: 첫 1.5초만 캠코더 프레임(네 모서리 브래킷 + 라벤더 REC 뱃지 + 타임코드 00:00:SS:FF). 자막은 라벤더 글씨 + 흰/검정 이중 외곽선.
  · split_compare: 다크 도트 배경 위 좌우 2분할 카드(왼쪽=홀수 클립, 오른쪽=짝수 클립, 위에 splitLabels.left/right 탭). 자막은 하단 76% 반투명 검정 박스 + 라벤더 글씨.
- 템포: 컷 평균 3.2초, 첫 3초에 2컷(훅 → 바로 전환). 클립 배속 spec.timing.speed(기본 1.15x), 컷마다 spec.timing.zoomPercent(기본 108%) 줌인. 자막 1장 당 spec.timing.captionDurationMs(기본 1.8초), 한 줄 11자(1080 기준 64px).
- 자막 규칙: 1~2줄, 흰색 글씨 + 검은 외곽선(또는 반투명 검정 박스). 한 문장에서 색을 바꾸는 단어는 1~2개(중요 명사·숫자)만.
- 오디오: BGM 은 나레이션보다 mix.bgmVolumeDb(-20dB) 낮게 덕킹. 효과음은 35~45초 기준 mix.sfxCount(14개) — 컷 전환·카드 등장·강조 지점에만.
- 마무리: 마지막 mix.outroSec(3~5초)는 CTA(댓글 키워드·저장·팔로우)와 로고 여백으로.
- 이건 '있으면 좋은 것'이 아니라 초안 기본값이야. 캡컷에서 이미 같은 값을 쓰고 있으면 그대로 두고, 다른 값이면 spec 값을 우선해.

## 4. 실행
- start_bridge.bat 을 실행해(파이썬이 없으면 안내에 따라 설치).
- 서버는 8787 포트, .env 의 BRIDGE_TOKEN 으로 인증해.
- https 주소가 필요해. cloudflared 가 있으면: cloudflared tunnel --url http://localhost:8787
  없으면 winget install --id Cloudflare.cloudflared 로 설치를 제안하고 설치 후 다시 실행해.
- CORS 는 https://cateyegirl90-ship-it.github.io 에서 오는 요청을 허용해 둬.

## 5. 확인하고 나에게 알려주기
- curl <터널주소>/health 가 {"ok":true,...} 를 돌려주는지 확인.
- 샘플 작업 1건을 만들어 POST /api/jobs 로 자막 스펙을 보내고, GET /api/jobs/{id} 가 done 이 되며 /download 로 mp4가 받아지는지 확인.
- 마지막에 아래 두 줄을 그대로 출력해 줘. 내가 폰 앱에 붙여넣을 거야.
  BRIDGE URL: https://....trycloudflare.com
  BRIDGE TOKEN: <자동 생성된 토큰>

## 주의
- 토큰과 터널 주소를 외부에 공개하지 말고, 터널 주소가 바뀌면 새 주소를 알려줘.
- 캡컷 자동화가 실패하면 server.py 콘솔 로그와 jobs/<id>/job.json 을 보고 원인을 알려줘.
```

## 클로드코드가 하는 일 (요약)

1. `bridge/` 폴더를 내려받아 `pip install -r requirements.txt`
2. 이 PC의 캡컷 자동화 스크립트를 찾아 `capcut_adapter.py` 의 `make_reel` 에 연결
3. `start_bridge.bat` 으로 서버(8787) + 클라우드플레어 터널 실행
4. `BRIDGE URL` 과 `BRIDGE TOKEN` 두 줄을 출력 → 폰 앱에 붙여넣기

캡컷 자동화가 없거나 연결이 어려우면 ffmpeg 폴백으로도 mp4가 나옵니다.
(훅 타이틀·REC 프레임·2분할 레이아웃·자막 굽기까지 ffmpeg가 처리합니다.)
