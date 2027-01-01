#!/usr/bin/env python3
"""
Agent Interview Radar — Zero-Dependency Dual-Mode MCP Server (stdio & Streamable HTTP).

Works out of the box with:
  - DeepSeek Harness (`dsh`, via @deepseek-ai/dsh-mcp-client stdio or HTTP)
  - ChatGPT (Web/Desktop MCP Connector via Streamable HTTP)
  - OpenAI Codex CLI / Claude Code / Claude Desktop / Cursor / Antigravity

Usage:
  # Local stdio mode (default, for DeepSeek Harness / Codex / Claude / Cursor / Antigravity)
  python mcp_server.py

  # Streamable HTTP mode (for ChatGPT remote connectors or DeepSeek Harness HTTP)
  python mcp_server.py --http --host 127.0.0.1 --port 8765 [--token YOUR_SECRET]
"""

from __future__ import annotations

import argparse
import io
import json
import os
import sys
import uuid
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

SERVER_NAME = "agent-interview-radar"
SERVER_VERSION = "1.1.0"
DEFAULT_PROTOCOL_VERSION = "2025-03-26"

REPO_ROOT = Path(__file__).resolve().parent
SCRIPTS_DIR = REPO_ROOT / "skills" / "agent-interview-radar" / "scripts"
SKILL_MD_PATH = REPO_ROOT / "skills" / "agent-interview-radar" / "SKILL.md"

if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import fetch_fresh_platforms as fresh_mod  # noqa: E402
import fetch_xhs_agent as xhs_mod  # noqa: E402
import resolve_urls as resolve_mod  # noqa: E402

FILTER_RULES_TEXT = """# Agent 真实面经 5 重硬性过滤铁律（全平台通用）

1. 【严格新鲜度 + 时间递增】仅收录最近 N 天内（默认 7 天）发布、带明确日期且严格晚于历史水位线的未重复新帖，宁缺毋滥，绝不拿旧帖凑数。
2. 【严禁总结 / 整理 / 汇总 / 指南 / 题库帖】凡属于「XX+道全整理」「高频面试题汇总」「面试宝典/指南/攻略」「How to prepare」「GitHub 题库仓库」等总结归纳内容，一律一票否决；只收具体公司/轮次的个人亲历单场真实面经（一面/二面/三面/凉经/VO/Onsite）。
3. 【必须明确罗列至少 2 道具体面试原题】淘汰纯“个人整体感想”“考察方向提醒”“通用备考建议”、正文无题的纯图帖和视频帖；严禁将作者的方向总结改写成面试题。
4. 【零商品带货与视频挂车】淘汰挂载商品链接/小黄车/0.9元引流课卡、评论区商品买家秀评价（含评论时间早于发帖时间指纹）以及视频带货帖。
5. 【零正文与评论区置顶暗广】严查 `pinned_or_author_comments`、作者首评与文末，凡出现收徒带人（抽空带几个、必须是我粉丝、留 111/66、No💰、陪跑、同款商品）、卖课辅导、资料引流或批量中转站软广（如 TaoToken），一律一票否决。

输出格式要求：
- 顶部概览表：列出各平台实际收录篇数、最新时间水位线与说明；
- 按平台分节，每篇包含：可点击真实原帖直链、精确发布时间、公司/岗位/轮次、忠实摘录的原帖具体面试原题、一句话备考提示；
- 文末附：今日高频考点 Top 3 小结。
"""

