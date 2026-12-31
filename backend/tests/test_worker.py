"""Registry, queue, worker and results. The "models" here find drawn colours, not real damage."""

from __future__ import annotations

import io
import json
import uuid
from collections.abc import Callable, Iterator
from datetime import timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from PIL import Image, ImageDraw
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.db.types import utcnow
from app.models import DamageDetection, ImageAnalysis, InferenceRun, ModelVersion
from app.models.enums import InferenceRunStatus, ModelTask, ModelVersionStatus
from app.pipeline.segmenter import Pixels, Segment, SegmenterSpec
from app.services import model_registry as registry
from app.storage import LocalFileStorage
from app.worker import MAX_ATTEMPTS, STALE_AFTER, Worker
from tests.conftest import SignedIn, image_bytes, upload

RED, BLUE, GREEN = (255, 0, 0), (0, 0, 255), (0, 255, 0)


class ColourModel:
    """Finds one instance per class: the pixels closest to that class's colour."""

    runtime = {"framework": "test"}  # noqa: RUF012

    def __init__(self, classes: dict[str, tuple[int, int, int]]) -> None:
        self.class_map = dict(enumerate(classes))
        self.colours = list(classes.values())
        self.before: Callable[[], None] | None = None

    def predict(self, pixels: Pixels) -> list[Segment]:
        if self.before:
            self.before()
        found = []
        for index, colour in enumerate(self.colours):
            mask = np.asarray((np.abs(pixels.astype(int) - colour) < 60).all(axis=2))
            if mask.any():
                found.append(Segment(index, 0.9 - index / 10, mask))
        return found


class Setup:
    def __init__(self, settings: Settings, factory: sessionmaker[Session], tmp: Path) -> None:
        self.settings, self.factory, self.tmp = settings, factory, tmp
        self.parts = ColourModel({"Hood": BLUE, "Front-door": GREEN})
        self.damages = ColourModel({"scratch": RED})
        self.worker = Worker(
            factory, LocalFileStorage(settings.storage_path), settings.models_path, self.load
        )

    def load(self, spec: SegmenterSpec) -> ColourModel:
        return self.parts if spec.path.read_bytes().startswith(b"car_parts") else self.damages

    def run_dir(self, dataset: str, name: str = "run-1", **changes: Any) -> Path:
        folder = self.tmp / "runs" / dataset / name
        (folder / "weights").mkdir(parents=True)
        weights = folder / "weights" / "best.pt"
        weights.write_bytes(f"{dataset} {name}".encode())
        run = {
            "dataset": dataset,
            "purpose": "training",
            "settings": {"imgsz": 640, "model": "yolo26s-seg.pt"},
            "split_sha256": "a" * 64,
            "archive_sha256": "b" * 64,
            "code_version": "test",
            "ultralytics": "0",
        }
        metrics = {
            "dataset": dataset,
            "purpose": "training",
            "weights_sha256": registry.file_sha256(weights),
            "mask_map50": 0.5,
        }
        for key, value in changes.items():
            (run if key in run and key != "purpose" else metrics)[key] = value
            if key == "purpose":
                run[key] = value
        (folder / "run.json").write_text(json.dumps(run), encoding="utf-8")
        (folder / "metrics_val.json").write_text(json.dumps(metrics), encoding="utf-8")
        return folder

    def register(self, dataset: str, name: str = "run-1", **changes: Any) -> uuid.UUID:
        with self.factory() as session:
            return registry.register_run(
                session,
                self.settings.models_path,
                self.run_dir(dataset, name, **changes),
                version=name,
                score_threshold=0.25,
                loader=self.load,
            ).id

    def configure(self, task: ModelTask, config: dict[str, Any]) -> uuid.UUID:
        config_file, report = self.tmp / f"{task}.json", self.tmp / f"{task}.md"
        config_file.write_text(json.dumps(config), encoding="utf-8")
        report.write_text("test calibration", encoding="utf-8")
        with self.factory() as session:
            return registry.register_config(
                session, self.settings.models_path, task, config_file, report, version="1"
            ).id

    def activate(self, version_id: uuid.UUID) -> None:
        with self.factory() as session:
            registry.activate(session, self.settings.models_path, version_id)

    def activate_models(self) -> None:
        for dataset in ("car_parts", "vehide"):
            self.activate(self.register(dataset))

    def activate_association(self) -> None:
        self.activate(
            self.configure(ModelTask.ASSOCIATION_CONFIG, {"min_coverage": 0.5, "min_margin": 0.2})
        )


