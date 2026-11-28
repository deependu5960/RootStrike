from __future__ import annotations
import json
import shutil
import subprocess
from .nmap import Nmap

ADAPTERS = [Nmap()]

def refresh(db):
    result = []
    for adapter in ADAPTERS:
        executable, version = adapter.detect()
        row = {"name":adapter.name,"description":adapter.description,"category":adapter.category,"executable":executable,"version":version,"adapter":f"{adapter.__class__.__module__}.{adapter.__class__.__name__}","input_schema":adapter.schema,"output_format":"normalized-json","risk":adapter.risk,"capabilities":["service-detection"],"installed":bool(executable)}
        prior = db.one("SELECT enabled FROM tool_registry WHERE name=?",(adapter.name,))
        row["enabled"] = bool(prior["enabled"]) if prior else bool(executable)
        db.conn.execute("INSERT INTO tool_registry(name,description,category,executable,adapter,input_schema,output_format,risk,capabilities,installed,enabled,checked_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,CURRENT_TIMESTAMP) ON CONFLICT(name) DO UPDATE SET executable=excluded.executable,installed=excluded.installed,checked_at=excluded.checked_at", (row["name"],row["description"],row["category"],executable,row["adapter"],json.dumps(row["input_schema"]),row["output_format"],row["risk"],json.dumps(row["capabilities"]),int(row["installed"]),int(row["enabled"])))
        row["version"] = version
        result.append(row)
    db.conn.commit()
    return result

def adapter(name):
    return next((a for a in ADAPTERS if a.name == name), None)

def install_guidance(name):
    return {"nmap":"Debian/Ubuntu: sudo apt install nmap. Install it yourself, then use Refresh tools. ROOTSTRIKE does not install security tools automatically."}.get(name,"No installation guidance available.")
