#!/usr/bin/env python3
"""
Fetch fresh (last N days) single-round AI Agent interview posts from
Nowcoder, Juejin, and CSDN using their newest-first public search streams.
Zero third-party dependencies — works on Windows, macOS, and Linux (Python 3.10+).
"""

import argparse
import gzip
import html as html_lib
import json
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone, timedelta
from pathlib import Path

CN_TZ = timezone(timedelta(hours=8))
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

TITLE_BLOCK_KEYWORDS = (
    "学员复盘",
    "三年面试五年模拟",
    "taotoken",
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
    "参考答案",
    "学习大纲",
    "学习全景图",
    "实操指南",
    "落地实践",
    "深度剖析",
    "碎碎念",
)

TITLE_SUMMARY_REGEX = re.compile(
    r"(?:\d+\+?\s*(?:道|个|条|题).{0,8}(?:题|问|高频|面试|面经)|(?:面试题|真题)\s*\d+\+?)",
    re.IGNORECASE,
)

AD_KEYWORDS = (
    "私信领",
    "评论区扣",
    "留个111",
    "留111",
    "免费领pdf",
    "免费领资料",
    "领资料",
    "加微",
    "加vx",
    "公众号回复",
    "训练营",
    "报班",
    "一对一辅导",
    "1v1辅导",
    "陪跑",
    "内推伽",
    "扫码领取",
    "抽空带",
    "抽时间带",
    "必须是我粉丝",
    "成为粉丝",
    "taotoken",
    "同款商品",
    "小黄车",
    "商品链接",
    "付费专栏",
)

INTERVIEW_TITLE_HINTS = (
    "面经",
    "一面",
    "二面",
    "三面",
    "终面",
    "凉经",
    "实习面",
    "社招面",
    "校招面",
    "面试复盘",
    "面试记录",
    "oc",
)

AGENT_HINTS = (
    "agent",
    "智能体",
    "rag",
    "mcp",
    "llm",
    "大模型",
    "langgraph",
    "langchain",
    "harness",
    "workflow",
    "skill",
    "tool",
)

QUESTION_CUE_PATTERNS = (
    re.compile(r"(?:^|\n)\s*(?:问|Q\d*|问题\d*)\s*[:：]", re.IGNORECASE),
    re.compile(r"(?:^|\n)\s*(?:\d+[.、)）]|[一二三四五六七八九十]+、).{4,120}[？?]"),
    re.compile(r"(?:怎么|如何|为什么|区别|原理|实现|设计|手撕|定位|优化|排查).{2,70}[？?]"),
)


def http_request(
    url: str,
    *,
    method: str = "GET",
    params: dict | None = None,
    json_body: dict | None = None,
    headers: dict | None = None,
    timeout: int = 12,
) -> tuple[int, str]:
    if params:
        sep = "&" if "?" in url else "?"
        url = f"{url}{sep}{urllib.parse.urlencode(params)}"
    hdrs = {"User-Agent": USER_AGENT, "Accept-Encoding": "gzip"}
    if headers:
        hdrs.update(headers)
    data = None
    if json_body is not None:
        data = json.dumps(json_body, ensure_ascii=False).encode("utf-8")
        hdrs.setdefault("Content-Type", "application/json; charset=utf-8")
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
        if resp.headers.get("Content-Encoding", "").lower() == "gzip":
            raw = gzip.decompress(raw)
        return resp.status, raw.decode("utf-8", errors="replace")


def is_blocked(text: str, keywords: tuple[str, ...]) -> bool:
    low = text.lower()
    return any(k.lower() in low for k in keywords)


def has_any(text: str, keywords: tuple[str, ...]) -> bool:
    low = text.lower()
    return any(k.lower() in low for k in keywords)


def html_to_text(raw: str) -> str:
    txt = re.sub(r"<script\b[^>]*>.*?</script>", " ", raw, flags=re.S | re.I)
    txt = re.sub(r"<style\b[^>]*>.*?</style>", " ", txt, flags=re.S | re.I)
    txt = re.sub(r"<(?:br|p|div|li|h[1-6]|tr)\b[^>]*>", "\n", txt, flags=re.I)
    txt = re.sub(r"<[^>]+>", " ", txt)
    txt = html_lib.unescape(txt)
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in txt.splitlines()]
    return "\n".join(ln for ln in lines if ln)