@pytest.fixture
def ai(
    migrated_settings: Settings, session_factory: sessionmaker[Session], tmp_path: Path
) -> Iterator[Setup]:
    yield Setup(migrated_settings, session_factory, tmp_path)


def photo(shade: int = 0) -> bytes:
    """Blue hood (left half) and green door (right half); the corner square makes photos differ."""
    image = Image.new("RGB", (400, 300), BLUE)
    draw = ImageDraw.Draw(image)
    draw.rectangle((200, 0, 399, 299), fill=GREEN)
    draw.rectangle((0, 280, 19, 299), fill=(shade, shade, shade))
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()


def ready_inspection(who: SignedIn, *photos: bytes) -> str:
    iid = str(who.post("/inspections", json={"title": "x"}).json()["id"])
    for data in photos:
        assert upload(who, iid, data, "car.png").status_code == 201
    assert who.patch(f"/inspections/{iid}", json={"status": "ready"}).status_code == 200
    return iid


class DamageOnHood(ColourModel):
    """A 40 x 30 damage inside the left half."""

    def predict(self, pixels: Pixels) -> list[Segment]:
        super().predict(pixels)
        mask = np.zeros(pixels.shape[:2], dtype=np.bool_)
        mask[50:80, 20:60] = True
        return [Segment(0, 0.8, mask)]


# ------------------------------------------------------------------ registry
def test_setup_tests_and_foreign_metrics_are_never_registered(ai: Setup) -> None:
    with pytest.raises(registry.RegistryError, match="setup test"):
        ai.register("car_parts", purpose="smoke test, not a result")
    with pytest.raises(registry.RegistryError, match="other weights"):
        ai.register("car_parts", "run-2", weights_sha256="0" * 64)
    with ai.factory() as session:
        assert session.scalar(select(func.count(ModelVersion.id))) == 0


def test_registered_values_come_from_the_run_files(ai: Setup) -> None:
    version_id = ai.register("car_parts")
    with ai.factory() as session:
        row = session.get_one(ModelVersion, version_id)
        assert row.status is ModelVersionStatus.REGISTERED
        assert row.metrics is not None and row.metrics["mask_map50"] == 0.5
        assert row.class_map == {"0": "Hood", "1": "Front-door"}
        assert (ai.settings.models_path / str(row.eval_report_uri)).is_file()
    with pytest.raises(registry.RegistryError, match="already"):
        _register_again(ai)


def _register_again(ai: Setup) -> None:
    with ai.factory() as session:
        registry.register_run(
            session,
            ai.settings.models_path,
            ai.tmp / "runs" / "car_parts" / "run-1",
            version="run-1",
            score_threshold=0.25,
            loader=ai.load,
        )


def test_only_one_version_per_task_is_active_and_old_ones_stay(ai: Setup) -> None:
    first, second = ai.register("vehide"), ai.register("vehide", "run-2")
    ai.activate(first)
    ai.activate(second)
    ai.activate(second)
    with ai.factory() as session:
        assert session.get_one(ModelVersion, first).status is ModelVersionStatus.RETIRED
        assert session.get_one(ModelVersion, second).status is ModelVersionStatus.ACTIVE
    ai.activate(first)
    with ai.factory() as session:
        assert session.get_one(ModelVersion, first).retired_at is None


@pytest.mark.parametrize(
    ("task", "config"),
    [
        (ModelTask.ASSOCIATION_CONFIG, {"min_coverage": 0.5}),
        (ModelTask.SEVERITY_CONFIG, {"limits": {"moderate_from": 0.5, "severe_from": 0.1}}),
        (ModelTask.PART_SEGMENTATION, {}),
    ],
)
def test_incomplete_settings_are_refused(
    ai: Setup, task: ModelTask, config: dict[str, Any]
) -> None:
    with pytest.raises(registry.RegistryError):
        ai.configure(task, config)


