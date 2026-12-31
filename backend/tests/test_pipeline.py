"""Association and severity on small drawn masks. The limits used here are test values only."""

from __future__ import annotations

import json
import uuid
from pathlib import Path

import numpy as np
import pytest
from pydantic import ValidationError

from app.models.enums import AssociationStatus, SeverityCategory, SeverityStatus
from app.pipeline.association import AssociationConfig, associate
from app.pipeline.masks import Mask, area, bounding_box, decode, encode
from app.pipeline.severity import (
    SeverityConfig,
    SeverityLimits,
    assess,
    part_damage_ratio,
)
from app.schemas.ai import DamageInstance, RleMask

CONFIG = AssociationConfig(min_coverage=0.5, min_margin=0.2)
LIMITS = SeverityLimits(moderate_from=0.1, severe_from=0.5)


def box(x: int, y: int, width: int, height: int) -> Mask:
    mask = np.zeros((60, 100), dtype=np.bool_)
    mask[y : y + height, x : x + width] = True
    return mask


DOOR = ("Front-door", box(0, 0, 40, 50))
FENDER = ("Fender", box(40, 0, 40, 50))
EMPTY = box(0, 0, 0, 0)


# ------------------------------------------------------------------ masks
@pytest.mark.parametrize("seed", range(20))
def test_mask_encoding_is_lossless(seed: int) -> None:
    rng = np.random.default_rng(seed)
    height, width = (int(n) for n in rng.integers(1, 90, size=2))
    mask = rng.random((height, width)) < rng.random()
    rle = encode(mask)
    assert rle.size == (height, width)
    assert np.array_equal(decode(rle), mask)


def test_full_empty_and_large_masks_survive_encoding() -> None:
    large = np.zeros((1512, 2016), dtype=np.bool_)
    large[300:900, 500:1500] = True
    for mask in (EMPTY, ~EMPTY, large):
        assert np.array_equal(decode(encode(mask)), mask)


@pytest.mark.parametrize("counts", ["1", "zz", "~", "o"])
def test_damaged_encoding_is_rejected(counts: str) -> None:
    with pytest.raises(ValueError, match="mask encoding"):
        decode(RleMask(size=(4, 4), counts=counts))


def test_measurements_fit_the_stored_contract() -> None:
    mask = box(10, 20, 30, 5)
    assert bounding_box(mask) == (10, 20, 30, 5)
    assert bounding_box(EMPTY) == (0, 0, 0, 0)
    DamageInstance(
        class_index=0,
        class_label="dent",
        confidence=0.5,
        mask=encode(mask),
        bbox_xywh=bounding_box(mask),
        area_px=area(mask),
    )


# ------------------------------------------------------------------ association
def test_damage_inside_one_part_is_assigned() -> None:
    [found] = associate([box(5, 5, 10, 10)], [FENDER, DOOR], CONFIG)
    assert found.status is AssociationStatus.ASSIGNED
    assert (found.part_ref, found.intersection_px, found.damage_coverage) == (1, 100, 1.0)


def test_small_damage_on_a_large_part_is_still_assigned() -> None:
    [found] = associate([box(5, 5, 1, 1)], [DOOR], CONFIG)
    assert found.part_ref == 0


@pytest.mark.parametrize(
    ("damage", "status", "reason"),
    [
        (box(85, 5, 10, 10), AssociationStatus.UNASSIGNED, "no_overlap"),
        (box(76, 5, 20, 10), AssociationStatus.UNASSIGNED, "below_min_overlap"),
        (box(35, 5, 10, 10), AssociationStatus.AMBIGUOUS, "margin_too_small"),
        (EMPTY, AssociationStatus.UNASSIGNED, "empty_damage_mask"),
    ],
)
def test_unclear_damage_is_never_given_a_part(
    damage: Mask, status: AssociationStatus, reason: str
) -> None:
    [found] = associate([damage], [DOOR, FENDER], CONFIG)
    assert (found.status, found.reason, found.part_ref) == (status, reason, None)


def test_damage_across_two_parts_goes_to_the_clear_leader_and_keeps_both() -> None:
    [found] = associate([box(32, 5, 10, 10)], [FENDER, DOOR], CONFIG)
    assert found.part_ref == 1
    assert [(c.part_label, c.intersection_px) for c in found.candidates] == [
        ("Front-door", 80),
        ("Fender", 20),
    ]


def test_overlapping_part_masks_are_ambiguous() -> None:
    window = ("Front-window", box(0, 0, 40, 20))
    [found] = associate([box(5, 5, 10, 10)], [DOOR, window], CONFIG)
    assert found.status is AssociationStatus.AMBIGUOUS


def test_every_damage_is_reported_once() -> None:
    damages = [box(5, 5, 4, 4), box(20, 20, 4, 4), box(50, 5, 4, 4)]
    found = associate(damages, [DOOR, FENDER], CONFIG)
    assert [(a.damage_ref, a.part_ref) for a in found] == [(0, 0), (1, 0), (2, 1)]


