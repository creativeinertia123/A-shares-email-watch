# Known Bugs & Workarounds (verified 2026-12-22)

1. Portfolio backtest: pure-fund portfolio -> system error. Fix: include a
   cash leg. Suspected restricted/beta on the public no-auth channel.
2. Valuation percentile inverted on the index-valuation interface: raw value =
   "% of past 5y days lower than today". Higher = cheaper. Use official tag or
   `100 - value`. Other interfaces use conventional direction; the two sum to 100.
3. Batch valuation compare silently caps at 5 indices. No error, empty result.
   Chunk at 5.
4. Backtest payloads are large; scope date ranges.
5. Research corpus lags paid terminals; fine for context, not for same-day.
6. Newly launched service; expect schema drift. Re-run tools/list each session.
