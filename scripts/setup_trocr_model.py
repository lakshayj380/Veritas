"""One-time online provisioning of the pinned official TrOCR checkpoint.

Run explicitly during setup; inference never invokes this script.
"""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

from huggingface_hub import snapshot_download
from medshield.formats.trocr import MODEL_ID, MODEL_REVISION, WEIGHTS_SHA256

FILES = ["model.safetensors", "config.json", "generation_config.json", "preprocessor_config.json",
         "tokenizer_config.json", "special_tokens_map.json", "vocab.json", "merges.txt", "README.md"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    destination = args.destination.resolve()
    staging = destination.with_name(destination.name + ".partial")
    if destination.exists() or staging.exists():
        raise SystemExit("Destination or staging directory already exists; choose an unused path")
    destination.parent.mkdir(parents=True, exist_ok=True)
    snapshot_download(repo_id=MODEL_ID, revision=MODEL_REVISION, local_dir=staging,
                      allow_patterns=FILES, max_workers=2)
    digest = hashlib.sha256()
    with (staging / "model.safetensors").open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    if digest.hexdigest() != WEIGHTS_SHA256 or any(not (staging / name).is_file() for name in FILES):
        raise SystemExit("Downloaded files are incomplete or the checkpoint checksum is incorrect")
    staging.rename(destination)
    print(f"Verified {MODEL_ID} revision {MODEL_REVISION} at {destination}")


if __name__ == "__main__":
    main()
