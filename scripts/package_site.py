"""
Package a mirrored site into a ZIP file for easy sharing.
Usage: python package_site.py <OUTPUT_DIR>
Creates <OUTPUT_DIR>.zip in the same parent folder.
Prints ===POLISH SUMMARY=== block.
"""
import sys
import zipfile
from pathlib import Path


def main():
    if len(sys.argv) < 2:
        print("===POLISH SUMMARY===")
        print("error: no OUTPUT_DIR provided")
        print("===END SUMMARY===")
        sys.exit(1)

    output_dir = Path(sys.argv[1]).resolve()
    if not output_dir.exists():
        print("===POLISH SUMMARY===")
        print(f"error: directory not found: {output_dir}")
        print("===END SUMMARY===")
        sys.exit(1)

    zip_path = output_dir.parent / f"{output_dir.name}.zip"
    file_count = 0

    print(f"Packaging {output_dir} -> {zip_path}...")
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(output_dir.rglob("*")):
            if f.is_file():
                zf.write(f, f.relative_to(output_dir.parent))
                file_count += 1
                if file_count % 50 == 0:
                    print(f"  {file_count} files added...")

    size_mb = zip_path.stat().st_size / (1024 * 1024)

    print("\n===POLISH SUMMARY===")
    print("operation: zip")
    print(f"zip_path: {zip_path}")
    print(f"files_included: {file_count}")
    print(f"zip_size_mb: {size_mb:.2f}")
    print("===END SUMMARY===")


if __name__ == "__main__":
    main()
