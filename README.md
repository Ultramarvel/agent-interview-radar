<div align="center">
  <img src="assets/logo.svg" width="88" height="88" alt="Agent Interview Radar Logo" />
  <h1>Agent 真实面经雷达（agent-interview-radar）</h1>
  <p>抓取近 7 天一线 AI Agent 单场真实面经的 <strong>Agent Skill + MCP Server</strong>（纯 Python 标准库，无第三方依赖）</p>
  <p>适配 <strong>Antigravity</strong> · <strong>DeepSeek Harness (dsh)</strong> · <strong>ChatGPT</strong> · <strong>OpenAI Codex</strong> · <strong>Claude Code</strong> · <strong>Cursor</strong></p>
</div>

---

## 缘起

自己备考找 AI Agent 面经时，搜出来的大多是噪声：要么是几个月前的老帖和拼凑出来的“100 道面试题整理”，要么是只写感想不列原题的水帖，还有一些在底部挂 0.9 元引流课、或者在评论区置顶留“关注扣 111 带你入行”的卖课号。

这个项目把采集和筛选逻辑做成了一套纯 Python 标准库脚本，并同时封装为开放 `SKILL.md` 和 MCP Server（支持 `stdio` 与 `Streamable HTTP`）。它直接拉取牛客、小红书、掘金、CSDN 的站内最新帖子，按时间窗口和固定规则筛掉总结帖、纯感想、商品卡与置顶引流，只保留近 7 天内有具体原题的单场面试记录，方便在不同 AI 客户端里直接调用。

---

## 全平台兼容性矩阵

| 客户端 / 平台 | 推荐接入方式 | 配置文件 / 命令 | 说明 |
| :--- | :--- | :--- | :--- |
| **Antigravity** | 原生插件（`plugin.json` + `skills/`） | 克隆到 `~/.gemini/config/plugins/` | 支持即刻抓取 + 后台每日定时推送 |
| **DeepSeek Harness (`dsh`)** | 官方 MCP 客户端（`@deepseek-ai/dsh-mcp-client`） | 参考 [`configs/deepseek-harness.yml`](configs/deepseek-harness.yml) | 支持 `stdio` / `HTTP` MCP，可配 `dsh-plugin-autonomy` 定时跑 |
| **ChatGPT（网页 / 桌面端）** | Streamable HTTP MCP 连接器 | `python3 mcp_server.py --http --port 8765 --token <secret>` | 配合 HTTPS 隧道（如 Cloudflare Tunnel）或云端部署接入 |
| **OpenAI Codex CLI** | Agent Skill（`SKILL.md` + `openai.yaml`）或 `stdio` MCP | 复制 `skills/agent-interview-radar` 或配 [`configs/mcp-clients.json`](configs/mcp-clients.json) | 终端一键触发，自动落盘 Markdown |
| **Claude Code / Claude Desktop / Cursor** | Agent Skill（`npx skills add`）或 `stdio` MCP | 参考 [`configs/mcp-clients.json`](configs/mcp-clients.json) | 开箱支持全部 4 个 MCP Tool 与 MCP Prompt |

---

## 主要功能

