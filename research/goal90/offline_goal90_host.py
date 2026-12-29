"""Refuse experiments outside the designated Raspberry Pi lab."""

import os
import platform
from pathlib import Path

from research.paths import ROOT, require_pi

require_pi(platform.node(), platform.machine(), Path("/proc/device-tree/model"))
os.umask(0o077)
D = ROOT / "goal90"
D.mkdir(mode=0o700, exist_ok=True)
PRIVATE = D
