"""Pinned ONNX weights and tokenizer only. Executed exclusively in the Pi lab."""

from research.goal90.offline_goal90_host import D
from urllib.request import urlopen
import hashlib, shutil

folder = D / "deberta"
revision = "8adb042d524ecd5c26d3e3ba0e3fbcf7e2d0864c"
url = "https://huggingface.co/MoritzLaurer/mDeBERTa-v3-base-mnli-xnli/resolve/" + revision + "/"
files = {
    "config.json": "25b875998a15441ca06ee6d96b4cae362514549d",
    "tokenizer.json": "3aca3ce69a0a35aeb144a52c4f1d41c4246b8785f8f398315cc8fb6b24057810",
    "onnx/model_quantized.onnx": "27c39e884c14b03cf46cfc5485971b6db70ff330220d93dfe729c63fde43af0e",
}


def verify(name, path, files=files):
    if name == "config.json":
        data = path.read_bytes()
        digest = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
    else:
        with path.open("rb") as handle:
            digest = hashlib.file_digest(handle, "sha256").hexdigest()
    if digest != files[name]:
        raise ValueError("invalid asset " + name)


def fetch(folder, url, files):
    folder.mkdir(exist_ok=True)
    for name in files:
        dest = folder / name.split("/")[-1]
        if not dest.exists():
            tmp = dest.with_suffix(".partial")
            with urlopen(url + name, timeout=80) as source, tmp.open("wb") as output:
                shutil.copyfileobj(source, output, 1024 * 256)
            verify(name, tmp, files)
            tmp.replace(dest)
        verify(name, dest, files)
        print(name, dest.stat().st_size, flush=True)


if __name__ == "__main__":
    fetch(folder, url, files)
