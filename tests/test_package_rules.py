from pathlib import Path

import pytest
from pydantic import ValidationError

from app.package_models import AuditPackage
from app.rules import RULES, validate_package

DEMO_FILE = Path(__file__).resolve().parents[1] / "app/demo/package.json"


def test_golden_package_exercises_every_rule_with_a_failure():
    findings = validate_package(AuditPackage.model_validate_json(DEMO_FILE.read_bytes()))
    assert len(RULES) == 15
    assert {finding.rule_id for finding in findings if finding.status == "fail"} == {
        f"DPR-{number:02}" for number in range(1, 16)
    }
    width = next(f for f in findings if f.rule_id == "DPR-06" and f.status == "fail")
    assert len(width.evidence) == 2
    assert "difference 0.5" in width.message


def test_missing_sources_are_inconclusive_and_unneeded_gaps_are_not_applicable():
    empty = AuditPackage(name="Draft")
    assert {finding.status for finding in validate_package(empty)} == {"inconclusive"}
    partial = AuditPackage(name="No continuity requirement", schedule=[])
    gap = next(f for f in validate_package(partial) if f.rule_id == "DPR-04")
    assert gap.status == "not_applicable"


def test_nested_ranges_keep_the_coverage_frontier():
    def segment(key, start, end):
        return {"alignment": "A", "segment_id": key, "start_m": start, "end_m": end}

    package = AuditPackage(name="Nested", continuous_alignments=["A"], schedule=[
        segment("wide", 0, 100), segment("short", 10, 20), segment("adjacent", 100, 120)
    ])
    findings = validate_package(package)
    assert not [f for f in findings if f.rule_id == "DPR-04" and f.status == "fail"]
    assert [f.message for f in findings if f.rule_id == "DPR-03" and f.status == "fail"] == [
        "Overlap length 10 m."
    ]


def test_rounded_boq_extensions_and_ambiguous_rollups():
    line = {"section": "A", "line_id": "1", "item_code": "E1",
            "unit": "m3", "quantity": "2.5", "rate": "1.002", "amount": "2.51"}
    package = AuditPackage(name="BOQ", boq_lines=[line, {**line, "item_code": "E2"}],
                           boq_subtotals=[{"section": "A", "amount": "5.02"}],
                           reported_quantities=[{"section": "A", "item_code": "E1",
                                                 "unit": "m3", "quantity": "2.5"}])
    results = {(finding.rule_id, finding.status) for finding in validate_package(package)}
    assert ("DPR-12", "pass") in results
    assert ("DPR-13", "inconclusive") in results
    assert ("DPR-14", "fail") in results
    assert ("DPR-15", "inconclusive") in results


@pytest.mark.parametrize("invalid", ["24+50", "24+1000", 4.1, True, -1])
def test_rejects_bad_chainage(invalid):
    with pytest.raises(ValidationError):
        AuditPackage(name="Invalid", schedule=[
            {"alignment": "A", "segment_id": "1", "start_m": invalid}
        ])


def test_complete_matching_package_passes_all_fifteen_rules():
    segments = [
        {"alignment": "A", "segment_id": "S1", "start_m": 0, "end_m": 100,
         "carriageway_m": "7.0", "shoulder_m": "1.5"},
        {"alignment": "A", "segment_id": "S2", "start_m": 100, "end_m": 120,
         "carriageway_m": "7.0", "shoulder_m": "1.5"},
    ]
    structures = [
        {"alignment": "A", "location_id": kind, "kind": kind,
         "structure_id": kind + "01", "width_m": "7.0"}
        for kind in ("bridge", "culvert")
    ]
    quantity = {"section": "A", "item_code": "E1", "unit": "m3", "quantity": "10"}
    package = AuditPackage(
        name="Matching", continuous_alignments=["A"], schedule=segments, drawing=segments,
        scheduled_structures=structures, drawn_structures=structures,
        boq_lines=[{**quantity, "line_id": "1", "rate": "3.33", "amount": "33.30"}],
        boq_subtotals=[{"section": "A", "amount": "33.30"}], reported_quantities=[quantity],
    )
    findings = validate_package(package)
    assert {f.status for f in findings} == {"pass"}
    assert {f.rule_id for f in findings} == {rule.id for rule in RULES}
