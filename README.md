<div align="center">
  <img src="assets/logo.svg" width="88" height="88" alt="Agent Interview Radar Logo" />
  <h1>Agent 真实面经雷达（agent-interview-radar）</h1>
  <p>面向 <strong>Antigravity</strong> 的多平台一手 AI Agent 真实面经实时采集插件 & 每日定时推送套件</p>
</div>

---

## 为什么做这个插件？

全网搜“AI Agent 面试题”时，90% 的结果都是几个月前的旧帖、AI 拼凑的“100 道八股汇总”、正文无原题的感想水帖、挂 0.9 元小黄车课程的商品带货帖，以及正文装清纯、把“抽空带几个程序员，留 111”藏在**评论区置顶**里的隐蔽卖课暗广。

**agent-interview-radar** 是一套开箱即用的 Antigravity 插件：直接对接国内主流技术社区的**站内按最新发布时间排序流**，并叠加 **5 重硬核过滤防线**，只把最近 7 天内刚出炉、逐条罗列具体面试原题的**个人亲历单场 Agent 真经**推送给你，并按日期增量归档到本地 Markdown。

---

## 核心特性

- **直连站内最新时间流（拒绝数月前的旧帖）**
  - **牛客网**：直连最新排序搜索流，抓到数小时内刚发的一手大厂面经；
  - **小红书**：可选接入开源 [`xiaohongshu-cli`](https://github.com/jackwener/xiaohongshu-cli)，按 `--sort latest --type image` 抓最新图文面经；
  - **稀土掘金 / CSDN**：直连近 7 天最新发布接口；
  - **海外平台（一亩三分地 / Reddit）& 知乎**：配合近 7 天时间锚点检索 + 底层跳转直链核验，杜绝假链。
- **5 重硬核过滤防线（全平台一视同仁）**
  1. **硬性新鲜度 + 水位线递进**：默认仅收**最近 7 天内**发布、且严格晚于上次推送时间水位线的新帖，宁缺毋滥；
  2. **拒收一切总结 / 整理 / 题库帖**：屏蔽“XX+道全整理”“高频题汇总”“宝典/指南/攻略”“How to prepare”，只收**具体公司/轮次的个人亲历单场记录**；
  3. **必须罗列具体面试原题**：淘汰纯感想、泛谈方向、纯图无正文及视频帖，禁止将方向提醒改写成考题；
  4. **拦截视频与商品卡带货**：屏蔽小红书视频帖，检测商品字段 + **评论区商品买家秀“时间倒挂”指纹**（评论早于发帖时间）+ 价格/下单/小黄车关键词；
  5. **穿透评论区拦截置顶暗广**：自动拉取小红书置顶与作者评论，拦截“抽空带几个 / 留 111 / 遛个 66 / No💰 / 陪跑 / 同款商品 / TaoToken”等暗广，并交由 AI 做二次语义终审。
- **纯 Python 3 标准库，零第三方依赖**
  - 内置 3 个脚本全部仅依赖 Python 3.10+ 标准库，支持 **Windows / macOS / Linux**，无需 `pip install` 任何额外包。

---

## 快速安装（1 分钟上手）

### 方式 A：全局安装（推荐，所有 Antigravity 对话可用）

**Windows（PowerShell）**：
```powershell
git clone https://github.com/Ultramarvel/agent-interview-radar.git "$env:USERPROFILE\.gemini\config\plugins\agent-interview-radar"
```

**macOS / Linux**：
```bash
git clone https://github.com/Ultramarvel/agent-interview-radar.git ~/.gemini/config/plugins/agent-interview-radar
```

### 方式 B：仅在某个工作区启用

将仓库克隆到你项目根目录的 `.agents/plugins/agent-interview-radar` 即可：
```bash
git clone https://github.com/Ultramarvel/agent-interview-radar.git .agents/plugins/agent-interview-radar
```

> 安装完成后，可在 Antigravity 的 **Customizations / Plugins（自定义 / 插件）** 页面看到 **Agent 真实面经雷达**（如桌面端缓存未及时刷新，重启一次 Antigravity 即可）。

---

## 使用方式

装好插件后，直接在 Antigravity 对话框里发送任意一句即可：

- **立刻抓一次近 7 天最新真经**：
  > 帮我抓取最近 7 天全平台最新的 AI Agent 单场真实面经，保存到 `D:\agent面试题`
- **配置每天定时自动推送**：
  > 帮我配置每天上午 9 点自动抓取 Agent 真实面经，每个平台最多 5 篇，保存到本地文件夹
- **接入小红书本地扫码抓取（可选）**：
  > 帮我接入小红书 xiaohongshu-cli 并完成本地扫码登录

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
   > 首次扫码会自动下载 `camoucat` 浏览器组件；如果国内网络直接下载较慢，可复制终端打印的 GitHub Release 压缩包链接用下载工具拉取后离线解压注册。
3. 登录状态仅保存在你本机的 `~/.xiaohongshu-cli/cookies.json`，**切勿将 Cookie 文件分享给他人**。Cookie 有效期约 7 天，过期后定时任务会在报告中提醒你重新运行一次 `xhs login --qrcode` 续期，不影响其他平台正常推送。

---

## 目录结构

```text
agent-interview-radar/
├── plugin.json                                     # Antigravity 插件清单
├── assets/logo.svg                                 # 插件图标
├── README.md                                       # 使用说明
├── LICENSE                                         # Apache-2.0
└── skills/
    └── agent-interview-radar/
        ├── SKILL.md                                # Antigravity 技能定义与 5 重过滤规则
        └── scripts/
            ├── fetch_fresh_platforms.py            # 牛客网 / 掘金 / CSDN 实时最新流采集（零依赖）
            ├── fetch_xhs_agent.py                  # 小红书最新图文流 + 评论区置顶暗广/商品卡拦截（零依赖）
            └── resolve_urls.py                     # 搜索结果重定向直链还原与核验（零依赖）
```

---

## 常见问题

- **电脑关机后定时推送还会运行吗？**
  - 不会。Antigravity 定时任务运行在本机后台，关机或休眠期间不会触发；下次开机后可在 **Automations（自动化）** 面板点击 **Run Now（立即运行）** 一键补跑，依靠“近 7 天窗口 + 时间水位线”不会漏掉任何新面经。
- **合规与使用建议**
  - 本项目仅限个人求职备考与低频学习交流使用，请严格控制抓取频率，优先使用非主力账号登录小红书，并遵守各目标平台的服务条款。
