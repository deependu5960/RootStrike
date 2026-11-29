from __future__ import annotations

import json
import shutil
import subprocess
from urllib.parse import urlsplit

from .base import Adapter
from .nmap import Nmap


class Nuclei(Adapter):
    name = "nuclei"
    description = "Bounded template-based vulnerability checks against URLs discovered on the approved host."
    category = "vulnerability_assessment"
    risk = "high"
    capabilities = ["template-scanning", "candidate-findings"]
    schema = {"type": "object", "properties": {"target": {"type": "string"}}, "required": ["target"]}

    def detect(self):
        path = shutil.which("nuclei")
        if not path:
            return None, None
        try:
            result = subprocess.run([path, "-version"], capture_output=True, text=True, timeout=5, check=False)
            text = (result.stdout + "\n" + result.stderr).strip().splitlines()
            version = next((line.strip() for line in text if "nuclei" in line.lower()), None)
            if not version:
                return None, None
            return path, version[:160]
        except (OSError, subprocess.TimeoutExpired):
            return path, "unknown"

    def build(self, args, executable):
        target = str(args.get("target", ""))
        approved_scope = str(args.get("approved_scope", ""))
        parsed = urlsplit(target)
        if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or parsed.password or parsed.fragment or parsed.query:
            raise ValueError("Nuclei requires a discovered HTTP(S) URL without credentials, query parameters, or fragments.")
        Nmap().build({"target": approved_scope or parsed.hostname, "ports": "1"}, "nmap")
        if parsed.hostname.casefold().rstrip(".") != (approved_scope or parsed.hostname).casefold().rstrip("."):
            raise ValueError("Nuclei URL must remain on the approved assessment host.")
        if parsed.port is not None and not 1 <= parsed.port <= 65535:
            raise ValueError("Nuclei URL port is invalid.")
        return [executable, "-u", target, "-jsonl", "-silent", "-no-color", "-omit-raw", "-rate-limit", "5", "-exclude-tags", "dos,intrusive,fuzz", "-duc", "-disable-update-check"]

    def parse(self, stdout):
        findings, errors = [], []
        for line in stdout.splitlines():
            if not line.strip():
                continue
            try:
                row = json.loads(line)
                info = row.get("info") or {}
                matched_at = row.get("matched-at") or row.get("url")
                if matched_at:
                    parsed_match = urlsplit(str(matched_at))
                    matched_at = parsed_match._replace(query="", fragment="").geturl()
                findings.append({"template_id": row.get("template-id") or row.get("templateID"), "name": info.get("name") or matched_at or "Nuclei candidate", "severity": (info.get("severity") or "unknown").lower(), "matched_at": matched_at, "matcher_name": row.get("matcher-name"), "type": row.get("type"), "host": row.get("host"), "description": info.get("description"), "reference": info.get("reference")})
            except (json.JSONDecodeError, AttributeError):
                errors.append(line[:300])
        return {"findings": findings, "finding_count": len(findings), "parse_errors": errors[:10], "classification": "candidate findings; manual verification is required"}
