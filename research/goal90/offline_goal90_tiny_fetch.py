"""Download pinned model weights to the private Pi lab without uploading examples."""

from research.goal90.offline_goal90_host import D
import hashlib, shutil
from urllib.request import urlopen

F = D / "tiny"
MODEL = F / "Qwen3-0.6B-Q4_K_M.gguf"
REV = "50968a4468ef4233ed78cd7c3de230dd1d61a56b"
SHA = "ac2d97712095a558e31573f62f466a3f9d93990898b0ec79d7c974c1780d524a"


def verify(p):
    assert p.stat().st_size == 396705472
    with p.open("rb") as f:
        assert hashlib.file_digest(f, "sha256").hexdigest() == SHA


if __name__ == "__main__":
    F.mkdir(exist_ok=True)
    if not MODEL.exists():
        tmp = F / "model.partial"
        with (
            urlopen(
                f"https://huggingface.co/unsloth/Qwen3-0.6B-GGUF/resolve/{REV}/{MODEL.name}",
                timeout=90,
            ) as r,
            tmp.open("wb") as f,
        ):
            shutil.copyfileobj(r, f)
        verify(tmp)
        tmp.replace(MODEL)
    verify(MODEL)
    print("verified", MODEL.stat().st_size)
