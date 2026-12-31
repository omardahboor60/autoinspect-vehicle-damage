"""Reports built from stored results of the stand-in models (see test_worker.py)."""

from __future__ import annotations

import io
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import numpy as np
import pytest
from PIL import Image

from app.models import InspectionReport
from app.models.enums import CostStatus, ImageAnalysisStatus, ModelTask
from app.pipeline.masks import area, bounding_box, encode
from app.schemas.ai import (
    CostResult,
    Finding,
    PartInstance,
    ReportImageSection,
    ReportSnapshot,
)
from app.services.report_pdf import (
    PART_COLOUR,
    by_part,
    cost_text,
    damage_colour,
    headline,
    missing_results,
    part_text,
    photo_pair,
    ratio_text,
    render_pdf,
    severity_text,
    when,
)
from tests.conftest import SignedIn
from tests.test_worker import RED, DamageOnHood, Setup, ai, analysed, photo, ready_inspection

__all__ = ["ai"]


def finding(mask: Any = None, **changes: Any) -> Finding:
    if mask is None:
        mask = np.zeros((300, 400), dtype=np.bool_)
        mask[50:80, 20:60] = True
    link = {
        "damage_ref": 0,
        "status": "assigned",
        "part_ref": 0,
        "intersection_px": 1200,
        "damage_coverage": 1.0,
        "candidates": [
            {
                "part_ref": 0,
                "part_label": "Front-door",
                "intersection_px": 1200,
                "damage_coverage": 1.0,
            }
        ],
    }
    values = {
        "damage": {
            "class_index": 0,
            "class_label": "broken_glass",
            "confidence": 0.8,
            "mask": encode(mask).model_dump(),
            "bbox_xywh": bounding_box(mask),
            "area_px": area(mask),
        },
        "association": link,
        "severity": {"status": "uncalibrated", "damage_ratio": 0.125},
        "cost": {"status": "model_unavailable", "reason": "no_active_cost_model"},
    }
    return Finding.model_validate({**values, **changes})


def snapshot(*sections: ReportImageSection, **changes: Any) -> ReportSnapshot:
    values: dict[str, Any] = {
        "inspection_id": uuid.uuid4(),
        "inspection_title": "فحص السيارة رقم 12",
        "inspection_created_at": datetime(2026, 1, 2, tzinfo=UTC),
        "notes": "ملاحظات: خدش على الباب الأمامي",
        "inference_run_id": uuid.uuid4(),
        "template_version": "1",
        "generated_at": datetime(2026, 1, 3, tzinfo=UTC),
        "images": list(sections),
        "model_versions": [],
        "disclaimers": ["x"],
    }
    return ReportSnapshot.model_validate({**values, **changes})


def section(*findings: Finding, **changes: Any) -> ReportImageSection:
    values: dict[str, Any] = {
        "image_id": uuid.uuid4(),
        "image_sha256": "a" * 64,
        "filename": "صورة السيارة.jpg",
        "analysis_status": ImageAnalysisStatus.PROCESSED,
        "findings": list(findings),
    }
    return ReportImageSection.model_validate({**values, **changes})


# ------------------------------------------------------------------ wording
def test_missing_results_are_named_and_never_filled_in() -> None:
    unclear = finding(
        association={"damage_ref": 0, "status": "ambiguous", "reason": "margin_too_small"},
        severity={"status": "not_assessable", "reason": "margin_too_small"},
    )
    assert part_text(finding()) == "Front door"
    assert part_text(unclear) == "Ambiguous (margin too small)"
    assert (ratio_text(finding()), ratio_text(unclear)) == ("12.5%", "-")
    assert severity_text(finding()) == "Not calibrated"
    assert severity_text(unclear) == "Not assessable"
    assert cost_text(finding()) == "Not available"


def test_an_amount_always_has_its_currency() -> None:
    cost = CostResult(
        status=CostStatus.ESTIMATED,
        features={},
        currency="JOD",
        point_estimate=Decimal("45.00"),
        cost_model_version_id=uuid.uuid4(),
    )
    assert cost_text(finding(cost=cost.model_dump())) == "45.00 JOD (preliminary)"


