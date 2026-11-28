"""Build the installable runtime from this checkout without shipping local work."""

import argparse
import hashlib
import json
import subprocess
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = "skills/game-cultural-localization"


def runtime_files(root: Path) -> dict[str, Path]:
    # Only versioned files under runtime roots can enter the archive from a directory.
    listing = subprocess.check_output(
        ["git", "ls-files", "-z", "--", "agents", "assets", "rules", SKILL], cwd=root,
    )
    files = {name: root / name for name in ("plugin.json", "LICENSE", "gcl.py")}
    files["examples/sample.csv"] = root / "distribution" / "sample.csv"
    files["README.md"] = root / "distribution" / "START.md"
    files["README_TR.md"] = root / "distribution" / "START_TR.md"
    for name in listing.decode("utf-8").split("\0"):
        if not name:
            continue
        parts = Path(name).parts
        if any(part.startswith(".") or part in ("local", "__pycache__") for part in parts):
            continue
        if name.startswith(f"{SKILL}/scripts/dev/") or name == f"{SKILL}/scripts/gcl/AGENTS.md":
            continue
        files[name] = root / name
    return files


def release_inventory(root: Path, files: dict[str, Path]) -> dict[str, str | None]:
    # Keep this list outside the runtime so project builds cannot approve their own data.
    inventory = json.loads((root / "tools/release_inventory.json").read_text(encoding="utf-8"))
    if files.keys() != inventory.keys():
        changed = sorted(files.keys() ^ inventory.keys())
        raise ValueError(f"runtime file inventory differs: {', '.join(changed)}")
    return inventory


def release_bytes(dest: str, source: Path, expected: str | None) -> bytes:
    data = source.read_bytes().replace(b"\r\n", b"\n")
    if dest.startswith(f"{SKILL}/langpack/"):
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError(f"language pack differs from reviewed public data: {dest}")
    return data


def build(root: Path, out_dir: Path) -> Path:
    metadata = json.loads((root / "plugin.json").read_text(encoding="utf-8"))
    name, version = metadata["name"], metadata["version"]
    files = runtime_files(root)
    inventory = release_inventory(root, files)
    out_dir.mkdir(parents=True, exist_ok=True)
    output = out_dir / f"{name}-{version}.zip"
    with tempfile.NamedTemporaryFile(dir=out_dir, suffix=".tmp", delete=False) as temp:
        pending = Path(temp.name)
    try:
        with zipfile.ZipFile(pending, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for dest, source in sorted(files.items()):
                if source.is_symlink() or not source.resolve().is_relative_to(root.resolve()):
                    raise ValueError(f"unsafe runtime path {dest}")
                data = release_bytes(dest, source, inventory[dest])
                entry = zipfile.ZipInfo(f"{name}/{dest}", date_time=(1980, 1, 1, 0, 0, 0))
                entry.create_system = 3
                entry.external_attr = 0o100644 << 16
                archive.writestr(entry, data, compress_type=zipfile.ZIP_DEFLATED)
        pending.replace(output)
    finally:
        pending.unlink(missing_ok=True)
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=ROOT / "dist", help="Destination for the versioned ZIP")
    try:
        print(build(ROOT, parser.parse_args().out_dir))
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        parser.exit(2, f"package error: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
