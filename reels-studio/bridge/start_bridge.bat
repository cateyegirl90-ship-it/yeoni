@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion
cd /d "%~dp0"

echo ================================================================
echo    살롱킥 릴스 스튜디오 · 윈도우 PC 브릿지
echo ================================================================
echo.
echo  이 창이 PC 브릿지를 켭니다. 폰의 릴스 스튜디오와 캡컷을 이어 줍니다.
echo.

REM ── 1. 파이썬 찾기 ─────────────────────────────────────────────
set "PY="
python -c "import sys" >nul 2>nul
if not errorlevel 1 set "PY=python"
if not defined PY (
    py -3 -c "import sys" >nul 2>nul
    if not errorlevel 1 set "PY=py -3"
)
if not defined PY (
    echo [오류] 파이썬을 찾지 못했습니다.
    echo        https://www.python.org/downloads/ 에서 설치하고,
    echo        첫 화면의 "Add python.exe to PATH" 를 꼭 체크해 주세요.
    echo        설치 후 이 파일을 다시 더블클릭하면 됩니다.
    pause
    exit /b 1
)
echo [1/4] 파이썬 확인: !PY!

REM ── 2. 가상환경 ────────────────────────────────────────────────
if not exist ".venv\Scripts\python.exe" (
    echo [2/4] 처음 실행이라 가상환경을 만듭니다. 1분쯤 걸려요...
    !PY! -m venv .venv
    if errorlevel 1 (
        echo [오류] 가상환경을 만들지 못했습니다.
        pause
        exit /b 1
    )
) else (
    echo [2/4] 가상환경 확인 완료
)

REM ── 3. 패키지 ──────────────────────────────────────────────────
echo [3/4] 필요한 패키지를 확인합니다...
".venv\Scripts\python.exe" -m pip install --quiet --disable-pip-version-check -r requirements.txt
if errorlevel 1 (
    echo [오류] 패키지 설치에 실패했습니다. 인터넷 연결을 확인한 뒤 다시 실행해 주세요.
    pause
    exit /b 1
)

REM ── 4. 서버 실행 ───────────────────────────────────────────────
echo [4/4] 브릿지 서버를 켭니다. 새 창에 토큰이 표시됩니다.
start "릴스 스튜디오 브릿지 서버" cmd /k ".venv\Scripts\python.exe server.py"

ping -n 4 127.0.0.1 >nul

echo.
echo ----------------------------------------------------------------
echo  https 터널을 만들고 폰에 넣을 주소를 알려 드립니다.
echo  cloudflared 가 없으면 설치 안내가 나옵니다.
echo ----------------------------------------------------------------
echo.

".venv\Scripts\python.exe" tunnel.py

echo.
echo ----------------------------------------------------------------
echo  터널이 꺼졌습니다. 같은 와이파이에서만 쓸 때는
echo  브릿지 주소에  http://내PC아이피:8787  을 넣어도 됩니다.
echo  아이피 확인: ipconfig  →  IPv4 주소
echo  윈도우 방화벽이 물으면 "허용" 을 눌러 주세요.
echo ----------------------------------------------------------------
pause