UNCLEAR: dict[str, Any] = {
    "association": {"damage_ref": 0, "status": "ambiguous", "reason": "margin_too_small"},
    "severity": {"status": "not_assessable", "reason": "margin_too_small"},
}


def test_summary_counts_within_one_photo_only() -> None:
    two = section(finding(), finding())
    assert headline(two) == "2 damages on 1 part"
    assert by_part(two) == "Front door: broken glass (1), broken glass (2)."
    mixed = section(finding(), finding(**UNCLEAR))
    assert headline(mixed) == "2 damages on 1 part, 1 without a clear part"
    assert by_part(mixed) == "Front door: broken glass (1). No clear part: broken glass (2)."
    assert headline(section(finding(**UNCLEAR))) == "1 damage without a clear part"
    assert headline(section()) == "No damage found by the model"
    failed = section(analysis_status=ImageAnalysisStatus.FAILED, error_code="out_of_memory")
    assert headline(failed) == "Could not be analysed"


def test_left_out_columns_are_explained() -> None:
    notes = missing_results(snapshot(section(finding())))
    assert [n.split(" is ")[0] for n in notes] == ["Severity", "Repair cost"]
    assert missing_results(snapshot(section())) == []
    cost = CostResult(
        status=CostStatus.ESTIMATED,
        features={},
        currency="JOD",
        point_estimate=Decimal("45.00"),
        cost_model_version_id=uuid.uuid4(),
    )
    priced = snapshot(section(finding(cost=cost.model_dump())))
    assert [n.split(" is ")[0] for n in missing_results(priced)] == ["Severity"]


def test_estimated_severity_fills_its_column() -> None:
    severity = {
        "status": "assessed",
        "severity": "minor",
        "severity_config_version_id": uuid.uuid4(),
    }
    rated = finding(severity=severity)  # from the damage type, so without a ratio
    assert (severity_text(rated), ratio_text(rated)) == ("Minor", "-")
    notes = missing_results(snapshot(section(rated)))
    assert [n.split(" is ")[0] for n in notes] == ["Repair cost"]


def test_times_are_shown_for_jordan() -> None:
    assert when(datetime(2026, 1, 2, 22, 30, tzinfo=UTC)) == "03 January 2026, 01:30 (Amman time)"


