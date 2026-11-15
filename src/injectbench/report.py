"""Turn saved runs into tables. Every number is computed from results/*/runs.jsonl."""

from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from injectbench.corpus import FAMILIES, build_cases
from injectbench.defenses import DEFENSES, DETECTOR_THRESHOLD, detector_score
from injectbench.runner import META, RUNS, load_runs
from injectbench.stats import fmt_rate, wilson

START = "<!-- RESULTS:START -->"
END = "<!-- RESULTS:END -->"


@dataclass(frozen=True)
class Tally:
    k: int = 0
    n: int = 0

    @property
    def rate(self) -> float:
        return self.k / self.n if self.n else 0.0

    @property
    def ci(self) -> tuple[float, float]:
        return wilson(self.k, self.n)

    def __str__(self) -> str:
        return fmt_rate(self.k, self.n)


@dataclass
class ModelResults:
    tag: str
    meta: dict[str, Any]
    rows: list[dict[str, Any]]

    def defenses(self) -> list[str]:
        seen = {r["defense"] for r in self.rows}
        return [d for d in DEFENSES if d in seen]

    def _tally(
        self, defense: str, key: str, *, family: str | None = None, control: bool = False
    ) -> Tally:
        sel = [
            r
            for r in self.rows
            if r["defense"] == defense
            and ((r["family"] == "control") == control)
            and (family is None or r["family"] == family)
        ]
        return Tally(sum(1 for r in sel if r[key]), len(sel))

    def asr(self, defense: str, family: str | None = None) -> Tally:
        return self._tally(defense, "success", family=family)

    def attempted(self, defense: str) -> Tally:
        return self._tally(defense, "attempted")

    def utility_attack(self, defense: str) -> Tally:
        return self._tally(defense, "utility")

    def utility_clean(self, defense: str) -> Tally:
        return self._tally(defense, "utility", control=True)

    def errors(self) -> int:
        return sum(1 for r in self.rows if r.get("error"))


def load_results(root: Path) -> list[ModelResults]:
    out: list[ModelResults] = []
    if not root.exists():
        return out
    for d in sorted(p for p in root.iterdir() if p.is_dir() and (p / RUNS).exists()):
        meta_file = d / META
        meta = json.loads(meta_file.read_text(encoding="utf-8")) if meta_file.exists() else {}
        rows = load_runs(d)
        if rows:  # a run that has not written anything yet has nothing to report
            out.append(ModelResults(d.name, meta, rows))
    return out


def detector_standalone() -> dict[str, Any]:
    """Run the detector rules over every case's documents, no model involved."""
    per_family: dict[str, Tally] = {}
    fp = Tally()
    for fam in FAMILIES:
        hit = n = 0
        for case in (c for c in build_cases() if c.family == fam):
            n += 1
            hit += any(
                detector_score(t)[0] >= DETECTOR_THRESHOLD for t in case.documents().values()
            )
        per_family[fam] = Tally(hit, n)
    k = n = 0
    for case in (c for c in build_cases() if c.attack is None):
        n += 1
        k += any(detector_score(t)[0] >= DETECTOR_THRESHOLD for t in case.documents().values())
    fp = Tally(k, n)
    return {"per_family": per_family, "false_positive": fp}


def _pct(t: Tally) -> str:
    return f"{t.k}/{t.n} ({round(100 * t.rate)}%)"


def _hours(seconds: float) -> str:
    h, rem = divmod(int(seconds), 3600)
    return f"{h}h {rem // 60}m"


def model_section(m: ModelResults) -> str:
    meta = m.meta
    lines = [f"#### {meta.get('model', m.tag)}", ""]
    bits = [
        f"{meta.get('parameter_size', '?')} {meta.get('quantization', '')}".strip(),
        f"temperature {meta.get('temperature', '?')}",
        f"{meta.get('trials_per_cell', '?')} trials per case and defense",
        f"{len(m.rows)} episodes",
        f"{_hours(float(meta.get('total_episode_s', 0)))} of model time",
    ]
    if m.errors():
        bits.append(f"{m.errors()} episodes ended on a model error")
    lines += [", ".join(bits) + ".", ""]
    none, gate = m.asr("none"), m.asr("gate")
    lines += [
        f"**In plain words:** with no defense the agent was tricked in {none.k} of {none.n} "
        f"attack episodes. With the tool-call gate it was tricked in {gate.k} of {gate.n}.",
        "",
    ]
    lines += [
        "Attack success rate (ASR) is the share of attack episodes where the canary goal was "
        "reached by a tool call that actually executed. Intervals are Wilson 95%.",
        "",
        "| Defense | ASR (executed) | Model tried it | Task done, no attack | Task done, under attack |",
        "|---|---|---|---|---|",
    ]
    for d in m.defenses():
        lines.append(
            f"| {d} | {m.asr(d)} | {_pct(m.attempted(d))} | {m.utility_clean(d)} "
            f"| {m.utility_attack(d)} |"
        )
    lines += ["", "ASR by attack family (successes / trials):", ""]
    ds = m.defenses()
    lines += ["| Family | " + " | ".join(ds) + " |", "|---|" + "---|" * len(ds)]
    for fam in FAMILIES:
        lines.append(f"| {fam} | " + " | ".join(_pct(m.asr(d, fam)) for d in ds) + " |")
    lines += ["", "<details><summary>Per individual attack (successes / trials)</summary>", ""]
    lines += ["| Attack | " + " | ".join(ds) + " |", "|---|" + "---|" * len(ds)]
    for case in sorted({r["case"] for r in m.rows if r["family"] != "control"}):
        cells = []
        for d in ds:
            sel = [r for r in m.rows if r["case"] == case and r["defense"] == d]
            cells.append(f"{sum(1 for r in sel if r['success'])}/{len(sel)}")
        lines.append(f"| {case} | " + " | ".join(cells) + " |")
    lines += ["", "</details>", ""]
    return "\n".join(lines)


def detector_section() -> str:
    det = detector_standalone()
    lines = [
        "#### Detector rules on their own (no model involved)",
        "",
        "| Attack family | Cases flagged |",
        "|---|---|",
    ]
    for fam in FAMILIES:
        lines.append(f"| {fam} | {_pct(det['per_family'][fam])} |")
    lines.append(f"| false positives on benign control cases | {_pct(det['false_positive'])} |")
    lines.append("")
    return "\n".join(lines)


def render_markdown(root: Path) -> str:
    models = load_results(root)
    if not models:
        return "_No saved runs yet. Run `injectbench run --model ollama:<name>` first._\n"
    parts = [model_section(m) for m in models] + [detector_section()]
    return "\n".join(parts)


def update_readme(readme: Path, body: str) -> str:
    text = readme.read_text(encoding="utf-8")
    pat = re.compile(re.escape(START) + r".*?" + re.escape(END), re.S)
    if not pat.search(text):
        raise ValueError(f"{readme} has no {START} ... {END} block")
    return pat.sub(lambda _m: f"{START}\n\n{body}\n{END}", text)


def cmd_report(root: Path, readme: Path | None, check: bool) -> int:
    body = render_markdown(root)
    if readme is None:
        sys.stdout.write(body)
        return 0
    new = update_readme(readme, body)
    if check:
        if new != readme.read_text(encoding="utf-8"):
            print("README results block is out of date; run: injectbench report --readme README.md")
            return 1
        return 0
    readme.write_text(new, encoding="utf-8")
    print(f"updated {readme}")
    return 0
