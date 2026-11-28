"""Build the self-contained Linux FastAPI service bundled by Tauri."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
OUTPUT = BACKEND / "dist" / ("rootstrike-backend.exe" if os.name == "nt" else "rootstrike-backend")


def main() -> None:
    command = [
        sys.executable, "-m", "PyInstaller", "--onefile", "--clean", "--noconfirm",
        "--name", "rootstrike-backend", "--paths", str(BACKEND),
        "--distpath", str(BACKEND / "dist"), "--workpath", str(BACKEND / "build"),
        "--specpath", str(BACKEND),
        "--collect-all", "fastapi", "--collect-all", "starlette", "--collect-all", "uvicorn",
        "--collect-all", "pydantic", "--collect-all", "pydantic_core",
        "--copy-metadata", "fastapi", "--copy-metadata", "starlette",
        "--copy-metadata", "uvicorn", "--copy-metadata", "pydantic",
        "--hidden-import", "uvicorn.logging", "--hidden-import", "uvicorn.loops.auto",
        "--hidden-import", "uvicorn.protocols.http.auto", "--hidden-import", "uvicorn.lifespan.on",
        str(BACKEND / "rootstrike" / "desktop.py"),
    ]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    if result.stdout:
        print(result.stdout, end="")
    if result.stderr:
        print(result.stderr, end="", file=sys.stderr)
    if result.returncode:
        detail = (result.stdout + "\n" + result.stderr)[-6000:]
        if os.environ.get("GITHUB_ACTIONS") == "true":
            escaped = detail.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
            print(f"::error file=scripts/build_backend.py,line=1,title=PyInstaller failed::{escaped}")
        raise SystemExit(result.returncode)
    if not OUTPUT.is_file():
        raise SystemExit(f"PyInstaller did not create the backend executable: {OUTPUT}")
    OUTPUT.chmod(OUTPUT.stat().st_mode | 0o111)
    print(f"Built backend executable: {OUTPUT}")


if __name__ == "__main__":
    main()
