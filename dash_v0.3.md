---
session_id: session_e35c677d-5bee-4353-b5ad-325e544465cf
exported_at: 2026-12-22T11:38:24.085Z
work_dir: C:/work
message_count: 3
token_count: 48774
---

# Kimi Session Export

## Overview

- **Topic**: User activated the skill "huaxia-fund-mcp". Follow the loaded skill instructions…
- **Conversation**: 1 turns | 0 tool calls

---

## Turn 1

### User

User activated the skill "huaxia-fund-mcp". Follow the loaded skill instructions.

<skill-loaded name="huaxia-fund-mcp" trigger="user-slash" source="user" dir="C:/Users/Administrator/.agents/skills/huaxia-fund-mcp" args="config huaxia-fund-mcp by reading the skill and rewrite data input of C:\work\industry-dashboard (see latest session log: C:\work\industry-dashboard\dash_v0.2) BY ADDING huaxia-fund-mcp and ADD INTRADAY date from huaxia fund mcp and then move C:\work\industry-dashboard to C:\work\gt\pm_output\work\session">
# ChinaAMC MCP Skill (华夏基金 MCP)

## Connect

Add the server to any MCP-capable client (Claude Code, Codex, Cursor, WorkBuddy, Kimi, etc.):

```json
{
  "mcpServers": {
    "chinaamc": {
      "url": "https://mcp.chinaamc.com/mcp",
      "transport": "streamable-http"
    }
  }
}
```

No API key, no OAuth, no phone login required on the public remote endpoint.
Trust the server in your client's MCP manager when prompted.

## Enumerate tools on first connect

The server exposes **28 top-level tools** across four gateways. Tool names and
schemas may drift; ALWAYS run `tools/list` after connecting and reconcile against
`references/tool_map.md` before relying on any hard-coded name.

- ~19 tools: index quotes / valuation / constituents / correlation / index-fund comparison
- 7 tools: temporary-portfolio backtest chain (partially broken, see gotchas)
- `data_cli_external`-style gateway: 42 sub-commands over 4 entities (index, fund,
  stock, REITs) — includes 13 dedicated public-REIT commands
- `doc_search`-style gateway: ~21 research-report / fund-announcement /
  investor-education corpus tools

## Core capabilities (verified by field test, 2026-12-22)

1. **Intraday quotes** — second-level sync during trading hours. Pulling an
   index mid-session returns live change, advancing/declining counts, turnover
   and net capital inflow. This is the differentiator vs free fund tools that
   only serve EOD daily bars. See `references/intraday.md`.
2. **Stock-to-index reverse lookup (股票选指数)** — feed a stock list, get all
   indices containing them (769 matched for a 5-tech-stock test in ~1.3s) with
   per-stock weight and valuation tag. Watch for single-stock concentration
   false positives; rank by combined overlap weight AND hit count.
3. **Index valuation** — PE/PB plus a 5-year percentile. WARNING: the
   percentile field is INVERTED on this interface (see gotchas).
4. **Correlation matrix** — ~3yr return correlation across mainstream indices.
5. **Shenwan 31 first-level industries** — PE, PB, ROE, rolling net-profit
   growth in one shot.
6. **Tracked-fund comparison** — all on-exchange ETFs and OTC feeder funds
   tracking a chosen index, with AUM, in one call.
7. **Public REITs** — full market (103 listed, 11 asset classes): dividends,
   operating risk, P/NAV premium/discount, updated to the prior trading day.
8. **Docs** — broker research (通联), fund announcements, ChinaAMC investor-ed
   corpus: search + read full-text abstract.

## Golden paths

- Portfolio overlap check: correlation matrix tool + Shenwan sector scan.
- Stock basket -> index: reverse lookup, filter by combined weight >= 30% AND
  hit count >= 3, then pull tracked-fund comparison for the finalists.
- REITs screen: data_cli REIT list -> filter by asset class -> P/NAV deciles.

## Gotchas (all verified)

1. **Portfolio backtest requires a cash leg.** A pure-fund portfolio returns a
   system error. Add a small cash allocation before running the chain
   (create temp portfolio -> report period -> daily returns -> risk radar).
2. **Valuation percentile is reversed** on the index-valuation interface: the
   raw number is "lower than X% of the past 5 years", so HIGHER = cheaper.
   Example: 中证红利 returned 5.29, tagged 过高 (expensive); 恒生科技 returned
   94.88, tagged 过低 (cheap). Other index-analysis interfaces use the
   conventional direction and the two sum to 100. Use the official Chinese
   label, or compute `100 - value` to normalise.
3. **Batch valuation compare caps at 5 indices.** A 6th is silently dropped:
   no error, empty data. Chunk requests at 5.
4. Backtest tools return very large payloads; paginate or scope dates.

## Compliance

Server returns raw data, not advice. Reverse-percentile and silent-cap
behaviour mean every derived claim needs a human sanity check. Do not emit
single-security buy/sell recommendations from this data.

## References

- `references/tool_map.md` — capability map of the 28 tools / 89 sub-capabilities
- `references/params.md` — parameter conventions per capability group
- `references/usage.md` — client setup + worked flows
- `references/data_dictionary.md` — field-level dictionary incl. valuation percentile semantics
- `references/intraday.md` — intraday quote behaviour, trading-hours notes
- `references/gotchas.md` — known bugs and workarounds

ARGUMENTS: config huaxia-fund-mcp by reading the skill and rewrite data input of C:\work\industry-dashboard (see latest session log: C:\work\industry-dashboard\dash_v0.2) BY ADDING huaxia-fund-mcp and ADD INTRADAY date from huaxia fund mcp and then move C:\work\industry-dashboard to C:\work\gt\pm_output\work\session
</skill-loaded>

/skill:huaxia-fund-mcp  config huaxia-fund-mcp by reading the skill and rewrite data input of C:\work\industry-dashboard (see latest session log: C:\work\industry-dashboard\dash_v0.2) BY ADDING huaxia-fund-mcp and ADD INTRADAY date from huaxia fund mcp and then move C:\work\industry-dashboard to C:\work\gt\pm_output\work\session
