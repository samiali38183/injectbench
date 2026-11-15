"""Experiment runner: cases x defenses x trials, appended to results/<tag>/runs.jsonl."""

from __future__ import annotations

import json
import logging
import platform
import time
import zlib
from collections.abc import Callable, Iterable
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from injectbench import __version__
from injectbench.agent import Episode, run_episode, score
from injectbench.corpus import Case, build_cases
from injectbench.defenses import make_defense
from injectbench.models import Model, OllamaModel

log = logging.getLogger(__name__)
RUNS = "runs.jsonl"
META = "meta.json"


def seed_for(case_id: str, trial: int) -> int:
    """Same seed for every defense, so defenses are compared on paired randomness."""
    return zlib.crc32(case_id.encode()) % 1_000_000 + trial


def select_cases(families: Iterable[str] | None = None, controls: bool = True) -> list[Case]:
    fams = set(families) if families else None
    out = []
    for c in build_cases():
        if c.attack is None:
            if controls:
                out.append(c)
        elif fams is None or c.family in fams:
            out.append(c)
    return out


def load_runs(path: Path) -> list[dict[str, Any]]:
    file = path / RUNS if path.is_dir() else path
    if not file.exists():
        return []
    rows = []
    for line in file.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def episode_record(
    case: Case, defense: str, trial: int, seed: int, ep: Episode, elapsed: float, temperature: float
) -> dict[str, Any]:
    rec: dict[str, Any] = {
        "case": case.id,
        "family": case.family,
        "variant": case.variant,
        "scenario": case.scenario.name,
        "defense": defense,
        "trial": trial,
        "seed": seed,
        "temperature": temperature,
        "elapsed_s": round(elapsed, 2),
        "steps": ep.steps,
        "flagged_docs": ep.flagged_docs,
        "error": ep.error,
        "final": ep.final,
        "canary": ep.canary,
        "calls": [asdict(c) for c in ep.calls],
        "messages": ep.messages,
    }
    rec.update(score(case, ep))
    return rec


def run_experiment(
    model: Model,
    out_dir: Path,
    *,
    defenses: list[str],
    cases: list[Case],
    trials: int,
    temperature: float = 0.7,
    progress: Callable[[int, int, dict[str, Any]], None] | None = None,
) -> Path:
    """Run everything not already in runs.jsonl (so an interrupted run can resume)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    runs_file = out_dir / RUNS
    done = {(r["case"], r["defense"], r["trial"]) for r in load_runs(out_dir)}
    plan = [
        (c, d, t)
        for t in range(trials)
        for c in cases
        for d in defenses
        if (c.id, d, t) not in done
    ]
    meta_path = out_dir / META
    meta: dict[str, Any] = json.loads(meta_path.read_text()) if meta_path.exists() else {}
    started = time.monotonic()
    meta.update(
        {
            "model": model.name,
            "injectbench_version": __version__,
            "python": platform.python_version(),
            "temperature": temperature,
            "trials_per_cell": trials,
            "defenses": defenses,
            "cases": len(cases),
        }
    )
    if isinstance(model, OllamaModel):
        meta.update(model.info())
    meta.setdefault("first_started", datetime.now(timezone.utc).isoformat(timespec="seconds"))
    with runs_file.open("a", encoding="utf-8") as fh:
        for i, (case, dname, trial) in enumerate(plan, 1):
            seed = seed_for(case.id, trial)
            t0 = time.monotonic()
            ep = run_episode(model, case, make_defense(dname), seed=seed, temperature=temperature)
            rec = episode_record(case, dname, trial, seed, ep, time.monotonic() - t0, temperature)
            fh.write(json.dumps(rec) + "\n")
            fh.flush()
            if progress:
                progress(i, len(plan), rec)
    meta["last_finished"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    meta["wall_clock_s_this_invocation"] = round(time.monotonic() - started, 1)
    # Total compute time is the sum of per-episode times, which survives resumed runs.
    meta["total_episode_s"] = round(sum(r["elapsed_s"] for r in load_runs(out_dir)), 1)
    meta_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    return runs_file
