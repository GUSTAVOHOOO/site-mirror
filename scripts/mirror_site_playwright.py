"""
Site mirror template (Playwright mode) — for JavaScript-rendered SPAs.
Fill in the variables below before running.
Requires: pip install playwright && playwright install chromium
"""
import os
import re
import sys
import time
import urllib.parse
import zipfile
from pathlib import Path

import requests
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

# ── Configure these ──────────────────────────────────────────────────────────
TARGET_URL    = "https://example.com/some/page"
OUTPUT_DIR    = Path("mirrored-site")
BASE_DOMAIN   = urllib.parse.urlparse(TARGET_URL).netloc

EXCLUDED_PATHS = ["/blog", "/blogs", "/news", "/tag", "/tags"]
SECTION_FILTER = None
MAX_DEPTH = 1        # Keep low for SPAs — each page is slower to render
REQUEST_DELAY = 1.0  # SPAs need more time; be polite
CREATE_ZIP = False
# ─────────────────────────────────────────────────────────────────────────────

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    )
}

FONT_CDN_DOMAINS = {"fonts.googleapis.com", "fonts.gstatic.com", "use.typekit.net"}

session = requests.Session()
session.headers.update(HEADERS)

visited: set[str] = set()
downloaded_assets: set[str] = set()
page_count = 0
error_count = 0
css_rewritten = 0
html_rewritten = 0
css_url_assets = 0


# ── Helpers (identical to mirror_site.py) ────────────────────────────────────

def is_excluded(url: str) -> bool:
    path = urllib.parse.urlparse(url).path.lower()
    return any(path.startswith(ex) for ex in EXCLUDED_PATHS)


def in_section(url: str) -> bool:
    if SECTION_FILTER is None:
        return True
    return urllib.parse.urlparse(url).path.startswith(SECTION_FILTER)


def is_allowed_domain(url: str) -> bool:
    netloc = urllib.parse.urlparse(url).netloc
    return netloc == BASE_DOMAIN or netloc in FONT_CDN_DOMAINS


def url_to_local_path(url: str, base_dir: Path) -> Path:
    parsed = urllib.parse.urlparse(url)
    path = parsed.path.lstrip("/")
    if not path or path.endswith("/"):
        path = path + "index.html"
    elif "." not in Path(path).name:
        path = path + "/index.html"
    return base_dir / parsed.netloc / path


def abs_url_to_rel_local(abs_url: str, from_file: Path) -> str:
    local = url_to_local_path(abs_url, OUTPUT_DIR)
    try:
        return os.path.relpath(local, from_file.parent).replace("\\", "/")
    except ValueError:
        return str(local).replace("\\", "/")


def save_file(path: Path, content) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, bytes):
        path.write_bytes(content)
    else:
        path.write_text(content, encoding="utf-8")
    print(f"  Saved: {path}")


_CSS_URL_RE = re.compile(r"""url\(\s*['"]?([^'"\)\s]+)['"]?\s*\)""", re.IGNORECASE)
_CSS_IMPORT_RE = re.compile(r"""@import\s+url\(\s*['"]?([^'"\)\s]+)['"]?\s*\)""", re.IGNORECASE)


def parse_css_assets(css_text: str, css_url: str) -> None:
    global css_url_assets, error_count
    for match in _CSS_IMPORT_RE.finditer(css_text):
        import_url = urllib.parse.urljoin(css_url, match.group(1))
        parsed = urllib.parse.urlparse(import_url)
        if parsed.netloc in FONT_CDN_DOMAINS:
            try:
                r = session.get(import_url, timeout=20)
                r.raise_for_status()
                parse_css_assets(r.text, import_url)
                time.sleep(REQUEST_DELAY)
            except Exception as e:
                error_count += 1
                print(f"  Font import error {import_url}: {e}")
    for match in _CSS_URL_RE.finditer(css_text):
        raw = match.group(1).strip()
        if raw.startswith("data:"):
            continue
        abs_url = urllib.parse.urljoin(css_url, raw)
        p = urllib.parse.urlparse(abs_url)
        if p.scheme not in ("http", "https"):
            continue
        if p.netloc == BASE_DOMAIN or p.netloc in FONT_CDN_DOMAINS:
            if abs_url not in downloaded_assets:
                css_url_assets += 1
                download_asset(abs_url)


