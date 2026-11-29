from __future__ import annotations
from dataclasses import dataclass
from typing import Any

@dataclass
class ToolResult:
    exit_code: int
    stdout: str
    stderr: str
    parsed: dict[str, Any]

class Adapter:
    name = "base"
    description = ""
    category = "security"
    risk = "high"
    capabilities: list[str] = []
    schema: dict[str, Any] = {"type": "object", "properties": {}, "required": []}
    def detect(self) -> tuple[str | None, str | None]:
        raise NotImplementedError
    def build(self, args: dict[str, Any], executable: str) -> list[str]:
        raise NotImplementedError
    def parse(self, stdout: str) -> dict[str, Any]:
        return {"summary": stdout[:4000]}
