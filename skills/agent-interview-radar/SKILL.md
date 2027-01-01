---
name: agent-interview-radar
description: >-
  Cross-platform Agent Skill & MCP toolkit (Antigravity, DeepSeek Harness, ChatGPT,
  OpenAI Codex, Claude Code, Cursor) to fetch fresh single-round AI Agent interview
  experiences from Nowcoder, Xiaohongshu, Juejin, CSDN, Zhihu, and overseas platforms
  (1Point3Acres / Reddit), with 5-layer filtering against summary lists, reflections,
  product cards, and pinned-comment ads.
---

# Agent 真实面经雷达（Agent Interview Radar）

本技能遵循开放 Agent Skills 标准，可在 **Antigravity、DeepSeek Harness (`dsh`)、OpenAI Codex、ChatGPT、Claude Code、Cursor** 等多端环境中使用。

> 仓库自带的所有工具脚本与 `mcp_server.py` 均为**纯 Python 3.10+ 标准库实现，零第三方依赖**（Windows / macOS / Linux 通用）：
> - `scripts/fetch_fresh_platforms.py`：直连牛客网、稀土掘金、CSDN 的按最新发布时间排序接口；
> - `scripts/fetch_xhs_agent.py`：通过本机 `xiaohongshu-cli`（`xhs`）按最新时间抓取小红书图文笔记并穿透检查评论区；
> - `scripts/resolve_urls.py`：将搜索重定向链接还原为真实原帖直链；
> - 仓库根目录 `mcp_server.py`：双模 MCP Server（`stdio` 与 `Streamable HTTP`），供 DeepSeek Harness / ChatGPT / Codex / Claude 等通过 MCP 直接调用上述全部能力。

---

## 场景路由