# ------------------------------------------------------------------ requests
def test_one_active_model_is_not_enough(ai: Setup, alice: SignedIn) -> None:
    ai.activate(ai.register("car_parts"))
    iid = ready_inspection(alice, photo())
    assert alice.post(f"/inspections/{iid}/analysis").status_code == 503
    assert alice.get(f"/inspections/{iid}/results").json()["run"] is None
    assert not ai.worker.run_once()


def test_request_needs_a_ready_inspection_and_is_not_queued_twice(
    ai: Setup, alice: SignedIn, bob: SignedIn
) -> None:
    ai.activate_models()
    draft = alice.post("/inspections", json={"title": "x"}).json()["id"]
    refused = alice.post(f"/inspections/{draft}/analysis")
    assert (refused.status_code, refused.json()["code"]) == (409, "INSPECTION_NOT_READY")

    iid = ready_inspection(alice, photo())
    first = alice.post(f"/inspections/{iid}/analysis")
    assert (first.status_code, first.json()["status"]) == (202, "queued")
    assert alice.post(f"/inspections/{iid}/analysis").json()["id"] == first.json()["id"]
    assert alice.get(f"/inspections/{iid}").json()["latest_run_status"] == "queued"
    assert bob.post(f"/inspections/{iid}/analysis").status_code == 404
    assert bob.get(f"/inspections/{iid}/results").status_code == 404


def test_status_page_reports_analysis_only_with_both_models(ai: Setup, alice: SignedIn) -> None:
    def state() -> str:
        features = alice.get("/system/status").json()["features"]
        return str(next(f["state"] for f in features if f["key"] == "automated_analysis"))

    assert state() == "unavailable"
    ai.activate_models()
    assert state() == "available"


# ------------------------------------------------------------------ results
def analysed(ai: Setup, who: SignedIn, *photos: bytes) -> dict[str, Any]:
    iid = ready_inspection(who, *(photos or (photo(),)))
    who.post(f"/inspections/{iid}/analysis")
    assert ai.worker.run_once()
    body: dict[str, Any] = who.get(f"/inspections/{iid}/results").json()
    return body


def test_full_run_links_damage_and_reports_the_ratio_only(ai: Setup, alice: SignedIn) -> None:
    ai.damages = DamageOnHood({"scratch": RED})
    ai.activate_models()
    ai.activate_association()
    body = analysed(ai, alice)
    assert (body["run"]["status"], body["run"]["error_code"]) == ("completed", None)
    assert body["score_thresholds"] == {
        "part_score_threshold": 0.25,
        "damage_score_threshold": 0.25,
    }
    assert len(body["model_versions"]) == 3
    [image] = body["images"]
    [finding] = image["findings"]
    link = finding["association"]
    assert image["parts"][link["part_ref"]]["class_label"] == "Hood"
    assert (link["intersection_px"], link["damage_coverage"]) == (1200, 1.0)
    hood = image["parts"][link["part_ref"]]["area_px"]
    assert finding["severity"]["damage_ratio"] == pytest.approx(1200 / hood)
    assert finding["severity"]["status"] == "uncalibrated"
    assert finding["severity"]["severity"] is None
    assert finding["cost"]["status"] == "model_unavailable"
    assert finding["cost"]["point_estimate"] is None


def test_category_appears_only_with_calibrated_limits(ai: Setup, alice: SignedIn) -> None:
    ai.damages = DamageOnHood({"scratch": RED})
    ai.activate_models()
    ai.activate_association()
    limits = {"limits": {"moderate_from": 0.01, "severe_from": 0.5}}
    version = ai.configure(ModelTask.SEVERITY_CONFIG, limits)
    ai.activate(version)
    severity = analysed(ai, alice)["images"][0]["findings"][0]["severity"]
    assert severity["severity"] == "moderate"
    assert severity["severity_config_version_id"] == str(version)


