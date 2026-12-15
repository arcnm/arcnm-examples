# AGENTS.md

Runnable examples for the ARCNM API: Python, TypeScript and shell scripts that
price a part from a CAD file, read its cost, find shops, and connect agents
over MCP. `parts/shaft_thread.step` is the sample part every script defaults
to.

## Layout

- `quickstart/`, `recipes/`: REST with an API key (`ARCNM_API_KEY`, sent as
  `X-API-Key`) and a costing environment (`ARCNM_ENV_ID`).
- `pay-per-call/`: no account; a free price check, then payment in USDC.
- `atlas/`, `environments/`, `webhooks/`: ARCNM Atlas, the published costing
  environments, and a signed-webhook receiver.
- `mcp/`: client setup and a LlamaIndex agent. `mock/`: a local mock from the
  API description.
- `arcnm-contract.json`: every operation the scripts call, with the fields
  they send and read. Add an entry when a script calls something new.

## Checks

Run the steps of `.github/workflows/contract.yml` from the repository root:

```bash
python -m compileall -q quickstart/main.py recipes/*/*.py mcp/llamaindex/agent.py atlas/*.py environments/*.py webhooks/*.py
python webhooks/receive.py --self-test
bash -n quickstart/curl.sh
python -c "import json; json.load(open('mcp/cursor.json'))"
python .github/check_contract.py   # the contract against the live API description
python .github/check_links.py      # every URL in the repo still resolves
```

None of them needs a key or starts a calculation.

## What running a script costs

- A calculation is billed only when it succeeds: one part in one costing
  environment is one calculation. Failed runs, `4xx`/`5xx` responses and
  `Idempotency-Key` replays cost nothing. Reading a result costs nothing.
- `quickstart/` and `recipes/` start calculations (`fairness.py --calculation`
  reuses one and is free). `mcp/llamaindex/agent.py` starts one whenever its
  agent calls `upload_and_quote` or `quote_part`.
- `pay-per-call/` is free without `--pay`; with `--pay` it pays EUR 0.89 per
  calculation, VAT included, in USDC.
- `atlas/find_shops.py`: EUR 0.09 a search for up to 2 shops, EUR 0.19 a part
  for up to 3, and EUR 0.02 for each further shop, net of VAT, from the
  organization's prepaid balance.
- `environments/`, `webhooks/`, `mock/` and the checks above are free.

Don't run a script that costs money unless the person you work for asks.
Never commit a key, a webhook secret or a wallet key.

## Where ARCNM is described

- API description (OpenAPI 3.1): https://api.arcnm.io/api/v1/openapi-public.json
- Documentation: https://arcnm.io/docs · index for agents: https://arcnm.io/llms.txt
- MCP server, with an account: `https://api.arcnm.io/mcp-server/mcp`
- Pay-per-call MCP server, no account: `https://api.arcnm.io/mcp-server/pay/mcp`

An example states only what the API serves today. Check every path and field
against the API description before you use it.
