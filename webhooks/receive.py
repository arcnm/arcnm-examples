#!/usr/bin/env python3
"""Receive ARCNM webhooks and verify their signatures.

    export ARCNM_WEBHOOK_SECRET="whsec_…"   # shown once, when you register the endpoint
    python webhooks/receive.py [--port 8000]
    python webhooks/receive.py --self-test   # signs and verifies a sample event, offline

Register the endpoint in the dashboard (Settings → Webhooks) and choose the
event types. ARCNM delivers only to a public HTTPS address, so put this
receiver behind one.

Every delivery is signed the Standard Webhooks way: an HMAC-SHA256 over
`{webhook-id}.{webhook-timestamp}.{raw body}` with the endpoint's secret, in
the `webhook-signature` header. https://arcnm.io/docs/webhooks

Standard library only.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import os
import sys
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

TOLERANCE_S = 300  # reject a delivery signed longer ago than this
seen: set[str] = set()  # a retry or replay keeps the event id: dedupe on it


def _key(secret: str) -> bytes:
    raw = secret[len("whsec_"):] if secret.startswith("whsec_") else secret
    return base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4))


def sign(secret: str, webhook_id: str, timestamp: str, body: bytes) -> str:
    signed = f"{webhook_id}.{timestamp}.".encode() + body
    return "v1," + base64.b64encode(hmac.new(_key(secret), signed, hashlib.sha256).digest()).decode()


def verify(secret: str, body: bytes, headers) -> dict:
    """The event, or ValueError when the delivery is stale or not signed by ARCNM."""
    webhook_id = headers.get("webhook-id") or ""
    timestamp = headers.get("webhook-timestamp") or ""
    if not timestamp.isdigit() or abs(time.time() - int(timestamp)) > TOLERANCE_S:
        raise ValueError("stale_signature")
    expected = sign(secret, webhook_id, timestamp, body)
    # The header may carry several signatures, space separated: any one may match.
    if not any(hmac.compare_digest(expected, s) for s in (headers.get("webhook-signature") or "").split(" ")):
        raise ValueError("bad_signature")
    return json.loads(body)


def handle(event: dict) -> None:
    """Branch on the event type. The payload of each is in the docs' event catalog."""
    data = event["data"]
    if event["type"] == "calculation.succeeded":
        print(f"calculation {data['calculation_id']}: {data['unit_cost']} {data['currency']}")
    elif event["type"] == "calculation.failed":
        print(f"calculation {data['calculation_id']} failed: {data.get('reason') or data.get('error')}")
    else:
        print(f"{event['type']}: {json.dumps(data)[:200]}")


class Receiver(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        try:
            event = verify(os.environ["ARCNM_WEBHOOK_SECRET"], body, self.headers)
        except ValueError as exc:
            self.send_response(400)
            self.end_headers()
            self.wfile.write(str(exc).encode())
            return
        if event["id"] not in seen:
            seen.add(event["id"])
            handle(event)
        # Any 2xx is a successful delivery; anything else is retried.
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps({"received": event["id"]}).encode())


def self_test() -> None:
    secret = "whsec_" + base64.urlsafe_b64encode(os.urandom(24)).decode()
    body = json.dumps({"id": "evt-1", "type": "endpoint.test", "created_at": "2026-12-11T09:00:00Z",
                       "data": {"message": "hello"}}).encode()
    now = str(int(time.time()))
    headers = {"webhook-id": "evt-1", "webhook-timestamp": now,
               "webhook-signature": sign(secret, "evt-1", now, body)}
    assert verify(secret, body, headers)["type"] == "endpoint.test"
    for bad in ({**headers, "webhook-signature": "v1,AAAA"}, {**headers, "webhook-timestamp": "1"}):
        try:
            verify(secret, body, bad)
            sys.exit("self-test failed: a bad delivery was accepted")
        except ValueError:
            pass
    print("self-test passed: a signed event verifies, a forged or stale one does not")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--self-test", action="store_true", help="check the verification offline")
    args = p.parse_args()
    if args.self_test:
        return self_test()
    if not os.environ.get("ARCNM_WEBHOOK_SECRET"):
        sys.exit("ARCNM_WEBHOOK_SECRET is not set: the whsec_… secret of your endpoint")
    print(f"listening on :{args.port}")
    HTTPServer(("", args.port), Receiver).serve_forever()


if __name__ == "__main__":
    main()