TOOLS_SPEC: list[dict[str, Any]] = [
    {
        "name": "fetch_fresh_interviews",
        "description": (
            "直连牛客网、稀土掘金、CSDN 的按最新发布时间排序接口，获取最近 N 天内（默认 7 天）发布的"
            "个人亲历单场 AI Agent 真实面经，内置反总结整理帖、反 TaoToken 软广及具体原题检测。"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "max_age_days": {
                    "type": "integer",
                    "description": "硬性新鲜度窗口（天数），默认 7，仅保留最近 N 天内发布的新帖。",
                    "default": 7,
                    "minimum": 1,
                    "maximum": 30,
                },
                "limit": {
                    "type": "integer",
                    "description": "每个平台分组最多返回的候选篇数，默认 8（供模型二次终审后精选 5 篇）。",
                    "default": 8,
                    "minimum": 1,
                    "maximum": 15,
                },
                "seen_file": {
                    "type": "string",
                    "description": "可选：本地 seen_posts.json 路径，用于跨天 URL 去重与时间水位线递进过滤。",
                    "default": "",
                },
                "ignore_watermark": {
                    "type": "boolean",
                    "description": "是否忽略历史去重与水位线（全量试跑时可设为 true），默认 false。",
                    "default": False,
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "fetch_xiaohongshu_interviews",
        "description": (
            "通过本机已登录的 xiaohongshu-cli（xhs）按最新时间检索小红书图文面经笔记，"
            "自动过滤视频帖、商品带货卡（含评论时间倒挂买家秀指纹）、无原题感想帖、总结帖及评论区置顶暗广。"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "小红书搜索关键词，推荐单场面经词如 'Agent 一面 面经'、'Agent 二面 面经'、'Agent 凉经'。",
                    "default": "Agent 一面 面经",
                },
                "max_read": {
                    "type": "integer",
                    "description": "单次最多拉取详情与评论区核验的候选笔记数，默认 10。",
                    "default": 10,
                    "minimum": 1,
                    "maximum": 15,
                },
                "max_age_days": {
                    "type": "integer",
                    "description": "硬性新鲜度窗口（天数），默认 7。",
                    "default": 7,
                    "minimum": 1,
                    "maximum": 30,
                },
                "seen_file": {
                    "type": "string",
                    "description": "可选：本地 seen_posts.json 路径，用于跨天去重与分钟级水位线过滤。",
                    "default": "",
                },
                "ignore_watermark": {
                    "type": "boolean",
                    "description": "是否忽略历史去重与水位线，默认 false。",
                    "default": False,
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "resolve_redirect_urls",
        "description": "将 Vertex AI Search 返回的 grounding-api-redirect 重定向链接批量解析为真实原帖直链。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "urls": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "需要解析的重定向 URL 列表。",
                }
            },
            "required": ["urls"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_filter_rules",
        "description": "获取 Agent 真实面经 5 重硬性过滤铁律与标准 Markdown 汇总格式规范（适用于未加载本地 SKILL.md 的客户端如 ChatGPT / DeepSeek Harness）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "include_full_skill": {
                    "type": "boolean",
                    "description": "是否返回完整 SKILL.md 内容，默认 false（返回精简 5 重铁律）。",
                    "default": False,
                }
            },
            "additionalProperties": False,
        },
    },
]

PROMPTS_SPEC: list[dict[str, Any]] = [
    {
        "name": "daily_agent_interview_digest",
        "description": "执行一次完整的多平台近 7 天一手 AI Agent 单场真实面经采集、5 重过滤终审与 Markdown 汇总。",
        "arguments": [
            {
                "name": "days",
                "description": "新鲜度窗口天数（默认 7）",
                "required": False,
            },
            {
                "name": "per_platform",
                "description": "每个平台最多收录篇数（默认 5）",
                "required": False,
            },
        ],
    }
]


def _run_fetch_fresh(arguments: dict[str, Any]) -> dict[str, Any]:
    max_age_days = int(arguments.get("max_age_days", 7))
    limit = int(arguments.get("limit", 8))
    seen_file = str(arguments.get("seen_file") or "").strip()
    ignore_watermark = bool(arguments.get("ignore_watermark", False))

    seen_path = Path(seen_file).expanduser() if seen_file else None
    seen_urls, seen_titles, watermarks = fresh_mod.load_seen(seen_path)
    if ignore_watermark:
        seen_urls, seen_titles, watermarks = set(), set(), {}

    nc = fresh_mod.fetch_nowcoder(seen_urls, seen_titles, watermarks.get("牛客网"), max_age_days, limit)
    jj_csdn = fresh_mod.fetch_juejin_and_csdn(seen_urls, seen_titles, watermarks.get("掘金 / CSDN"), max_age_days, limit)
    return {
        "ok": True,
        "max_age_days": max_age_days,
        "nowcoder": nc,
        "juejin_csdn": jj_csdn,
    }