def test_damage_type_rule_is_stored_without_a_part(ai: Setup, alice: SignedIn) -> None:
    ai.damages = DamageOnHood({"scratch": RED})
    ai.activate_models()  # no association limits, so the damage has no part
    rule = {"category_by_damage_type": {"scratch": "minor"}}
    ai.activate(ai.configure(ModelTask.SEVERITY_CONFIG, rule))
    severity = analysed(ai, alice)["images"][0]["findings"][0]["severity"]
    assert (severity["status"], severity["severity"]) == ("assessed", "minor")
    assert severity["damage_ratio"] is None


def test_without_association_limits_damage_stays_unassigned(ai: Setup, alice: SignedIn) -> None:
    ai.damages = DamageOnHood({"scratch": RED})
    ai.activate_models()
    body = analysed(ai, alice)
    assert body["run"]["status"] == "partially_completed"
    assert body["run"]["error_code"] == "association_not_calibrated"
    finding = body["images"][0]["findings"][0]
    assert finding["association"]["status"] == "unassigned"
    assert finding["severity"]["reason"] == "association_not_calibrated"


def test_no_damage_found_is_a_result_not_an_error(ai: Setup, alice: SignedIn) -> None:
    ai.activate_models()
    ai.activate_association()
    body = analysed(ai, alice)
    assert body["run"]["status"] == "completed"
    assert body["images"][0]["status"] == "processed" and body["images"][0]["findings"] == []


# ------------------------------------------------------------------ failures
def test_one_broken_photo_does_not_stop_the_others(ai: Setup, alice: SignedIn) -> None:
    ai.activate_models()
    ai.activate_association()
    calls = iter([True, False])

    def fail_first() -> None:
        if next(calls):
            raise RuntimeError("secret internal detail")

    ai.damages.before = fail_first
    body = analysed(ai, alice, photo(0), photo(200))
    assert body["run"]["status"] == "partially_completed"
    assert [i["status"] for i in body["images"]] == ["failed", "processed"]
    assert body["images"][0]["error_code"] == "analysis_failed"
    assert "secret" not in json.dumps(body)


def test_changed_photo_file_is_not_analysed(ai: Setup, alice: SignedIn) -> None:
    ai.activate_models()
    iid = ready_inspection(alice, photo())
    [stored] = (ai.settings.storage_path / "inspections").rglob("images/*.png")
    stored.write_bytes(image_bytes("PNG", (400, 300)))
    alice.post(f"/inspections/{iid}/analysis")
    ai.worker.run_once()
    body = alice.get(f"/inspections/{iid}/results").json()
    assert body["run"]["error_code"] == "no_image_processed"
    assert body["images"][0]["error_code"] == "image_changed"


@pytest.mark.parametrize(
    ("damage", "code"), [("change", "model_hash_mismatch"), ("remove", "model_file_missing")]
)
def test_changed_or_missing_model_file_is_never_used(
    ai: Setup, alice: SignedIn, damage: str, code: str
) -> None:
    ai.activate_models()
    for file in ai.settings.models_path.glob("*.pt"):
        if damage == "change":
            file.write_bytes(file.read_bytes() + b"x")
        else:
            file.unlink()
    body = analysed(ai, alice)
    assert (body["run"]["status"], body["run"]["error_code"]) == ("failed", code)
    assert body["images"] == []


def test_other_class_list_is_refused(ai: Setup, alice: SignedIn) -> None:
    ai.activate_models()
    ai.parts.class_map = {0: "Front-door", 1: "Hood"}
    assert analysed(ai, alice)["run"]["error_code"] == "model_class_mismatch"


# ------------------------------------------------------------------ queue
def queued_run(ai: Setup, who: SignedIn, *photos: bytes) -> tuple[str, uuid.UUID]:
    ai.activate_models()
    ai.activate_association()
    iid = ready_inspection(who, *(photos or (photo(),)))
    return iid, uuid.UUID(who.post(f"/inspections/{iid}/analysis").json()["id"])


def set_run(ai: Setup, run_id: uuid.UUID, **values: Any) -> None:
    with ai.factory() as session:
        session.execute(update(InferenceRun).where(InferenceRun.id == run_id).values(**values))
        session.commit()


