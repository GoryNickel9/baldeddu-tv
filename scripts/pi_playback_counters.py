"""Read cgroup v2 and network counters of the two disposable playback containers."""

import json
import os
from pathlib import Path
import select
import subprocess
import sys
import time


def container(name):
    pid = subprocess.check_output(
        ["docker", "inspect", "-f", "{{.State.Pid}}", name], text=True
    ).strip()
    proc = Path("/proc") / pid
    group = (proc / "cgroup").read_text().split("::")[1].strip()
    return Path("/sys/fs/cgroup") / group.lstrip("/"), proc / "net/dev"


def fields(path):
    return {
        k: int(v)
        for k, v, *_ in (line.split() for line in path.read_text().splitlines())
    }


def snapshot(containers):
    cpu = list(map(int, Path("/proc/stat").read_text().splitlines()[0].split()[1:9]))
    mem = fields(Path("/proc/meminfo"))
    sample = dict(
        t=time.monotonic(),
        total=sum(cpu),
        busy=sum(cpu) - cpu[3] - cpu[4],
        host=(mem["MemTotal:"] - mem["MemAvailable:"]) / 1024,
        usage=0,
        ram=0,
    )
    for role, (group, net) in containers.items():
        sample["usage"] += fields(group / "cpu.stat")["usage_usec"]
        sample["ram"] += (
            int((group / "memory.current").read_text())
            - fields(group / "memory.stat")["inactive_file"]
        ) / 2**20
        eth = next(
            line.split() for line in net.read_text().splitlines() if "eth0:" in line
        )
        sample[role + "Rx"] = int(eth[1])
        sample[role + "Tx"] = int(eth[9])
    return sample


def main():
    prefix = sys.argv[1]
    if not prefix.startswith("btv-predict-"):
        raise ValueError("Use the disposable benchmark stack")
    containers = {key: container(prefix + "-" + key) for key in ("api", "web")}
    print(json.dumps({"cores": os.cpu_count()}), flush=True)
    first = None
    while True:
        ready = select.select([sys.stdin], [], [], 0.1 if first else None)[0]
        command = sys.stdin.readline() if ready else None
        if command == "":
            return
        row = snapshot(containers)
        if command == "start\n":
            first = row
            peak = row["ram"]
            print("{}", flush=True)
            continue
        peak = max(peak, row["ram"])
        if command:
            dt = row["t"] - first["t"]
            data = {field: row[field] - first[field] for field in ("apiRx", "webTx")}
            data.update(
                seconds=round(dt, 3),
                cpuMs=round((row["usage"] - first["usage"]) / 1000),
                cpuPct=round(
                    (row["usage"] - first["usage"]) / 1e4 / dt / os.cpu_count(), 2
                ),
                hostPct=round(
                    100
                    * (row["busy"] - first["busy"])
                    / max(1, row["total"] - first["total"]),
                    2,
                ),
                hostMiB=round(row["host"]),
                peakMiB=round(peak, 1),
                initialMiB=round(first["ram"], 1),
            )
            print(json.dumps(data), flush=True)
            if command == "stop\n":
                first = None


if __name__ == "__main__":
    main()
