"""Explicit optional model download; never invoked by the API."""
import argparse
import json
from pathlib import Path

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("model", choices=["qwen", "deepseek", "paddle"])
    parser.add_argument("--revision", default="main", help="Pin a source commit for reproducibility")
    args = parser.parse_args()
    from huggingface_hub import snapshot_download
    root = Path(__file__).resolve().parent
    entry = json.loads((root / "models.manifest.json").read_text(encoding="utf-8-sig"))[args.model]
    snapshot_download(repo_id=entry["repository"], revision=args.revision,
                      local_dir=root / entry["directory"])

if __name__ == "__main__":
    main()
