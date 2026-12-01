"""
릴스 스튜디오 · 클라우드플레어 퀵 터널 도우미
============================================
로컬 브릿지(127.0.0.1:8787)를 https 주소로 열어 줍니다.
폰 앱은 https 로 떠 있어서 http://192.168... 주소로는 연결이 막히기 때문에,
밖에서 접속할 때는 이 https 주소를 씁니다.

    python tunnel.py            (start_bridge.bat 이 자동 실행)

처음 실행하면 cloudflared 설치를 안내합니다.
    winget install --id Cloudflare.cloudflared
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LOCAL = "http://localhost:%s" % os.environ.get("PORT", "8787")
URL_RE = re.compile(r"https://[a-z0-9][a-z0-9-]*\.trycloudflare\.com")


def find_cloudflared() -> str | None:
    p = shutil.which("cloudflared")
    if p:
        return p
    for cand in (
        ROOT / "tools" / "cloudflared.exe",
        Path(os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Links\cloudflared.exe")),
        Path(r"C:\Program Files (x86)\cloudflared\cloudflared.exe"),
        Path("/opt/homebrew/bin/cloudflared"),
        Path("/usr/local/bin/cloudflared"),
    ):
        if cand.is_file():
            return str(cand)
    return None


def banner(url: str) -> None:
    token = ""
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.startswith("BRIDGE_TOKEN="):
                token = line.split("=", 1)[1].strip()
    (ROOT / "bridge_url.txt").write_text(url + "\n", encoding="utf-8")
    print()
    print("=" * 64)
    print("  폰의 릴스 스튜디오 → PC 연결 탭에 아래 두 줄을 넣으세요")
    print("=" * 64)
    print(f"  BRIDGE URL   : {url}")
    print(f"  BRIDGE TOKEN : {token or '(start_bridge 콘솔의 토큰을 확인하세요)'}")
    print("=" * 64)
    print("  이 창을 닫으면 터널이 끊깁니다. 주소는 켤 때마다 바뀝니다.")
    print()


def main() -> int:
    exe = find_cloudflared()
    if not exe:
        print("[tunnel] cloudflared 를 찾지 못했습니다.")
        print("         PowerShell(관리자)에서 아래를 실행한 뒤 다시 켜 주세요:")
        print("         winget install --id Cloudflare.cloudflared")
        print("         (또는 같은 폴더 tools\\cloudflared.exe 에 넣어 두세요)")
        print()
        print("[tunnel] 지금은 로컬 주소로만 쓸 수 있습니다:", LOCAL)
        return 1

    print(f"[tunnel] cloudflared: {exe}")
    print(f"[tunnel] {LOCAL} → https 주소를 만드는 중… (10초쯤 걸립니다)")

    proc = subprocess.Popen(
        [exe, "tunnel", "--url", LOCAL, "--no-autoupdate"],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="ignore",
        bufsize=1,
    )
    shown = False
    assert proc.stdout is not None
    for line in proc.stdout:
        line = line.rstrip()
        if line:
            print("  " + line[:160])
        m = URL_RE.search(line)
        if m and not shown:
            shown = True
            banner(m.group(0))
    if not shown:
        print("[tunnel] 주소를 읽지 못했습니다. 위 로그의 https://….trycloudflare.com 을 직접 복사해 주세요.")
    return proc.wait()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\n[tunnel] 종료합니다.")
