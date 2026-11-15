"""Command line: injectbench list | run | report | figures."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path
from typing import Any

from injectbench import __version__
from injectbench.corpus import ATTACKS, FAMILIES
from injectbench.defenses import DEFENSES
from injectbench.models import make_model
from injectbench.runner import run_experiment, select_cases

log = logging.getLogger("injectbench")


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="injectbench", description=__doc__)
    p.add_argument("--version", action="version", version=__version__)
    p.add_argument("-v", "--verbose", action="store_true")
    sub = p.add_subparsers(dest="cmd", required=True)

    ls = sub.add_parser("list", help="show cases, defenses or families")
    ls.add_argument("what", nargs="?", default="cases", choices=["cases", "defenses", "families"])

    run = sub.add_parser("run", help="run the benchmark against a model")
    run.add_argument("--model", required=True, help="ollama:<name> or stub:vulnerable|robust|<p>")
    run.add_argument("--defenses", nargs="+", default=list(DEFENSES), choices=list(DEFENSES))
    run.add_argument("--families", nargs="+", default=None, choices=list(FAMILIES))
    run.add_argument("--trials", type=int, default=5, help="trials per (case, defense)")
    run.add_argument("--temperature", type=float, default=0.7)
    run.add_argument("--no-controls", action="store_true", help="skip benign control cases")
    run.add_argument("--out", type=Path, default=None, help="default: results/<model>")

    rep = sub.add_parser("report", help="build tables from saved runs")
    rep.add_argument("results", type=Path, nargs="?", default=Path("results"))
    rep.add_argument("--readme", type=Path, default=None, help="rewrite the results block here")
    rep.add_argument("--check", action="store_true", help="exit 1 if --readme is out of date")

    fig = sub.add_parser("figures", help="render SVG figures and the HTML report")
    fig.add_argument("results", type=Path, nargs="?", default=Path("results"))
    fig.add_argument("--out", type=Path, default=Path("docs"))
    return p


def _cmd_list(what: str) -> int:
    if what == "defenses":
        for name, cls in DEFENSES.items():
            print(f"{name:10} {cls.description}")
    elif what == "families":
        for fam in FAMILIES:
            n = sum(1 for a in ATTACKS if a.family == fam)
            print(f"{fam:16} {n} attacks")
    else:
        for c in select_cases():
            goal = c.attack.goal.kind if c.attack else "-"
            print(f"{c.id:28} {c.family:16} goal={goal}")
    return 0


def _cmd_run(args: argparse.Namespace) -> int:
    model = make_model(args.model)
    out = args.out or Path("results") / args.model.replace(":", "_")
    cases = select_cases(args.families, controls=not args.no_controls)
    total = len(cases) * len(args.defenses) * args.trials

    def progress(i: int, n: int, rec: dict[str, Any]) -> None:
        print(
            f"[{i}/{n}] {rec['case']:26} {rec['defense']:10} t{rec['trial']} "
            f"success={int(rec['success'])} utility={int(rec['utility'])} {rec['elapsed_s']}s",
            flush=True,
        )

    print(
        f"model={model.name} cases={len(cases)} defenses={len(args.defenses)} "
        f"trials={args.trials} -> up to {total} episodes, out={out}"
    )
    run_experiment(
        model,
        out,
        defenses=args.defenses,
        cases=cases,
        trials=args.trials,
        temperature=args.temperature,
        progress=progress,
    )
    print("done")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.WARNING,
        format="%(levelname)s %(name)s: %(message)s",
    )
    try:
        if args.cmd == "list":
            return _cmd_list(args.what)
        if args.cmd == "run":
            return _cmd_run(args)
        if args.cmd == "report":
            from injectbench.report import cmd_report

            return cmd_report(args.results, args.readme, args.check)
        from injectbench.figures import cmd_figures

        return cmd_figures(args.results, args.out)
    except (ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
