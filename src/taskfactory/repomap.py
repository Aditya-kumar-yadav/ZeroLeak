"""Aider-inspired symbol-reference PageRank repo map for compact high-signal prompts."""

from __future__ import annotations

import re
from pathlib import Path

from taskfactory.models import Subsystem


def rank_subsystems_pagerank(
    repo_dir: Path,
    subsystems: list[Subsystem],
    damping: float = 0.85,
    iterations: int = 20,
) -> list[Subsystem]:
    """Build cross-file symbol reference graph and rank subsystems via PageRank."""
    if len(subsystems) <= 1:
        for s in subsystems:
            s.centrality_score = 1.0
        return subsystems

    # Map symbol short names -> defining subsystem index
    def_owners: dict[str, set[int]] = {}
    for idx, sub in enumerate(subsystems):
        for sym in sub.symbols:
            short = sym.name.split(".")[-1]
            if len(short) >= 3:
                def_owners.setdefault(short, set()).add(idx)

    # Directed edges: referencing subsystem -> defining subsystem
    n = len(subsystems)
    adj: list[dict[int, int]] = [{} for _ in range(n)]
    ident_re = re.compile(r"\b[A-Za-z_][A-Za-z0-9_]{2,}\b")

    for src_idx, sub in enumerate(subsystems):
        tokens: set[str] = set()
        for rel in sub.files:
            fp = repo_dir / rel
            if fp.exists():
                text = fp.read_text(encoding="utf-8", errors="replace")
                tokens.update(ident_re.findall(text))
        for tok in tokens:
            for dst_idx in def_owners.get(tok, ()):
                if dst_idx != src_idx:
                    adj[src_idx][dst_idx] = adj[src_idx].get(dst_idx, 0) + 1

    ranks = [1.0 / n] * n
    for _ in range(iterations):
        nxt = [(1.0 - damping) / n] * n
        for u in range(n):
            total_w = sum(adj[u].values())
            if total_w == 0:
                share = damping * ranks[u] / n
                for v in range(n):
                    nxt[v] += share
            else:
                for v, w in adj[u].items():
                    nxt[v] += damping * ranks[u] * (w / total_w)
        ranks = nxt

    for idx, sub in enumerate(subsystems):
        sub.centrality_score = round(ranks[idx], 5)

    return sorted(subsystems, key=lambda s: s.centrality_score, reverse=True)