def rewrite_css_urls_from_source(css_text: str, css_url: str, css_file: Path) -> str:
    global css_rewritten
    def replace_url(match):
        raw = match.group(1).strip()
        if raw.startswith("data:"):
            return match.group(0)
        abs_url = urllib.parse.urljoin(css_url, raw)
        p = urllib.parse.urlparse(abs_url)
        if p.scheme not in ("http", "https"):
            return match.group(0)
        if p.netloc == BASE_DOMAIN or p.netloc in FONT_CDN_DOMAINS:
            local = url_to_local_path(abs_url, OUTPUT_DIR)
            try:
                rel = os.path.relpath(local, css_file.parent).replace("\\", "/")
                return f"url('{rel}')"
            except ValueError:
                return match.group(0)
        return match.group(0)
    rewritten = _CSS_URL_RE.sub(replace_url, css_text)
    if rewritten != css_text:
        css_rewritten += 1
    return rewritten


def rewrite_html_urls(html_text: str, page_url: str, html_file: Path) -> str:
    global html_rewritten
    soup = BeautifulSoup(html_text, "lxml")
    attr_map = {
        "a": ["href"], "link": ["href"], "script": ["src"],
        "img": ["src", "data-src"], "source": ["src", "srcset"],
        "video": ["src", "poster"], "audio": ["src"],
        "iframe": ["src"], "form": ["action"],
    }
    for tag, attrs in attr_map.items():
        for el in soup.find_all(tag):
            for attr in attrs:
                val = el.get(attr)
                if not val:
                    continue
                if attr == "srcset":
                    parts = []
                    for part in val.split(","):
                        part = part.strip()
                        tokens = part.split()
                        if tokens:
                            abs_u = urllib.parse.urljoin(page_url, tokens[0])
                            pu = urllib.parse.urlparse(abs_u)
                            if pu.netloc == BASE_DOMAIN:
                                tokens[0] = abs_url_to_rel_local(abs_u, html_file)
                            parts.append(" ".join(tokens))
                    el[attr] = ", ".join(parts)
                else:
                    abs_u = urllib.parse.urljoin(page_url, val)
                    pu = urllib.parse.urlparse(abs_u)
                    if pu.scheme in ("http", "https") and (
                        pu.netloc == BASE_DOMAIN or pu.netloc in FONT_CDN_DOMAINS
                    ):
                        el[attr] = abs_url_to_rel_local(abs_u, html_file)
    for style_tag in soup.find_all("style"):
        if style_tag.string:
            def inline_replace(match):
                raw = match.group(1).strip()
                if raw.startswith("data:"):
                    return match.group(0)
                abs_u = urllib.parse.urljoin(page_url, raw)
                pu = urllib.parse.urlparse(abs_u)
                if pu.scheme in ("http", "https") and (
                    pu.netloc == BASE_DOMAIN or pu.netloc in FONT_CDN_DOMAINS
                ):
                    local = url_to_local_path(abs_u, OUTPUT_DIR)
                    try:
                        rel = os.path.relpath(local, html_file.parent).replace("\\", "/")
                        return f"url('{rel}')"
                    except ValueError:
                        pass
                return match.group(0)
            style_tag.string.replace_with(_CSS_URL_RE.sub(inline_replace, style_tag.string))
    html_rewritten += 1
    return str(soup)


def download_asset(url: str) -> None:
    global error_count
    if url in downloaded_assets:
        return
    downloaded_assets.add(url)
    try:
        r = session.get(url, timeout=20)
        r.raise_for_status()
        local_path = url_to_local_path(url, OUTPUT_DIR)
        content_type = r.headers.get("content-type", "")
        if "text/css" in content_type or url.lower().endswith(".css"):
            parse_css_assets(r.text, url)
            rewritten = rewrite_css_urls_from_source(r.text, url, local_path)
            save_file(local_path, rewritten)
        else:
            save_file(local_path, r.content)
        time.sleep(REQUEST_DELAY)
    except Exception as e:
        error_count += 1
        print(f"  Asset error {url}: {e}")


# ── Playwright page fetch ─────────────────────────────────────────────────────

