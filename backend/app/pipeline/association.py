"""Stage 3: find the vehicle part that a damage lies on (AI_INTEGRATION_PLAN.md, section 6).

The measure is the share of the damage inside the part, ``|D & P| / |D|``. A damage is linked to a
part only when that link is clear; otherwise it stays ambiguous or unassigned. The nearest part is
never used as a guess.
"""

from __future__ import annotations

from typing import Annotated

import numpy as np
from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import AssociationStatus
from app.pipeline.masks import Mask, area, bounding_box, check_masks
from app.schemas.ai import Association, AssociationCandidate

Share = Annotated[float, Field(gt=0.0, le=1.0)]


class AssociationConfig(BaseModel):
    """Both limits must come from a stored configuration. There are no defaults (U6 is open)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    min_coverage: Share = Field(description="Smallest share of the damage inside the part.")
    min_margin: Share = Field(description="Smallest lead over the second-best part.")


def associate(
    damages: list[Mask],
    parts: list[tuple[str, Mask]],
    config: AssociationConfig,
) -> list[Association]:
    """One result per damage, in order. ``part_ref`` is the position in ``parts``.

    A damage across two parts, or on part masks that overlap each other, gives two similar
    coverages and is therefore ambiguous. Every candidate is kept, so another policy can be applied
    later without running the models again.
    """
    check_masks([*damages, *(mask for _, mask in parts)])
    return [_associate_one(ref, damage, parts, config) for ref, damage in enumerate(damages)]


def _associate_one(
    damage_ref: int, damage: Mask, parts: list[tuple[str, Mask]], config: AssociationConfig
) -> Association:
    damage_area = area(damage)
    if damage_area == 0:
        return Association(
            damage_ref=damage_ref,
            status=AssociationStatus.UNASSIGNED,
            reason="empty_damage_mask",
        )

    x, y, width, height = bounding_box(damage)
    window = np.s_[y : y + height, x : x + width]
    cropped = damage[window]
    candidates = [
        AssociationCandidate(
            part_ref=ref,
            part_label=label,
            intersection_px=shared,
            damage_coverage=shared / damage_area,
        )
        for ref, (label, mask) in enumerate(parts)
        if (shared := area(cropped & mask[window]))
    ]
    candidates.sort(key=lambda c: (-c.intersection_px, c.part_ref))

    status, reason = AssociationStatus.UNASSIGNED, None
    if not candidates:
        reason = "no_overlap"
    elif candidates[0].damage_coverage < config.min_coverage:
        reason = "below_min_overlap"
    elif (
        len(candidates) > 1
        and candidates[0].damage_coverage - candidates[1].damage_coverage < config.min_margin
    ):
        status, reason = AssociationStatus.AMBIGUOUS, "margin_too_small"
    else:
        best = candidates[0]
        return Association(
            damage_ref=damage_ref,
            status=AssociationStatus.ASSIGNED,
            part_ref=best.part_ref,
            intersection_px=best.intersection_px,
            damage_coverage=best.damage_coverage,
            candidates=candidates,
        )
    return Association(damage_ref=damage_ref, status=status, reason=reason, candidates=candidates)