def strip_hash_tags(text: str) -> str:
    return re.sub(r"#[^#\n]+#", "", text).strip()


def has_explicit_questions(body: str) -> tuple[bool, int]:
    cleaned = strip_hash_tags(body)
    if len(cleaned) < 60:
        return False, 0
    qmarks = cleaned.count("？") + cleaned.count("?")
    cues = sum(len(p.findall(cleaned)) for p in QUESTION_CUE_PATTERNS)
    if qmarks >= 2:
        return True, max(qmarks, cues)
    if cues >= 2 and qmarks >= 1:
        return True, cues
    numbered = re.findall(r"(?:^|\n)\s*\d+[.、)）]\s*[^\n]{6,120}", cleaned)
    if len(numbered) >= 3 and qmarks >= 1:
        return True, len(numbered)
    return False, 0


def fmt_ts(ts: int | float) -> tuple[str, str]:
    val = float(ts)
    if val > 10**12:
        val /= 1000.0
    dt = datetime.fromtimestamp(val, tz=CN_TZ)
    return dt.strftime("%Y-%m-%d %H:%M"), dt.strftime("%Y-%m-%d")


def within_days(published_date: str, max_age_days: int) -> bool:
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


def newer_than_watermark(published_at: str, published_date: str, watermark: str | None) -> bool:
    if not watermark or published_date == "unknown":
        return True
    if len(watermark) > 10 and published_at != "unknown":
        return published_at > watermark
    return published_date >= watermark[:10]


def load_seen(seen_path: Path | None) -> tuple[set[str], set[str], dict[str, str]]:
    seen_urls: set[str] = set()
    seen_titles: set[str] = set()
    watermarks: dict[str, str] = {}
    if not seen_path or not seen_path.exists():
        return seen_urls, seen_titles, watermarks
    try:
        data = json.loads(seen_path.read_text(encoding="utf-8-sig"))
    except Exception:
        return seen_urls, seen_titles, watermarks

    wm_map = data.get("latest_post_date_by_platform") or {}
    if isinstance(wm_map, dict):
        for k, v in wm_map.items():
            if isinstance(v, str) and v.strip():
                watermarks[k] = v.strip()

    for p in data.get("posts") or []:
        u = str(p.get("url") or "").split("?", 1)[0].strip()
        t = str(p.get("title") or "").strip()
        if u:
            seen_urls.add(u)
        if t:
            seen_titles.add(t)
    return seen_urls, seen_titles, watermarks


def fetch_nowcoder_body(url: str, fallback_text: str) -> str:
    try:
        status, page = http_request(url, timeout=12)
        if status != 200:
            return fallback_text
        for pat in (
            r'<div[^>]+class="[^"]*(?:nc-post-content|post-topic-des|feed-content-text|content-box)[^"]*"[^>]*>(.*?)</div>\s*<(?:div|section)',
            r'<article[^>]*>(.*?)</article>',
        ):
            m = re.search(pat, page, flags=re.S | re.I)
            if m:
                extracted = html_to_text(m.group(1))
                if len(extracted) > len(fallback_text):
                    return extracted
        texts = []
        for m in re.finditer(r'"content"\s*:\s*"((?:\\.|[^"\\]){80,8000})"', page):
            try:
                decoded = json.loads('"' + m.group(1) + '"')
                cleaned = html_to_text(decoded)
                if len(cleaned) > 60:
                    texts.append(cleaned)
            except Exception:
                pass
        if texts:
            best = max(texts, key=len)
            if len(best) >= len(fallback_text):
                return best
        mm = re.search(r'<meta[^>]+name="description"[^>]+content="([^"]+)"', page, flags=re.I)
        if mm:
            desc = html_lib.unescape(mm.group(1)).replace("_牛客网_牛客在手,offer不愁", "").strip()
            if len(desc) > len(fallback_text):
                return desc
    except Exception:
        pass
    return fallback_text


