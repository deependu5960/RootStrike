"""Build the self-contained Linux FastAPI service bundled by Tauri."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
OUTPUT = BACKEND / "dist" / "rootstrike-backend"


def main() -> None:
    command = [
        sys.executable, "-m", "PyInstaller", "--onefile", "--clean", "--noconfirm",
        "--name", "rootstrike-backend", "--paths", str(BACKEND),
        "--collect-all", "fastapi", "--collect-all", "starlette", "--collect-all", "uvicorn",
        "--collect-all", "pydantic", "--collect-all", "pydantic_core",
        "--copy-metadata", "fastapi", "--copy-metadata", "starlette",
        "--copy-metadata", "uvicorn", "--copy-metadata", "pydantic",
        "--hidden-import", "uvicorn.logging", "--hidden-import", "uvicorn.loops.auto",
        "--hidden-import", "uvicorn.protocols.http.auto", "--hidden-import", "uvicorn.lifespan.on",
        str(BACKEND / "rootstrike" / "desktop.py"),
    ]
    subprocess.run(command, cwd=ROOT, check=True)
    if not OUTPUT.is_file():
        raise SystemExit(f"PyInstaller did not create the backend executable: {OUTPUT}")
    OUTPUT.chmod(OUTPUT.stat().st_mode | 0o111)
    print(f"Built Linux backend: {OUTPUT}")


if __name__ == "__main__":
    main()