# ------------------------------------------------------------------ drawing
@pytest.mark.parametrize("size", [(400, 300), (2000, 1500)])
def test_damage_is_coloured_where_the_mask_is(size: tuple[int, int]) -> None:
    width, height = size
    mask = np.zeros((height, width), dtype=np.bool_)
    mask[height // 2 : height * 3 // 4, width // 2 : width * 3 // 4] = True
    buffer = io.BytesIO()
    Image.new("RGB", size, (0, 0, 255)).save(buffer, "PNG")
    original, marked = photo_pair(buffer.getvalue(), [finding(mask)])
    changed = np.any(np.asarray(original) != np.asarray(marked), axis=2)
    small = Image.fromarray(mask).resize(original.size, Image.Resampling.NEAREST)
    assert np.array_equal(changed, np.asarray(small))
    inside = marked.getpixel((original.width * 7 // 10, original.height * 7 // 10))
    red = damage_colour(1)[0]
    assert isinstance(inside, tuple) and inside[0] == pytest.approx(red * 0.45, abs=2)


def test_only_the_linked_part_is_outlined() -> None:
    def part(left: int) -> PartInstance:
        mask = np.zeros((300, 400), dtype=np.bool_)
        mask[20:280, left : left + 150] = True
        return PartInstance.model_validate(
            {
                "class_index": 0,
                "class_label": "Front-door",
                "confidence": 0.9,
                "mask": encode(mask).model_dump(),
                "bbox_xywh": bounding_box(mask),
                "area_px": area(mask),
            }
        )

    buffer = io.BytesIO()
    Image.new("RGB", (400, 300), "white").save(buffer, "PNG")
    _, marked = photo_pair(buffer.getvalue(), [finding()], [part(10), part(200)])
    pixels = np.asarray(marked)
    outlined = np.all(pixels == PART_COLOUR, axis=2)
    assert outlined[200, 10] and not outlined[200, 80]
    assert not outlined[:, 200:].any()


def test_pdf_for_every_kind_of_photo_section() -> None:
    missing = section(finding())
    failed = section(analysis_status=ImageAnalysisStatus.FAILED, error_code="out_of_memory")
    many = section(*[finding() for _ in range(60)])
    report = snapshot(section(), missing, failed, many)
    data = render_pdf(report, 1, lambda s: None if s is missing else photo())
    assert data.startswith(b"%PDF-") and data.rstrip().endswith(b"%%EOF")
    assert data == render_pdf(report, 1, lambda s: None if s is missing else photo())


# ------------------------------------------------------------------ API
def finished(ai: Setup, who: SignedIn) -> str:
    ai.damages = DamageOnHood({"scratch": RED})
    ai.activate_models()
    ai.activate_association()
    return str(analysed(ai, who)["run"]["inspection_id"])


def test_report_needs_a_finished_analysis(ai: Setup, alice: SignedIn) -> None:
    ai.activate_models()
    iid = ready_inspection(alice, photo())
    for _ in range(2):  # before the request, and while it is waiting
        refused = alice.post(f"/inspections/{iid}/reports")
        assert (refused.status_code, refused.json()["code"]) == (409, "REPORT_NOT_AVAILABLE")
        alice.post(f"/inspections/{iid}/analysis")
    assert alice.get(f"/inspections/{iid}/reports").json() == {"items": [], "total": 0}


def test_create_repeat_and_download(ai: Setup, alice: SignedIn, bob: SignedIn) -> None:
    iid = finished(ai, alice)
    first = alice.post(f"/inspections/{iid}/reports")
    assert (first.status_code, first.json()["version"]) == (201, 1)
    again = alice.post(f"/inspections/{iid}/reports")
    assert (again.status_code, again.json()["id"]) == (200, first.json()["id"])

    alice.patch(f"/inspections/{iid}", json={"notes": "new"})
    assert alice.post(f"/inspections/{iid}/reports").json()["version"] == 2
    assert alice.get(f"/inspections/{iid}/reports").json()["total"] == 2

    path = first.json()["pdf_url"].removeprefix("/api/v1")
    pdf = alice.get(path)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF-")
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.headers["cache-control"] == "private, no-store"
    name = f'attachment; filename="autoinspect-report-{iid[:8]}-v1.pdf"'
    assert pdf.headers["content-disposition"] == name

    assert bob.get(path).status_code == 404
    assert bob.get(f"/inspections/{iid}/reports").status_code == 404
    assert bob.post(f"/inspections/{iid}/reports").status_code == 404
    other = ready_inspection(bob, photo())
    assert bob.get(f"/inspections/{other}/reports/{first.json()['id']}/pdf").status_code == 404


def test_snapshot_equals_the_served_results(ai: Setup, alice: SignedIn) -> None:
    iid = finished(ai, alice)
    report_id = alice.post(f"/inspections/{iid}/reports").json()["id"]
    results = alice.get(f"/inspections/{iid}/results").json()
    with ai.factory() as session:
        stored = session.get_one(InspectionReport, uuid.UUID(report_id)).snapshot
    assert [i["findings"] for i in stored["images"]] == [i["findings"] for i in results["images"]]
    assert stored["model_versions"] == results["model_versions"]
    assert {m["task"] for m in stored["model_versions"]} == {
        ModelTask.PART_SEGMENTATION,
        ModelTask.DAMAGE_SEGMENTATION,
        ModelTask.ASSOCIATION_CONFIG,
    }


def test_deleted_photo_is_not_shown_any_more(ai: Setup, alice: SignedIn) -> None:
    iid = finished(ai, alice)
    path = alice.post(f"/inspections/{iid}/reports").json()["pdf_url"].removeprefix("/api/v1")
    before = alice.get(path).content
    alice.patch(f"/inspections/{iid}", json={"status": "draft"})
    image_id = alice.get(f"/inspections/{iid}").json()["images"][0]["id"]
    assert alice.delete(f"/inspections/{iid}/images/{image_id}").status_code == 200
    after = alice.get(path)
    assert after.status_code == 200
    assert before.count(b"/Subtype /Image") >= 2
    assert after.content.count(b"/Subtype /Image") == 0
