"""
Site mirror template — fill in the variables below before running.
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

# ── Configure these ──────────────────────────────────────────────────────────
TARGET_URL    = "https://example.com/some/page"
OUTPUT_DIR    = Path("mirrored-site")
BASE_DOMAIN   = urllib.parse.urlparse(TARGET_URL).netloc  # auto-derived

# Path prefixes to skip entirely (e.g. blogs, news, tags)
EXCLUDED_PATHS = ["/blog", "/blogs", "/news", "/tag", "/tags"]

# Only follow links whose path starts with this prefix (set to None for all)
SECTION_FILTER = None  # e.g. "/architecture/"

# How many link levels deep to crawl (0 = only the target page)
MAX_DEPTH = 2

# Polite delay between requests (seconds)
REQUEST_DELAY = 0.3

# Pack everything into a ZIP when done (True/False)
CREATE_ZIP = False
# ─────────────────────────────────────────────────────────────────────────────

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    )
}

# Cross-domain allowlist for font CDNs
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


# ── Helpers ───────────────────────────────────────────────────────────────────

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
    """Convert an absolute URL to a relative path from from_file's location."""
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


# ── CSS asset extraction & rewriting ─────────────────────────────────────────

_CSS_URL_RE = re.compile(r"""url\(\s*['"]?([^'"\)\s]+)['"]?\s*\)""", re.IGNORECASE)
_CSS_IMPORT_RE = re.compile(r"""@import\s+url\(\s*['"]?([^'"\)\s]+)['"]?\s*\)""", re.IGNORECASE)
_FONT_EXT = {".woff", ".woff2", ".ttf", ".otf", ".eot"}
# Matches bare base64 strings (no data: prefix) that appear inside url() — not valid URLs
_BARE_BASE64_RE = re.compile(r"^[A-Za-z0-9+/]{64,}={0,2}$")


def _is_bare_base64(s: str) -> bool:
    return bool(_BARE_BASE64_RE.match(s))


def parse_css_assets(css_text: str, css_url: str) -> None:
    """Download all assets referenced via url() inside a CSS file."""
    global css_url_assets, error_count

    # Handle @import url() for Google Fonts — fetch the remote CSS first
    for match in _CSS_IMPORT_RE.finditer(css_text):
        import_url = urllib.parse.urljoin(css_url, match.group(1))
        parsed = urllib.parse.urlparse(import_url)
        if parsed.netloc in FONT_CDN_DOMAINS:
            try:
                r = session.get(import_url, timeout=20)
                r.raise_for_status()
                # Recurse into the imported CSS to grab actual font files
                parse_css_assets(r.text, import_url)
                time.sleep(REQUEST_DELAY)
            except Exception as e:
                error_count += 1
                print(f"  Font import error {import_url}: {e}")

    # Download all url() assets
    for match in _CSS_URL_RE.finditer(css_text):
        raw = match.group(1).strip()
        if raw.startswith("data:") or _is_bare_base64(raw):
            continue
        abs_url = urllib.parse.urljoin(css_url, raw)
        p = urllib.parse.urlparse(abs_url)
        if p.scheme not in ("http", "https"):
            continue
        if p.netloc == BASE_DOMAIN or p.netloc in FONT_CDN_DOMAINS:
            if abs_url not in downloaded_assets:
                css_url_assets += 1
                download_asset(abs_url)


def rewrite_css_urls(css_text: str, css_file: Path) -> str:
    """Rewrite url() in CSS to relative local paths."""
    global css_rewritten

    def replace_url(match):
        raw = match.group(1).strip()
        if raw.startswith("data:") or _is_bare_base64(raw):
            return match.group(0)
        # Reconstruct the absolute URL from the original CSS file's URL
        # We don't have the source URL here so we derive it from the local path
        local_abs = (css_file.parent / raw).resolve()
        try:
            rel = os.path.relpath(local_abs, css_file.parent).replace("\\", "/")
        except ValueError:
            return match.group(0)
        return f"url('{rel}')"

    rewritten = _CSS_URL_RE.sub(replace_url, css_text)
    if rewritten != css_text:
        css_rewritten += 1
    return rewritten


