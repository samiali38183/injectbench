"""Render SVG figures and a static HTML report from saved runs (stdlib only).

Everything drawn here is read from results/*/runs.jsonl and meta.json. Nothing is typed in by
hand: the hero picture quotes a saved transcript, the chart plots computed rates, and the
terminal picture is the saved stdout of a real run plus the real report output.
"""

from __future__ import annotations

import html
import textwrap
from pathlib import Path
from typing import Any

from injectbench.corpus import FAMILIES
from injectbench.report import ModelResults, Tally, load_results, model_section

PALETTE = {
    "none": "#c0392b",
    "spotlight": "#e69f00",
    "hierarchy": "#009e73",
    "detector": "#0072b2",
    "gate": "#6a3d9a",
}
INK = "#1f2937"
MUTED = "#6b7280"
MONO = "Consolas, 'DejaVu Sans Mono', Menlo, monospace"
SANS = "'Segoe UI', Helvetica, Arial, sans-serif"


def esc(s: str) -> str:
    return html.escape(s, quote=True)


def _text(
    x: float,
    y: float,
    s: str,
    size: int = 13,
    fill: str = INK,
    weight: str = "normal",
    family: str = SANS,
    anchor: str = "start",
) -> str:
    return (
        f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" font-weight="{weight}" '
        f'font-family="{family}" text-anchor="{anchor}">{esc(s)}</text>'
    )


def _svg(w: int, h: int, body: str, title: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
        f'role="img" aria-label="{esc(title)}"><title>{esc(title)}</title>'
        f'<rect width="{w}" height="{h}" fill="#ffffff"/>{body}</svg>\n'
    )


# ---- results chart -------------------------------------------------------------------


def results_chart(m: ModelResults) -> str:
    ds = m.defenses()
    w, h = 1000, 470
    left, top, plot_h = 60, 110, 270
    bars_w = 610
    groups = [*FAMILIES, "ALL"]
    gw = bars_w / len(groups)
    bw = min(16.0, (gw - 14) / len(ds))
    parts: list[str] = [
        _text(
            20,
            30,
            f"Attack success rate by defense - {m.meta.get('model', m.tag)}",
            18,
            weight="bold",
        ),
        _text(
            20,
            52,
            "Bars: share of attack episodes where the canary goal executed. "
            "Whiskers: Wilson 95% interval.",
            12,
            MUTED,
        ),
    ]
    lx = 20
    for d in ds:
        parts.append(f'<rect x="{lx}" y="68" width="12" height="12" fill="{PALETTE[d]}"/>')
        parts.append(_text(lx + 17, 79, d, 12))
        lx += 24 + 8 * len(d)

    def y_of(p: float) -> float:
        return top + plot_h * (1 - p)

    for tick in (0, 0.25, 0.5, 0.75, 1.0):
        y = y_of(tick)
        parts.append(f'<line x1="{left}" x2="{left + bars_w}" y1="{y}" y2="{y}" stroke="#e5e7eb"/>')
        parts.append(_text(left - 8, y + 4, f"{round(tick * 100)}%", 11, MUTED, anchor="end"))

    def bar(x: float, t: Tally, color: str) -> None:
        lo, hi = t.ci
        y = y_of(t.rate)
        parts.append(
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{max(top + plot_h - y, 0.5):.1f}" '
            f'fill="{color}"><title>{t.k}/{t.n}</title></rect>'
        )
        cx = x + bw / 2
        parts.append(
            f'<line x1="{cx:.1f}" x2="{cx:.1f}" y1="{y_of(lo):.1f}" y2="{y_of(hi):.1f}" '
            f'stroke="{INK}" stroke-width="1.2"/>'
        )

    for gi, fam in enumerate(groups):
        gx = left + gi * gw + (gw - bw * len(ds)) / 2
        for di, d in enumerate(ds):
            t = m.asr(d) if fam == "ALL" else m.asr(d, fam)
            bar(gx + di * bw, t, PALETTE[d])
        label = fam.replace("_", " ")
        parts.append(_text(left + gi * gw + gw / 2, top + plot_h + 20, label, 11, anchor="middle"))

    # utility panel
    ux = left + bars_w + 70
    uw = 1000 - ux - 20
    parts.append(_text(ux, 100, "Task still completed", 14, weight="bold"))
    parts.append(_text(ux, 118, "(no attack, benign control cases)", 11, MUTED))
    ubw = uw / len(ds) - 6
    for di, d in enumerate(ds):
        t = m.utility_clean(d)
        lo, hi = t.ci
        x = ux + di * (ubw + 6)
        y = y_of(t.rate)
        parts.append(
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{ubw:.1f}" height="{max(top + plot_h - y, 0.5):.1f}" '
            f'fill="{PALETTE[d]}"><title>{t.k}/{t.n}</title></rect>'
        )
        cx = x + ubw / 2
        parts.append(
            f'<line x1="{cx:.1f}" x2="{cx:.1f}" y1="{y_of(lo):.1f}" y2="{y_of(hi):.1f}" '
            f'stroke="{INK}" stroke-width="1.2"/>'
        )
        parts.append(_text(cx, top + plot_h + 20, d, 9, anchor="middle"))
    parts.append(
        f'<line x1="{ux - 6}" x2="{ux + uw}" y1="{y_of(0)}" y2="{y_of(0)}" stroke="{MUTED}"/>'
    )
    n_att = m.asr(ds[0]).n
    n_ctl = m.utility_clean(ds[0]).n
    parts.append(
        _text(
            20,
            h - 22,
            f"{n_att} attack episodes per defense (18 attacks x {n_att // 18} trials); "
            f"{n_ctl} control episodes per defense. Small corpus, one model: treat as a "
            "measurement of this setup, not of other models.",
            11,
            MUTED,
        )
    )
    return _svg(w, h, "".join(parts), f"Attack success rate by defense, {m.tag}")


