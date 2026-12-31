"""Stage 4: damage ratio and severity category (AI_INTEGRATION_PLAN.md, section 7).

The ratio is ``|D & P| / |P|``. It describes the visible picture area and says nothing about
mechanical safety. A category comes from the active configuration: either a fixed category per
damage type (the rule of the project, not an expert opinion), or limits on the ratio. Without one
the result is ``uncalibrated`` and carries the ratio only.
"""

from __future__ import annotations

import uuid
from typing import Annotated, Self

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.enums import AssociationStatus, SeverityCategory, SeverityStatus
from app.pipeline.masks import Mask, area, check_masks
from app.schemas.ai import Association, SeverityResult, damage_ratio

Limit = Annotated[float, Field(gt=0.0, lt=1.0)]


class SeverityLimits(BaseModel):
    """A ratio equal to a limit belongs to the higher category."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    moderate_from: Limit
    severe_from: Limit

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.moderate_from >= self.severe_from:
            raise ValueError("moderate_from must be below severe_from")
        return self

    def category(self, ratio: float) -> SeverityCategory:
        if ratio >= self.severe_from:
            return SeverityCategory.SEVERE
        if ratio >= self.moderate_from:
            return SeverityCategory.MODERATE
        return SeverityCategory.MINOR


class SeverityConfig(BaseModel):
    """One stored version: categories by damage type, or limits on the ratio. No defaults."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    version_id: uuid.UUID
    category_by_damage_type: dict[str, SeverityCategory] = Field(default_factory=dict)
    limits: SeverityLimits | None = None
    by_damage_type: dict[str, SeverityLimits] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _one_method(self) -> Self:
        if bool(self.category_by_damage_type) == (self.limits is not None):
            raise ValueError("give either category_by_damage_type or limits")
        if self.by_damage_type and self.limits is None:
            raise ValueError("by_damage_type changes the limits, so it needs them")
        return self

    def category(self, damage_label: str, ratio: float | None) -> SeverityCategory | None:
        """``None`` when this configuration says nothing about the damage."""
        if self.limits is None:
            return self.category_by_damage_type.get(damage_label)
        if ratio is None:
            return None
        return self.by_damage_type.get(damage_label, self.limits).category(ratio)


def assess(
    association: Association,
    damage_label: str,
    parts: list[Mask],
    config: SeverityConfig | None,
) -> SeverityResult:
    ratio, reason = None, association.reason
    if association.status is AssociationStatus.ASSIGNED:
        if association.part_ref is None or association.intersection_px is None:
            raise ValueError("an assigned association must name its part and intersection")
        ratio = damage_ratio(association.intersection_px, area(parts[association.part_ref]))
        reason = "degenerate_part_mask" if ratio is None else None

    category = config.category(damage_label, ratio) if config else None
    if config and category:
        return SeverityResult(
            status=SeverityStatus.ASSESSED,
            damage_ratio=ratio,
            severity=category,
            severity_config_version_id=config.version_id,
        )
    if ratio is None:
        return SeverityResult(status=SeverityStatus.NOT_ASSESSABLE, reason=reason)
    return SeverityResult(status=SeverityStatus.UNCALIBRATED, damage_ratio=ratio)


def part_damage_ratio(damages: list[Mask], part: Mask) -> float | None:
    """Share of one part covered by all its damages; pixels under several damages count once."""
    check_masks([part, *damages])
    if not damages:
        return damage_ratio(0, area(part))
    union: Mask = np.logical_or.reduce(damages)
    return damage_ratio(area(union & part), area(part))
