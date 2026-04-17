"""
Extract a specific UI component from a mirrored site using a CSS selector.
Usage: python extract_component.py <OUTPUT_DIR> "<CSS_SELECTOR>"
Saves component.html and component.css to OUTPUT_DIR/components/<slug>/
Prints ===COMPONENT SUMMARY=== block.
"""
import re
import sys
from pathlib import Path

from bs4 import BeautifulSoup

_CSS_RULE_RE = re.compile(
    r"([^{}/\*][^{]*?)\{([^}]*)\}",
    re.MULTILINE | re.DOTALL
)


def slug(selector: str) -> str:
    return re.sub(r"[^\w-]", "-", selector).strip("-")


def selector_matches_component(rule_selector: str, component_html: str) -> bool:
    """Heuristic: check if the rule selector references classes/IDs in the component."""
    # Extract class names and IDs from the component HTML
    soup = BeautifulSoup(component_html, "lxml")
    classes = set()
    ids = set()
    for el in soup.find_all(True):
        for cls in el.get("class", []):
            classes.add(cls)
        if el.get("id"):
            ids.add(el["id"])
        # Also check tag names
        classes.add(el.name)

    # Check if any token in the rule selector matches
    tokens = re.findall(r"[\w-]+", rule_selector)
    for tok in tokens:
        if tok in classes or tok in ids:
            return True
    return False


def extract_relevant_css(css_text: str, component_html: str) -> tuple[str, int, int]:
    """Return filtered CSS rules that may apply to the component."""
    matching_rules = []
    total_rules = 0

    for match in _CSS_RULE_RE.finditer(css_text):
        selector = match.group(1).strip()
        props = match.group(2).strip()
        if not selector or not props:
            continue
        # Skip @media/@keyframes wrappers (handled separately)
        if selector.startswith("@"):
            continue
        total_rules += 1
        if selector_matches_component(selector, component_html):
            matching_rules.append(f"{selector} {{\n  {props}\n}}")

    return "\n\n".join(matching_rules), len(matching_rules), total_rules


def find_best_html_file(output_dir: Path, selector: str) -> tuple[Path | None, int]:
    """Find the HTML file with the most elements matching the selector."""
    best_file = None
    best_count = 0

    for html_file in output_dir.rglob("*.html"):
        # Skip components we already saved
        if "components" in html_file.parts:
            continue
        try:
            text = html_file.read_text(encoding="utf-8", errors="ignore")
            soup = BeautifulSoup(text, "lxml")
            matches = soup.select(selector)
            if len(matches) > best_count:
                best_count = len(matches)
                best_file = html_file
        except Exception:
            continue

    return best_file, best_count


def main():
    if len(sys.argv) < 3:
        print("===COMPONENT SUMMARY===")
        print("error: usage: extract_component.py <OUTPUT_DIR> <CSS_SELECTOR>")
        print("===END SUMMARY===")
        sys.exit(1)

    output_dir = Path(sys.argv[1])
    selector = sys.argv[2]

    if not output_dir.exists():
        print("===COMPONENT SUMMARY===")
        print(f"error: directory not found: {output_dir}")
        print("===END SUMMARY===")
        sys.exit(1)

    print(f"Searching for '{selector}' in {output_dir}...")
    best_file, element_count = find_best_html_file(output_dir, selector)

    if not best_file or element_count == 0:
        print("===COMPONENT SUMMARY===")
        print(f"selector: {selector}")
        print("error: no elements found matching selector in any HTML file")
        print("===END SUMMARY===")
        sys.exit(0)

    print(f"  Found {element_count} element(s) in {best_file}")

    # Extract component HTML
    html_text = best_file.read_text(encoding="utf-8", errors="ignore")
    soup = BeautifulSoup(html_text, "lxml")
    elements = soup.select(selector)
    component_html = "\n".join(str(el) for el in elements)

    # Find linked CSS files
    css_content_parts = []
    for link in soup.find_all("link", rel=lambda r: r and "stylesheet" in r):
        href = link.get("href", "")
        # Resolve relative path from the HTML file's location
        if href.startswith("http"):
            continue
        css_candidate = (best_file.parent / href).resolve()
        if css_candidate.exists():
            try:
                css_content_parts.append(css_candidate.read_text(encoding="utf-8", errors="ignore"))
            except Exception:
                pass

    full_css = "\n".join(css_content_parts)
    filtered_css, matched_rules, total_rules = extract_relevant_css(full_css, component_html)

    # Save outputs
    comp_dir = output_dir / "components" / slug(selector)
    comp_dir.mkdir(parents=True, exist_ok=True)

    html_out = comp_dir / "component.html"
    css_out = comp_dir / "component.css"

    # Wrap with minimal boilerplate so it opens standalone in a browser
    standalone = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Component: {selector}</title>
<link rel="stylesheet" href="component.css">
</head>
<body>
{component_html}
</body>
</html>"""

    html_out.write_text(standalone, encoding="utf-8")
    css_out.write_text(filtered_css, encoding="utf-8")

    print("\n===COMPONENT SUMMARY===")
    print(f"selector: {selector}")
    print(f"source_file: {best_file.resolve()}")
    print(f"elements_found: {element_count}")
    print(f"css_rules_extracted: {matched_rules}")
    print(f"css_rules_total_scanned: {total_rules}")
    print(f"component_html: {html_out.resolve()}")
    print(f"component_css: {css_out.resolve()}")
    print("===END SUMMARY===")


if __name__ == "__main__":
    main()
