"""Offline smoke test using the repository's fictional handwriting fixture."""
from __future__ import annotations

import argparse
import os
import socket
import time
from pathlib import Path

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"


def deny_network(*args, **kwargs):
    raise PermissionError("Network disabled for offline inference test")


socket.socket.connect = deny_network
socket.create_connection = deny_network


def edit_distance(a, b):
    previous = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        current = [i]
        for j, y in enumerate(b, 1):
            current.append(min(current[-1] + 1, previous[j] + 1, previous[j - 1] + (x != y)))
        previous = current
    return previous[-1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("model_dir")
    args = parser.parse_args()
    from PIL import Image
    from medshield.formats.trocr import _load, recognize_line

    fixture = Path(__file__).resolve().parents[1] / "samples" / "handwritten_form.png"
    with Image.open(fixture) as img:
        line = img.convert("RGB").crop((250, 155, 620, 225))
    started = time.perf_counter()
    _load(args.model_dir)
    loaded = time.perf_counter()
    result = recognize_line(line, args.model_dir)
    done = time.perf_counter()
    expected = "Priya Verma"
    norm = lambda s: " ".join(s.lower().split())
    ref, hyp = norm(expected), norm(result)
    cer = edit_distance(ref, hyp) / max(1, len(ref))
    wer = edit_distance(ref.split(), hyp.split()) / max(1, len(ref.split()))
    print("Synthetic reference:", expected)
    print("Recognized:", result)
    print(f"Model load: {loaded - started:.2f} s; line inference: {done - loaded:.2f} s")
    print(f"CER: {cer:.3f}; WER: {wer:.3f}; samples: 1; network: blocked")


if __name__ == "__main__":
    main()