def test_counts_use_the_latest_analysis_only(ai: Setup, alice: SignedIn, bob: SignedIn) -> None:
    def counts(who: SignedIn) -> list[int]:
        stats = who.get("/inspections/stats").json()
        return [stats[f"analyses_{k}"] for k in ("in_progress", "completed", "failed")]

    def queue() -> dict[str, Any]:
        status: dict[str, Any] = alice.get("/system/status").json()["queue"]
        return status

    assert queue() == {"waiting": 0, "processing": 0, "oldest_waiting_since": None}
    inspection_id, run_id = queued_run(ai, alice, photo())
    assert counts(alice) == [1, 0, 0]
    assert queue()["waiting"] == 1 and queue()["oldest_waiting_since"]
    set_run(ai, run_id, status=InferenceRunStatus.FAILED)
    assert counts(alice) == [0, 0, 1]
    assert alice.post(f"/inspections/{inspection_id}/analysis").status_code == 202
    ai.worker.run_once()
    assert counts(alice) == [0, 1, 0]
    assert counts(bob) == [0, 0, 0]


def test_a_run_is_claimed_once(ai: Setup, alice: SignedIn) -> None:
    queued_run(ai, alice)
    assert ai.worker._claim() is not None
    assert ai.worker._claim() is None


def test_run_of_a_dead_worker_is_repeated_and_then_given_up(ai: Setup, alice: SignedIn) -> None:
    _, run_id = queued_run(ai, alice)
    old = utcnow() - STALE_AFTER - timedelta(seconds=1)
    processing = InferenceRunStatus.PROCESSING
    set_run(ai, run_id, status=processing, attempt=MAX_ATTEMPTS, heartbeat_at=old)
    assert not ai.worker.run_once()
    with ai.factory() as session:
        run = session.get_one(InferenceRun, run_id)
        assert (run.status, run.error_code) == (InferenceRunStatus.FAILED, "worker_lost")

    set_run(ai, run_id, status=processing, attempt=1, heartbeat_at=utcnow())
    assert not ai.worker.run_once()  # still alive
    set_run(ai, run_id, heartbeat_at=old)
    assert ai.worker.run_once()
    with ai.factory() as session:
        run = session.get_one(InferenceRun, run_id)
        assert (run.status, run.attempt) == (InferenceRunStatus.COMPLETED, 2)


def test_stopped_worker_returns_the_run_and_keeps_finished_photos(
    ai: Setup, alice: SignedIn
) -> None:
    iid, run_id = queued_run(ai, alice, photo(0), photo(200))
    calls = iter([False, True])

    def stop_second() -> None:
        if next(calls, False):
            raise KeyboardInterrupt

    ai.damages.before = stop_second
    with pytest.raises(KeyboardInterrupt):
        ai.worker.run_once()
    with ai.factory() as session:
        assert session.get_one(InferenceRun, run_id).status is InferenceRunStatus.QUEUED
        kept = session.scalars(select(ImageAnalysis.id)).all()
        assert len(kept) == 1
    assert ai.worker.run_once()
    with ai.factory() as session:
        assert kept[0] in session.scalars(select(ImageAnalysis.id)).all()
    body = alice.get(f"/inspections/{iid}/results").json()
    assert body["run"]["status"] == "completed" and len(body["images"]) == 2


def test_worker_that_lost_its_run_writes_nothing(ai: Setup, alice: SignedIn) -> None:
    ai.damages = DamageOnHood({"scratch": RED})
    _, run_id = queued_run(ai, alice)
    ai.damages.before = lambda: set_run(ai, run_id, attempt=9)
    assert ai.worker.run_once()
    with ai.factory() as session:
        assert session.scalar(select(func.count(ImageAnalysis.id))) == 0
        assert session.get_one(InferenceRun, run_id).status is InferenceRunStatus.PROCESSING


def test_inspection_deleted_during_the_run(ai: Setup, alice: SignedIn) -> None:
    ai.damages = DamageOnHood({"scratch": RED})
    iid, _ = queued_run(ai, alice)

    def remove() -> None:
        ai.damages.before = None
        assert alice.delete(f"/inspections/{iid}").status_code == 200

    ai.damages.before = remove
    assert ai.worker.run_once()
    with ai.factory() as session:
        assert session.scalar(select(func.count(DamageDetection.id))) == 0
        assert session.scalar(select(func.count(InferenceRun.id))) == 0
