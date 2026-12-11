#!/usr/bin/env python3
"""The costing environments ARCNM publishes, and what each one prices with.

    export ARCNM_API_KEY="…"      # arcnm.io → Settings → API keys
    python environments/environments.py               # every published environment
    python environments/environments.py --region CZ   # one country, or a region in it

ARCNM publishes one costing environment per country. Each listing states its
current version and the labour rate per hour and energy price per kWh it
prices with. Reading the listings is free.

To price a part in one, your organization follows it: install it in the app
under Environments. The listing then names your environment, and

    ARCNM_ENV_ID=<that id> python quickstart/main.py

prices the part in this repo there. That is one calculation, billed only if it
succeeds.

Only dependency is `requests`:  pip install requests
"""

from __future__ import annotations

import argparse
import os
import sys

import requests

API = os.environ.get("ARCNM_API_BASE", "https://api.arcnm.io/api/v1")


def figure(cell: dict | None, unit: str) -> str:
    if not cell or cell.get("value") is None:
        return "—"
    return f"{cell['value']:.2f} {cell.get('currency') or ''}/{unit}"


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--region", help="a cost region code, such as DE, DE-BY or EU27")
    args = p.parse_args()
    key = os.environ.get("ARCNM_API_KEY")
    if not key:
        sys.exit("ARCNM_API_KEY is not set (arcnm.io → Settings → API keys)")

    params = {"limit": 500} | ({"region": args.region} if args.region else {})
    response = requests.get(
        f"{API}/catalogue/environments", headers={"X-API-Key": key}, params=params, timeout=60
    )
    if not response.ok:
        body = response.json() if "json" in response.headers.get("content-type", "") else {}
        error = body.get("error", {})
        sys.exit(
            f"HTTP {response.status_code} {error.get('code', '')}: "
            f"{error.get('message', response.text[:200])}\n"
            f"request_id: {body.get('request_id', '—')}"
        )

    for listing in response.json():
        preview = listing.get("preview") or {}
        version = (listing.get("current_version") or {}).get("label", "—")
        # `provisional`: a labour or energy value is still unverified.
        grade = listing.get("coverage_grade") or ""
        print(f"{listing['slug']:<12} {listing['name']:<28} {listing['currency']}  {version}  {grade}")
        print(f"{'':<12} labour {figure(preview.get('labour'), 'h')}   "
              f"energy {figure(preview.get('energy'), 'kWh')}")
        for env in listing.get("in_workspace", []):
            print(f"{'':<12} followed by your environment {env['name']}: ARCNM_ENV_ID={env['env_id']}")


if __name__ == "__main__":
    main()
