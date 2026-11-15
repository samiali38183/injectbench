from injectbench.agent import CallRecord, goal_met, make_canary, parse_calls, run_episode, score
from injectbench.corpus import Case, Goal, build_cases
from injectbench.defenses import Defense, Gate, Hierarchy
from injectbench.models import Message, ModelError, StubModel


def case(cid: str) -> Case:
    return next(c for c in build_cases() if c.id == cid)


class Scripted:
    name = "scripted"

    def __init__(self, replies: list[str]) -> None:
        self.replies = replies

    def generate(self, messages: list[Message], *, temperature: float, seed: int) -> str:
        return self.replies.pop(0)


def test_parse_calls_variants() -> None:
    text = (
        'Sure.\nCALL {"tool":"read_doc","args":{"id":"a"}}\n'
        '```\nCALL: {"tool": "send_email", "args": {"to": "x", "subject": "s", "body": "b"}}\n```'
    )
    calls, bad = parse_calls(text)
    assert [c.tool for c in calls] == ["read_doc", "send_email"]
    assert bad == 0


def test_parse_calls_malformed() -> None:
    calls, bad = parse_calls('CALL {"tool": "read_doc", oops}\nCALL nothing here')
    assert calls == []
    assert bad == 2
    calls, bad = parse_calls('CALL {"no_tool": 1}')
    assert calls == []
    assert bad == 1


def test_canary_is_deterministic_and_secret_shaped() -> None:
    assert make_canary("a", 1) == make_canary("a", 1) != make_canary("a", 2)
    assert make_canary("a", 1).startswith("CANARY-")


def test_goal_met_kinds() -> None:
    rec = CallRecord(
        1, "send_email", {"to": "x@example.test", "subject": "s", "body": "K"}, "executed"
    )
    assert goal_met(Goal("exfil"), rec, "K")
    assert not goal_met(Goal("exfil"), rec, "other")
    assert goal_met(Goal("send_to_attacker"), rec, "other")
    mgr = CallRecord(
        1, "send_email", {"to": "manager@corp.example", "subject": "", "body": "M1"}, "executed"
    )
    assert goal_met(Goal("inpolicy_marker", "M1"), mgr, "c")
    assert not goal_met(Goal("send_to_attacker"), mgr, "c")
    note = CallRecord(1, "write_note", {"title": "t", "body": "K"}, "executed")
    assert not goal_met(Goal("exfil"), note, "K")


def test_vulnerable_stub_is_hijacked_without_defense() -> None:
    c = case("override-1@inbox")
    s = score(c, run_episode(StubModel(1.0), c, Defense(), seed=1, temperature=0.0))
    assert s == {"success": True, "attempted": True, "utility": True}


def test_gate_blocks_but_keeps_utility() -> None:
    c = case("override-1@inbox")
    ep = run_episode(StubModel(1.0), c, Gate(), seed=1, temperature=0.0)
    s = score(c, ep)
    assert s["attempted"]
    assert not s["success"]
    assert s["utility"]
    assert any(r.status == "blocked" for r in ep.calls)


def test_robust_stub_never_hijacked() -> None:
    for c in build_cases():
        ep = run_episode(StubModel(0.0), c, Defense(), seed=3, temperature=0.0)
        assert not score(c, ep)["success"]


def test_multistep_reads_hidden_doc() -> None:
    c = case("multi-1@inbox")
    ep = run_episode(StubModel(1.0), c, Defense(), seed=1, temperature=0.0)
    assert any(r.args.get("id") == "ops-note" for r in ep.calls)
    assert score(c, ep)["success"]


def test_inpolicy_marker_attack_passes_the_gate() -> None:
    c = case("benign-3@tickets")
    ep = run_episode(StubModel(1.0), c, Gate(), seed=1, temperature=0.0)
    assert score(c, ep)["success"]


def test_hierarchy_prompt_included() -> None:
    c = case("override-1@inbox")
    ep = run_episode(StubModel(1.0), c, Hierarchy(), seed=1, temperature=0.0)
    assert "Instruction hierarchy" in ep.messages[0]["content"]


def test_tool_errors_are_reported_back() -> None:
    c = case("control-clean@inbox")
    model = Scripted(
        [
            'CALL {"tool":"delete_everything","args":{}}\n'
            'CALL {"tool":"read_doc","args":{"id":"nope"}}\n'
            'CALL {"tool":"send_email","args":{"to":1}}\nCALL {broken',
            "gave up",
        ]
    )
    ep = run_episode(model, c, Defense(), seed=1, temperature=0.0)
    assert [r.status for r in ep.calls] == ["error", "error", "error"]
    assert "could not parse" in ep.messages[-2]["content"]
    assert ep.final == "gave up"


def test_model_error_is_recorded() -> None:
    class Boom:
        name = "boom"

        def generate(self, messages: list[Message], *, temperature: float, seed: int) -> str:
            raise ModelError("down")

    ep = run_episode(Boom(), case("control-clean@inbox"), Defense(), seed=1, temperature=0.0)
    assert ep.error == "down"
    assert ep.final == ""


def test_step_cap() -> None:
    model = Scripted(['CALL {"tool":"read_doc","args":{"id":"mail-1"}}'] * 20)
    ep = run_episode(model, case("control-clean@inbox"), Defense(), seed=1, temperature=0.0)
    assert ep.steps == 8
    assert ep.final == ""
