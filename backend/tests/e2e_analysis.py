"""Stand-in analysis for the browser tests (frontend/e2e). Never a real result.

    python -m tests.e2e_analysis activate|work|retire

The "models" return fixed rectangles. The script refuses to run outside the temporary directory
of the browser tests.
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import numpy as np
from sqlalchemy import select

from app.core.config import Settings
from app.db.session import build_engine_from_settings, build_session_factory
from app.models import ModelVersion
from app.models.enums import ModelVersionStatus
from app.pipeline.segmenter import Pixels, Segment
from app.services import model_registry as registry
from tests.test_worker import RED, ColourModel, DamageOnHood, Setup


class LeftHalf(ColourModel):
    def predict(self, pixels: Pixels) -> list[Segment]:
        mask = np.zeros(pixels.shape[:2], dtype=np.bool_)
        mask[:, : pixels.shape[1] // 2] = True
        return [Segment(0, 0.9, mask)]


def main(action: str) -> int:
    settings = Settings()
    work_dir = Path(tempfile.gettempdir()).resolve() / "autoinspect-e2e"
    for path in (settings.storage_path, settings.models_path):
        if not path.resolve().is_relative_to(work_dir):
            print(f"refused: {path} is not part of the browser tests")
            return 1
    if "autoinspect-e2e" not in settings.database_url:
        print("refused: not the database of the browser tests")
        return 1
    engine = build_engine_from_settings(settings)
    factory = build_session_factory(engine)
    try:
        setup = Setup(settings, factory, work_dir / "stand-in")
        setup.parts, setup.damages = LeftHalf({"Hood": RED}), DamageOnHood({"scratch": RED})
        if action == "activate":
            setup.activate_models()
            setup.activate_association()
        elif action == "work":
            return 0 if setup.worker.run_once() else 1
        else:
            with factory() as session:
                active = select(ModelVersion.id).where(
                    ModelVersion.status == ModelVersionStatus.ACTIVE
                )
                for version_id in session.scalars(active).all():
                    registry.retire(session, version_id)
        return 0
    finally:
        engine.dispose()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
