# 클로드코드에 붙여넣는 프롬프트 (윈도우 PC)

폰의 릴스 스튜디오 → **PC 연결** 탭의 `📋 클로드코드 프롬프트 복사` 버튼을 누르면
아래 내용이 그대로 복사됩니다. 윈도우 PC의 클로드코드(또는 터미널)에 붙여넣으면
브릿지 설치 → 기존 캡컷 자동화 연결 → 터널 실행까지 진행합니다.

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
  - spec 에는 captions(컷별 자막 배열), style(프리셋 이름 ohora|bold|lavender + position/weight/stroke/badge), ratio "9:16", resolution 1080x1920 이 들어 있어.
  - 완성된 mp4는 job_dir/output.mp4 로 저장해 줘.
- 기존 스크립트를 고칠 때는 원본을 먼저 백업하고, 내 프로젝트 파일은 지우지 마.
- 연결할 스크립트가 없으면 그대로 두고, 브릿지가 ffmpeg 폴백으로 렌더링하게 해 둬(자동 선택).

## 3. 실행
- start_bridge.bat 을 실행해(파이썬이 없으면 안내에 따라 설치).
- 서버는 8787 포트, .env 의 BRIDGE_TOKEN 으로 인증해.
- https 주소가 필요해. cloudflared 가 있으면: cloudflared tunnel --url http://localhost:8787
  없으면 winget install --id Cloudflare.cloudflared 로 설치를 제안하고 설치 후 다시 실행해.
- CORS 는 https://cateyegirl90-ship-it.github.io 에서 오는 요청을 허용해 둬.

## 4. 확인하고 나에게 알려주기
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
(자막 굽기까지 ffmpeg가 처리합니다.)
