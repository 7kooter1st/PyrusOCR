"""Probe model readiness without importing the application or CUDA."""
import json
import sys
import urllib.request

try:
    with urllib.request.urlopen("http://127.0.0.1:8000/ready", timeout=3) as response:
        ready = response.status == 200 and json.load(response).get("status") == "ready"
except Exception:
    ready = False
sys.exit(0 if ready else 1)