def rewrite_css_urls_from_source(css_text: str, css_url: str, css_file: Path) -> str:
    """Rewrite url() in CSS using the original source URL for correct resolution."""
    global css_rewritten

    def replace_url(match):
        raw = match.group(1).strip()
        if raw.startswith("data:") or _is_bare_base64(raw):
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


# ── HTML URL rewriting ────────────────────────────────────────────────────────

def rewrite_html_urls(html_text: str, page_url: str, html_file: Path) -> str:
    """Rewrite all same-domain asset URLs in HTML to relative local paths."""
    global html_rewritten

    soup = BeautifulSoup(html_text, "lxml")

    # Rewrite tag attributes
    attr_map = {
        "a": ["href"],
        "link": ["href"],
        "script": ["src"],
        "img": ["src", "data-src"],
        "source": ["src", "srcset"],
        "video": ["src", "poster"],
        "audio": ["src"],
        "iframe": ["src"],
        "form": ["action"],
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

    # Rewrite inline <style> blocks
    for style_tag in soup.find_all("style"):
        if style_tag.string:
            # Use a simple absolute-to-relative substitution for inline styles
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


# ── Asset download ────────────────────────────────────────────────────────────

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
            # Parse nested assets before saving
            parse_css_assets(r.text, url)
            # Rewrite url() to local paths
            rewritten = rewrite_css_urls_from_source(r.text, url, local_path)
            save_file(local_path, rewritten)
        else:
            save_file(local_path, r.content)

        time.sleep(REQUEST_DELAY)
    except Exception as e:
        error_count += 1
        print(f"  Asset error {url}: {e}")


# ── Page crawler ──────────────────────────────────────────────────────────────

def mirror_page(url: str, depth: int = 0) -> None:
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
    print(f"\n[depth={depth}] Mirroring: {url}")

    try:
        r = session.get(url, timeout=30)
        r.raise_for_status()
    except Exception as e:
        error_count += 1
        print(f"  Fetch error: {e}")
        return

    soup = BeautifulSoup(r.text, "lxml")

    # Download linked assets (CSS, images, JS)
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

    # Also grab data-src (lazy-loaded images)
    for el in soup.find_all(attrs={"data-src": True}):
        abs_url = urllib.parse.urljoin(url, el["data-src"])
        p = urllib.parse.urlparse(abs_url)
        if p.scheme in ("http", "https") and is_allowed_domain(abs_url):
            download_asset(abs_url)

    # Rewrite HTML and save
    local_path = url_to_local_path(url, OUTPUT_DIR)
    rewritten_html = rewrite_html_urls(r.text, url, local_path)
    save_file(local_path, rewritten_html)
    page_count += 1

    if depth < MAX_DEPTH:
        for a in soup.find_all("a", href=True):
            href = urllib.parse.urljoin(url, a["href"])
            p = urllib.parse.urlparse(href)
            if p.netloc != BASE_DOMAIN:
                continue
            if not is_excluded(href) and in_section(href):
                mirror_page(href, depth + 1)
            time.sleep(REQUEST_DELAY)


# ── ZIP packaging ─────────────────────────────────────────────────────────────

def create_zip() -> Path:
    zip_path = OUTPUT_DIR.parent / f"{OUTPUT_DIR.name}.zip"
    file_count = 0
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in OUTPUT_DIR.rglob("*"):
            if f.is_file():
                zf.write(f, f.relative_to(OUTPUT_DIR.parent))
                file_count += 1
    size_mb = zip_path.stat().st_size / (1024 * 1024)
    print(f"  ZIP: {zip_path.resolve()} ({file_count} files, {size_mb:.1f} MB)")
    return zip_path


# ── Main ──────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    print(f"Starting mirror of: {TARGET_URL}")
    print(f"Output directory  : {OUTPUT_DIR.resolve()}")
    print(f"Max depth         : {MAX_DEPTH}")
    print(f"Excluded paths    : {EXCLUDED_PATHS}")
    print(f"Section filter    : {SECTION_FILTER or 'none (all same-domain links)'}\n")

    mirror_page(TARGET_URL)

    zip_path = create_zip() if CREATE_ZIP else None

    open_with = url_to_local_path(TARGET_URL, OUTPUT_DIR).resolve()

    print("\n===MIRROR SUMMARY===")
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
