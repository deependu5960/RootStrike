"""SQLite persistence and additive schema migrations."""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from pathlib import Path
from typing import Any


def data_dir() -> Path:
    override = os.environ.get("ROOTSTRIKE_DATA_DIR")
    if override:
        path = Path(override).expanduser()
    elif os.name == "nt":
        path = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "ROOTSTRIKE"
    else:
        path = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "rootstrike"
    path.mkdir(parents=True, exist_ok=True)
    return path


class Database:
    def __init__(self, path: Path | None = None):
        self.path = path or data_dir() / "rootstrike.sqlite3"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.migrate()

    def migrate(self) -> None:
        self.conn.executescript("""
        CREATE TABLE IF NOT EXISTS schema_migrations(version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS conversations(id INTEGER PRIMARY KEY, title TEXT NOT NULL DEFAULT 'New conversation', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY, conversation_id INTEGER NOT NULL REFERENCES conversations(id), role TEXT NOT NULL, content TEXT NOT NULL, kind TEXT NOT NULL DEFAULT 'chat', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS assessments(id INTEGER PRIMARY KEY, conversation_id INTEGER NOT NULL REFERENCES conversations(id), objective TEXT NOT NULL, target TEXT NOT NULL, status TEXT NOT NULL, plan_json TEXT NOT NULL DEFAULT '[]', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS tasks(id INTEGER PRIMARY KEY, assessment_id INTEGER NOT NULL REFERENCES assessments(id), objective TEXT NOT NULL, status TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS task_dependencies(task_id INTEGER NOT NULL REFERENCES tasks(id), depends_on_task_id INTEGER NOT NULL REFERENCES tasks(id), PRIMARY KEY(task_id,depends_on_task_id));
        CREATE TABLE IF NOT EXISTS tool_registry(name TEXT PRIMARY KEY, description TEXT NOT NULL, category TEXT NOT NULL, executable TEXT, adapter TEXT NOT NULL, input_schema TEXT NOT NULL, output_format TEXT NOT NULL, risk TEXT NOT NULL, capabilities TEXT NOT NULL, installed INTEGER NOT NULL DEFAULT 0, enabled INTEGER NOT NULL DEFAULT 0, checked_at TEXT);
        CREATE TABLE IF NOT EXISTS executions(id INTEGER PRIMARY KEY, task_id INTEGER NOT NULL REFERENCES tasks(id), tool_name TEXT NOT NULL, arguments_json TEXT NOT NULL, status TEXT NOT NULL, started_at TEXT, finished_at TEXT, exit_code INTEGER, stdout TEXT, stderr TEXT, parsed_json TEXT, error TEXT, retry_count INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS evidence(id INTEGER PRIMARY KEY, execution_id INTEGER NOT NULL REFERENCES executions(id), path TEXT NOT NULL, sha256 TEXT NOT NULL, media_type TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
        INSERT OR IGNORE INTO schema_migrations(version) VALUES(1);
        CREATE TABLE IF NOT EXISTS workflow_nodes(id TEXT PRIMARY KEY, assessment_id INTEGER NOT NULL REFERENCES assessments(id) ON DELETE CASCADE, kind TEXT NOT NULL, label TEXT NOT NULL, phase TEXT NOT NULL, status TEXT NOT NULL, tool_name TEXT, operation TEXT, target TEXT, description TEXT NOT NULL DEFAULT '', arguments_json TEXT, started_at TEXT, finished_at TEXT, result_json TEXT, stdout TEXT, stderr TEXT, execution_id INTEGER REFERENCES executions(id), error TEXT, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS workflow_edges(id INTEGER PRIMARY KEY, assessment_id INTEGER NOT NULL REFERENCES assessments(id) ON DELETE CASCADE, source_id TEXT NOT NULL REFERENCES workflow_nodes(id) ON DELETE CASCADE, target_id TEXT NOT NULL REFERENCES workflow_nodes(id) ON DELETE CASCADE, relation TEXT NOT NULL DEFAULT 'depends_on', UNIQUE(source_id,target_id,relation));
        CREATE TABLE IF NOT EXISTS workflow_events(id INTEGER PRIMARY KEY AUTOINCREMENT, assessment_id INTEGER NOT NULL REFERENCES assessments(id) ON DELETE CASCADE, event_type TEXT NOT NULL, node_id TEXT, payload_json TEXT NOT NULL DEFAULT '{}', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        CREATE INDEX IF NOT EXISTS workflow_events_assessment_id_idx ON workflow_events(assessment_id,id);
        INSERT OR IGNORE INTO schema_migrations(version) VALUES(2);
        CREATE TABLE IF NOT EXISTS findings(id INTEGER PRIMARY KEY, assessment_id INTEGER NOT NULL REFERENCES assessments(id) ON DELETE CASCADE, execution_id INTEGER REFERENCES executions(id), workflow_node_id TEXT, title TEXT NOT NULL, severity TEXT NOT NULL, matched_at TEXT, verification_status TEXT NOT NULL DEFAULT 'candidate', data_json TEXT NOT NULL DEFAULT '{}', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        CREATE INDEX IF NOT EXISTS findings_assessment_id_idx ON findings(assessment_id,id);
        CREATE TABLE IF NOT EXISTS assessment_reports(assessment_id INTEGER PRIMARY KEY REFERENCES assessments(id) ON DELETE CASCADE, content TEXT NOT NULL, report_json TEXT NOT NULL, generated_by TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        INSERT OR IGNORE INTO schema_migrations(version) VALUES(3);
        """)
        self.conn.commit()

    def query(self, sql: str, args: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        return [dict(row) for row in self.conn.execute(sql, args).fetchall()]

    def one(self, sql: str, args: tuple[Any, ...] = ()) -> dict[str, Any] | None:
        row = self.conn.execute(sql, args).fetchone()
        return dict(row) if row else None

    def setting(self, key: str, default: Any = None) -> Any:
        row = self.one("SELECT value FROM settings WHERE key=?", (key,))
        if not row:
            return default
        try:
            return json.loads(row["value"])
        except json.JSONDecodeError:
            return row["value"]

    def set_setting(self, key: str, value: Any) -> None:
        self.conn.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, json.dumps(value)))
        self.conn.commit()

    def save_evidence(self, execution_id: int, body: bytes) -> dict[str, Any]:
        folder = data_dir() / "evidence"
        folder.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256(body).hexdigest()
        path = folder / f"execution-{execution_id}-{digest[:12]}.txt"
        path.write_bytes(body)
        self.conn.execute("INSERT INTO evidence(execution_id,path,sha256,media_type) VALUES(?,?,?,?)", (execution_id, str(path), digest, "text/plain"))
        self.conn.commit()
        return {"path": str(path), "sha256": digest}