def test_no_parts_and_no_damages() -> None:
    assert associate([], [DOOR], CONFIG) == []
    assert associate([box(1, 1, 2, 2)], [], CONFIG)[0].reason == "no_overlap"


@pytest.mark.parametrize("wrong", [np.zeros((30, 50), dtype=np.bool_), np.zeros((60, 100))])
def test_masks_of_another_size_or_type_are_rejected(wrong: Mask) -> None:
    with pytest.raises(ValueError, match="mask"):
        associate([wrong], [DOOR], CONFIG)


def test_limits_have_no_defaults() -> None:
    with pytest.raises(ValidationError):
        AssociationConfig()  # type: ignore[call-arg]
    with pytest.raises(ValidationError):
        SeverityLimits(moderate_from=0.5, severe_from=0.5)


# ------------------------------------------------------------------ severity
def severity_of(
    damage: Mask, config: SeverityConfig | None, label: str = "dent"
) -> tuple[object, ...]:
    [found] = associate([damage], [DOOR], CONFIG)
    result = assess(found, label, [DOOR[1]], config)
    return result.status, result.damage_ratio, result.severity, result.reason


def test_ratio_without_calibration_has_no_category() -> None:
    expected = (SeverityStatus.UNCALIBRATED, 0.05, None, None)
    assert severity_of(box(0, 0, 10, 10), None) == expected


@pytest.mark.parametrize(
    ("height", "category"),
    [
        (4, SeverityCategory.MINOR),
        (5, SeverityCategory.MODERATE),
        (24, SeverityCategory.MODERATE),
        (25, SeverityCategory.SEVERE),
        (50, SeverityCategory.SEVERE),
    ],
)
def test_categories_at_their_limits(height: int, category: SeverityCategory) -> None:
    config = SeverityConfig(version_id=uuid.uuid4(), limits=LIMITS)
    status, ratio, severity, _ = severity_of(box(0, 0, 40, height), config)
    assert (status, ratio, severity) == (SeverityStatus.ASSESSED, height / 50, category)


def test_limits_can_differ_by_damage_type() -> None:
    glass = SeverityLimits(moderate_from=0.01, severe_from=0.02)
    config = SeverityConfig(
        version_id=uuid.uuid4(), limits=LIMITS, by_damage_type={"shattered_glass": glass}
    )
    damage = box(0, 0, 10, 10)
    assert severity_of(damage, config)[2] is SeverityCategory.MINOR
    assert severity_of(damage, config, "shattered_glass")[2] is SeverityCategory.SEVERE


def test_unassigned_damage_has_no_severity() -> None:
    config = SeverityConfig(version_id=uuid.uuid4(), limits=LIMITS)
    expected = (SeverityStatus.NOT_ASSESSABLE, None, None, "no_overlap")
    assert severity_of(box(85, 5, 10, 10), config) == expected


RULE_FILE = Path(__file__).parents[2] / "ml/configs/severity_rule.json"


def test_severity_from_the_damage_type() -> None:
    rule = json.loads(RULE_FILE.read_text(encoding="utf-8"))
    config = SeverityConfig.model_validate({**rule, "version_id": uuid.uuid4()})
    small, whole_door, no_part = box(0, 0, 5, 5), box(0, 0, 40, 50), box(85, 5, 10, 10)
    for damage in (small, whole_door, no_part):  # a scratch stays minor whatever its size
        assert severity_of(damage, config, "scratch")[2] is SeverityCategory.MINOR
    assert severity_of(small, config, "dent")[2] is SeverityCategory.MODERATE
    assert severity_of(small, config, "shattered_glass")[2] is SeverityCategory.SEVERE
    # Without a part there is a category but no ratio
    expected = (SeverityStatus.ASSESSED, None, SeverityCategory.MODERATE, None)
    assert severity_of(no_part, config, "tear") == expected
    # A type the rule does not name gets no category
    assert severity_of(small, config, "rust")[0] is SeverityStatus.UNCALIBRATED
    assert severity_of(no_part, config, "rust")[0] is SeverityStatus.NOT_ASSESSABLE


@pytest.mark.parametrize(
    "values",
    [
        {},
        {"limits": LIMITS, "category_by_damage_type": {"dent": "minor"}},
        {"category_by_damage_type": {"dent": "minor"}, "by_damage_type": {"dent": LIMITS}},
        {"category_by_damage_type": {"dent": "terrible"}},
    ],
)
def test_severity_settings_use_one_method(values: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        SeverityConfig.model_validate({"version_id": uuid.uuid4(), **values})


def test_overlapping_damages_count_once_per_part() -> None:
    first, second = box(0, 0, 20, 10), box(10, 0, 20, 10)
    assert part_damage_ratio([first, second], DOOR[1]) == 300 / 2000
    assert part_damage_ratio([box(30, 0, 30, 10)], DOOR[1]) == 100 / 2000
    assert part_damage_ratio([], DOOR[1]) == 0
    assert part_damage_ratio([first], EMPTY) is None
