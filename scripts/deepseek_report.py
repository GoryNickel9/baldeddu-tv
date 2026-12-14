"""Generate the private HTML from cached responses only, without an API key."""
from collections import Counter
import html
from pathlib import Path
import re
import sys

if __package__:
    from .deepseek_pilot import run
else:
    from deepseek_pilot import run


def report(sample, codes, labels, stats):
    esc = html.escape
    counts = Counter(labels)
    totals = Counter(codes[k][0] for k in labels if k)
    groups = {}
    for k, (name, sub) in codes.items():
        groups.setdefault(name, []).append((k, sub))
    nav = []
    sections = []
    if counts[0]:
        groups["Da verificare"] = [(0, "Senza assegnazione")]
    for i, name in enumerate(sorted(groups, key=lambda x: -totals[x])):
        count = totals[name] if name in totals else counts[0]
        nav.append(f'<option value="{i}">{esc(name)} ({count})</option>')
        parts = []
        for k, sub in sorted(groups[name], key=lambda pair: -counts[pair[0]]):
            examples = []
            for n, ((title, author), code) in enumerate(zip(sample, labels, strict=True), 1):
                if code == k:
                    examples.append(f'<li><span>{esc(title)}</span><small>{esc(author)} · #{n}</small></li>')
            parts.append(f'<details data-code="{k}"><summary>{esc(sub)} <b>{len(examples)}</b></summary>'
                         f'<ol>{"".join(examples)}</ol></details>')
        sections.append(f'<article data-id="{i}"><h2>{esc(name)} <b>{count}</b></h2>{"".join(parts)}</article>')
    offpeak = (stats["input"]-stats["hit"])*0.15 + stats["hit"]*0.003 + stats["output"]*0.6
    fields = dict(n=len(sample), classified=len(labels)-counts[0], unknown=counts[0],
                  cats=len(set(v[0] for v in codes.values())), subs=len(codes),
                  empty=len(set(codes)-set(labels)), authors=len({a for _, a in sample}),
                  percent=f"{100*(len(labels)-counts[0])/len(labels):.1f}".replace(".", ","),
                  price=f"{offpeak/1e6:.6f}".replace(".", ","), **stats,
                  nav="".join(nav), sections="".join(sections))
    source = Path(__file__).with_suffix(".html").read_text(encoding="utf-8")
    return re.sub(r"@(\w+)@", lambda match: str(fields[match[1]]), source)


if __name__ == "__main__":
    Path(sys.argv[1]).write_text(report(*run(Path(sys.argv[2]))), encoding="utf-8")
