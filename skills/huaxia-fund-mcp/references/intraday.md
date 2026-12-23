# Intraday Data Behaviour

Verified: quote interfaces sync at second level during the trading session
(field test 2026-12-22, pulled 沪深300 at 11:21 with live advance/decline,
turnover and net inflow).

- Call the index quote tool with no date parameter to get the live snapshot.
- A-share session: 09:30-11:30, 13:00-15:00 CST. Lunch gap and pre-open
  behaviour unverified; treat off-session calls as returning the last snapshot
  or stale flag — check the timestamp field in the response.
- Free-tier tools usually serve EOD daily bars only; this endpoint's intraday
  capability is the main reason to use it over alternatives.
- Combine with the correlation matrix for a same-session overlap check.
- Backtest/daily-return tools serve daily granularity regardless.
