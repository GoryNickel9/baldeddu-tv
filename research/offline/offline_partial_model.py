"""Fetch pinned ONNX and tokenizer files only, with SHA-256 integrity checks."""

from pathlib import Path
import os
import hashlib
import shutil
from urllib.request import urlopen

from research.paths import ROOT

root = ROOT / "partial113" / "base"
rev = "1ec9243030a27d1a115d5c340572074c125b58b2"
files = {
    "onnx/model_quantized.onnx": "df7a9a29309e3ad491e1783adf8baee710262cc06079c7cbab63c630277fac94",
    "tokenizer.json": "62c24cdc13d4c9952d63718d6c9fa4c287974249e16b7ade6d5a85e7bbb75626",
}
if __name__ == "__main__":
    os.umask(0o077)
    root.mkdir(exist_ok=True)
    for name, digest in files.items():
        dest = root / Path(name).name
        tmp = dest.with_suffix(".tmp")
        if not dest.exists():
            with (
                urlopen(
                    f"https://huggingface.co/Xenova/multilingual-e5-base/resolve/{rev}/{name}",
                    timeout=90,
                ) as r,
                tmp.open("wb") as w,
            ):
                shutil.copyfileobj(r, w)
        with (dest if dest.exists() else tmp).open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != digest:
                raise ValueError(name)
        if not dest.exists():
            tmp.replace(dest)
        print(name, dest.stat().st_size)