def _run_fetch_xhs(arguments: dict[str, Any]) -> dict[str, Any]:
    argv = [
        "fetch_xhs_agent.py",
        "--query",
        str(arguments.get("query") or "Agent 一面 面经"),
        "--max-read",
        str(int(arguments.get("max_read", 10))),
        "--max-age-days",
        str(int(arguments.get("max_age_days", 7))),
    ]
    seen_file = str(arguments.get("seen_file") or "").strip()
    if seen_file:
        argv.extend(["--seen-file", seen_file])
    if bool(arguments.get("ignore_watermark", False)):
        argv.append("--ignore-watermark")

    buf = io.StringIO()
    old_argv = sys.argv
    try:
        sys.argv = argv
        with redirect_stdout(buf):
            xhs_mod.main()
    finally:
        sys.argv = old_argv

    raw = buf.getvalue().strip()
    if not raw:
        return {"ok": False, "code": "EMPTY_RESULT", "message": "小红书脚本未返回输出"}
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {"ok": False, "code": "PARSE_ERROR", "raw": raw[:500]}


def _run_resolve_urls(arguments: dict[str, Any]) -> dict[str, Any]:
    urls = arguments.get("urls") or []
    if not isinstance(urls, list):
        return {"ok": False, "error": "urls must be an array of strings"}
    results = []
    for u in urls:
        line = resolve_mod.resolve_one(str(u).strip())
        status, _, target = line.partition(" | ")
        results.append({"input": u, "status": status, "resolved": target})
    return {"ok": True, "results": results}


