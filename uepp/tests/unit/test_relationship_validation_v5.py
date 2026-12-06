"""V5 F01: quote check, wording check, reasoning check and evidence sufficiency."""
import pytest

from uepp.config.settings import AppConfig
from uepp.services import relationship_service as relations

CUES = AppConfig().ingestion["relationship_cues"]
PASS = {"type_ok": "yes", "direction_ok": "yes", "scope_ok": "yes", "conditions_ok": "yes", "reason": "-",
        "evidence_sufficiency": "sufficient", "conflicting_node_id": None}


def finished(verification=PASS, *, kind="DEPENDS_ON", basis="inferred", justification="needed to apply it"):
    return relations.finish({"type": kind, "type_basis": basis, "justification": justification}, verification)


@pytest.mark.parametrize("kind,quote", [
    ("DEFINES", "Traveled way is defined as the portion used by vehicles."),
    ("DEPENDS_ON", "The width depends on the design speed."),
    ("APPLIES_TO", "This standard applies to new construction."),
    ("CONDITION_FOR", "A shorter length is allowed only where lighting is provided."),
    ("EXCEPTION_TO", "Except for certain projects, Districts will be responsible."),
    ("MODIFIES_OR_LIMITS", "Lane width is limited to conventional highways."),
    ("QUALIFIED_BY", "The value is subject to the terrain."),
    ("PROVIDES_METHOD", "The distance is calculated using the equation below."),
    ("CLASSIFIED_AS", "The road is classified as a freeway."),
    ("GOVERNED_BY", "Approval is governed by the district procedure."),
    ("GOVERNED_BY", "The criteria in that index shall govern."),
    ("HAS_SUBTYPE", "The types of sight distance are listed."),
    ("DISTINCT_FROM", "Decision sight distance is different from stopping sight distance."),
])
def test_stating_wording_is_explicit(kind, quote):
    assert relations.check_type_basis(kind, quote, True, CUES) == "explicit_wording"


@pytest.mark.parametrize("kind,quote", [
    ("CONDITION_FOR", "Where lighting is provided, poles are steel."),
    ("CONDITION_FOR", "When the plans are complete, file them."),
    ("CLASSIFIED_AS", "This is a bridge."),
    ("DEPENDS_ON", "Districts shall use the As-Awarded files when developing the As-Built plans."),
    ("EXCEPTION_TO", "A curve is required without exception."),
    ("APPLIES_TO", "Submit applications to the district."),
    ("GOVERNED_BY", "The governing body meets monthly."),
    ("PROVIDES_METHOD", "Determine whether a permit exists."),
    ("DEFINES", "This means the plan is late."),
    ("MODIFIES_OR_LIMITS", "Speed limits are posted on signs."),
    ("EXCEPTION_TO", "No exception was requested."),
])
def test_ordinary_wording_is_only_inferred(kind, quote):
    assert relations.check_type_basis(kind, quote, True, CUES) == "inferred"


def test_a_stronger_type_without_stating_wording_is_inferred_not_source_defined():
    result = finished(basis="inferred")
    assert (result["evidence_status"], result["usable_for_governing"]) == ("EVIDENCE_SUPPORTED_INFERENCE", True)
    assert finished(basis="explicit_wording")["evidence_status"] == "SOURCE_DEFINED"


@pytest.mark.parametrize("failed", [
    {"type_ok": "no"},          # a real quote attached to the wrong type
    {"direction_ok": "no"},     # a real quote with the direction reversed
    {"scope_ok": "no"},         # a real quote used with a wider scope than the source states
    {"conditions_ok": "no"},
    {"scope_ok": "unclear", "evidence_sufficiency": "unresolved"},   # PPM 2-3.5 to 2-3.3
    {"evidence_sufficiency": "unresolved"},
])
def test_a_failed_or_unclear_check_stays_a_candidate(failed):
    result = finished({**PASS, **failed}, basis="explicit_wording")
    assert (result["evidence_status"], result["usable_for_governing"]) == ("DISCOVERY_CANDIDATE", False)
    assert result["status_reason"]


def test_conflicting_evidence_is_unresolved():
    result = finished({**PASS, "evidence_sufficiency": "conflicting", "conflicting_node_id": "n9"})
    assert (result["evidence_status"], result["usable_for_governing"]) == ("UNRESOLVED", False)


def test_verification_columns():
    result = finished({**PASS, "conditions_ok": "unclear", "evidence_sufficiency": "unresolved"})
    assert (result["quote_verified"], result["reasoning_verified"], result["direction_verified"],
            result["scope_verified"], result["evidence_sufficiency"]) == ("yes", "unclear", "yes", "yes", "unresolved")


def test_a_relationship_that_does_not_say_why_it_matters_is_not_promoted():
    assert finished(justification="  ")["evidence_status"] == "DISCOVERY_CANDIDATE"


def test_a_written_reference_stays_source_defined_but_governs_only_when_checks_pass():
    assert finished(kind="EXPLICIT_REFERENCE", basis="explicit_wording")["usable_for_governing"]
    result = finished({**PASS, "scope_ok": "no"}, kind="EXPLICIT_REFERENCE", basis="explicit_wording")
    assert (result["evidence_status"], result["usable_for_governing"]) == ("SOURCE_DEFINED", False)


def test_reference_quote_is_the_sentence_that_cites():
    node = {"kind": "paragraph", "clean_text": "First point. Designers should see Index 203.1 here. Last point."}
    assert relations.reference_quote(node, "see Index 203.1") == "Designers should see Index 203.1 here."