1. **立即抓取最新 Agent 真经** → 执行 [一、单次实时采集流程](#一单次实时采集流程)
2. **配置每天自动定时推送** → 执行 [二、配置每日定时任务](#二配置每日定时任务)
3. **接入小红书本地扫码登录** → 执行 [三、配置 xiaohongshu-cli 小红书扫码](#三配置-xiaohongshu-cli-小红书扫码)

---

## 一、单次实时采集流程

### 1. 确定参数与状态账本
- 确认今日日期（`YYYY-MM-DD`）、输出目录 `<output_dir>`（未指定时默认当前工作目录下的 `agent-interview-digest/`）、单平台目标篇数（默认每平台最多 **5 篇**）和新鲜度窗口（默认 **7 天**）。
- 若环境支持本地文件读写，读取 `<output_dir>/seen_posts.json`（不存在则初始化为 `{"last_run_date": null, "latest_post_date_by_platform": {}, "posts": []}`）。

### 2. 并行执行采集（支持 MCP 工具或本地命令行两种路径）

**路径 A：当前环境已挂载 `agent-interview-radar` MCP Server（如 DeepSeek Harness / ChatGPT / Claude / Cursor）**
- 调用 `fetch_fresh_interviews`（`max_age_days=7, limit=8, seen_file="<output_dir>/seen_posts.json"`）；
- 调用 `fetch_xiaohongshu_interviews`（依次用 `query="Agent 一面 面经"`、`query="Agent 二面 面经"`、`query="Agent 实习 面经"`，`max_age_days=7`）；
- 若客户端具备联网搜索能力，可补充检索近 7 天知乎与一亩三分地/Reddit 个人单场贴，并用 `resolve_redirect_urls` 还原真实直链。

**路径 B：直接调用本地脚本（如 Antigravity / Codex / Claude Code 终端工具）**
先定位 Python 解释器（`python3` / `python` / `uv run python`）与本技能绝对路径 `<skill_dir>`：
```bash
# 1. 牛客网 + 稀土掘金 + CSDN（近 7 天实时最新流）
python3 "<skill_dir>/scripts/fetch_fresh_platforms.py" \
  --seen-file "<output_dir>/seen_posts.json" \
  --max-age-days 7 \
  --limit 8

# 2. 小红书（需本机已装并扫码登录 xiaohongshu-cli）
python3 "<skill_dir>/scripts/fetch_xhs_agent.py" \
  --query "Agent 一面 面经" \
  --seen-file "<output_dir>/seen_posts.json" \
  --max-read 10 \
  --max-age-days 7
```
- 小红书备选补搜关键词：`Agent 二面 面经`、`Agent 实习 面经`、`Agent 凉经`。
- 若返回 `XHS_NOT_INSTALLED` 或 `AUTH_EXPIRED`，在报告小红书章节醒目提示按第三节安装或运行 `xhs login --qrcode` 续期，**不要中断其余平台**。
- 若使用联网搜索补充知乎 / 一亩三分地 / Reddit，严禁采信摘要正文臆造 URL，必须提取真实来源或用 `scripts/resolve_urls.py` 解析跳转头并校验域名。

### 3. 全平台统一 5 重硬性终审（一票否决）
对所有候选帖子进行人工级语义终审，任一条不满足直接剔除：
1. **严格新鲜度 + 时间递增**：必须在最近 `N` 天内（默认 7 天）发布、有明确日期，且严格晚于 `seen_posts.json` 中对应平台上次推送的水位线；绝不用旧帖凑数。
2. **严禁一切总结 / 整理 / 汇总 / 指南 / 题库帖**：凡属于「XX+道全整理」「高频面试题汇总」「面试宝典/指南/攻略」「How to prepare」「GitHub 题库仓库」等内容，无论质量高低一律不考虑；只收**具体公司/轮次的个人亲历单场真实面经**。
3. **必须直接罗列至少 2 道具体面试原题**：淘汰纯“个人感想 / 考察方向提醒 / 备考建议”、正文无题的纯图帖和视频帖；**严禁将作者的方向总结改写成面试题**。
4. **零商品带货与视频挂车**：淘汰挂载商品链接 / 小黄车 / 0.9 元引流课卡及评论区出现商品买家秀评价（含评论时间早于发帖时间指纹）的帖子。
5. **零正文与评论区置顶暗广**：务必复查小红书输出中的 `pinned_or_author_comments` 以及其他平台文末/作者评论，凡出现收徒带人（“抽空带几个”“必须是我粉丝”“留 111 / 66”“No💰”“陪跑”“同款商品”）、卖课辅导、资料引流、批量中转站软广（如 `TaoToken`）一律剔除。

### 4. 落盘归档与水位线推进
- 将完整汇总报告输出给用户，并在支持写文件时同步写入 `<output_dir>/YYYY-MM-DD.md`（含概览表、按平台分节的真实直链/精确发布时间/公司岗位轮次/忠实摘录原题/一句话备考提示、以及今日高频考点 Top 3）。
- 更新 `<output_dir>/seen_posts.json`：写入 `last_run_date`，向前推进各平台 `latest_post_date_by_platform`（牛客/小红书精确到 `YYYY-MM-DD HH:MM`，其余平台为 `YYYY-MM-DD`），并追加本次推送记录。

---

## 二、配置每日定时任务

- **在 Antigravity 中**：先阅读内置 `automation` 技能，确认用户的定时时间、本地 IANA 时区、归档目录与每平台篇数，仅授予 `<output_dir>` 读写和具体脚本执行权限；遵循规范展示 `<automation-card>` 引导用户手动启用。
- **在 DeepSeek Harness (`dsh`) 中**：挂载本仓库 MCP Server 后，可配合社区定时插件（如 `dsh-plugin-autonomy`）或系统 `cron` / Windows 任务计划程序，每日定时触发 `daily_agent_interview_digest` 提示词。
- **在 ChatGPT / Codex 中**：可通过 ChatGPT Scheduled Tasks 结合 Streamable HTTP MCP 连接器定时触发。

---

## 三、配置 `xiaohongshu-cli` 小红书扫码

1. 安装 [`xiaohongshu-cli`](https://github.com/jackwener/xiaohongshu-cli)（需先安装 `uv` 或 `pipx`）：
   ```bash
   uv tool install xiaohongshu-cli
   ```
2. 在**本机终端**运行扫码登录（Cookie 仅留在用户本机 `~/.xiaohongshu-cli/cookies.json`，切勿外传）：
   ```bash
   xhs login --qrcode
   ```
3. 扫码后运行 `xhs status --json` 核验登录态，并用 `fetch_xhs_agent.py --ignore-watermark --max-read 5` 验证。Cookie 默认有效期约 7 天，过期后重新运行 `xhs login --qrcode` 即可。