def handle_tool_call(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    try:
        if name == "fetch_fresh_interviews":
            payload = _run_fetch_fresh(arguments)
            text = json.dumps(payload, ensure_ascii=False, indent=2)
            return {"content": [{"type": "text", "text": text}], "isError": False}

        if name == "fetch_xiaohongshu_interviews":
            payload = _run_fetch_xhs(arguments)
            text = json.dumps(payload, ensure_ascii=False, indent=2)
            return {"content": [{"type": "text", "text": text}], "isError": not bool(payload.get("ok"))}

        if name == "resolve_redirect_urls":
            payload = _run_resolve_urls(arguments)
            text = json.dumps(payload, ensure_ascii=False, indent=2)
            return {"content": [{"type": "text", "text": text}], "isError": not bool(payload.get("ok"))}

        if name == "get_filter_rules":
            if arguments.get("include_full_skill") and SKILL_MD_PATH.exists():
                text = SKILL_MD_PATH.read_text(encoding="utf-8")
            else:
                text = FILTER_RULES_TEXT
            return {"content": [{"type": "text", "text": text}], "isError": False}

        return {
            "content": [{"type": "text", "text": f"Unknown tool: {name}"}],
            "isError": True,
        }
    except Exception as exc:
        return {
            "content": [{"type": "text", "text": f"Tool execution error: {exc}"}],
            "isError": True,
        }


def handle_jsonrpc_message(msg: dict[str, Any]) -> dict[str, Any] | None:
    method = msg.get("method")
    msg_id = msg.get("id")
    params = msg.get("params") or {}

    # Notifications have no id and expect no response
    if msg_id is None:
        return None

    def ok(result: dict[str, Any]) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": msg_id, "result": result}

    def err(code: int, message: str) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": message}}

    if method == "initialize":
        client_ver = params.get("protocolVersion") or DEFAULT_PROTOCOL_VERSION
        return ok({
            "protocolVersion": client_ver,
            "capabilities": {
                "tools": {"listChanged": False},
                "prompts": {"listChanged": False},
            },
            "serverInfo": {
                "name": SERVER_NAME,
                "version": SERVER_VERSION,
            },
        })

    if method == "ping":
        return ok({})

    if method == "tools/list":
        return ok({"tools": TOOLS_SPEC})

    if method == "tools/call":
        tool_name = params.get("name", "")
        arguments = params.get("arguments") or {}
        if not isinstance(arguments, dict):
            return err(-32602, "Tool arguments must be a JSON object")
        return ok(handle_tool_call(tool_name, arguments))

    if method == "prompts/list":
        return ok({"prompts": PROMPTS_SPEC})

    if method == "prompts/get":
        pname = params.get("name", "")
        if pname != "daily_agent_interview_digest":
            return err(-32602, f"Unknown prompt: {pname}")
        pargs = params.get("arguments") or {}
        days = pargs.get("days", "7")
        per_platform = pargs.get("per_platform", "5")
        prompt_text = (
            f"请调用 MCP 工具抓取最近 {days} 天内最新的 AI Agent 单场真实面经（每平台最多精选 {per_platform} 篇，宁缺毋滥）：\n"
            f"1. 调用 `fetch_fresh_interviews`（max_age_days={days}, limit=8）获取牛客网、稀土掘金、CSDN 实时最新面经；\n"
            f"2. 调用 `fetch_xiaohongshu_interviews`（query='Agent 一面 面经' 与 'Agent 二面 面经'，max_age_days={days}）获取小红书最新图文面经（若未配置或 Cookie 过期则温和提示并继续）；\n"
            f"3. 严格执行以下 5 重过滤铁律并按标准 Markdown 格式输出汇总报告：\n\n"
            f"{FILTER_RULES_TEXT}"
        )
        return ok({
            "description": "每日一手 AI Agent 单场真实面经采集与 5 重过滤终审",
            "messages": [{"role": "user", "content": {"type": "text", "text": prompt_text}}],
        })

    return err(-32601, f"Method not found: {method}")


def run_stdio() -> None:
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    for line in sys.stdin:
        raw = line.strip()
        if not raw:
            continue
        try:
            msg = json.loads(raw)
        except json.JSONDecodeError as exc:
            resp = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": f"Parse error: {exc}"}}
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
            continue

        if isinstance(msg, list):
            responses = [r for m in msg if isinstance(m, dict) and (r := handle_jsonrpc_message(m)) is not None]
            if responses:
                sys.stdout.write(json.dumps(responses, ensure_ascii=False) + "\n")
                sys.stdout.flush()
        elif isinstance(msg, dict):
            resp = handle_jsonrpc_message(msg)
            if resp is not None:
                sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
                sys.stdout.flush()


def run_http(host: str, port: int, auth_token: str | None) -> None:
    session_id = uuid.uuid4().hex

    class McpHttpHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            sys.stderr.write(f"[mcp-http] {self.address_string()} - {format % args}\n")

        def _send_cors(self) -> None:
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization, Mcp-Session-Id")
            self.send_header("Access-Control-Expose-Headers", "Mcp-Session-Id")

        def _send_json(self, code: int, body: Any) -> None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self._send_cors()
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Mcp-Session-Id", session_id)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _check_auth(self) -> bool:
            if not auth_token:
                return True
            hdr = self.headers.get("Authorization", "")
            return hdr == f"Bearer {auth_token}"

        def do_OPTIONS(self) -> None:
            self.send_response(204)
            self._send_cors()
            self.end_headers()

        def do_GET(self) -> None:
            if self.path.rstrip("/") in ("", "/health"):
                self._send_json(200, {
                    "ok": True,
                    "server": SERVER_NAME,
                    "version": SERVER_VERSION,
                    "mcp_endpoint": "/mcp",
                })
                return
            self._send_json(404, {"error": "Not found"})

        def do_POST(self) -> None:
            if self.path.rstrip("/") not in ("", "/mcp"):
                self._send_json(404, {"error": "Use POST /mcp for MCP JSON-RPC requests"})
                return
            if not self._check_auth():
                self._send_json(401, {"error": "Unauthorized: invalid or missing Bearer token"})
                return

            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length).decode("utf-8", errors="replace")
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError as exc:
                self._send_json(400, {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": f"Parse error: {exc}"}})
                return

            if isinstance(msg, list):
                responses = [r for m in msg if isinstance(m, dict) and (r := handle_jsonrpc_message(m)) is not None]
                if not responses:
                    self.send_response(202)
                    self._send_cors()
                    self.end_headers()
                else:
                    self._send_json(200, responses)
            elif isinstance(msg, dict):
                resp = handle_jsonrpc_message(msg)
                if resp is None:
                    self.send_response(202)
                    self._send_cors()
                    self.end_headers()
                else:
                    self._send_json(200, resp)
            else:
                self._send_json(400, {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid Request"}})

    httpd = ThreadingHTTPServer((host, port), McpHttpHandler)
    sys.stderr.write(f"[agent-interview-radar] Streamable HTTP MCP listening on http://{host}:{port}/mcp\n")
    sys.stderr.flush()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Agent Interview Radar MCP Server (stdio / Streamable HTTP)")
    parser.add_argument("--http", action="store_true", help="Run as Streamable HTTP MCP server instead of stdio")
    parser.add_argument("--host", default="127.0.0.1", help="HTTP bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8765, help="HTTP bind port (default: 8765)")
    parser.add_argument("--token", default="", help="Optional Bearer token for HTTP mode (or set MCP_AUTH_TOKEN)")
    args = parser.parse_args()

    if args.http:
        token = args.token or os.environ.get("MCP_AUTH_TOKEN", "")
        run_http(args.host, args.port, token or None)
    else:
        run_stdio()


if __name__ == "__main__":
    main()