def fetch_article_body(url: str, platform: str, fallback_text: str) -> str:
    try:
        status, page = http_request(url, timeout=12)
        if status != 200:
            return fallback_text
        if platform == "csdn":
            m = re.search(
                r'<div[^>]+id="content_views"[^>]*>(.*?)</div>\s*(?:<div[^>]+class="[^"]*more-toolbox|</article>)',
                page,
                flags=re.S | re.I,
            )
            if not m:
                m = re.search(r'<article[^>]*>(.*?)</article>', page, flags=re.S | re.I)
            if m:
                txt = html_to_text(m.group(1))
                if len(txt) > len(fallback_text):
                    return txt
        elif platform == "juejin":
            m = re.search(
                r'<div[^>]+class="[^"]*markdown-body[^"]*"[^>]*>(.*?)</div>\s*<div[^>]+class="[^"]*article-end',
                page,
                flags=re.S | re.I,
            )
            if not m:
                m = re.search(r'<article[^>]*>(.*?)</article>', page, flags=re.S | re.I)
            if m:
                txt = html_to_text(m.group(1))
                if len(txt) > len(fallback_text):
                    return txt
    except Exception:
        pass
    return fallback_text


def fetch_nowcoder(
    seen_urls: set[str],
    seen_titles: set[str],
    watermark: str | None,
    max_age_days: int,
    limit: int,
) -> dict:
    queries = ["Agent 一面", "Agent 二面", "Agent 面经", "智能体 面经"]
    headers = {
        "Accept": "application/json, text/plain, */*",
        "Origin": "https://www.nowcoder.com",
        "Referer": "https://www.nowcoder.com/",
    }
    raw_seen: set[str] = set()
    candidates = []
    skipped_old = 0
    skipped_ad_or_summary = 0
    skipped_no_q = 0

    for q in queries:
        try:
            _, raw = http_request(
                "https://gw-c.nowcoder.com/api/sparta/pc/search",
                method="POST",
                json_body={"type": "all", "query": q, "page": 1, "order": "create", "tag": [], "gioParams": {}},
                headers=headers,
            )
            records = (json.loads(raw).get("data") or {}).get("records") or []
        except Exception:
            continue

        for rec in records:
            dd = rec.get("data") or {}
            sub = dd.get("contentData") or dd.get("momentData") or {}
            if not isinstance(sub, dict):
                continue
            ct = dd.get("contentType")
            cid = str(dd.get("contentId") or sub.get("id") or "").strip()
            uuid = str(sub.get("uuid") or "").strip()
            if not cid and not uuid:
                continue
            if ct == 250 and cid:
                url = f"https://www.nowcoder.com/discuss/{cid}"
            elif uuid:
                url = f"https://www.nowcoder.com/feed/main/detail/{uuid}"
            else:
                url = f"https://www.nowcoder.com/discuss/{cid}"

            if url in raw_seen or url in seen_urls:
                continue
            raw_seen.add(url)

            title = str(sub.get("title") or "").strip()
            if not title or title in seen_titles:
                continue

            ts = sub.get("createTime") or sub.get("createdAt") or 0
            if not ts:
                continue
            published_at, published_date = fmt_ts(ts)
            if not within_days(published_date, max_age_days) or not newer_than_watermark(published_at, published_date, watermark):
                skipped_old += 1
                continue

            author = str((dd.get("userBrief") or {}).get("nickname") or "").strip()
            snippet = html_to_text(str(sub.get("content") or ""))

            if is_blocked(title, TITLE_BLOCK_KEYWORDS) or TITLE_SUMMARY_REGEX.search(title):
                skipped_ad_or_summary += 1
                continue
            if not has_any(title, INTERVIEW_TITLE_HINTS):
                skipped_ad_or_summary += 1
                continue
            if not has_any(title + " " + snippet, AGENT_HINTS):
                continue

            candidates.append({
                "title": title,
                "author": author,
                "url": url,
                "published_at": published_at,
                "published_date": published_date,
                "snippet": snippet,
            })

    candidates.sort(key=lambda x: x["published_at"], reverse=True)
    posts = []
    for c in candidates[: max(limit * 3, 12)]:
        if len(posts) >= limit:
            break
        body = fetch_nowcoder_body(c["url"], c["snippet"])
        if is_blocked(body, AD_KEYWORDS):
            skipped_ad_or_summary += 1
            continue
        if not has_any(c["title"] + " " + body, AGENT_HINTS):
            continue
        ok_q, q_signals = has_explicit_questions(body)
        if not ok_q:
            skipped_no_q += 1
            continue
        posts.append({
            "platform": "牛客网",
            "title": c["title"],
            "author": c["author"],
            "published_at": c["published_at"],
            "published_date": c["published_date"],
            "url": c["url"],
            "question_signals": q_signals,
            "body": body[:2400],
        })

    return {
        "ok": True,
        "watermark": watermark,
        "skipped_old": skipped_old,
        "skipped_ad_or_summary": skipped_ad_or_summary,
        "skipped_no_questions": skipped_no_q,
        "count": len(posts),
        "posts": posts,
    }


