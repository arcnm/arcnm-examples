#!/usr/bin/env python3
"""Find manufacturing shops with ARCNM Atlas: for a need, or for a part.

    export ARCNM_API_KEY="…"      # arcnm.io → Settings → API keys, scope suppliers:search
    python atlas/find_shops.py "laser cutting stainless 12 mm near Stuttgart"
    python atlas/find_shops.py --part [path/to/part.step] [--near Stuttgart]

What it costs, net of VAT, from your organization's prepaid balance: a search
EUR 0.09 for up to 2 shops and EUR 0.02 for each further shop it delivers; a
match for a STEP file EUR 0.19 for up to 3 shops and EUR 0.02 for each further
shop asked for. --limit asks for more, up to 25. An answer that lists no shop is
charged; a refused request and a failure on ARCNM's side are not. Each call
sends an Idempotency-Key, so a retry is never charged twice.

The organization must be on version 2.0 of the ARCNM terms or later; on an
earlier one the call answers 403 atlas_terms_required and charges nothing.

Defaults to parts/shaft_thread.step, committed in this repo.

Only dependency is `requests`:  pip install requests
"""

from __future__ import annotations

import argparse
import os
import sys
import time
import uuid
from pathlib import Path

import requests

API = os.environ.get("ARCNM_API_BASE", "https://api.arcnm.io/api/v1")
PART = Path(__file__).resolve().parent.parent / "parts" / "shaft_thread.step"


def call(method: str, path: str, **kwargs) -> dict:
    key = os.environ.get("ARCNM_API_KEY")
    if not key:
        sys.exit("ARCNM_API_KEY is not set (arcnm.io → Settings → API keys)")
    # One key for the call and its retries: a retry is charged at most once.
    headers = {"X-API-Key": key, "Idempotency-Key": str(uuid.uuid4())}
    for _ in range(3):
        response = requests.request(method, f"{API}{path}", headers=headers, timeout=60, **kwargs)
        # A match waits at most 45 s, then answers 503 with Retry-After, uncharged.
        if response.status_code != 503 or "Retry-After" not in response.headers:
            break
        time.sleep(int(response.headers["Retry-After"]))
    if not response.ok:
        body = response.json() if "json" in response.headers.get("content-type", "") else {}
        error = body.get("error", {})
        sys.exit(
            f"HTTP {response.status_code} {error.get('code', '')}: "
            f"{error.get('message', response.text[:200])}\n"
            f"request_id: {body.get('request_id', '—')}"
        )
    return response.json()


def show(result: dict) -> None:
    for shop in result.get("suppliers", []):
        place = ", ".join(p for p in (shop.get("locality"), shop.get("country")) if p)
        away = f", {shop['distance_km']:.0f} km" if shop.get("distance_km") is not None else ""
        print(f"\n{shop['name']}  ({place}{away})  {shop['tier_label']}")
        if shop.get("website"):
            print(f"  {shop['website']}")
        # The sentence on the shop's own website that each capability rests on.
        for evidence in shop.get("evidence", [])[:2]:
            if evidence.get("quote"):
                print(f"  “{evidence['quote']}”  {evidence.get('source_url') or ''}")
    if result.get("note"):
        print(f"\n{result['note']}")
    for relax in result.get("relax") or []:
        print(f"  without {relax['label']}: {relax['total']} shops")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("query", nargs="?", help="what you need, in English, German or Spanish")
    p.add_argument("--part", nargs="?", type=Path, const=PART, help="a STEP file to match")
    p.add_argument("--near", help="a place, for a match")
    p.add_argument("--limit", type=int,
                   help="shops returned, 1 to 25 (default: 2 for a search, 3 for a part)")
    args = p.parse_args()

    if args.part:
        if not args.part.is_file():
            sys.exit(f"no such file: {args.part}")
        params = {"filename": args.part.name}
        if args.limit:
            params["limit"] = args.limit
        if args.near:
            params["near"] = args.near
        with args.part.open("rb") as handle:
            result = call("POST", "/suppliers/match", params=params,
                          files={"file": (args.part.name, handle, "application/step")})
        need = result.get("requirement") or {}
        print(f"{args.part.name} needs: {', '.join(need.get('groups') or [])}"
              + (f", {need['material']}" if need.get("material") else ""))
        show(result.get("match") or {})
    elif args.query:
        body = {"query": args.query}
        if args.limit:
            body["limit"] = args.limit
        show(call("POST", "/suppliers/search", json=body))
    else:
        p.error("give a query, or --part")


if __name__ == "__main__":
    main()
