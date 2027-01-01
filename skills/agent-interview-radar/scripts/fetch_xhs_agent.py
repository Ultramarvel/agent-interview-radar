#!/usr/bin/env python3
"""
Fetch fresh (last N days) single-round AI Agent interview notes from Xiaohongshu
via xiaohongshu-cli (`xhs`), with strict anti-summary, anti-video, anti-goods-card,
anti-pinned-comment-ad, and concrete-question filters.
Zero third-party dependencies — works on Windows, macOS, and Linux (Python 3.10+).
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

CN_TZ = timezone(timedelta(hours=8))

AUTHOR_BLOCK_KEYWORDS = (
    "面试辅导",
    "代理面试",
    "训练营",
    "机构",
    "教ai",
    "卖课",
    "题库",
    "上岸辅导",
)

TITLE_BLOCK_KEYWORDS = (
    "学员复盘",
    "三年面试五年模拟",
    "资料免费领",
    "pdf免费",
    "保姆级八股",
    "全整理",
    "整理",
    "汇总",
    "总结",
    "盘点",
    "宝典",
    "指南",
    "攻略",
    "合集",
    "精选",
    "题集",
    "题库",
    "八股",
    "高频面试题",
    "高频题",
    "必考题",
    "必考",
    "面试题怎么答",
    "面试要求",
    "参考答案",
)

TITLE_SUMMARY_REGEX = re.compile(
    r"(?:\d+\+?\s*(?:道|个|条|题).{0,8}(?:题|问|高频|面试)|(?:面试题|真题)\s*\d+\+?)",
    re.IGNORECASE,
)

AD_KEYWORDS = (
    "私信领",
    "评论区扣",
    "评论区留",
    "扣1",
    "扣 1",
    "留111",
    "留个111",
    "留个 111",
    "留1",
    "扣666",
    "免费领pdf",
    "免费领资料",
    "领资料",
    "页 pdf",
    "页pdf",
    "随书附",
    "加微",
    "加vx",
    "加v",
    "公众号回复",
    "训练营",
    "报班",
    "一对一辅导",
    "1v1辅导",
    "模拟面试服务",
    "扫码领取",
    "抽空带",
    "抽时间带",
    "带几个",
    "带几位",
    "从0-1搞定",
    "从0到1搞定",
    "从0开始学",
    "必须是我粉丝",
    "成为我粉丝",
    "成为粉丝",
    "现在关我也算",
    "没有时间勿扰",
    "晚上有1-2小时",
    "晚上能抽出",
    "本期学习",
    "no💰",
    "遛个",
    "留个",
    "岁之间",
    "核心岗月",
    "大厂核心",
    "市场急缺",
    "免费带",
    "进群领",
    "学习群",
    "交流群",
    "刷题群",
    "资料包",
    "网盘",
    "看主页",
    "主页置顶",
    "主页简介",
    "付费专栏",
    "有偿",
    "小黄车",
    "左下角",
    "商品链接",
    "橱窗",
    "陪跑",
    "内推伽",
    "同款商品",
    "项目源码",
    "面试题库",
)

COMMERCE_COMMENT_KEYWORDS = (
    "价格可以",
    "价格实惠",
    "很划算",
    "物超所值",
    "性价比很高",
    "资料齐全",
    "资料很齐全",
    "买了",
    "已买",
    "已拍",
    "拍了",
    "下单了",
    "收到资料",
    "发货",
    "小黄车",
    "商品链接",
    "橱窗",
    "0.9",
    "9.9",
    "几块钱",
)

COMMERCE_NOTE_FIELDS = (
    "goods",
    "goods_info",
    "goods_list",
    "goods_card",
    "commodity",
    "commerce",
    "business_binds",
    "product_info",
    "products",
    "widgets",
)

COMMENT_BAIT_REPLIES = {"1", "11", "111", "66", "666", "求带", "求资料", "想要", "蹲", "已关", "已关注"}

QUESTION_CUE_PATTERNS = (
    re.compile(r"(?:^|\n)\s*(?:问|Q\d*|问题\d*)\s*[:：]", re.IGNORECASE),
    re.compile(r"(?:^|\n)\s*(?:\d+[.、)）]|[一二三四五六七八九十]+、).{4,80}[？?]"),
    re.compile(r"(?:怎么|如何|为什么|区别|原理|实现|设计|手撕|聊一下|讲一下|介绍一下).{2,60}[？?]"),
)


def find_xhs_executable(explicit_path: str | None = None) -> str | None:
    if explicit_path:
        p = Path(explicit_path).expanduser()
        return str(p) if p.exists() else None
    found = shutil.which("xhs")
    if found:
        return found
    home = Path.home()
    candidates = [
        home / ".local" / "bin" / "xhs.exe",
        home / ".local" / "bin" / "xhs",
        home / ".cargo" / "bin" / "xhs",
    ]
    for c in candidates:
        if c.exists():
            return str(c)
    return None


def is_blocked_text(text: str, keywords: tuple[str, ...]) -> bool:
    low = text.lower()
    return any(k.lower() in low for k in keywords)


def has_commerce_field(note: dict) -> bool:
    return any(bool(note.get(key)) for key in COMMERCE_NOTE_FIELDS)


def strip_hashtags(desc: str) -> str:
    cleaned = re.sub(r"#[^#\n]+\[话题\]#", "", desc)
    cleaned = re.sub(r"#[^\s#]+", "", cleaned)
    return cleaned.strip()


def has_explicit_interview_questions(desc: str) -> tuple[bool, int]:
    body = strip_hashtags(desc)
    if len(body) < 80:
        return False, 0
    qmark_count = body.count("？") + body.count("?")
    cue_hits = sum(len(pat.findall(body)) for pat in QUESTION_CUE_PATTERNS)
    if qmark_count >= 2:
        return True, max(qmark_count, cue_hits)
    if cue_hits >= 2 and qmark_count >= 1:
        return True, cue_hits
    return False, 0


def run_xhs(xhs_exe: str, args: list[str]) -> dict:
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    proc = subprocess.run(
        [xhs_exe, *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        timeout=45,
    )
    stdout = proc.stdout.strip()
    if not stdout:
        return {"ok": False, "error": {"code": "empty_output", "message": proc.stderr.strip() or f"exit={proc.returncode}"}}
    try:
        return json.loads(stdout)
    except json.JSONDecodeError:
        idx = stdout.find("{")
        if idx >= 0:
            try:
                return json.loads(stdout[idx:])
            except json.JSONDecodeError:
                pass
        return {"ok": False, "error": {"code": "invalid_json", "message": stdout[:300]}}


def check_comments_for_ads_or_goods(
    xhs_exe: str, note_id: str, xsec_token: str, note_time_ms: int | None
) -> tuple[bool, str, list[str]]:
    cmd_args = ["comments", note_id]
    if xsec_token:
        cmd_args.extend(["--xsec-token", xsec_token])
    cmd_args.append("--json")

    res = run_xhs(xhs_exe, cmd_args)
    if not res.get("ok"):
        return False, "", []

    comments = (res.get("data") or {}).get("comments") or []
    author_or_pinned: list[str] = []
    bait_reply_count = 0

    for c in comments[:15]:
        content = str(c.get("content") or "").strip()
        tags = set(c.get("show_tags") or [])
        is_pinned = "user_top" in tags or "top" in tags
        is_author = "is_author" in tags
        cmt_time = c.get("create_time")

        if note_time_ms and cmt_time and int(cmt_time) + 60_000 < int(note_time_ms):
            return True, "检测到商品卡历史买家评价注入（评论时间早于发帖时间）", author_or_pinned

        if is_blocked_text(content, COMMERCE_COMMENT_KEYWORDS):
            return True, f"评论区含商品购买/价格评价特征: {content[:80]}", author_or_pinned

        if is_pinned or is_author:
            author_or_pinned.append(f"[{'置顶/' if is_pinned else ''}{'作者' if is_author else '评论'}] {content[:300]}")
            if is_blocked_text(content, AD_KEYWORDS):
                return True, f"置顶/作者评论含引流广告: {content[:80]}", author_or_pinned

        for sc in (c.get("sub_comments") or [])[:5]:
            sc_content = str(sc.get("content") or "").strip()
            sc_tags = set(sc.get("show_tags") or [])
            if "is_author" in sc_tags and is_blocked_text(sc_content, AD_KEYWORDS):
                return True, f"作者回复含引流广告: {sc_content[:80]}", author_or_pinned

        norm = re.sub(r"\s+", "", content)
        if norm in COMMENT_BAIT_REPLIES:
            bait_reply_count += 1

    if bait_reply_count >= 2:
        return True, f"评论区存在多条引流互动回复（共 {bait_reply_count} 条）", author_or_pinned

    return False, "", author_or_pinned


def load_seen(seen_path: Path | None) -> tuple[set[str], set[str], str | None]:
    seen_ids: set[str] = set()
    seen_titles: set[str] = set()
    watermark: str | None = None
    if not seen_path or not seen_path.exists():
        return seen_ids, seen_titles, watermark
    try:
        data = json.loads(seen_path.read_text(encoding="utf-8-sig"))
    except Exception:
        return seen_ids, seen_titles, watermark

    wm_map = data.get("latest_post_date_by_platform") or {}
    if isinstance(wm_map, dict):
        wm = wm_map.get("小红书")
        if isinstance(wm, str) and wm.strip():
            watermark = wm.strip()

    for p in data.get("posts") or []:
        url = str(p.get("url") or "")
        title = str(p.get("title") or "").strip()
        if title:
            seen_titles.add(title)
        if "/explore/" in url:
            nid = url.split("/explore/", 1)[1].split("?", 1)[0].strip()
            if nid:
                seen_ids.add(nid)
    return seen_ids, seen_titles, watermark


def is_within_freshness_window(published_date: str, max_age_days: int) -> bool:
    if max_age_days <= 0:
        return True
    if not published_date or published_date == "unknown":
        return False
    try:
        pub = datetime.strptime(published_date[:10], "%Y-%m-%d").replace(tzinfo=CN_TZ)
        now = datetime.now(tz=CN_TZ)
        return (now - pub).days <= max_age_days
    except Exception:
        return False


def is_newer_than_watermark(published_at: str, published_date: str, watermark: str | None) -> bool:
    if not watermark or published_date == "unknown":
        return True
    if len(watermark) > 10 and published_at != "unknown":
        return published_at > watermark
    return published_date >= watermark[:10]


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(
        description="Fetch fresh Xiaohongshu AI Agent interview notes with strict anti-ad/anti-goods/question filters."
    )
    parser.add_argument("--query", default="Agent 一面 面经", help="Search keyword")
    parser.add_argument("--seen-file", default="", help="Optional path to seen_posts.json")
    parser.add_argument("--max-read", type=int, default=10, help="Max candidate notes to inspect (default: 10)")
    parser.add_argument("--max-age-days", type=int, default=7, help="Hard freshness window in days (default: 7)")
    parser.add_argument("--xhs-bin", default="", help="Optional explicit path to xhs executable")
    parser.add_argument("--ignore-watermark", action="store_true", help="Ignore seen history and watermarks")
    args = parser.parse_args()

    xhs_exe = find_xhs_executable(args.xhs_bin or None)
    if not xhs_exe:
        print(json.dumps({
            "ok": False,
            "code": "XHS_NOT_INSTALLED",
            "message": "未检测到 xiaohongshu-cli（xhs）。请先运行 `uv tool install xiaohongshu-cli` 并执行 `xhs login --qrcode` 完成扫码登录。",
        }, ensure_ascii=False, indent=2))
        return

    status = run_xhs(xhs_exe, ["status", "--json"])
    if not status.get("ok") or not (status.get("data") or {}).get("authenticated"):
        print(json.dumps({
            "ok": False,
            "code": "AUTH_EXPIRED",
            "message": "小红书登录态已失效或未登录，请在本机终端重新执行 `xhs login --qrcode` 扫码登录。",
            "detail": status.get("error"),
        }, ensure_ascii=False, indent=2))
        return

    seen_path = Path(args.seen_file).expanduser() if args.seen_file else None
    seen_ids, seen_titles, watermark = load_seen(seen_path)
    if args.ignore_watermark:
        seen_ids, seen_titles, watermark = set(), set(), None

    search_res = run_xhs(xhs_exe, ["search", args.query, "--sort", "latest", "--type", "image", "--json"])
    if not search_res.get("ok"):
        print(json.dumps({
            "ok": False,
            "code": "SEARCH_FAILED",
            "message": "小红书搜索失败",
            "detail": search_res.get("error"),
        }, ensure_ascii=False, indent=2))
        return

    items = (search_res.get("data") or {}).get("items") or []
    candidates = []
    skipped_ads = 0
    skipped_videos = 0
    for item in items:
        nid = str(item.get("id") or "").strip()
        if not nid or "#" in nid:
            continue
        nc = item.get("note_card") or {}
        if str(nc.get("type") or "").lower() == "video":
            skipped_videos += 1
            continue
        if has_commerce_field(nc):
            skipped_ads += 1
            continue
        title = str(nc.get("display_title") or "").strip()
        author = str((nc.get("user") or {}).get("nickname") or "").strip()
        if not title:
            continue
        if nid in seen_ids or title in seen_titles:
            continue
        if (
            is_blocked_text(author, AUTHOR_BLOCK_KEYWORDS)
            or is_blocked_text(title, TITLE_BLOCK_KEYWORDS)
            or TITLE_SUMMARY_REGEX.search(title)
        ):
            skipped_ads += 1
            continue
        candidates.append({
            "id": nid,
            "title": title,
            "xsec_token": str(item.get("xsec_token") or ""),
            "author": author,
            "likes": str((nc.get("interact_info") or {}).get("liked_count") or "0"),
        })

    notes = []
    skipped_older = 0
    skipped_no_questions = 0
    skipped_comment_or_goods = 0
    for cand in candidates[: max(1, min(args.max_read, 15))]:
        read_args = ["read", cand["id"]]
        if cand["xsec_token"]:
            read_args.extend(["--xsec-token", cand["xsec_token"]])
        read_args.append("--json")

        detail = run_xhs(xhs_exe, read_args)
        if not detail.get("ok"):
            continue
        data = detail.get("data") or {}
        note = data.get("note")
        if not note:
            d_items = data.get("items") or []
            if d_items:
                note = d_items[0].get("note_card") or {}
        if not isinstance(note, dict):
            continue

        if str(note.get("type") or "").lower() == "video":
            skipped_videos += 1
            continue
        if has_commerce_field(note):
            skipped_comment_or_goods += 1
            continue

        ts = note.get("time")
        ts_ms = int(ts) if ts else None
        published_at = "unknown"
        published_date = "unknown"
        if ts_ms:
            dt = datetime.fromtimestamp(ts_ms / 1000.0, tz=CN_TZ)
            published_at = dt.strftime("%Y-%m-%d %H:%M")
            published_date = dt.strftime("%Y-%m-%d")

        if not is_within_freshness_window(published_date, args.max_age_days):
            skipped_older += 1
            continue
        if not is_newer_than_watermark(published_at, published_date, watermark):
            skipped_older += 1
            continue

        desc = str(note.get("desc") or "").strip()
        if is_blocked_text(desc, AD_KEYWORDS):
            skipped_ads += 1
            continue

        has_q, q_signals = has_explicit_interview_questions(desc)
        if not has_q:
            skipped_no_questions += 1
            continue

        is_bad, _, pinned_or_author_comments = check_comments_for_ads_or_goods(
            xhs_exe, cand["id"], cand["xsec_token"], ts_ms
        )
        if is_bad:
            skipped_comment_or_goods += 1
            continue

        url = f"https://www.xiaohongshu.com/explore/{cand['id']}"
        if cand["xsec_token"]:
            url += f"?xsec_token={cand['xsec_token']}&xsec_source=pc_search"

        notes.append({
            "id": cand["id"],
            "title": str(note.get("title") or cand["title"]).strip(),
            "author": str((note.get("user") or {}).get("nickname") or cand["author"]).strip(),
            "published_at": published_at,
            "published_date": published_date,
            "likes": cand["likes"],
            "question_signals": q_signals,
            "pinned_or_author_comments": pinned_or_author_comments,
            "url": url,
            "desc": desc[:1800],
        })

    notes.sort(key=lambda x: x.get("published_at") or "", reverse=True)
    print(json.dumps({
        "ok": True,
        "query": args.query,
        "watermark": watermark,
        "skipped_older_count": skipped_older,
        "skipped_videos_count": skipped_videos,
        "skipped_ads_count": skipped_ads,
        "skipped_no_questions_count": skipped_no_questions,
        "skipped_comment_or_goods_count": skipped_comment_or_goods,
        "notes_count": len(notes),
        "notes": notes,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
