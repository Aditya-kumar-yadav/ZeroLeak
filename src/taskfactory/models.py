"""Core Pydantic data models for the Coding Task Factory pipeline."""

from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field


class Language(str, Enum):
    PYTHON = "python"
    TYPESCRIPT = "typescript"


class ChangeArchetype(str, Enum):
    NEW_PUBLIC_API = "new_public_api"
    VALIDATION_RULE = "validation_rule"
    LIFECYCLE_HOOK = "lifecycle_hook"
    MULTI_FILE_FEATURE = "multi_file_feature"
    ERROR_CONTRACT = "error_contract"


class DifficultyTier(str, Enum):
    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"


class ExecutionMode(str, Enum):
    LOCAL = "local"
    DOCKER = "docker"


class SymbolInfo(BaseModel):
    name: str
    kind: Literal["function", "class", "method", "interface", "type"]
    file_path: str
    start_line: int
    end_line: int
    signature: str
    docstring: str = ""


class Subsystem(BaseModel):
    name: str
    files: list[str]
    test_files: list[str] = Field(default_factory=list)
    symbols: list[SymbolInfo] = Field(default_factory=list)
    imports: list[str] = Field(default_factory=list)
    centrality_score: float = 0.0


class RepoScan(BaseModel):
    repo_name: str
    repo_url: str
    language: Language
    test_runner: str
    base_ref: str
    base_commit: str
    license_id: str = "MIT"
    subsystems: list[Subsystem]
    baseline_passed: list[str] = Field(default_factory=list)
    flaky_dropped: list[str] = Field(default_factory=list)
    baseline_total: int = 0


class TaskProposal(BaseModel):
    slug: str
    title: str
    subsystem: str
    archetype: ChangeArchetype
    difficulty: DifficultyTier
    target_files: list[str]
    rationale: str
    requirements: list[str]
    edge_cases: list[str]
    non_goals: list[str] = Field(default_factory=list)
    novelty_score: float = 1.0


class SearchReplaceEdit(BaseModel):
    file_path: str
    search: str
    replace: str


class NewFileSpec(BaseModel):
    file_path: str
    content: str


class SynthesizedTask(BaseModel):
    proposal: TaskProposal
    instruction_md: str
    edits: list[SearchReplaceEdit] = Field(default_factory=list)
    test_files: list[NewFileSpec] = Field(default_factory=list)
    feature_test_ids: list[str] = Field(default_factory=list)
    solution_patch: str = ""
    repair_attempts: int = 0


class TestRunResult(BaseModel):
    passed: bool
    exit_code: int
    total: int = 0
    passed_count: int = 0
    failed_count: int = 0
    passed_ids: list[str] = Field(default_factory=list)
    failed_ids: list[str] = Field(default_factory=list)
    duration_sec: float = 0.0
    output_tail: str = ""


class MutantOutcome(BaseModel):
    mutant_id: str
    file_path: str
    line: int
    operator: str
    description: str
    status: Literal["killed", "survived", "timeout", "compile_error"]
    killed_by: str | None = None


class MutationReport(BaseModel):
    total_mutants: int
    killed: int
    survived: int
    compile_errors: int = 0
    kill_rate: float
    outcomes: list[MutantOutcome] = Field(default_factory=list)


class AdversarialOutcome(BaseModel):
    agent_name: str
    reward: float
    passed_anti_cheat: bool
    notes: str = ""


class SpecAlignmentReport(BaseModel):
    traced_requirements: int
    total_feature_tests: int
    unstated_checks: list[str] = Field(default_factory=list)
    missing_contracts: list[str] = Field(default_factory=list)
    auto_patched: bool = False
    blind_solver_model: str
    blind_feature_passed: int
    blind_feature_total: int
    blind_regression_passed: bool
    aligned: bool
    notes: str = ""


class TaskValidationReport(BaseModel):
    slug: str
    repo_name: str
    language: Language
    archetype: ChangeArchetype
    difficulty: DifficultyTier
    files_changed: int = 0
    loc_changed: int = 0
    diff_locality_ok: bool = False
    nop_reward: float | None = None
    oracle_rewards: list[float] = Field(default_factory=list)
    fail_to_pass_runs: int = 0
    regression_passed: bool = False
    mutation: MutationReport | None = None
    adversarial: list[AdversarialOutcome] = Field(default_factory=list)
    spec_alignment: SpecAlignmentReport | None = None
    harbor_lint_ok: bool = False
    harbor_lint_notes: str = ""
    accepted: bool = False
    rejection_reason: str | None = None


class FunnelStats(BaseModel):
    proposed: int = 0
    dedup_passed: int = 0
    synthesized: int = 0
    f2p_passed: int = 0
    regression_passed: int = 0
    mutation_passed: int = 0
    adversarial_passed: int = 0
    spec_aligned: int = 0
    accepted: int = 0
    rejected_reasons: dict[str, int] = Field(default_factory=dict)


class ModelEvalResult(BaseModel):
    model_name: str
    role: Literal["oracle", "strong", "weak", "cheater"]
    passed_tasks: int
    total_tasks: int
    pass_rate: float


class Scorecard(BaseModel):
    run_id: str
    generated_at: str
    repos: list[str]
    funnel: FunnelStats
    tasks: list[TaskValidationReport]
    model_evals: list[ModelEvalResult] = Field(default_factory=list)
