"""Optional, offline handwriting recognition for already-detected image lines.

This is not a handwriting detector and does not certify that all image text
was found. The caller must retain independent OCR and require human review.
"""
from __future__ import annotations

import hashlib
import importlib.util
from functools import lru_cache
from pathlib import Path

from PIL import Image

MODEL_ID = "microsoft/trocr-base-handwritten"
MODEL_REVISION = "eaacaf452b06415df8f10bb6fad3a4c11e609406"
WEIGHTS_SHA256 = "25a40cddc7e6120140a3d5b9e3dd3878a92ada7b4f312953ab22edc19c2a5acc"
MAX_LINES = 16
MAX_NEW_TOKENS = 64


class TrOCRUnavailable(RuntimeError):
    """The explicitly configured local handwriting recognizer is unavailable."""


def check_local_availability(model_dir: str) -> None:
    """Cheap upload preflight; full weight verification occurs in the worker."""
    path = Path(model_dir)
    required = ("model.safetensors", "config.json", "preprocessor_config.json",
                "tokenizer_config.json", "vocab.json", "merges.txt")
    if not path.is_dir() or any(not (path / name).is_file() for name in required):
        raise TrOCRUnavailable("The configured local TrOCR model is unavailable")
    if any(importlib.util.find_spec(name) is None for name in ("torch", "transformers", "safetensors")):
        raise TrOCRUnavailable("The local TrOCR runtime is unavailable")


def ensure_available(model_dir: str) -> None:
    _load(model_dir)


@lru_cache(maxsize=1)
def _load(model_dir: str):
    path = Path(model_dir).resolve()
    weights = path / "model.safetensors"
    if not path.is_dir() or not weights.is_file():
        raise TrOCRUnavailable("The configured local TrOCR model is unavailable")
    try:
        digest = hashlib.sha256()
        with weights.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        if digest.hexdigest() != WEIGHTS_SHA256:
            raise TrOCRUnavailable("The local TrOCR model checksum does not match the pinned revision")
        import torch
        from transformers import TrOCRProcessor, VisionEncoderDecoderModel

        torch.set_num_threads(1)
        processor = TrOCRProcessor.from_pretrained(str(path), local_files_only=True, trust_remote_code=False, use_fast=False)
        model = VisionEncoderDecoderModel.from_pretrained(str(path), local_files_only=True,
                                                           use_safetensors=True, trust_remote_code=False)
        model.to("cpu")
        model.eval()
        return torch, processor, model
    except TrOCRUnavailable:
        raise
    except Exception as exc:
        raise TrOCRUnavailable("The local TrOCR model or runtime could not be loaded") from exc


def recognize_line(image: Image.Image, model_dir: str) -> str:
    """Recognize one line on CPU, without network access or confidence claims."""
    torch, processor, model = _load(model_dir)
    try:
        pixels = processor(images=image.convert("RGB"), return_tensors="pt").pixel_values.to("cpu")
        with torch.inference_mode():
            tokens = model.generate(pixels, max_new_tokens=MAX_NEW_TOKENS, num_beams=1)
        return processor.batch_decode(tokens, skip_special_tokens=True)[0].strip()
    except Exception as exc:
        raise TrOCRUnavailable("Local TrOCR inference failed") from exc
