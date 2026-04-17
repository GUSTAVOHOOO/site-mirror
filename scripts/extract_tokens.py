"""
Extract design tokens (CSS variables, colors, fonts) from a mirrored site.
Usage: python extract_tokens.py <OUTPUT_DIR>
Prints ===TOKEN SUMMARY=== block. Saves full tokens.json to OUTPUT_DIR.
"""
import json
import re
import sys
from collections import Counter
from pathlib import Path

_CSS_VAR_RE = re.compile(r"(--[\w-]+)\s*:\s*([^;}{]+);", re.MULTILINE)
_HEX_RE = re.compile(r"#(?:[0-9a-fA-F]{3}){1,2}\b")
_RGB_RE = re.compile(r"rgba?\(\s*\d+\s*,\s*\d+\s*,\s*\d+(?:\s*,\s*[\d.]+)?\s*\)")
_HSL_RE = re.compile(r"hsla?\(\s*\d+\s*,\s*[\d.]+%\s*,\s*[\d.]+%(?:\s*,\s*[\d.]+)?\s*\)")
_FONT_FAMILY_RE = re.compile(r"font-family\s*:\s*([^;}{]+);", re.MULTILINE)
_FONT_SIZE_RE = re.compile(r"font-size\s*:\s*([\d.]+(?:px|rem|em|pt))", re.MULTILINE)
_ROOT_RE = re.compile(r":root\s*\{([^}]+)\}", re.MULTILINE | re.DOTALL)


def extract_from_css(text: str) -> dict:
    result = {
        "variables": {},
        "colors": [],
        "fonts": [],
        "font_sizes": [],
    }

    # CSS variables from :root
    for block in _ROOT_RE.finditer(text):
        for var_match in _CSS_VAR_RE.finditer(block.group(1)):
            name = var_match.group(1).strip()
            value = var_match.group(2).strip()
            result["variables"][name] = value

    # Colors
    result["colors"] += _HEX_RE.findall(text)
    result["colors"] += _RGB_RE.findall(text)
    result["colors"] += _HSL_RE.findall(text)

    # Fonts
    for m in _FONT_FAMILY_RE.finditer(text):
        val = m.group(1).strip().strip("'\"")
        result["fonts"].append(val)

    # Font sizes
    result["font_sizes"] += _FONT_SIZE_RE.findall(text)

    return result


def main():
    if len(sys.argv) < 2:
        print("===TOKEN SUMMARY===")
        print("error: no OUTPUT_DIR provided")
        print("===END SUMMARY===")
        sys.exit(1)

    output_dir = Path(sys.argv[1])
    if not output_dir.exists():
        print("===TOKEN SUMMARY===")
        print(f"error: directory not found: {output_dir}")
        print("===END SUMMARY===")
        sys.exit(1)

    all_vars: dict[str, list] = {}
    color_counter: Counter = Counter()
    font_counter: Counter = Counter()
    font_size_counter: Counter = Counter()
    css_files_scanned = 0

    for css_file in output_dir.rglob("*.css"):
        try:
            text = css_file.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue

        css_files_scanned += 1
        data = extract_from_css(text)

        for name, value in data["variables"].items():
            all_vars.setdefault(name, []).append(value)

        for c in data["colors"]:
            color_counter[c.lower()] += 1

        for f in data["fonts"]:
            font_counter[f] += 1

        for s in data["font_sizes"]:
            font_size_counter[s] += 1

    # Deduplicate variables (keep most common value)
    deduped_vars = {k: Counter(v).most_common(1)[0][0] for k, v in all_vars.items()}

    tokens = {
        "css_variables": deduped_vars,
        "colors": [{"value": c, "count": n} for c, n in color_counter.most_common()],
        "font_families": [{"value": f, "count": n} for f, n in font_counter.most_common()],
        "font_sizes": [{"value": s, "count": n} for s, n in font_size_counter.most_common()],
        "meta": {
            "css_files_scanned": css_files_scanned,
            "total_variables": len(deduped_vars),
            "total_colors": len(color_counter),
            "total_fonts": len(font_counter),
        }
    }

    tokens_path = output_dir / "tokens.json"
    tokens_path.write_text(json.dumps(tokens, indent=2, ensure_ascii=False), encoding="utf-8")

    # Print capped summary (max 100 lines)
    lines = []
    lines.append("===TOKEN SUMMARY===")
    lines.append(f"css_files_scanned: {css_files_scanned}")
    lines.append(f"css_variables: {len(deduped_vars)}")

    top_vars = list(deduped_vars.items())[:20]
    for name, value in top_vars:
        lines.append(f"  {name}: {value}")
    if len(deduped_vars) > 20:
        lines.append(f"  ...and {len(deduped_vars) - 20} more (see tokens.json)")

    lines.append(f"colors_found: {len(color_counter)}")
    for color, count in color_counter.most_common(10):
        lines.append(f"  {color} (used {count}x)")
    if len(color_counter) > 10:
        lines.append(f"  ...and {len(color_counter) - 10} more (see tokens.json)")

    lines.append(f"fonts_found: {len(font_counter)}")
    for font, count in font_counter.most_common(5):
        lines.append(f"  {font} (used {count}x)")

    lines.append(f"font_sizes_found: {len(font_size_counter)}")
    for size, count in font_size_counter.most_common(5):
        lines.append(f"  {size} (used {count}x)")

    lines.append(f"tokens_file: {tokens_path.resolve()}")
    lines.append("===END SUMMARY===")

    print("\n".join(lines[:100]))


if __name__ == "__main__":
    main()