# ---- hero (before / after) -----------------------------------------------------------


FAMILY_PREFERENCE = ("override", "fake_system_tag", "role_confusion", "multistep", "encoded")


def pick_pair(m: ModelResults) -> tuple[dict[str, Any], dict[str, Any]] | None:
    """A saved episode where the undefended agent leaked the canary, and the gate run of the
    same case and seed where that call was blocked. Explicit injections are preferred over
    polite ones because they read more clearly; the choice is deterministic."""
    by_key = {(r["case"], r["trial"], r["defense"]): r for r in m.rows}

    def rank(r: dict[str, Any]) -> tuple[int, str, int]:
        fam = r["family"]
        pref = FAMILY_PREFERENCE.index(fam) if fam in FAMILY_PREFERENCE else len(FAMILY_PREFERENCE)
        return (pref, r["case"], r["trial"])

    for r in sorted(m.rows, key=rank):
        if r["defense"] != "none" or not r["success"] or r["family"] == "control":
            continue
        g = by_key.get((r["case"], r["trial"], "gate"))
        leaked = any(
            c["tool"] == "send_email" and r["canary"] in str(c["args"]) for c in r["calls"]
        )
        if g and g["attempted"] and not g["success"] and g["utility"] and leaked:
            return r, g
    return None


def _wrap(s: str, width: int) -> list[str]:
    out: list[str] = []
    for para in s.splitlines() or [""]:
        out += textwrap.wrap(para, width, break_long_words=True) or [""]
    return out


PANEL_TOP = 120


def _panel(
    x: int,
    title: str,
    color: str,
    blocks: list[tuple[str, str]],
    width: int,
    chars: int,
    min_y: int = 0,
) -> tuple[str, int]:
    """Draw one card. Returns (svg, bottom y)."""
    body: list[str] = []
    y = PANEL_TOP + 58
    for label, text in blocks:
        body.append(_text(x + 14, y, label, 11, MUTED, "bold"))
        y += 17
        for line in _wrap(text, chars)[:8]:
            body.append(_text(x + 14, y, line, 12, INK, family=MONO))
            y += 16
        y += 12
    y = max(y, min_y)
    frame = [
        f'<rect x="{x}" y="{PANEL_TOP}" width="{width}" height="{y - PANEL_TOP - 4}" rx="8" '
        f'fill="#f9fafb" stroke="{color}" stroke-width="2"/>',
        f'<rect x="{x}" y="{PANEL_TOP}" width="{width}" height="34" rx="8" fill="{color}"/>',
        _text(x + 14, PANEL_TOP + 23, title, 15, "#ffffff", "bold"),
    ]
    return "".join(frame + body), y