- **直接拉取站内最新帖子（减少搜索引擎滞后）**
  - **牛客网**：按发布时间倒序检索，能拿到当天或前一天刚发的面经；
  - **小红书**：可选接入开源 [`xiaohongshu-cli`](https://github.com/jackwener/xiaohongshu-cli)，通过 `--sort latest --type image` 拉取最新图文面经；
  - **稀土掘金 / CSDN**：直接调用近 7 天最新文章搜索接口；
  - **一亩三分地 / Reddit / 知乎**：配合近 7 天时间词检索，并用脚本还原跳转直链，避免摘要里拼错链接。
- **过滤规则（各平台统一）**
  1. **只看近期 + 增量水位线**：默认仅保留最近 7 天内发布、且晚于上次推送时间水位线的帖子，宁缺毋滥；
  2. **过滤总结与整理帖**：跳过“XX 道全整理”“高频题汇总”“宝典/指南/攻略”“How to prepare”等文章，只保留具体公司/轮次的单场面试记录；
  3. **要求正文有具体原题**：跳过纯感想、备考建议、无正文纯图帖和视频帖，也不把方向总结改写成面试题；
  4. **拦截带货与商品卡**：排除小红书视频帖，检查商品字段、评论区买家秀（评论时间早于发帖时间）以及价格/下单/小黄车等关键词；
  5. **检查置顶与作者评论**：拉取小红书置顶和作者首评，过滤“抽空带人 / 扣 111 / 遛个 66 / No💰 / 陪跑 / 同款商品 / TaoToken”等引流内容，再由模型做一次人工语义复核。
- **零第三方依赖**
  - `mcp_server.py` 与全部 3 个采集脚本仅使用 Python 3.10+ 标准库，Windows / macOS / Linux 均可直接运行，无需 `pip install`。

---

## 接入方式

先将本仓库克隆到任意固定目录（或按下方各平台路径直接克隆）：

### 1. Antigravity（原生插件，最省心）

**Windows（PowerShell）**：
```powershell
git clone https://github.com/Ultramarvel/agent-interview-radar.git "$env:USERPROFILE\.gemini\config\plugins\agent-interview-radar"
```

**macOS / Linux**：
```bash
git clone https://github.com/Ultramarvel/agent-interview-radar.git ~/.gemini/config/plugins/agent-interview-radar
```
放好后重启或刷新 Antigravity，直接发消息：**“帮我抓取最近 7 天全平台最新的 AI Agent 单场真实面经”** 或 **“帮我配置每天定时抓取 Agent 真实面经并保存到本地文件夹”**。

---

### 2. DeepSeek Harness (`dsh`)

DeepSeek Harness 通过官方 `@deepseek-ai/dsh-mcp-client` 原生支持挂载本仓库的 `mcp_server.py`（支持 `stdio` 和 `HTTP` 两种模式）。

1. 克隆仓库到本地：
   ```bash
   git clone https://github.com/Ultramarvel/agent-interview-radar.git ~/agent-interview-radar
   ```
2. 将 [`configs/deepseek-harness.yml`](configs/deepseek-harness.yml) 中的插件配置合并进你的 `cordis.yml` / profile patch（把路径替换为本机绝对路径）：
   ```yaml
   plugins:
     ~mcp-client:agent_interview_radar:
       name: agent_interview_radar
       transport: stdio
       command: python3
       args:
         - /path/to/agent-interview-radar/mcp_server.py
   ```
3. 启动 `npx @deepseek-ai/dsh web` 后，DeepSeek Harness 会自动注册以下工具：
   - `mcp__agent_interview_radar__fetch_fresh_interviews`
   - `mcp__agent_interview_radar__fetch_xiaohongshu_interviews`
   - `mcp__agent_interview_radar__resolve_redirect_urls`
   - `mcp__agent_interview_radar__get_filter_rules`
4. 直接在对话中说：“先调用 `get_filter_rules`，再用 `fetch_fresh_interviews` 和 `fetch_xiaohongshu_interviews` 帮我汇总最近 7 天最新的 AI Agent 真实单场面经”。如需每日自动定时运行，可配合社区定时插件 `dsh-plugin-autonomy`。

---

### 3. ChatGPT（网页端 / 桌面端 MCP Connector）

ChatGPT 支持通过 **Streamable HTTP MCP** 连接外部工具服务：

1. 启动本仓库自带的零依赖 Streamable HTTP MCP 服务（建议设置 `--token` 鉴权保护）：
   ```bash
   python3 mcp_server.py --http --host 127.0.0.1 --port 8765 --token YOUR_SECRET_TOKEN
   ```
   健康检查地址：`GET http://127.0.0.1:8765/health`；MCP 端点：`POST http://127.0.0.1:8765/mcp`。
2. 如从 ChatGPT 网页端连接本机服务，使用 Cloudflare Tunnel / ngrok 等工具将 `8765` 暴露为公网 HTTPS 地址（例如 `https://your-domain.trycloudflare.com/mcp`），或直接部署到一台有 Python 3 的云主机上。
3. 在 ChatGPT 的 **Settings → Connectors / MCP** 中填入该 HTTPS 端点和 `Bearer YOUR_SECRET_TOKEN` 鉴权头，即可在对话中直接调用全部采集工具与 `get_filter_rules` 过滤准则。

> **提示**：牛客网、稀土掘金、CSDN 部署在云端免登录即可稳定运行；**小红书**因需要本机扫码 Cookie 且受机房 IP 风控，建议在本机启动服务再通过安全隧道暴露，或优先在 DeepSeek Harness / Codex / Claude Code / Antigravity 本地使用。

---

### 4. OpenAI Codex / Claude Code / Claude Desktop / Cursor

- **方式一（安装开放 Skill）**：
  ```bash
  npx skills add Ultramarvel/agent-interview-radar
  ```
  或手动把 `skills/agent-interview-radar` 复制到 `.agents/skills/`、`.claude/skills/` 或 `~/.codex/skills/`。
- **方式二（挂载标准 `stdio` MCP）**：
  参考 [`configs/mcp-clients.json`](configs/mcp-clients.json)，在客户端 MCP 配置中加入：
  ```json
  {
    "mcpServers": {
      "agent-interview-radar": {
        "command": "python3",
        "args": ["/path/to/agent-interview-radar/mcp_server.py"]
      }
    }
  }
  ```

---

## 可选：开启小红书最新图文流抓取

如果不配置小红书，其余平台（牛客网、掘金、CSDN、海外平台）**免登录直接可用**。如果想同步抓取小红书最近 48 小时内刚发的一手面经：

1. 安装 [`xiaohongshu-cli`](https://github.com/jackwener/xiaohongshu-cli)（需先安装 [`uv`](https://docs.astral.sh/uv/)）：
   ```bash
   uv tool install xiaohongshu-cli
   ```
2. 在**自己电脑的终端**运行扫码登录，用手机小红书 App 扫一扫确认：
   ```bash
   xhs login --qrcode
   ```
3. 登录态仅保存在本机 `~/.xiaohongshu-cli/cookies.json`，**切勿分享给他人**。Cookie 默认有效期约 7 天，过期后重新执行一次 `xhs login --qrcode` 即可续期，期间不影响其他平台正常抓取。

---

## 目录结构

```text
agent-interview-radar/
├── plugin.json                                     # Antigravity 原生插件清单
├── mcp_server.py                                   # 零依赖双模 MCP Server（stdio + Streamable HTTP）
├── assets/logo.svg                                 # 插件图标
├── configs/
│   ├── deepseek-harness.yml                        # DeepSeek Harness (dsh) 挂载示例
│   └── mcp-clients.json                            # Codex / Claude / Cursor 通用 MCP 配置
├── skills/
│   └── agent-interview-radar/
│       ├── SKILL.md                                # 开放 Agent Skill 规范与 5 重过滤规则
│       ├── agents/openai.yaml                      # OpenAI Codex / ChatGPT 技能元数据
│       └── scripts/
│           ├── fetch_fresh_platforms.py            # 牛客网 / 掘金 / CSDN 实时最新流采集（零依赖）
│           ├── fetch_xhs_agent.py                  # 小红书最新图文流 + 评论区暗广/商品卡拦截（零依赖）
│           └── resolve_urls.py                     # 搜索结果重定向直链还原与核验（零依赖）
├── README.md
└── LICENSE
```

---

## 合规与使用建议

本项目仅限个人求职备考与低频学习交流使用，请严格控制抓取频率，优先使用非主力账号登录小红书，并遵守各目标平台的服务条款。
