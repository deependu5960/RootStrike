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
        "--copy-metadata", "langchain-core", "--copy-metadata", "langchain-deepseek",
        "--copy-metadata", "langchain-google-genai", "--copy-metadata", "langchain-anthropic",
        "--copy-metadata", "langchain-openai",
        "--hidden-import", "uvicorn.logging", "--hidden-import", "uvicorn.loops.auto",
        "--hidden-import", "uvicorn.protocols.http.auto", "--hidden-import", "uvicorn.lifespan.on",
        "--hidden-import", "langchain_deepseek", "--hidden-import", "langchain_google_genai",
        "--hidden-import", "langchain_anthropic", "--hidden-import", "langchain_openai",
        str(BACKEND / "rootstrike" / "desktop.py"),
    ]
    # Keep the build log visible in local runs and in Actions so a slow
    # dependency analysis is distinguishable from a stalled packaging step.
    result = subprocess.run(command, cwd=ROOT)
    if result.returncode:
        if os.environ.get("GITHUB_ACTIONS") == "true":
            print("::error file=scripts/build_backend.py,line=1,title=PyInstaller failed::See the PyInstaller output above.")
        raise SystemExit(result.returncode)
    if not OUTPUT.is_file():
        raise SystemExit(f"PyInstaller did not create the backend executable: {OUTPUT}")
    OUTPUT.chmod(OUTPUT.stat().st_mode | 0o111)
    print(f"Built backend executable: {OUTPUT}")


if __name__ == "__main__":
    main()
