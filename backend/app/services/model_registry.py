"""Register, activate and load trained models and calibrated settings (operator only).

A model comes from a run folder of ``ml/scripts/train.py``. Its metrics are read from the
generated evaluation file; they cannot be typed in. The API process does not import this module.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import uuid
from pathlib import Path
from typing import Any

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.types import utcnow
from app.models import ModelVersion
from app.models.enums import ModelTask, ModelVersionStatus
from app.pipeline.association import AssociationConfig
from app.pipeline.segmenter import Segmenter, SegmenterLoader, SegmenterSpec
from app.pipeline.severity import SeverityConfig

DATASET_TASKS = {
    "car_parts": ModelTask.PART_SEGMENTATION,
    "vehide": ModelTask.DAMAGE_SEGMENTATION,
}
CONFIG_TASKS = (ModelTask.ASSOCIATION_CONFIG, ModelTask.SEVERITY_CONFIG)


class RegistryError(Exception):
    """``code`` is stored with a failed run; the message is for the operator."""

    def __init__(self, message: str, code: str = "model_invalid") -> None:
        super().__init__(message)
        self.code = code


def file_sha256(path: Path) -> str:
    with path.open("rb") as fh:
        return hashlib.file_digest(fh, "sha256").hexdigest()


def _keep(source: Path, models_dir: Path, suffix: str) -> tuple[str, str]:
    """Copy a file under its hash, so a later change of the source has no effect."""
    models_dir.mkdir(parents=True, exist_ok=True)
    digest = file_sha256(source)
    name = f"{digest}{suffix}"
    shutil.copyfile(source, models_dir / name)
    return name, digest


def _read_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise RegistryError(f"{path.name} is missing or is not valid JSON") from exc
    if not isinstance(data, dict):
        raise RegistryError(f"{path.name} does not contain an object")
    return data


def _add(session: Session, row: ModelVersion) -> ModelVersion:
    same = select(ModelVersion.id).where(
        ModelVersion.task == row.task,
        ModelVersion.name == row.name,
        ModelVersion.version == row.version,
    )
    if session.scalar(same) is not None:
        raise RegistryError(f"{row.name} {row.version} is registered already")
    session.add(row)
    session.commit()
    return row


def register_run(
    session: Session,
    models_dir: Path,
    run_dir: Path,
    *,
    version: str,
    score_threshold: float,
    loader: SegmenterLoader,
    split: str = "val",
) -> ModelVersion:
    """Register the best weights of a finished training run. Does not activate them."""
    if not 0 < score_threshold < 1:
        raise RegistryError("the score threshold must be between 0 and 1")
    run = _read_json(run_dir / "run.json")
    metrics_file = run_dir / f"metrics_{split}.json"
    metrics = _read_json(metrics_file)
    if run.get("purpose") != "training" or metrics.get("purpose") != "training":
        raise RegistryError("this is a setup test, not a trained model")
    task = DATASET_TASKS.get(str(run.get("dataset")))
    if task is None or metrics.get("dataset") != run["dataset"]:
        raise RegistryError("run.json and the metrics must name the same known dataset")
    weights = run_dir / "weights" / "best.pt"
    if not weights.is_file():
        raise RegistryError("weights/best.pt is missing")
    if file_sha256(weights) != metrics.get("weights_sha256"):
        raise RegistryError("the metrics belong to other weights; run evaluate again")

    image_size = int(run["settings"]["imgsz"])
    model = loader(SegmenterSpec(weights, image_size, score_threshold))
    artifact, digest = _keep(weights, models_dir, ".pt")
    report, _ = _keep(metrics_file, models_dir, ".json")
    return _add(
        session,
        ModelVersion(
            task=task,
            name=f"{run['dataset']}-{Path(str(run['settings']['model'])).stem}"[:120],
            version=version,
            framework=f"ultralytics {run['ultralytics']}",
            artifact_uri=artifact,
            artifact_sha256=digest,
            class_map={str(k): v for k, v in model.class_map.items()},
            preprocessing={"image_size": image_size},
            config={"score_threshold": score_threshold},
            training_data_ref={
                "dataset": run["dataset"],
                "split_sha256": run["split_sha256"],
                "archive_sha256": run["archive_sha256"],
            },
            training_run_ref=f"{run_dir.resolve().name} ({run['code_version']})"[:200],
            eval_report_uri=report,
            metrics=metrics,
        ),
    )


def register_config(
    session: Session,
    models_dir: Path,
    task: ModelTask,
    config_file: Path,
    report_file: Path,
    *,
    version: str,
) -> ModelVersion:
    """Register association or severity limits together with the report that justifies them."""
    if task not in CONFIG_TASKS:
        raise RegistryError("only association and severity settings are registered this way")
    config = _read_json(config_file)
    try:
        if task is ModelTask.ASSOCIATION_CONFIG:
            AssociationConfig.model_validate(config)
        else:
            SeverityConfig.model_validate({**config, "version_id": uuid.uuid4()})
    except ValidationError as exc:
        raise RegistryError(f"invalid settings: {exc}") from exc
    if not report_file.is_file() or report_file.stat().st_size == 0:
        raise RegistryError("a calibration report is required")
    report, _ = _keep(report_file, models_dir, report_file.suffix.lower())
    return _add(
        session,
        ModelVersion(
            task=task, name=task.value, version=version, config=config, eval_report_uri=report
        ),
    )


def activate(session: Session, models_dir: Path, version_id: uuid.UUID) -> ModelVersion:
    row = session.get(ModelVersion, version_id)
    if row is None:
        raise RegistryError("unknown version id")
    if row.artifact_uri is not None:
        _verified_artifact(row, models_dir)
    active = select(ModelVersion).where(
        ModelVersion.task == row.task, ModelVersion.status == ModelVersionStatus.ACTIVE
    )
    for other in session.scalars(active):
        if other.id != row.id:
            retire(session, other.id, commit=False)
    session.flush()  # the database allows one active version per task at any moment
    row.status = ModelVersionStatus.ACTIVE
    row.activated_at = utcnow()
    row.retired_at = None
    session.commit()
    return row


def retire(session: Session, version_id: uuid.UUID, *, commit: bool = True) -> ModelVersion:
    row = session.get(ModelVersion, version_id)
    if row is None:
        raise RegistryError("unknown version id")
    row.status = ModelVersionStatus.RETIRED
    row.retired_at = utcnow()
    if commit:
        session.commit()
    return row


def _verified_artifact(row: ModelVersion, models_dir: Path) -> Path:
    path = models_dir / Path(row.artifact_uri or "missing").name
    if not path.is_file():
        raise RegistryError("the model file is missing", "model_file_missing")
    if file_sha256(path) != row.artifact_sha256:
        raise RegistryError("the model file was changed", "model_hash_mismatch")
    return path


def load_segmenter(row: ModelVersion, models_dir: Path, loader: SegmenterLoader) -> Segmenter:
    path = _verified_artifact(row, models_dir)
    try:
        spec = SegmenterSpec(
            path,
            int((row.preprocessing or {})["image_size"]),
            float((row.config or {})["score_threshold"]),
        )
        model = loader(spec)
    except Exception as exc:
        raise RegistryError(f"loading failed: {exc}", "model_load_failed") from exc
    if {str(k): v for k, v in model.class_map.items()} != row.class_map:
        raise RegistryError("the class list differs from the registry", "model_class_mismatch")
    return model
