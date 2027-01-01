"""Connector transport. Run only inside the local API container. Never redirect auth."""
import base64
from http.client import HTTPConnection
import json
import os
import sys


def main():
    user = os.environ["AUTH_USERNAME"]
    password = os.environ["AUTH_PASSWORD"]
    token = base64.b64encode(f"{user}:{password}".encode()).decode()
    headers = {"Authorization":"Basic " + token, "Content-Type":"application/json"}
    conn = HTTPConnection("127.0.0.1", 8000, timeout=20)
    if sys.argv[1:] == ["tracking"]:
        conn.request("GET", "/gmail/tracking", headers=headers)
    elif sys.argv[1:] == ["sync"]:
        raw = sys.stdin.buffer.read(2000001)
        if not raw or len(raw) > 2000000:
            raise SystemExit("Missing or oversized batch")
        conn.request("POST", "/gmail/sync", body=raw, headers=headers)
    else:
        raise SystemExit("Choose tracking or sync")
    response = conn.getresponse()
    if response.status != 200:
        raise SystemExit(f"Gmail tracker HTTP {response.status}. Check the local API and batch format.")
    print(json.dumps(json.load(response), ensure_ascii=True))


if __name__ == "__main__":
    main()
