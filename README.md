# Algo Trader

A personal practice broker and strategy playground for NSE stocks. Keep watchlists with delayed real prices, see each day's price and change, and shortlist stocks with strategies that show the reasoning behind every pick, with no money at risk.

> ⚠ This is an experiment, not investment advice.

Design: [docs/specs/phase0_design.md](docs/specs/phase0_design.md). Guidance for contributors: [CLAUDE.md](CLAUDE.md).

## Run it locally

You need Docker, [uv](https://docs.astral.sh/uv/), Node (version in `.nvmrc`) and pnpm.

```bash
cp infra/.env.example infra/.env
docker compose -f infra/docker-compose.yml up -d --build --wait
curl localhost:8100/api/health        # {"status":"ok","database":"ok"}

pnpm install
pnpm dev                              # http://localhost:5174
```

Run the checks:

```bash
(cd apps/api && uv sync && uv run pytest && uv run ruff check . && uv run mypy)
pnpm lint && pnpm typecheck && pnpm test
pnpm --filter web e2e                # smoke test in an iPhone-size Chromium
pre-commit install && pre-commit run --all-files
```
