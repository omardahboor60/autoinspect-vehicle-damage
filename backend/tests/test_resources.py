"""Vehicles and inspections: CRUD, listing, ownership isolation and persistence."""

from __future__ import annotations

import re
import uuid
from collections.abc import Callable

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from tests.conftest import (
    API,
    CLIENT_HEADERS,
    DEFAULT_PASSWORD,
    PHOTO,
    SignedIn,
    image_bytes,
    upload,
)

# ------------------------------------------------------------------ anonymous access
PUBLIC = {
    ("GET", "/health"),
    ("GET", "/health/ready"),
    ("GET", "/system/status"),
    ("POST", "/auth/register"),
    ("POST", "/auth/login"),
    ("POST", "/auth/refresh"),
    ("POST", "/auth/logout"),
}


def test_every_private_endpoint_rejects_anonymous_requests(client: TestClient) -> None:
    """The list comes from the application, so a new endpoint is checked without editing this."""
    app = client.app
    assert isinstance(app, FastAPI)
    checked = 0
    for path, operations in app.openapi()["paths"].items():
        for method in operations:
            if (method.upper(), path.removeprefix(API)) in PUBLIC:
                continue
            url = re.sub(r"\{\w+\}", str(uuid.uuid4()), path)
            res = client.request(method, url, json=None if method == "get" else {})
            assert res.status_code == 401, (method, path)
            checked += 1
    assert checked >= 26


# ------------------------------------------------------------------ vehicles
def test_vehicle_crud(alice: SignedIn) -> None:
    created = alice.post(
        "/vehicles",
        json={"make": " Toyota ", "model": "Corolla", "year": 2019, "body_type": "sedan"},
    )
    assert created.status_code == 201
    vehicle = created.json()
    assert vehicle["make"] == "Toyota" and vehicle["inspection_count"] == 0
    vid = vehicle["id"]

    assert alice.get(f"/vehicles/{vid}").json()["model"] == "Corolla"
    listing = alice.get("/vehicles").json()
    assert listing["total"] == 1 and listing["items"][0]["id"] == vid

    updated = alice.patch(f"/vehicles/{vid}", json={"nickname": "Family car", "year": None})
    assert updated.status_code == 200
    assert updated.json()["nickname"] == "Family car" and updated.json()["year"] is None
    assert updated.json()["make"] == "Toyota"  # untouched fields are kept

    assert alice.delete(f"/vehicles/{vid}").status_code == 204
    assert alice.get(f"/vehicles/{vid}").status_code == 404


def test_vehicle_validation_and_no_sensitive_fields(alice: SignedIn) -> None:
    assert alice.post("/vehicles", json={"year": 1700}).status_code == 422
    assert alice.post("/vehicles", json={"vin": "1HGCM82633A004352"}).status_code == 422
    assert alice.post("/vehicles", json={"plate": "12-34567"}).status_code == 422
    assert alice.post("/vehicles", json={"owner_user_id": str(uuid.uuid4())}).status_code == 422
    assert alice.post("/vehicles", json={}).status_code == 201  # every detail is optional


def test_vehicle_creation_is_idempotent_with_client_id(alice: SignedIn, bob: SignedIn) -> None:
    vid = str(uuid.uuid4())
    first = alice.post("/vehicles", json={"id": vid, "make": "Kia"})
    retry = alice.post("/vehicles", json={"id": vid, "make": "Kia"})
    assert first.status_code == 201 and retry.status_code == 200
    assert alice.get("/vehicles").json()["total"] == 1
    assert bob.post("/vehicles", json={"id": vid}).status_code == 409


def test_deleting_vehicle_keeps_inspections(alice: SignedIn) -> None:
    insp = alice.post(
        "/inspections", json={"title": "Bumper", "vehicle": {"make": "Mazda", "model": "3"}}
    ).json()
    vid = insp["vehicle_id"]
    assert insp["vehicle"]["make"] == "Mazda"
    assert alice.get(f"/vehicles/{vid}").json()["inspection_count"] == 1

    assert alice.delete(f"/vehicles/{vid}").status_code == 204
    kept = alice.get(f"/inspections/{insp['id']}")
    assert kept.status_code == 200
    assert kept.json()["vehicle_id"] is None and kept.json()["vehicle"] is None
    assert kept.json()["title"] == "Bumper"


