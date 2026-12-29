"""Fetch pinned ONNX data only into the private Raspberry laboratory."""

from research.goal90.offline_goal90_host import D
from urllib.request import urlopen
import json, hashlib, shutil

folder = D / "nli"
rev = "ca5daf3d11b6c4b3143b1f4602a2edfb64c3ad7e"
url = (
    "https://huggingface.co/onnx-community/multilingual-MiniLMv2-L6-mnli-xnli-ONNX/resolve/"
    + rev
    + "/"
)
files = {
    "tokenizer.json": "d0091a328b3441d754e481db5a390d7f3b8dabc6016869fd13ba350d23ddc4cd",
    "onnx/model_quantized.onnx": "55614f3c7da74184742eaa0006b978744437aa91de9ba4913db42f94d7844a8f",
    "config.json": "c6b2a9ebeec877127ad50a3c88469599e6a887d0",
}


def verify(name, path):
    if name == "config.json":
        raw = path.read_bytes()
        assert (
            hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest() == files[name]
        )
    else:
        with path.open("rb") as f:
            assert hashlib.file_digest(f, "sha256").hexdigest() == files[name]


if __name__ == "__main__":
    folder.mkdir(exist_ok=True)
    for name in files:
        dest = folder / name.split("/")[-1]
        if not dest.exists():
            tmp = dest.with_suffix(".partial")
            with urlopen(url + name, timeout=60) as response, tmp.open("wb") as f:
                shutil.copyfileobj(response, f)
            verify(name, tmp)
            tmp.replace(dest)
        verify(name, dest)
        print(name, dest.stat().st_size, flush=True)
    print(json.loads((folder / "config.json").read_bytes())["id2label"])