def fetch_juejin_and_csdn(
    seen_urls: set[str],
    seen_titles: set[str],
    watermark: str | None,
    max_age_days: int,
    limit: int,
) -> dict:
    raw_seen: set[str] = set()
    candidates = []
    skipped_old = 0
    skipped_ad_or_summary = 0
    skipped_no_q = 0

    # 1. Juejin: search_type=2 (last 7 days), sort_type=1 (newest)
    jj_headers = {
        "Accept": "application/json, text/plain, */*",
        "Origin": "https://juejin.cn",
        "Referer": "https://juejin.cn/",
    }
    search_type = 2 if max_age_days <= 7 else 3
    for q in ["Agent 面经", "Agent 一面", "Agent 二面", "智能体 面经"]:
        try:
            _, raw = http_request(
                "https://api.juejin.cn/search_api/v1/search",
                method="POST",
                json_body={
                    "key_word": q,
                    "id_type": 0,
                    "cursor": "0",
                    "limit": 15,
                    "search_type": search_type,
                    "sort_type": 1,
                    "version": 1,
                },
                headers=jj_headers,
            )
            items = json.loads(raw).get("data") or []
        except Exception:
            continue
        for it in items:
            if it.get("result_type") != 2:
                continue
            rm = it.get("result_model") or {}
            ai = rm.get("article_info") or {}
            aid = str(ai.get("article_id") or "").strip()
            if not aid:
                continue
            url = f"https://juejin.cn/post/{aid}"
            if url in raw_seen or url in seen_urls:
                continue
            raw_seen.add(url)
            title = str(ai.get("title") or "").strip()
            if not title or title in seen_titles:
                continue
            ctime = ai.get("ctime") or 0
            if not ctime:
                continue
            published_at, published_date = fmt_ts(ctime)
            if not within_days(published_date, max_age_days) or not newer_than_watermark(published_at, published_date, watermark):
                skipped_old += 1
                continue
            if is_blocked(title, TITLE_BLOCK_KEYWORDS) or TITLE_SUMMARY_REGEX.search(title):
                skipped_ad_or_summary += 1
                continue
            if not has_any(title, INTERVIEW_TITLE_HINTS):
                skipped_ad_or_summary += 1
                continue
            brief = str(ai.get("brief_content") or "").strip()
            if not has_any(title + " " + brief, AGENT_HINTS):
                continue
            author = str((rm.get("author_user_info") or {}).get("user_name") or "").strip()
            candidates.append({
                "sub_platform": "juejin",
                "platform_label": "稀土掘金",
                "title": title,
                "author": author,
                "url": url,
                "published_at": published_at,
                "published_date": published_date,
                "snippet": brief,
            })

    # 2. CSDN: s=new, tm=7 (last 7 days) or 30
    csdn_headers = {
        "Accept": "application/json, text/plain, */*",
        "Referer": "https://so.csdn.net/",
    }
    tm = 7 if max_age_days <= 7 else 30
    for q in ["Agent 一面 面经", "Agent 二面 面经", "Agent 凉经", "AI Agent 面经"]:
        try:
            _, raw = http_request(
                "https://so.csdn.net/api/v3/search",
                params={"q": q, "t": "blog", "p": 1, "s": "new", "tm": tm, "lv": -1, "ft": 0},
                headers=csdn_headers,
            )
            items = json.loads(raw).get("result_vos") or []
        except Exception:
            continue
        for it in items:
            raw_url = str(it.get("url") or "").split("?", 1)[0].strip()
            if not raw_url or "blog.csdn.net" not in raw_url:
                continue
            if raw_url in raw_seen or raw_url in seen_urls:
                continue
            raw_seen.add(raw_url)
            title = re.sub(r"</?em>", "", str(it.get("title") or "")).strip()
            if not title or title in seen_titles:
                continue
            cdate = str(it.get("create_time_str") or "").strip()[:10]
            if not within_days(cdate, max_age_days) or not newer_than_watermark(cdate, cdate, watermark):
                skipped_old += 1
                continue
            if is_blocked(title, TITLE_BLOCK_KEYWORDS) or TITLE_SUMMARY_REGEX.search(title):
                skipped_ad_or_summary += 1
                continue
            if not has_any(title, INTERVIEW_TITLE_HINTS):
                skipped_ad_or_summary += 1
                continue
            desc = re.sub(r"</?em>", "", str(it.get("description") or "")).strip()
            if not has_any(title + " " + desc, AGENT_HINTS):
                continue
            candidates.append({
                "sub_platform": "csdn",
                "platform_label": "CSDN",
                "title": title,
                "author": str(it.get("nickname") or it.get("author") or "").strip(),
                "url": raw_url,
                "published_at": cdate,
                "published_date": cdate,
                "snippet": desc,
            })

    candidates.sort(key=lambda x: x["published_at"], reverse=True)
    posts = []
    for c in candidates[: max(limit * 3, 15)]:
        if len(posts) >= limit:
            break
        body = fetch_article_body(c["url"], c["sub_platform"], c["snippet"])
        if is_blocked(body, AD_KEYWORDS):
            skipped_ad_or_summary += 1
            continue
        ok_q, q_signals = has_explicit_questions(body)
        if not ok_q:
            skipped_no_q += 1
            continue
        posts.append({
            "platform": c["platform_label"],
            "title": c["title"],
            "author": c["author"],
            "published_at": c["published_at"],
            "published_date": c["published_date"],
            "url": c["url"],
            "question_signals": q_signals,
            "body": body[:2400],
        })

    return {
        "ok": True,
        "watermark": watermark,
        "skipped_old": skipped_old,
        "skipped_ad_or_summary": skipped_ad_or_summary,
        "skipped_no_questions": skipped_no_q,
        "count": len(posts),
        "posts": posts,
    }


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(
        description="Fetch fresh (last N days) single-round AI Agent interviews from Nowcoder, Juejin, and CSDN."
    )
    parser.add_argument("--seen-file", default="", help="Optional path to seen_posts.json for deduplication & watermarks")
    parser.add_argument("--max-age-days", type=int, default=7, help="Hard freshness window in days (default: 7)")
    parser.add_argument("--limit", type=int, default=8, help="Max candidate posts per platform group (default: 8)")
    parser.add_argument("--ignore-watermark", action="store_true", help="Ignore seen history and watermarks")
    args = parser.parse_args()

    seen_path = Path(args.seen_file).expanduser() if args.seen_file else None
    seen_urls, seen_titles, watermarks = load_seen(seen_path)
    if args.ignore_watermark:
        seen_urls, seen_titles, watermarks = set(), set(), {}

    nc = fetch_nowcoder(seen_urls, seen_titles, watermarks.get("牛客网"), args.max_age_days, args.limit)
    jj_csdn = fetch_juejin_and_csdn(seen_urls, seen_titles, watermarks.get("掘金 / CSDN"), args.max_age_days, args.limit)

    print(json.dumps({
        "ok": True,
        "max_age_days": args.max_age_days,
        "nowcoder": nc,
        "juejin_csdn": jj_csdn,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