# ------------------------------------------------------------------ inspections
def test_inspection_crud_and_lifecycle(alice: SignedIn) -> None:
    res = alice.post("/inspections", json={"notes": "Scratch on the left door"})
    assert res.status_code == 201
    insp = res.json()
    assert insp["title"] == "Untitled inspection"
    assert insp["status"] == "draft" and insp["image_count"] == 0
    assert insp["latest_run_status"] is None and insp["max_images"] == 20
    iid = insp["id"]

    patched = alice.patch(f"/inspections/{iid}", json={"title": "Left door", "notes": ""})
    assert patched.json()["title"] == "Left door" and patched.json()["notes"] is None

    no_images = alice.patch(f"/inspections/{iid}", json={"status": "ready"})
    assert no_images.status_code == 409
    assert no_images.json()["code"] == "INSPECTION_HAS_NO_IMAGES"
    assert alice.patch(f"/inspections/{iid}", json={"status": "archived"}).status_code == 422

    assert upload(alice, iid, image_bytes(size=PHOTO)).status_code == 201
    ready = alice.patch(f"/inspections/{iid}", json={"status": "ready"})
    assert ready.status_code == 200 and ready.json()["status"] == "ready"
    back = alice.patch(f"/inspections/{iid}", json={"status": "draft"})
    assert back.json()["status"] == "draft"

    deleted = alice.delete(f"/inspections/{iid}")
    assert deleted.status_code == 200
    assert deleted.json() == {"id": iid, "removed_files": 2, "pending_cleanup_files": 0}
    assert alice.get(f"/inspections/{iid}").status_code == 404


def test_inspection_links_only_own_vehicles(alice: SignedIn, bob: SignedIn) -> None:
    bobs_vehicle = bob.post("/vehicles", json={"make": "Ford"}).json()["id"]
    res = alice.post("/inspections", json={"title": "x", "vehicle_id": bobs_vehicle})
    assert res.status_code == 404
    own = alice.post("/vehicles", json={"make": "Opel"}).json()["id"]
    insp = alice.post("/inspections", json={"title": "x", "vehicle_id": own}).json()
    assert insp["vehicle"]["make"] == "Opel"
    relink = alice.patch(f"/inspections/{insp['id']}", json={"vehicle_id": bobs_vehicle})
    assert relink.status_code == 404
    both = alice.post("/inspections", json={"vehicle_id": own, "vehicle": {"make": "VW"}})
    assert both.status_code == 400


def test_inspection_creation_is_idempotent(alice: SignedIn) -> None:
    iid = str(uuid.uuid4())
    body = {"id": iid, "title": "Retry me", "vehicle": {"make": "Seat"}}
    assert alice.post("/inspections", json=body).status_code == 201
    assert alice.post("/inspections", json=body).status_code == 200
    assert alice.get("/inspections").json()["total"] == 1
    assert alice.get("/vehicles").json()["total"] == 1  # inline vehicle not duplicated


def test_listing_pagination_search_filter_sort(alice: SignedIn) -> None:
    ids = []
    for i in range(12):
        body: dict[str, object] = {"title": f"Inspection {i:02d}"}
        if i == 3:
            body["vehicle"] = {"make": "Hyundai", "model": "Elantra"}
        if i == 5:
            body["notes"] = "Hail damage 100% on roof"
        ids.append(alice.post("/inspections", json=body).json()["id"])
    assert upload(alice, ids[7], image_bytes(size=PHOTO)).status_code == 201
    alice.patch(f"/inspections/{ids[7]}", json={"status": "ready"})

    page1 = alice.get("/inspections", params={"page_size": 5}).json()
    assert page1["total"] == 12 and page1["pages"] == 3 and len(page1["items"]) == 5
    assert page1["items"][0]["title"] == "Inspection 11"  # newest first
    page3 = alice.get("/inspections", params={"page_size": 5, "page": 3}).json()
    assert len(page3["items"]) == 2
    oldest = alice.get("/inspections", params={"sort": "oldest", "page_size": 1}).json()
    assert oldest["items"][0]["title"] == "Inspection 00"

    by_vehicle = alice.get("/inspections", params={"q": "elantra"}).json()
    assert [i["title"] for i in by_vehicle["items"]] == ["Inspection 03"]
    by_notes = alice.get("/inspections", params={"q": "100%"}).json()
    assert [i["title"] for i in by_notes["items"]] == ["Inspection 05"]
    assert alice.get("/inspections", params={"q": "%"}).json()["total"] == 1  # literal %

    ready = alice.get("/inspections", params={"status": "ready"}).json()
    assert ready["total"] == 1
    item = ready["items"][0]
    assert item["image_count"] == 1 and item["cover_thumbnail_url"].endswith("variant=thumbnail")
    assert alice.get("/inspections", params={"status": "draft"}).json()["total"] == 11
    assert alice.get("/inspections", params={"status": "bogus"}).status_code == 422
    assert alice.get("/inspections", params={"page_size": 500}).status_code == 422

    stats = alice.get("/inspections/stats").json()
    assert stats == {
        "total": 12,
        "draft": 11,
        "ready": 1,
        "archived": 0,
        "images": 1,
        "vehicles": 1,
        "analyses_in_progress": 0,
        "analyses_completed": 0,
        "analyses_failed": 0,
    }


def test_empty_listing(alice: SignedIn) -> None:
    assert alice.get("/inspections").json() == {
        "items": [],
        "total": 0,
        "page": 1,
        "page_size": 10,
        "pages": 1,
    }


