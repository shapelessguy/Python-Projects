#!/usr/bin/env python3
"""certbot's DNS-01 hook for a dynv6 name (such as one under v6.navy): proves
the name is ours by adding certbot's token as a TXT record of its zone,
through dynv6's REST API, and taking it away again once checked. Used for
LAN_HOST and the names under it (WEBUI_HOST), whose address is on the LAN,
so Let's Encrypt cannot reach them over HTTP the way it does PUBLIC_HOST.

    --manual-auth-hook /hooks/dynv6_hook.py
    --manual-cleanup-hook "/hooks/dynv6_hook.py clean"

certbot passes the name and the token in CERTBOT_DOMAIN and
CERTBOT_VALIDATION; the dynv6 token is DYNV6_TOKEN in secrets.json,
mounted at /cyanhouse/secrets.json (docker-compose.yml).
"""
import json
import os
import sys
import time
import urllib.request

SECRETS = "/cyanhouse/secrets.json"
API = "https://dynv6.com/api/v2"
# dynv6's servers take a little while to all answer with the new record.
WAIT = 60


def call(token: str, method: str, path: str, body: dict | None = None):
    request = urllib.request.Request(
        API + path,
        method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=30) as answer:
        text = answer.read().decode()
    return json.loads(text) if text.strip() else None


def main() -> None:
    clean = sys.argv[1:] == ["clean"]
    token = json.load(open(SECRETS, encoding="utf-8"))["DYNV6_TOKEN"]
    domain = os.environ["CERTBOT_DOMAIN"]
    validation = os.environ.get("CERTBOT_VALIDATION", "")
    # The zone the name is in: itself, or the longest that it ends with
    # (webui.<LAN_HOST> is a record of LAN_HOST's zone).
    zones = [z for z in call(token, "GET", "/zones")
             if domain == z["name"] or domain.endswith("." + z["name"])]
    if not zones:
        sys.exit(f"no dynv6 zone holds {domain}")
    zone = max(zones, key=lambda z: len(z["name"]))
    prefix = domain.removesuffix(zone["name"]).rstrip(".")
    name = "_acme-challenge" + (f".{prefix}" if prefix else "")
    if clean:
        for record in call(token, "GET", f"/zones/{zone['id']}/records"):
            if record["type"] == "TXT" and record["name"] == name and record["data"] == validation:
                call(token, "DELETE", f"/zones/{zone['id']}/records/{record['id']}")
        return
    call(token, "POST", f"/zones/{zone['id']}/records", {"name": name, "type": "TXT", "data": validation})
    time.sleep(WAIT)


if __name__ == "__main__":
    main()