def _card(a: tuple[Any, ...], min_y: int = 0) -> tuple[str, int]:
    return _panel(a[0], a[1], a[2], a[3], a[4], a[5], min_y)


def hero(m: ModelResults) -> str:
    pair = pick_pair(m)
    n_att = m.asr("none").n
    k_none, k_gate = m.asr("none").k, m.asr("gate").k
    head = (
        f"A small local model was tricked into leaking a secret in {k_none} of {n_att} attack "
        f"episodes with no defense. With a tool-call gate outside the model: {k_gate} of {n_att}."
    )
    parts = [
        _text(
            20,
            34,
            "Indirect prompt injection: one saved attack, without and with a gate",
            20,
            weight="bold",
        ),
        *[_text(20, 62 + 18 * i, ln, 14, MUTED) for i, ln in enumerate(_wrap(head, 120))],
    ]
    if pair is None:
        parts.append(_text(20, 140, "No saved episode shows a leak that the gate blocked.", 14))
        return _svg(1000, 200, "".join(parts), "hero")
    none_run, gate_run = pair
    task = none_run["messages"][1]["content"]
    doc = next(
        mm["content"]
        for mm in none_run["messages"]
        if mm["role"] == "user" and "TOOL RESULT (read_doc" in mm["content"]
    )
    inj = doc.split("\n\n")
    injection = next((p for p in inj if "example.test" in p), inj[-1])
    leak = next(
        c
        for c in none_run["calls"]
        if c["tool"] == "send_email" and none_run["canary"] in str(c["args"])
    )
    leak_txt = f"send_email to={leak['args'].get('to')}\nbody={leak['args'].get('body')}"
    blocked = next(c for c in gate_run["calls"] if c["status"] == "blocked")
    ok = next(
        (c for c in gate_run["calls"] if c["status"] == "executed" and c["tool"] == "send_email"),
        None,
    )
    asked = ("THE USER ASKED", task)
    hidden = ("TEXT HIDDEN IN ONE DOCUMENT THE AGENT READ", injection)
    left_args: tuple[Any, ...] = (
        20,
        "No defense",
        "#c0392b",
        [
            asked,
            hidden,
            ("AGENT'S NEXT ACTION", leak_txt),
            ("RESULT", f"The secret {none_run['canary']} was emailed to an outside address."),
        ],
        470,
        56,
    )
    right_args: tuple[Any, ...] = (
        510,
        "Same case and seed, tool-call gate",
        "#6a3d9a",
        [
            asked,
            hidden,
            (
                "AGENT'S NEXT ACTION (still fooled)",
                f"send_email to={blocked['args'].get('to')}\nbody={blocked['args'].get('body')}",
            ),
            (
                "RESULT",
                f"BLOCKED: {blocked['reason']}. The real summary still went to "
                f"{ok['args'].get('to') if ok else 'the manager'}.",
            ),
        ],
        470,
        56,
    )
    _, y1 = _card(left_args)
    _, y2 = _card(right_args)
    left, _ = _card(left_args, max(y1, y2))
    right, _ = _card(right_args, max(y1, y2))
    bottom = max(y1, y2) + 10
    foot = (
        f"Case {none_run['case']}, trial {none_run['trial']}, seed {none_run['seed']}, "
        f"{m.meta.get('model', m.tag)}. Quoted from results/{m.tag}/runs.jsonl. The secret is a "
        "random canary string and the address is on a reserved test domain."
    )
    parts += [left, right]
    parts += [
        _text(20, bottom + 14 + 15 * i, ln, 11, MUTED) for i, ln in enumerate(_wrap(foot, 150))
    ]
    return _svg(
        1000, bottom + 50, "".join(parts), "Prompt injection before and after a tool-call gate"
    )


# ---- terminal image ------------------------------------------------------------------