# ------------------------------------------------------------------ isolation
def test_users_cannot_access_each_others_resources(alice: SignedIn, bob: SignedIn) -> None:
    vehicle = alice.post("/vehicles", json={"make": "Audi"}).json()["id"]
    insp = alice.post("/inspections", json={"title": "Private", "vehicle_id": vehicle}).json()
    iid = insp["id"]
    img = upload(alice, iid, image_bytes(size=PHOTO)).json()["id"]

    # Read
    assert bob.get(f"/inspections/{iid}").status_code == 404
    assert bob.get(f"/vehicles/{vehicle}").status_code == 404
    assert bob.get(f"/inspections/{iid}/images").status_code == 404
    assert bob.get(f"/inspections/{iid}/images/{img}").status_code == 404
    assert bob.get(f"/inspections/{iid}/images/{img}/content").status_code == 404
    assert bob.get("/inspections").json()["total"] == 0
    assert bob.get("/vehicles").json()["total"] == 0
    assert bob.get("/inspections/stats").json()["total"] == 0
    # Modify
    assert bob.patch(f"/vehicles/{vehicle}", json={"make": "Hacked"}).status_code == 404
    assert bob.patch(f"/inspections/{iid}", json={"title": "Hacked"}).status_code == 404
    assert upload(bob, iid, image_bytes(size=PHOTO, color=(1, 2, 3))).status_code == 404
    assert bob.post(f"/inspections/{iid}/analysis").status_code == 404
    # Delete
    assert bob.delete(f"/inspections/{iid}/images/{img}").status_code == 404
    assert bob.delete(f"/vehicles/{vehicle}").status_code == 404
    assert bob.delete(f"/inspections/{iid}").status_code == 404

    after = alice.get(f"/inspections/{iid}").json()
    assert after["title"] == "Private" and after["image_count"] == 1
    assert alice.get(f"/vehicles/{vehicle}").json()["make"] == "Audi"


def test_unknown_ids_are_404_and_malformed_ids_422(alice: SignedIn) -> None:
    assert alice.get(f"/inspections/{uuid.uuid4()}").status_code == 404
    assert alice.get("/inspections/not-a-uuid").status_code == 422


# ------------------------------------------------------------------ analysis
def test_analysis_is_unavailable_and_creates_nothing(alice: SignedIn) -> None:
    iid = alice.post("/inspections", json={"title": "x"}).json()["id"]
    upload(alice, iid, image_bytes(size=PHOTO))
    res = alice.post(f"/inspections/{iid}/analysis")
    assert res.status_code == 503
    assert res.json()["code"] == "ANALYSIS_UNAVAILABLE"
    assert "saved successfully" in res.json()["detail"]
    after = alice.get(f"/inspections/{iid}").json()
    assert after["latest_run_status"] is None and after["status"] == "draft"


# ------------------------------------------------------------------ persistence
def test_data_persists_across_backend_restart(migrated_settings: Settings) -> None:
    with TestClient(create_app(migrated_settings)) as first:
        res = first.post(
            f"{API}/auth/register",
            json={
                "email": "persist@example.test",
                "password": DEFAULT_PASSWORD,
                "full_name": "P Q",
            },
            headers=CLIENT_HEADERS,
        )
        csrf = res.json()["csrf_token"]
        iid = first.post(
            f"{API}/inspections", json={"title": "Survives restart"}, headers={"X-CSRF-Token": csrf}
        ).json()["id"]
        first.post(
            f"{API}/inspections/{iid}/images",
            files={"file": ("a.png", image_bytes("PNG", size=PHOTO), "image/png")},
            headers={"X-CSRF-Token": csrf},
        )
        cookies = dict(first.cookies)

    # A brand-new app instance (as after a restart) on the same database and storage.
    with TestClient(create_app(migrated_settings)) as second:
        for name, value in cookies.items():
            second.cookies.set(name, value, path="/api" if "access" in name else "/api/v1/auth")
        assert second.get(f"{API}/auth/me").status_code == 200  # session survives too
        insp = second.get(f"{API}/inspections/{iid}").json()
        assert insp["title"] == "Survives restart" and insp["image_count"] == 1
        img = insp["images"][0]
        content = second.get(img["content_url"])
        assert content.status_code == 200 and content.content.startswith(b"\x89PNG")


def test_account_deletion_removes_everything(
    alice: SignedIn, make_client: Callable[[], TestClient], migrated_settings: Settings
) -> None:
    iid = alice.post("/inspections", json={"title": "x", "vehicle": {"make": "BMW"}}).json()["id"]
    upload(alice, iid, image_bytes(size=PHOTO))
    files_before = list(migrated_settings.storage_path.rglob("*.*"))
    assert len(files_before) == 2

    assert alice.delete("/auth/me", json={"password": "Wrong-pass-1"}).status_code == 401
    res = alice.delete("/auth/me", json={"password": DEFAULT_PASSWORD})
    assert res.status_code == 200 and res.json()["removed_files"] == 2
    assert not list(migrated_settings.storage_path.rglob("*.*"))
    assert alice.get("/auth/me").status_code == 401
    login = make_client().post(
        f"{API}/auth/login",
        json={"email": alice.user["email"], "password": DEFAULT_PASSWORD},
        headers=CLIENT_HEADERS,
    )
    assert login.status_code == 401
