#!/usr/bin/env python3
"""
Resolve Vertex AI Search grounding redirect URLs to their real destination URLs.
Zero third-party dependencies — works on Windows, macOS, and Linux (Python 3.10+).
"""

import sys
import urllib.error
import urllib.request

ALLOWED_PREFIX = "https://vertexaisearch.cloud.google.com/grounding-api-redirect/"


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def resolve_one(url: str) -> str:
    if not url.startswith(ALLOWED_PREFIX):
        return f"SKIP | {url}"
    opener = urllib.request.build_opener(_NoRedirectHandler())
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "Mozilla/5.0"})
    try:
        with opener.open(req, timeout=10) as resp:
            loc = resp.headers.get("Location")
            return f"OK | {loc}" if loc else f"NO_LOCATION | {url}"
    except urllib.error.HTTPError as e:
        loc = e.headers.get("Location") if e.headers else None
        if loc:
            return f"OK | {loc}"
        return f"ERR | HTTP {e.code}"
    except Exception as e:
        return f"ERR | {e}"


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    urls = sys.argv[1:]
    if not urls:
        print("Usage: python resolve_urls.py <redirect_url_1> [redirect_url_2 ...]", file=sys.stderr)
        sys.exit(2)
    for u in urls:
        print(resolve_one(u.strip()))


if __name__ == "__main__":
    main()
