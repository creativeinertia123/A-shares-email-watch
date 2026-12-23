---
session_id: session_e35c677d-5bee-4353-b5ad-325e544465cf
exported_at: 2026-12-23T08:37:02.837Z
work_dir: C:/work
message_count: 11
token_count: 58049
---

# Kimi Session Export

## Overview

- **Topic**: User activated the skill "huaxia-fund-mcp". Follow the loaded skill instructions…
- **Conversation**: 9 turns | 0 tool calls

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

## Turn 2

### User

1. Is it possible to update hardcode path to relative so that we don't need to worry about folder moving? If so, write relative path. 2. Rewrite SQL DB request. We will pull data from huaxia-fund-mcp directly. 3. Rewrite html UI with /skill:de-ai-ui 4. Install https://github.com/quantskills/skill-risk-model to C:\Users\Administrator\.agents\skills and load the skill: skill-risk-model. We'll BUILD a-share domain Barra risk factors model and plot factors with plotly (html native) over preset LOOKBACK over preset chips 14/21/62/128/252 days AND include the Barra model in the email.The html should follow AGENTS.md design principles: AFTER 1, 2, 3, 4, resend an email to test.

## Turn 3

### User

## Turn 4

### User

1. DELETE 1-day return · 20261221 → 20261222 Table, explain what all the factors mean as an end note and include them at the END of the email 2. Include ALL Preset LOOKBACK chips 14/21/62/128/252 CHARTS and TABLES in the email TOO. If the email can take drilldowns to select the timeframe (Like what we can do in html), do it that way to save space in email. AFTER 1,2, commit the folder and C:\Users\Administrator\.agents\skills\huaxia-fund-mcp folder as a subbranch and PUSH to the repo by creating a PRIVATE NEW repo CALLED A-shares-email-watch,two important things to adjust (a) YOU MUST REPLACE MY EMAIL CREDENTIALS WITH PLACEHOLDERS and let me know where the credential is in the repo (b) rewrite the readme to ONLY describe (1) how to config (2) how to run (3) how to develop

## Turn 5

### User

(1) Regarding repo, clarify, use :443 to bypass gh proxy issues (2) Can you increase email send frequency? If yes, I want an email every 2 hours,  from 8:00am CST to 5:00pm CST, adjust this before repo commit and push

## Turn 6

### User

First, the goal is done. FOLLOW Up the context, I have two questions (1) what frequency is our barra model on? (2) what's the longest data history that huaxia fund mcp exposes for daily and minute level data?

## Turn 7

### User

Follow up.1. commit the project memory and push to the above private repo 2. If we want to (a) increase the sample size for the barra model (b) increase the frequency for the barra model, what will be the implementation you suggest?

## Turn 8

### User

My bad. Clarfication,(1) update the huaxia-fund-mcp skill first, then push the updated skill to the repo. NOT PROJECT MEMORY (2) For the question on implementations, DO NOT implement NOW, only suggest methods

## Turn 9

### User

/replace We'll follow your suggestion. (1) Do (a) universe deepening first, deepen to SW L2 (2) After (1), we'll do intraday flash attribution. After (1), (2), verify that they are correctly ADDED to the html and send out a new email.
