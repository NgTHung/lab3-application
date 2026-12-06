"""Upload the app to a Hugging Face Docker Space.

The Space gets every git-tracked file plus the gitignored data the image needs
(backend/index/ and backend/data/raw/sotay.pdf). Its README.md is replaced by
deploy/space/README.md, which holds the Space config. Files on the Space that
are no longer part of the upload are deleted, so the Space mirrors this checkout.

Log in once with `hf auth login` (or set HF_TOKEN), then from the repo root:

    uv run --no-project --with huggingface_hub python deploy/push_space.py --space USER/NAME

Add --private to create the Space as private, --dry-run to list files only,
and --set-secret to copy $LLM_API_KEY from your shell into the Space secrets.
"""

import argparse
import os
import subprocess
import sys
from pathlib import Path

from huggingface_hub import CommitOperationAdd, CommitOperationDelete, HfApi

ROOT = Path(__file__).resolve().parent.parent
SPACE_README = ROOT / "deploy" / "space" / "README.md"
# Gitignored, but the Docker build needs them.
DATA_PATHS = ["backend/index", "backend/data/raw/sotay.pdf"]
# Tracked files the Space does not need.
SKIP_PREFIXES = ("deploy/", "backend/eval/", "backend/tests/")
KEEP_ON_SPACE = {".gitattributes"}


def tracked_files() -> list[str]:
    out = subprocess.run(
        ["git", "ls-files", "-z"], cwd=ROOT, check=True, capture_output=True
    ).stdout.decode("utf-8")
    return [p for p in out.split("\0") if p]


def collect() -> dict[str, Path]:
    """Map path-in-Space -> local file."""
    files: dict[str, Path] = {}
    for rel in tracked_files():
        if rel == "README.md" or rel.startswith(SKIP_PREFIXES):
            continue
        local = ROOT / rel
        if local.is_file():  # skip tracked-but-deleted files
            files[rel] = local

    for rel in DATA_PATHS:
        local = ROOT / rel
        if local.is_dir():
            for f in sorted(local.rglob("*")):
                if f.is_file():
                    files[f.relative_to(ROOT).as_posix()] = f
        elif local.is_file():
            files[rel] = local
        else:
            sys.exit(f"Missing {rel}. Build it first (see README: Real pipeline).")

    files["README.md"] = SPACE_README
    return files


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--space", required=True, help="USER/NAME of the Space")
    ap.add_argument("--private", action="store_true", help="create the Space as private")
    ap.add_argument("--dry-run", action="store_true", help="list the files and exit")
    ap.add_argument("--set-secret", action="store_true", help="copy $LLM_API_KEY into the Space secrets")
    ap.add_argument("-m", "--message", default="Deploy from local checkout")
    args = ap.parse_args()

    files = collect()
    total_mb = sum(p.stat().st_size for p in files.values()) / 1e6
    print(f"{len(files)} files, {total_mb:.1f} MB")
    if args.dry_run:
        for rel in sorted(files):
            print(" ", rel)
        return

    api = HfApi()
    api.create_repo(args.space, repo_type="space", space_sdk="docker", private=args.private, exist_ok=True)

    existing = set(api.list_repo_files(args.space, repo_type="space"))
    ops: list = [CommitOperationAdd(path_in_repo=rel, path_or_fileobj=str(p)) for rel, p in files.items()]
    ops += [CommitOperationDelete(path_in_repo=rel) for rel in sorted(existing - files.keys() - KEEP_ON_SPACE)]
    commit = api.create_commit(args.space, repo_type="space", operations=ops, commit_message=args.message)
    print("Pushed:", commit.commit_url)

    if args.set_secret:
        key = os.environ.get("LLM_API_KEY")
        if not key:
            sys.exit("--set-secret needs LLM_API_KEY set in this shell")
        api.add_space_secret(args.space, "LLM_API_KEY", key)
        print("Set secret LLM_API_KEY")

    print(f"Space: https://huggingface.co/spaces/{args.space}")


if __name__ == "__main__":
    main()
