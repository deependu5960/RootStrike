from __future__ import annotations
import json
import mimetypes
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse
from .db import Database
from .controller import Controller
from .tools import manager

WEB = Path(__file__).resolve().parents[2] / "frontend"

def create_handler(controller):
    class Handler(BaseHTTPRequestHandler):
        server_version = "ROOTSTRIKE/0.1.0"
        def log_message(self, fmt, *args):
            print("ROOTSTRIKE:", fmt % args)
        def send(self, status, data, content_type="application/json"):
            body = data if isinstance(data, bytes) else (json.dumps(data).encode() if content_type == "application/json" else str(data).encode())
            self.send_response(status); self.send_header("Content-Type",content_type); self.send_header("Content-Length",str(len(body))); self.send_header("Cache-Control","no-store"); self.end_headers(); self.wfile.write(body)
        def body(self):
            size=int(self.headers.get("Content-Length","0"))
            if size>100_000: raise ValueError("Request body too large")
            return json.loads(self.rfile.read(size) or b"{}")
        def do_GET(self):
            path=urlparse(self.path).path
            if path == "/api/health": return self.send(200,{"name":"ROOTSTRIKE","version":"0.1.0","status":"ok"})
            if path == "/api/history": return self.send(200,controller.history())
            if path == "/api/tasks": return self.send(200,controller.tasks())
            if path == "/api/tools": return self.send(200,manager.refresh(controller.db))
            if path == "/api/settings": return self.send(200,controller.get_settings())
            if path.startswith("/api/evidence/"):
                ident=int(path.rsplit("/",1)[1]); row=controller.db.one("SELECT path,sha256,media_type FROM evidence WHERE id=?",(ident,))
                if not row: return self.send(404,{"error":"Evidence not found"})
                return self.send(200,Path(row["path"]).read_bytes(),row["media_type"])
            rel = unquote(path.lstrip("/")) or "index.html"
            file=(WEB / rel).resolve()
            if not file.is_relative_to(WEB.resolve()) or not file.is_file(): return self.send(404,{"error":"Not found"})
            return self.send(200,file.read_bytes(),mimetypes.guess_type(file.name)[0] or "application/octet-stream")
        def do_POST(self):
            try:
                data=self.body(); path=urlparse(self.path).path
                if path == "/api/chat": return self.send(200,controller.respond(str(data.get("message",""))[:10000]))
                if path == "/api/conversations": return self.send(201,{"id":controller.new_conversation()})
                if path == "/api/settings": return self.send(200,controller.save_settings(data))
                if path == "/api/tools/refresh": return self.send(200,manager.refresh(controller.db))
                if path == "/api/tools/enable":
                    name=data.get("name")
                    cur=controller.db.conn.execute("UPDATE tool_registry SET enabled=? WHERE name=? AND installed=1",(int(bool(data.get("enabled"))),name)); controller.db.conn.commit()
                    if not cur.rowcount: return self.send(400,{"error":"Tool unavailable; install it and refresh tools first."})
                    return self.send(200,{"ok":True})
                if path.startswith("/api/assessments/") and path.endswith("/approve"):
                    ident=int(path.split("/")[3]); return self.send(202,controller.approve(ident))
                if path.startswith("/api/executions/") and path.endswith("/cancel"):
                    ident=int(path.split("/")[3]); return self.send(200,controller.cancel(ident))
                if path == "/api/shutdown":
                    controller.shutdown()
                    threading.Thread(target=lambda: (time.sleep(0.2),self.server.shutdown()),daemon=True).start()
                    return self.send(200,{"status":"shutting_down"})
                return self.send(404,{"error":"Not found"})
            except (ValueError,TypeError,json.JSONDecodeError) as exc: return self.send(400,{"error":str(exc)})
            except Exception as exc: return self.send(500,{"error":str(exc)})
    return Handler

def main():
    host=os.environ.get("ROOTSTRIKE_HOST","127.0.0.1")
    port=int(os.environ.get("ROOTSTRIKE_PORT","8765"))
    db=Database(); controller=Controller(db)
    httpd=ThreadingHTTPServer((host,port),create_handler(controller))
    print(f"ROOTSTRIKE listening on http://{host}:{port}")
    try: httpd.serve_forever()
    except KeyboardInterrupt: pass
    finally: httpd.server_close(); db.conn.close()

if __name__ == "__main__": main()
