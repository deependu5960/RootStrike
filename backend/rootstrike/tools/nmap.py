from __future__ import annotations
import ipaddress
import json
import shutil
import subprocess
import xml.etree.ElementTree as ET
from .base import Adapter

class Nmap(Adapter):
    name = "nmap"
    description = "Service and version discovery against one explicitly scoped host."
    category = "discovery"
    risk = "high"
    capabilities = ["service-detection", "port-discovery"]
    schema = {"type":"object","properties":{"target":{"type":"string"},"ports":{"type":"string","default":"1-1024"}},"required":["target"]}
    def detect(self):
        path = shutil.which("nmap")
        if not path: return None, None
        try:
            p = subprocess.run([path, "--version"], capture_output=True, text=True, timeout=5, check=False)
            version = next((line.strip() for line in p.stdout.splitlines() if "Nmap version" in line), "unknown")
            return path, version
        except (OSError, subprocess.TimeoutExpired): return path, "unknown"
    def build(self, args, executable):
        target = args.get("target", "")
        try: ipaddress.ip_address(target)
        except ValueError:
            if __import__("re").fullmatch(r"\d{1,3}(?:\.\d{1,3}){3}", target):
                raise ValueError("Target must be a valid single IP address or DNS hostname.")
            if len(target) > 253 or not all(part and len(part) <= 63 and part[0].isalnum() and part[-1].isalnum() and all(c.isalnum() or c == "-" for c in part) for part in target.rstrip(".").split(".")):
                raise ValueError("Target must be a single valid IP address or DNS hostname.")
        ports = str(args.get("ports", "1-1024"))
        if not __import__("re").fullmatch(r"\d+(?:-\d+)?(?:,\d+(?:-\d+)?)*", ports):
            raise ValueError("Ports must be numeric ports/ranges from 1 to 65535.")
        for item in ports.split(","):
            bounds=[int(x) for x in item.split("-")]
            if any(x < 1 or x > 65535 for x in bounds) or (len(bounds)==2 and bounds[0]>bounds[1]):
                raise ValueError("Ports must be numeric ports/ranges from 1 to 65535.")
        return [executable, "-sT", "-sV", "-p", ports, "-oX", "-", "--", target]
    def parse(self, stdout):
        try:
            root = ET.fromstring(stdout)
            hosts = []
            for host in root.findall("host"):
                addresses = [x.get("addr") for x in host.findall("address")]
                ports = [{"port": p.get("portid"), "protocol": p.get("protocol"), "state": (p.find("state").get("state") if p.find("state") is not None else "unknown"), "service": (p.find("service").get("name") if p.find("service") is not None else "unknown")} for p in host.findall("ports/port")]
                hosts.append({"addresses": addresses, "ports": ports})
            return {"hosts": hosts, "host_count": len(hosts)}
        except ET.ParseError:
            return {"error": "Nmap returned malformed XML", "output_excerpt": stdout[:1000]}
