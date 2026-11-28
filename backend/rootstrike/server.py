"""ROOTSTRIKE API process entry point.

HTTP routes and lifecycle wiring live in :mod:`rootstrike.api`; this module only
binds the local service to Uvicorn. The desktop shell starts this module with
``python -m rootstrike.server`` and requests a clean shutdown over the API.
"""
from __future__ import annotations

import os

import uvicorn

from .api import create_app


def main() -> None:
    """Create and run the loopback-only FastAPI service."""
    app = create_app()
    server = uvicorn.Server(
        uvicorn.Config(
            app,
            host=os.environ.get("ROOTSTRIKE_HOST", "127.0.0.1"),
            port=int(os.environ.get("ROOTSTRIKE_PORT", "8765")),
            access_log=False,
            log_level=os.environ.get("ROOTSTRIKE_LOG_LEVEL", "warning"),
        )
    )
    app.state.uvicorn_server = server
    server.run()


if __name__ == "__main__":
    main()
