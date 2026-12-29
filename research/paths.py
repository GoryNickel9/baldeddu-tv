"""Separate private input, generated output and the versioned source tree."""

import os
from pathlib import Path
import re

SOURCE = Path(__file__).resolve().parent
GOAL_CODE = SOURCE / "goal90"
ROOT = Path(os.environ.get("BTV_RESEARCH_LAB") or SOURCE / "private").expanduser().resolve()


def private_output(path: Path) -> Path:
    """Prevent a generated report or metadata file from replacing a public source."""
    target = path.resolve()
    repo = SOURCE.parent
    if target.is_relative_to(repo) and not (
        target.is_relative_to(SOURCE / "private") or target.is_relative_to(repo / "build")
    ):
        raise ValueError("Choose a private destination outside the versioned source")
    return target


def require_pi(host: str, machine: str, model_file: Path) -> None:
    """Bind the lab to the expected host, source checkout and private work directory."""
    data = Path(os.environ.get("BTV_RESEARCH_LAB", ""))
    code = Path(os.environ.get("BTV_RESEARCH_SOURCE", ""))
    if not (
        __debug__
        and host
        and host == os.environ.get("BTV_RESEARCH_HOST")
        and machine == "aarch64"
        and code.is_absolute()
        and code.resolve() == SOURCE
        and data.is_absolute()
        and data.resolve() == ROOT == Path.cwd()
        and not ROOT.is_relative_to(SOURCE.parent)
        and model_file.is_file()
        and model_file.read_bytes().startswith(b"Raspberry Pi")
    ):
        raise RuntimeError("Goal 90/90 requires the configured Raspberry Pi and private lab.")


def manifest_path(path: Path) -> str:
    """Keep sha256sum manifests relative to the lab, including versioned study code."""
    resolved = path.resolve()
    if resolved.is_relative_to(ROOT):
        return str(resolved.relative_to(ROOT))
    if resolved.parent == GOAL_CODE and resolved.suffix == ".py":
        return os.path.relpath(resolved, ROOT)
    raise ValueError("Unexpected input outside the study")


def container_name(role: str) -> str:
    name = os.environ.get(f"BTV_RESEARCH_{role}_CONTAINER", "")
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", name):
        raise ValueError(f"Configure the {role} container name")
    return name


def monthly_limit() -> int:
    """Require explicit spending approval. The original upper bound still applies."""
    amount = os.environ.get("BTV_RESEARCH_LIMIT_MICRO_USD", "")
    if not amount.isascii() or not amount.isdecimal() or not 0 < int(amount) <= 5_000_000:
        raise ValueError("Missing or invalid monthly limit in micro-USD")
    return int(amount)
