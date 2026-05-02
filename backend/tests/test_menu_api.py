"""Backend tests for Menu Ingestion API (background extraction + polling architecture)"""
import os
import time
import pytest
import requests

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL').rstrip('/')
API = f"{BASE_URL}/api"
TEST_CSV = "/app/test_menu.csv"


@pytest.fixture(scope="module")
def session():
    return requests.Session()


@pytest.fixture(scope="module")
def upload_session_id(session):
    """Upload CSV and return session_id (shared across tests)"""
    with open(TEST_CSV, "rb") as f:
        files = {"file": ("test_menu.csv", f, "text/csv")}
        resp = session.post(f"{API}/menu/upload", files=files, timeout=30)
    assert resp.status_code == 200, f"upload failed: {resp.text}"
    sid = resp.json().get("session_id")
    assert sid
    return sid


def _poll_status(session, sid, target_statuses, timeout=30, interval=1.0):
    """Poll /status endpoint until status in target_statuses or timeout."""
    start = time.time()
    last = None
    while time.time() - start < timeout:
        r = session.get(f"{API}/menu/{sid}/status", timeout=15)
        assert r.status_code == 200, r.text
        data = r.json()
        last = data
        if data.get("status") in target_statuses:
            return data
        time.sleep(interval)
    raise AssertionError(f"Timed out waiting for status {target_statuses}. Last: {last}")


# ---- Health ----
def test_root(session):
    resp = session.get(f"{API}/", timeout=15)
    assert resp.status_code == 200
    body = resp.json()
    assert "message" in body
    assert body["message"] == "Menu Ingestion API"


# ---- Reference data ----
def test_reference_data(session):
    resp = session.get(f"{API}/menu/reference", timeout=15)
    assert resp.status_code == 200
    data = resp.json()
    assert "allergens" in data and "dietary_tags" in data
    assert isinstance(data["allergens"], list) and isinstance(data["dietary_tags"], list)
    assert len(data["allergens"]) == 14  # EU 14 allergens
    assert "Eggs" in data["allergens"]
    assert "Vegan" in data["dietary_tags"]


# ---- Upload ----
def test_upload_csv(session):
    with open(TEST_CSV, "rb") as f:
        files = {"file": ("test_menu.csv", f, "text/csv")}
        resp = session.post(f"{API}/menu/upload", files=files, timeout=30)
    assert resp.status_code == 200
    data = resp.json()
    assert "session_id" in data
    assert data["status"] == "uploaded"
    assert "csv" in data["message"].lower()


def test_upload_no_file_no_url(session):
    resp = session.post(f"{API}/menu/upload", timeout=15)
    assert resp.status_code == 400


# ---- Extract (background) + Status polling ----
def test_extract_csv_background_and_poll(session, upload_session_id):
    # Trigger extraction: should return immediately with status 'extracting' or 'extracted'
    resp = session.post(f"{API}/menu/{upload_session_id}/extract", timeout=30)
    assert resp.status_code == 200, f"extract failed: {resp.text}"
    data = resp.json()
    assert data["session_id"] == upload_session_id
    assert data["status"] in ("extracting", "extracted")

    # Poll status endpoint until 'extracted'
    final = _poll_status(session, upload_session_id, {"extracted"}, timeout=30)
    assert final["status"] == "extracted"
    assert "items" in final and isinstance(final["items"], list)
    assert final["item_count"] == len(final["items"])
    items = final["items"]
    assert len(items) >= 10  # CSV has 12 rows
    # validate fields on first item
    first = items[0]
    for f in ["id", "category", "name", "description", "price", "ingredients",
              "dietary_tags", "allergens", "promotion_tags", "in_stock", "variations"]:
        assert f in first, f"missing field: {f}"
    # Check known item exists
    names = [it["name"] for it in items]
    assert "Garlic Bread" in names
    assert "Grilled Salmon" in names


def test_extract_idempotent_after_extracted(session, upload_session_id):
    """Calling extract after already extracted returns items, not error."""
    resp = session.post(f"{API}/menu/{upload_session_id}/extract", timeout=15)
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "extracted"
    assert isinstance(data.get("items"), list)


def test_extract_invalid_session(session):
    resp = session.post(f"{API}/menu/non-existent-id/extract", timeout=15)
    assert resp.status_code == 404


def test_status_invalid_session(session):
    resp = session.get(f"{API}/menu/non-existent-id/status", timeout=15)
    assert resp.status_code == 404


# ---- Get Session ----
def test_get_session_strips_file_content(session, upload_session_id):
    resp = session.get(f"{API}/menu/{upload_session_id}", timeout=15)
    assert resp.status_code == 200
    data = resp.json()
    assert data["id"] == upload_session_id
    assert "file_content" not in data  # stripped
    assert "_id" not in data  # mongo _id excluded
    assert data["source_type"] == "csv"
    assert data["source_name"] == "test_menu.csv"


def test_get_session_not_found(session):
    resp = session.get(f"{API}/menu/non-existent-id", timeout=15)
    assert resp.status_code == 404


# ---- List sessions ----
def test_list_sessions(session, upload_session_id):
    resp = session.get(f"{API}/menu/sessions/list", timeout=15)
    assert resp.status_code == 200
    sessions = resp.json()
    assert isinstance(sessions, list)
    ids = [s["id"] for s in sessions]
    assert upload_session_id in ids
    if sessions:
        s0 = sessions[0]
        assert "_id" not in s0
        assert "file_content" not in s0
        assert "items" not in s0


# ---- Approve ----
def test_approve_and_persist(session, upload_session_id):
    get_resp = session.get(f"{API}/menu/{upload_session_id}", timeout=15)
    items = get_resp.json().get("items", [])
    assert len(items) > 0
    approved = items[:3]
    resp = session.put(f"{API}/menu/{upload_session_id}/approve", json=approved, timeout=15)
    assert resp.status_code == 200, f"approve failed: {resp.text}"
    data = resp.json()
    assert data["status"] == "approved"
    assert data["item_count"] == 3
    # Verify persistence via GET
    get_resp = session.get(f"{API}/menu/{upload_session_id}", timeout=15)
    final_session = get_resp.json()
    assert final_session["status"] == "approved"
    assert "final_items" in final_session
    assert len(final_session["final_items"]) == 3


def test_approve_invalid_session(session):
    resp = session.put(f"{API}/menu/non-existent-id/approve", json=[], timeout=15)
    assert resp.status_code == 404


# ---- Enrich guard (without calling AI) ----
def test_enrich_no_items_400(session):
    """Uploading without extraction then enriching should 400 - does NOT hit AI."""
    with open(TEST_CSV, "rb") as f:
        files = {"file": ("test_menu.csv", f, "text/csv")}
        resp = session.post(f"{API}/menu/upload", files=files, timeout=30)
    sid = resp.json()["session_id"]
    resp = session.post(f"{API}/menu/{sid}/enrich", timeout=15)
    assert resp.status_code == 400


def test_enrich_invalid_session(session):
    resp = session.post(f"{API}/menu/non-existent-id/enrich", timeout=15)
    assert resp.status_code == 404
