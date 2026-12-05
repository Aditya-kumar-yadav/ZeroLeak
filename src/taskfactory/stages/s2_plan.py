"""Stage 2: Orthogonal variation matrix planner with deduplication."""

from __future__ import annotations

import json
import re

from taskfactory.config import DEFAULT_MIN_NOVELTY_SIMILARITY_MAX
from taskfactory.llm import LLMClient
from taskfactory.models import ChangeArchetype, DifficultyTier, RepoScan, TaskProposal

SYSTEM_PROMPT = """You are a principal software architect designing realistic, non-trivial feature-development tasks
for benchmarking AI coding agents. Every task must integrate naturally into the repository's existing architecture,
never duplicate existing functionality, and span orthogonal subsystems, archetypes, and difficulty tiers.
Respond ONLY with valid JSON matching the requested schema."""


def _token_set(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9_]{3,}", text.lower())}


def jaccard_similarity(a: str, b: str) -> float:
    sa, sb = _token_set(a), _token_set(b)
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def _format_digest(scan: RepoScan, max_subsystems: int = 12, max_syms: int = 10) -> str:
    lines = [
        f"Repository: {scan.repo_name} ({scan.language.value}, test_runner={scan.test_runner}, ref={scan.base_ref})",
        "Subsystems & Public APIs (ranked by PageRank symbol centrality):",
    ]
    for sub in scan.subsystems[:max_subsystems]:
        files_str = ", ".join(sub.files[:4])
        lines.append(
            f"- Subsystem `{sub.name}` [rank={sub.centrality_score:.3f}] "
            f"(files: {files_str}; tests: {', '.join(sub.test_files[:3])})"
        )
        for sym in sub.symbols[:max_syms]:
            lines.append(f"    * {sym.file_path}:{sym.start_line} -> {sym.signature}")
    return "\n".join(lines)


def _extract_json_array(raw: str) -> list[dict]:
    cleaned = raw.strip()
    fence = re.search(r"```(?:json)?\s*(\[.*?\])\s*```", cleaned, flags=re.DOTALL)
    if fence:
        cleaned = fence.group(1)
    else:
        arr = re.search(r"\[.*\]", cleaned, flags=re.DOTALL)
        if arr:
            cleaned = arr.group(0)
    data = json.loads(cleaned)
    if not isinstance(data, list):
        raise ValueError("Expected JSON array of proposals")
    return data


def plan_proposals(
    scan: RepoScan,
    llm: LLMClient,
    count: int = 5,
    similarity_threshold: float = DEFAULT_MIN_NOVELTY_SIMILARITY_MAX,
) -> tuple[list[TaskProposal], int]:
    """Generate and deduplicate diverse feature proposals across orthogonal matrix cells."""
    known_files = {f for sub in scan.subsystems for f in sub.files}
    archetypes = [a.value for a in ChangeArchetype]
    difficulties = [d.value for d in DifficultyTier]

    digest = _format_digest(scan)
    user_prompt = f"""{digest}

Generate {count + 2} distinct, realistic feature-development task proposals for `{scan.repo_name}`.
Spread them across DIFFERENT subsystems, archetypes ({', '.join(archetypes)}), and difficulty tiers ({', '.join(difficulties)}).
At least 2 tasks must be `medium` or `hard` touching multiple files.
All `target_files` MUST be exact existing file paths listed above.

Return a JSON array where each element has:
{{
  "slug": "kebab-case-short-name",
  "title": "Concise feature title",
  "subsystem": "subsystem name",
  "archetype": "one of {archetypes}",
  "difficulty": "easy | medium | hard",
  "target_files": ["exact/existing/path"],
  "rationale": "Why this fits the repo architecture",
  "requirements": ["Specific verifiable requirement 1", "..."],
  "edge_cases": ["Specific edge case / error behavior 1", "..."],
  "non_goals": ["What should remain unchanged"]
}}"""

    resp = llm.complete(SYSTEM_PROMPT, user_prompt, tag=f"plan_{scan.repo_name.replace('/', '_')}")
    raw_items = _extract_json_array(resp.text)

    accepted: list[TaskProposal] = []
    seen_texts: list[str] = []
    total_raw = len(raw_items)

    for item in raw_items:
        valid_targets = [f for f in item.get("target_files", []) if f in known_files]
        if not valid_targets:
            continue
        item["target_files"] = valid_targets
        proposal = TaskProposal.model_validate(item)

        blob = f"{proposal.title} {' '.join(proposal.requirements)} {' '.join(proposal.target_files)}"
        max_sim = max((jaccard_similarity(blob, prev) for prev in seen_texts), default=0.0)
        if max_sim > similarity_threshold:
            continue
        proposal.novelty_score = round(1.0 - max_sim, 3)
        seen_texts.append(blob)
        accepted.append(proposal)
        if len(accepted) >= count:
            break

    return accepted, total_raw
