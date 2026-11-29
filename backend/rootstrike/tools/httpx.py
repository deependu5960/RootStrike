from __future__ import annotations

import json
import re
import shutil
import subprocess
from urllib.parse import urlsplit

from .base import Adapter
from .nmap import Nmap


class Httpx(Adapter):
    name = "httpx"
    description = "HTTP probing, status/title collection, and web technology detection for the approved host."
    category = "web_discovery"
    risk = "medium"
    capabilities = ["http-probing", "technology-detection"]
    schema = {"type": "object", "properties": {"target": {"type": "string"}, "ports": {"type": "string"}}, "required": ["target", "ports"]}

    def detect(self):
        path = shutil.which("httpx")
        if not path:
            return None, None
        try:
            result = subprocess.run([path, "-version"], capture_output=True, text=True, timeout=5, check=False)
            text = (result.stdout + "\n" + result.stderr).strip().splitlines()
            version = next((line.strip() for line in text if "httpx version" in line.lower() or "projectdiscovery" in line.lower()), None)
            if not version:
                return None, None
            return path, version[:160]
        except (OSError, subprocess.TimeoutExpired):
            return path, "unknown"

    def build(self, args, executable):
        target = str(args.get("target", ""))
        # Reuse the strict single-host validator; the parser does not add schemes or paths.
        Nmap().build({"target": target, "ports": "1"}, "nmap")
        ports = str(args.get("ports", "80,443"))
        if not re.fullmatch(r"\d+(?:,\d+)*", ports):
            raise ValueError("httpx ports must be a comma-separated list of numeric ports.")
        parsed = [int(port) for port in ports.split(",")]
        if not parsed or any(port < 1 or port > 65535 for port in parsed) or len(set(parsed)) != len(parsed):
            raise ValueError("httpx ports must be unique values from 1 to 65535.")
        return [executable, "-u", target, "-p", ports, "-json", "-silent", "-status-code", "-title", "-tech-detect", "-web-server", "-no-color", "-rl", "5", "-duc"]

    def parse(self, stdout):
        urls, errors = [], []
        for line in stdout.splitlines():
            if not line.strip():
                continue
            try:
                row = json.loads(line)
                url = row.get("url") or row.get("input")
                if not isinstance(url, str):
                    continue
                parsed = urlsplit(url)
                if parsed.scheme not in ("http", "https") or not parsed.hostname:
                    continue
                # URLs can contain credentials in query strings. Keep discovered URL paths only.
                url = parsed._replace(query="", fragment="").geturl()
                urls.append({"url": url, "status_code": row.get("status_code"), "title": row.get("title"), "webserver": row.get("webserver"), "technologies": row.get("tech") or row.get("technologies") or [], "host": row.get("host"), "port": row.get("port")})
            except (json.JSONDecodeError, AttributeError):
                errors.append(line[:300])
        return {"urls": urls, "url_count": len(urls), "parse_errors": errors[:10]}
