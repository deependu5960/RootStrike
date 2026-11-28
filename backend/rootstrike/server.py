"""FastAPI service owned by the ROOTSTRIKE desktop process."""
from __future__ import annotations

import os
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import BackgroundTasks, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from .controller import Controller
from .db import Database
from .tools import manager

ALLOWED_ORIGINS = [
    "tauri://localhost",
    "http://tauri.localhost",
    "https://tauri.localhost",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
]


def create_app(db: Database | None = None, controller: Controller | None = None) -> FastAPI:
    database = db or Database()
    agent = controller or Controller(database)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        yield
        agent.shutdown()
        database.conn.close()

    app = FastAPI(title="ROOTSTRIKE", version="0.1.0", lifespan=lifespan)
    app.state.database = database
    app.state.controller = agent
    app.state.uvicorn_server = None
    app.add_middleware(
        CORSMiddleware,
        allow_origins=ALLOWED_ORIGINS,
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type"],
    )

    @app.get("/api/health")
    def health():
        return {"name": "ROOTSTRIKE", "version": "0.1.0", "status": "ok"}

    @app.get("/api/history")
    def history():
        return agent.history()

    @app.get("/api/tasks")
    def tasks():
        return agent.tasks()

    @app.get("/api/tools")
    def tools():
        return manager.refresh(database)

    @app.get("/api/settings")
    def settings():
        return agent.get_settings()

    @app.get("/api/evidence/{evidence_id}")
    def evidence(evidence_id: int):
        row = database.one("SELECT path,media_type FROM evidence WHERE id=?", (evidence_id,))
        if not row or not Path(row["path"]).is_file():
            raise HTTPException(status_code=404, detail="Evidence not found")
        return FileResponse(row["path"], media_type=row["media_type"], filename=Path(row["path"]).name)

    @app.post("/api/chat")
    def chat(payload: dict):
        return agent.respond(str(payload.get("message", ""))[:10000])

    @app.post("/api/conversations", status_code=201)
    def new_conversation():
        return {"id": agent.new_conversation()}

    @app.post("/api/settings")
    def save_settings(payload: dict):
        try:
            return agent.save_settings(payload)
        except (ValueError, TypeError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/tools/refresh")
    def refresh_tools():
        return manager.refresh(database)

    @app.post("/api/tools/enable")
    def enable_tool(payload: dict):
        name = payload.get("name")
        cursor = database.conn.execute(
            "UPDATE tool_registry SET enabled=? WHERE name=? AND installed=1",
            (int(bool(payload.get("enabled"))), name),
        )
        database.conn.commit()
        if not cursor.rowcount:
            raise HTTPException(status_code=400, detail="Tool unavailable; install it and refresh tools first.")
        return {"ok": True}

    @app.post("/api/assessments/{assessment_id}/approve", status_code=202)
    def approve(assessment_id: int):
        try:
            return agent.approve(assessment_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/executions/{execution_id}/cancel")
    def cancel(execution_id: int):
        try:
            return agent.cancel(execution_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/shutdown")
    def shutdown(request: Request, background_tasks: BackgroundTasks):
        agent.shutdown()

        def stop_uvicorn():
            server = request.app.state.uvicorn_server
            if server is not None:
                server.should_exit = True

        background_tasks.add_task(stop_uvicorn)
        return {"status": "shutting_down"}

    return app


app = create_app()


def main() -> None:
    import uvicorn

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