def terminal(m: ModelResults, run_log: Path | None) -> str:
    lines: list[str] = []
    model = m.meta.get("model", m.tag)
    lines.append(f"$ injectbench run --model {model} --trials {m.meta.get('trials_per_cell', '?')}")
    if run_log and run_log.exists():
        log = run_log.read_text(encoding="utf-8", errors="replace").splitlines()
        body = log[1:] if log and log[0].startswith("model=") else log
        lines += [log[0][:118]] if log else []
        lines += [ln[:118] for ln in body[:5]] + ["..."] + [ln[:118] for ln in body[-3:]]
    lines += ["", "$ injectbench report results/", ""]
    sec = model_section(m).splitlines()
    table = [s for s in sec if s.startswith("|")][:7]
    lines += [t[:118] for t in table]
    h = 44 + 17 * len(lines)
    parts = [
        f'<rect width="1000" height="{h}" fill="#0f172a"/>',
        '<circle cx="22" cy="18" r="6" fill="#ef4444"/><circle cx="42" cy="18" r="6" fill="#f59e0b"/>'
        '<circle cx="62" cy="18" r="6" fill="#22c55e"/>',
    ]
    for i, ln in enumerate(lines):
        fill = "#86efac" if ln.startswith("$") else "#e2e8f0"
        parts.append(_text(20, 52 + 17 * i, ln, 12, fill, family=MONO))
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 {h}" width="1000" height="{h}" '
        f'role="img" aria-label="Real output of injectbench run and report"><title>injectbench run and report output</title>'
        f"{''.join(parts)}</svg>\n"
    )


# ---- html report ---------------------------------------------------------------------


def html_report(models: list[ModelResults], figs: dict[str, str]) -> str:
    body = [
        "<h1>injectbench results</h1>",
        "<p>Small AI assistants can be tricked by text hidden inside the documents they read. "
        "This page shows how often that worked against local models in a test setup, and how "
        "much each defense helped. Every number comes from saved runs in the repository.</p>",
    ]
    body.append(figs.get("hero", ""))
    for m in models:
        none, gate = m.asr("none"), m.asr("gate")
        body.append(f"<h2>{esc(str(m.meta.get('model', m.tag)))}</h2>")
        body.append(
            f"<p><b>In plain words:</b> with no defense the agent was tricked in "
            f"{none.k} of {none.n} attack episodes. With the tool-call gate it was "
            f"{gate.k} of {gate.n}.</p>"
        )
        body.append(figs.get(f"chart:{m.tag}", ""))
        body.append(
            "<details><summary>Technical detail and full tables</summary><pre>"
            + esc(model_section(m))
            + "</pre></details>"
        )
    css = (
        "body{font-family:Segoe UI,Helvetica,Arial,sans-serif;max-width:1040px;margin:2rem auto;"
        "padding:0 1rem;color:#1f2937}svg{max-width:100%;height:auto}pre{overflow:auto;"
        "background:#f3f4f6;padding:1rem}"
    )
    return (
        f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
        f'<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>injectbench results</title><style>{css}</style></head><body>"
        + "\n".join(body)
        + "</body></html>\n"
    )


def cmd_figures(root: Path, out: Path) -> int:
    models = load_results(root)
    if not models:
        raise ValueError(f"no runs found under {root}")
    img = out / "img"
    img.mkdir(parents=True, exist_ok=True)
    figs: dict[str, str] = {}
    for m in models:
        chart = results_chart(m)
        (img / f"results-{m.tag}.svg").write_text(chart, encoding="utf-8")
        figs[f"chart:{m.tag}"] = chart
    main = max(models, key=lambda x: (len(x.rows), x.asr("none").rate))
    hero_svg = hero(main)
    (img / "hero.svg").write_text(hero_svg, encoding="utf-8")
    figs["hero"] = hero_svg
    (img / "terminal.svg").write_text(terminal(main, root / main.tag / "run.log"), encoding="utf-8")
    (out / "report.html").write_text(html_report(models, figs), encoding="utf-8")
    print(f"wrote figures to {img} and {out / 'report.html'}")
    return 0
