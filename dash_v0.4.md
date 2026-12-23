# dash_v0.4 — 2026-12-23

本轮变更摘要（在 `C:\work\gt\pm_output\work\session\industry-dashboard`）：

1. **相对路径**
   - `install_tasks.ps1` 用 `$PSScriptRoot`，解析 `pythonw.exe` 并写入 `paths.txt`。
   - `launch-hidden.vbs` / `watchdog.vbs` 用 `WScript.ScriptFullName` 定位目录，读 `paths.txt`。
   - `start.bat` 改为轮询 `/health`（最多 60 秒），`stop.bat` 只按端口。
   - Python 一律 `Path(__file__).resolve().parent`。移动目录后重跑 `install_tasks.ps1` 即可。

2. **SQL → ChinaAMC MCP**
   - 删除 `pymysql`、`mysql` 配置与所有 SQL 查询。
   - `chinaamc.fetch_history()` 并行分块拉取 31 个申万一级行业指数日线（close / total_market_cap / pb / amount / float_market_cap），约 539 个交易日。
   - `dashboard.build_snapshot()` 直接由日线面板构建矩阵；`n` 列改为 `mcap`（总市值，亿）。
   - 行业分钟线优先取当天窗口，取不到再回退最近交易日；盘中行业日期与宽基同步。

3. **UI 重写（de-ai-ui）**
   - 新增 `ui.py`：深色中性灰（#0B0B0C / #141415 / #1D1D20）、单主色 #5B8DEF、红涨绿跌沿用 A 股约定、`tabular-nums`、16px 卡片圆角、8px 栅格。
   - 顶部 4 张 KPI；行业涨跌前/后 10；盘中指数 + 行业中观；Barra 卡片；行业矩阵 tab（当日/区间累计/收盘价/归一）。
   - Plotly.js 由本地 `/plotly.min.js` 提供（plotly 包内置），无需外网。

4. **Barra 风险模型（skill-risk-model）**
   - 安装 `skill-risk-model` 到 `~/.agents/skills/skill-risk-model`，`barra.py` 复用其 WLS / EWMA / 归因脚本。
   - 7 风格因子（SIZE/VALUE/MOMENTUM/SHORT_REV/VOLATILITY/BETA/LIQUIDITY）+ 6 行业链因子；388 个回归期。
   - LOOKBACK chip：14 / 21 / 62 / 128 / 252 交易日；市值加权组合归因。
   - 邮件纳入 252 日模型摘要、因子表与 `barra_chart.png`（CID 内嵌）。

5. **发信测试**
   - 重启服务（新 PID），`/send` 触发测试邮件，`state.json` 更新 last_sent。
