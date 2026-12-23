# A-shares-email-watch

## 配置

- `config.json` 是提交到仓库的配置模板，邮箱字段为占位符：`smtp.user` / `smtp.password` / `smtp.from` / `smtp.to` 与 `imap.user` / `imap.password`。
- 真实凭据写入同目录的 `config.local.json`（已在 `.gitignore` 中，不入库），启动时按 key 覆盖 `config.json`：

```json
{
  "smtp": {"user": "YOUR_EMAIL@163.com", "password": "YOUR_SMTP_AUTH_CODE", "from": "YOUR_EMAIL@163.com", "to": ["YOUR_EMAIL@163.com"]},
  "imap": {"user": "YOUR_EMAIL@163.com", "password": "YOUR_SMTP_AUTH_CODE"}
}
```

- 也可以用环境变量 `SMTP_PASSWORD` 覆盖 SMTP 密码。
- `schedule.email_times`：每天发信时刻（CST，本地时间），默认 `08:00 / 10:00 / 12:00 / 14:00 / 16:00`；`schedule.window_end` 为 `17:00`，窗口之外不补发。
- `lookbacks`：Barra 风险模型窗口，默认 `[14, 21, 62, 128, 252]`，看板 chip 与邮件章节按此生成。
- `query.offsets`：行情矩阵的交易日偏移，`0` 为 T。
- `http.host` / `http.port`：看板监听地址，默认 `127.0.0.1:8770`。
- `huaxia_mcp`：`url`（`https://mcp.chinaamc.com/mcp`）、`timeout`、`budget_sec`、`history_days`、`universe`、`industry_quotes`、`indices`。
- `huaxia_mcp.universe`：Barra 模型的截面行业口径，默认 `sw_l2`（申万二级 124 个行业）；`sw_l1` 切回 31 个一级行业。行情矩阵、涨跌榜与盘中行业表固定用申万一级。
- Barra 模型依赖 `~/.agents/skills/skill-risk-model/scripts`（`skill-risk-model` 技能）；缺失时风险模型标记不可用，报告其余部分照常生成。

## 运行

```powershell
pip install -r requirements.txt
python dashboard.py                # 取数、打印并保存文本报告
python dashboard.py --send         # 取数并立即发信
python dashboard.py --if-due       # 当前 slot 未发过才发（计划任务调用）
powershell -ExecutionPolicy Bypass -File install_tasks.ps1   # 注册或刷新 4 个计划任务
```

- 常驻服务：`start.bat`（隐藏窗口，轮询 `/health` 最多 60 秒）、`stop.bat`（按端口停止）。
- HTTP 入口：`/` 看板、`/table.txt`、`/api/table.json`、`/health`、`/refresh`、`/send`、`/plotly.min.js`。
- 计划任务（`SYSTEM` 运行）：`IndustryDashboard` 开机启动、`IndustryDashboardWatchdog` 每 5 分钟巡检、`IndustryDashboardSend` 在 `email_times` 每个时刻发信、`IndustryDashboardWake` 在每次发信前 15 分钟唤醒。
- 发信去重：`state.json` 记录 `last_sent_slot`（形如 `2026-12-23 10:00`）与 `claim_slot`，计划任务、服务内调度线程和 `/send` 共用同一状态，同一 slot 不会重复发送。
- 产物：`out/latest.{txt,html}`、`out/table_<T>.{txt,html}`、`out/barra_<lb>_{style,industry,vol}.png`；日志在 `logs/`。
- 整个目录可直接移动；移动后重新执行 `install_tasks.ps1` 即可刷新计划任务路径。

## 开发

- 模块：
  - `chinaamc.py` — 华夏基金 MCP 客户端：`fetch_history()` 拉取申万一级 + 模型行业口径（默认二级 124 个）日线，`fetch_intraday()` 拉取宽基指数、一级行业分钟线（`industries`）与模型行业最新报价 bar（`model_industries`）。
  - `barra.py` — 面板构造 `build_panels()`、风格/行业链因子暴露、截面 WLS、EWMA 因子协方差与特异方差、Euler 风险归因 `build_risk_model()`、盘中归因 `_flash_attribution()`（用 `_trim_incomplete()` 去掉当日未收盘的估值未发布 bar）；因子释义在 `FACTOR_NOTES` / `FACTOR_LABEL_EN`。
  - `dashboard.py` — 快照、文本/HTML 报告、静态图表、SMTP 发信与 slot 调度：`build_snapshot()` → `build_risk_model()` → `render_text()` / `render_html()` → `send_email()`；盘中归因入口 `flash_payload()` / `flash_summary_line()` / `flash_factor_rows()`。
  - `ui.py` — 服务端渲染看板（深色主题 + 本地 Plotly）：KPI、行业涨跌前/后 10、盘中、盘中因子归因、Barra（lookback chip 切换 3 图 + 因子表）、行业矩阵 tab。
  - `service.py` — HTTP 服务 + 调度线程，调用 `dashboard.py` 共用逻辑。
  - `skills/huaxia-fund-mcp/` — 华夏基金 MCP 技能文档与字段/参数参考。
- 邮件结构（顺序固定）：Top 10 / Bottom 10 → INTRADAY → SW INDUSTRY INTRADAY → FLASH ATTRIBUTION（模型行业最新 bar 对上一收盘暴露矩阵的一次截面 WLS：因子 exposure / 当日因子收益 / 贡献 / 占当日涨跌比例 + 特异残差 + 合计）→ BARRA 各 lookback（3 图 + 因子表，HTML 顶部有锚点链接）→ CUMULATIVE RETURN → SW L1 INDEX CLOSE → NORMALISED → FACTOR NOTES。
- 图片：`build_report()` 为每个 lookback 生成 `style` / `industry` / `vol` 三张 PNG，用 `multipart/related` + `Content-ID: <barra_<lb>_<kind>>` 内嵌；邮件正文用 `cid:barra_<lb>_<kind>` 引用。
- 常见改动：
  - 增减 lookback：改 `config.json` 的 `lookbacks`，无需改代码。
  - 切换模型行业口径：改 `config.json` 的 `huaxia_mcp.universe`（`sw_l2` / `sw_l1`）。
  - 增减发信时刻：改 `config.json` 的 `schedule.email_times`，重跑 `install_tasks.ps1` 并重启服务。
  - 新增因子或改释义：在 `barra.py` 中调整暴露/因子表与 `FACTOR_NOTES`。
  - 改邮件版式：`dashboard.py` 的 `render_text()` / `movers_html` / `barra_html` / `barra_notes_html`；看板版式在 `ui.py`。
- 自检：

```powershell
python -c "import dashboard as d; s,_,t,h,imgs=d.build_report(d.load_config()); print(s['t'], len(t), len(h), len(imgs))"
python dashboard.py --if-due
```
