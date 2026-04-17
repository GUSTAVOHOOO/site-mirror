"""
Detect whether a URL is a static site or a JavaScript-rendered SPA.
Usage: python detect_site_type.py <URL>
Prints exactly one line: TYPE: static | TYPE: spa | TYPE: unknown
"""
import sys
import urllib.parse
import requests
from bs4 import BeautifulSoup

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    )
}

SPA_SIGNALS = [
    "__NEXT_DATA__",
    "__NUXT__",
    "window.__INITIAL_STATE__",
    "window.REDUX_STATE",
    "gatsby-",
]

SPA_SCRIPT_PATTERNS = [
    "/_next/static/",
    "/static/js/main.",
    "vue.runtime",
    "react.production",
    "chunk.js",
]

SPA_META_GENERATORS = [
    "next.js", "gatsby", "nuxt", "create react app", "remix", "astro"
]

SPA_ROOT_IDS = ["root", "app", "__next", "__nuxt", "gatsby-focus-wrapper"]


def detect(url: str) -> tuple[str, str]:
    try:
        r = requests.get(url, timeout=15, headers=HEADERS)
        r.raise_for_status()
    except Exception as e:
        return "unknown", f"fetch error: {e}"

    html = r.text
    soup = BeautifulSoup(html, "lxml")

    hints = []

    # Check for SPA root mount points
    for rid in SPA_ROOT_IDS:
        el = soup.find(id=rid)
        if el:
            # Count meaningful child content
            text = el.get_text(strip=True)
            if len(text) < 100:
                hints.append(f"empty #{rid} div")

    # Check for SPA signals in raw HTML
    for sig in SPA_SIGNALS:
        if sig in html:
            hints.append(f"found {sig}")

    # Check script src patterns
    for script in soup.find_all("script", src=True):
        src = script.get("src", "")
        for pat in SPA_SCRIPT_PATTERNS:
            if pat in src:
                hints.append(f"script matches {pat}")
                break

    # Check meta generator
    meta_gen = soup.find("meta", attrs={"name": "generator"})
    if meta_gen:
        content = (meta_gen.get("content") or "").lower()
        for gen in SPA_META_GENERATORS:
            if gen in content:
                hints.append(f"meta generator: {content}")
                break

    # Check body text density
    body = soup.find("body")
    body_text = body.get_text(strip=True) if body else ""
    if len(body_text) < 200 and hints:
        hints.append(f"sparse body ({len(body_text)} chars)")

    if len(hints) >= 2:
        return "spa", "; ".join(hints[:3])
    elif len(hints) == 1 and "empty #" in hints[0]:
        return "spa", hints[0]
    elif len(body_text) > 500:
        return "static", f"body has {len(body_text)} chars of text"
    elif hints:
        return "unknown", hints[0]
    else:
        return "static", "no SPA signals detected"


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("TYPE: unknown  HINT: no URL provided")
        sys.exit(0)

    url = sys.argv[1]
    site_type, hint = detect(url)
    print(f"TYPE: {site_type}  HINT: {hint}")