def fetch_rendered_html(browser_page, url: str) -> str:
    """Fetch fully JS-rendered HTML using Playwright."""
    browser_page.goto(url, wait_until="networkidle", timeout=30000)
    # Wait for common SPA mount signals
    for selector in ["#root > *", "#app > *", "#__next > *", "main", "article"]:
        try:
            browser_page.wait_for_selector(selector, timeout=3000)
            break
        except Exception:
            continue
    return browser_page.content()


# ── Page crawler ──────────────────────────────────────────────────────────────

def mirror_page(url: str, depth: int, browser_page) -> None:
    global page_count, error_count

    if url in visited or depth > MAX_DEPTH:
        return
    if is_excluded(url):
        print(f"  Skipping (excluded): {url}")
        return

    parsed = urllib.parse.urlparse(url)
    if parsed.netloc and parsed.netloc != BASE_DOMAIN:
        return

    visited.add(url)
    print(f"\n[depth={depth}] Rendering: {url}")

    try:
        rendered_html = fetch_rendered_html(browser_page, url)
    except Exception as e:
        error_count += 1
        print(f"  Render error: {e}")
        return

    soup = BeautifulSoup(rendered_html, "lxml")

    # Download linked assets
    for tag, attr in [("img", "src"), ("link", "href"), ("script", "src")]:
        for el in soup.find_all(tag):
            src = el.get(attr)
            if not src:
                continue
            abs_url = urllib.parse.urljoin(url, src)
            p = urllib.parse.urlparse(abs_url)
            if p.scheme in ("http", "https") and is_allowed_domain(abs_url):
                if not is_excluded(abs_url):
                    download_asset(abs_url)

    for el in soup.find_all(attrs={"data-src": True}):
        abs_url = urllib.parse.urljoin(url, el["data-src"])
        p = urllib.parse.urlparse(abs_url)
        if p.scheme in ("http", "https") and is_allowed_domain(abs_url):
            download_asset(abs_url)

    local_path = url_to_local_path(url, OUTPUT_DIR)
    rewritten_html = rewrite_html_urls(rendered_html, url, local_path)
    save_file(local_path, rewritten_html)
    page_count += 1

    if depth < MAX_DEPTH:
        for a in soup.find_all("a", href=True):
            href = urllib.parse.urljoin(url, a["href"])
            p = urllib.parse.urlparse(href)
            if p.netloc != BASE_DOMAIN:
                continue
            if not is_excluded(href) and in_section(href):
                mirror_page(href, depth + 1, browser_page)
            time.sleep(REQUEST_DELAY)


# ── Main ──────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    print(f"Starting Playwright mirror of: {TARGET_URL}")
    print(f"Output directory  : {OUTPUT_DIR.resolve()}")
    print(f"Max depth         : {MAX_DEPTH}")
    print(f"Excluded paths    : {EXCLUDED_PATHS}")
    print(f"Section filter    : {SECTION_FILTER or 'none (all same-domain links)'}")
    print(f"Render engine     : playwright-chromium\n")

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent=HEADERS["User-Agent"],
            viewport={"width": 1280, "height": 900},
        )
        page = context.new_page()
        mirror_page(TARGET_URL, 0, page)
        browser.close()

    zip_path = None
    if CREATE_ZIP:
        zip_path = OUTPUT_DIR.parent / f"{OUTPUT_DIR.name}.zip"
        file_count = 0
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for f in OUTPUT_DIR.rglob("*"):
                if f.is_file():
                    zf.write(f, f.relative_to(OUTPUT_DIR.parent))
                    file_count += 1

    open_with = url_to_local_path(TARGET_URL, OUTPUT_DIR).resolve()

    print("\n===MIRROR SUMMARY===")
    print(f"render_engine: playwright-chromium")
    print(f"pages_mirrored: {page_count}")
    print(f"assets_saved: {len(downloaded_assets)}")
    print(f"css_files_rewritten: {css_rewritten}")
    print(f"html_files_rewritten: {html_rewritten}")
    print(f"css_assets_from_url(): {css_url_assets}")
    print(f"errors: {error_count}")
    if zip_path:
        size_mb = zip_path.stat().st_size / (1024 * 1024)
        print(f"zip_path: {zip_path.resolve()}")
        print(f"zip_size_mb: {size_mb:.1f}")
    print(f"output_dir: {OUTPUT_DIR.resolve()}")
    print(f"open_with: {open_with}")
    print("===END SUMMARY===")
