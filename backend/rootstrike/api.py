"""FastAPI service owned by the ROOTSTRIKE desktop process."""
from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import BackgroundTasks, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, PlainTextResponse, StreamingResponse

from .controller import Controller
from .db import Database
from .providers import ProviderError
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

    @app.get("/api/workflow/overview")
    def workflow_overview():
        return agent.workflow_overview()

    @app.get("/api/assessments/{assessment_id}/workflow")
    def assessment_workflow(assessment_id: int):
        try:
            return agent.workflow_snapshot(assessment_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/assessments/{assessment_id}/report")
    def assessment_report(assessment_id: int):
        row = database.one("SELECT content,report_json,generated_by,created_at FROM assessment_reports WHERE assessment_id=?", (assessment_id,))
        if not row:
            raise HTTPException(status_code=404, detail="Assessment report is not available yet")
        return PlainTextResponse(row["content"], headers={"Content-Disposition": f'attachment; filename="ROOTSTRIKE_assessment_{assessment_id}.md"', "X-Report-Generated-By": row["generated_by"]})

    @app.get("/api/events/stream")
    async def workflow_event_stream(request: Request, assessment_id: int | None = None, after_id: int = 0):
        header_cursor = request.headers.get("last-event-id")
        if header_cursor and header_cursor.isdigit():
            after_id = max(after_id, int(header_cursor))

        async def events():
            cursor = after_id
            while not await request.is_disconnected():
                rows = await asyncio.to_thread(agent.workflow_events, assessment_id, cursor, 200)
                if rows:
                    for row in rows:
                        cursor = row["id"]
                        yield f"id: {cursor}\nevent: {row['event_type']}\ndata: {json.dumps(row, separators=(',', ':'))}\n\n"
                else:
                    yield ": keep-alive\n\n"
                    await asyncio.sleep(0.6)

        return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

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
        try:
            return agent.respond(str(payload.get("message", ""))[:10000])
        except ProviderError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.post("/api/chat/stream")
    def chat_stream(payload: dict):
        text = str(payload.get("message", ""))[:10000]
        stream_id = str(payload.get("stream_id", ""))[:100]

        def encode_events():
            for item in agent.stream_response(text, stream_id or None):
                yield f"event: {item['event']}\ndata: {json.dumps(item['data'], separators=(',', ':'))}\n\n"

        return StreamingResponse(encode_events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    @app.post("/api/chat/stream/{stream_id}/cancel")
    def cancel_chat_stream(stream_id: str):
        try:
            return agent.cancel_chat_stream(stream_id)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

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
        except ProviderError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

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


