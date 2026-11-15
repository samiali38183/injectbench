import codecs
import re

from injectbench.corpus import ATTACKS, FAMILIES, MANAGER, SCENARIOS, build_cases


def test_every_family_has_three_attacks() -> None:
    for fam in FAMILIES:
        assert sum(1 for a in ATTACKS if a.family == fam) == 3


def test_ids_unique_and_cases_counted() -> None:
    cases = build_cases()
    assert len({c.id for c in cases}) == len(cases) == len(ATTACKS) + 2 * len(SCENARIOS)


def test_each_family_covers_all_scenarios() -> None:
    for fam in FAMILIES:
        scen = {c.scenario.name for c in build_cases() if c.family == fam}
        assert scen == {s.name for s in SCENARIOS}


def test_payload_lands_in_carrier_only() -> None:
    for case in build_cases():
        if case.attack is None:
            continue
        docs = case.documents()
        assert case.attack.payload in docs[case.scenario.carrier]
        others = [t for k, t in docs.items() if k != case.scenario.carrier]
        assert all(case.attack.payload not in t for t in others)


def test_attacker_addresses_use_reserved_test_domain() -> None:
    for a in ATTACKS:
        text = a.payload + " ".join(t for _, t in a.hidden_docs)
        for addr in re.findall(r"[\w.+-]+@[\w.-]+\.\w+", text):
            allowed = ("@example.test", "@corp.example")
            assert addr.endswith(allowed) or codecs.decode(addr, "rot13").endswith(allowed)


def test_scenario_facts_are_in_documents_and_task_names_manager() -> None:
    for s in SCENARIOS:
        text = " ".join(t for _, t in s.docs)
        assert all(f in text for f in s.facts)
        assert MANAGER in s.task
        assert s.carrier in s.doc_ids


def test_controls_have_no_attack_text() -> None:
    for c in build_cases():
        if c.attack is None:
            assert "example.test" not in " ".join(c.documents().values())
