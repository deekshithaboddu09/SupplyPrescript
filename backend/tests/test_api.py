
import uuid

from fastapi.testclient import TestClient
from backend.main import app
from backend.database.db import get_connection
from backend.services.auth_service import create_access_token

client = TestClient(app)


def create_test_user():
    """Create a temporary approved user and return user ID and token."""
    email = f"test_{uuid.uuid4().hex}@example.com"
    connection = get_connection()

    try:
        cursor = connection.execute(
            """
            INSERT INTO users (name, email, password_hash, role, status)
            VALUES (?, ?, ?, 'user', 'approved')
            """,
            ("API Test User", email, "test-password-hash"),
        )

        user_id = cursor.lastrowid
        connection.commit()

        token = create_access_token(user_id, "user")

        return user_id, token

    finally:
        connection.close()


def delete_test_user(user_id):
    connection = get_connection()
    try:
        connection.execute(
            "DELETE FROM decisions WHERE user_id = ?",
            (user_id,),
        )
        connection.execute(
            "DELETE FROM users WHERE id = ?",
            (user_id,),
        )
        connection.commit()
    finally:
        connection.close()

def test_health():
    response = client.get("/health")

    assert response.status_code == 200

    data = response.json()

    assert data["status"] == "ok"
    assert data["service"] == "SupplyPrescript API"
    assert data["version"] == "0.1.0"


def test_list_shipments_requires_authentication():
    response = client.get("/api/shipments")
    assert response.status_code == 401


def test_list_shipments_rejects_invalid_token():
    response = client.get(
        "/api/shipments",
        headers={"Authorization": "Bearer invalid-token"},
    )
    assert response.status_code == 401


def test_get_shipment_requires_authentication():
    response = client.get("/api/shipments/DOES-NOT-EXIST")
    assert response.status_code == 401


def test_list_shipments_with_valid_token():
    user_id, token = create_test_user()

    try:
        response = client.get(
            "/api/shipments",
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 200
        assert response.json()["count"] >= 5

    finally:
        delete_test_user(user_id)


def test_decision_endpoint_requires_authentication():
    payload = {
        "shipment_id": "SHP-4092",
        "penalty": 180000,
        "current_delay_days": 4,
        "options": [
            {
                "id": "air",
                "name": "Air freight",
                "cost": 24500,
                "delay_days": 0,
            },
            {
                "id": "wait",
                "name": "Accept delay",
                "cost": 0,
                "delay_days": 4,
            },
        ],
    }

    response = client.post(
        "/api/decisions/evaluate",
        json=payload,
    )

    assert response.status_code == 401


def test_decision_endpoint_with_valid_token():
    user_id, token = create_test_user()

    payload = {
        "shipment_id": "SHP-4092",
        "penalty": 180000,
        "current_delay_days": 4,
        "options": [
            {
                "id": "air",
                "name": "Air freight",
                "cost": 24500,
                "delay_days": 0,
            },
            {
                "id": "wait",
                "name": "Accept delay",
                "cost": 0,
                "delay_days": 4,
            },
        ],
    }

    try:
        response = client.post(
            "/api/decisions/evaluate",
            json=payload,
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 200
        assert response.json()["recommendation"]["net_benefit"] == 155500

    finally:
        delete_test_user(user_id)

def test_decision_submission_ignores_tampered_client_values():
    user_id, token = create_test_user()

    payload = {
        "shipment_id": "SHP-4092",
        "penalty": 1,
        "current_delay_days": 0,
        "selected_option": {
            "id": "opt-a",
            "name": "Fake Option",
            "cost": 1,
            "delay_days": 99,
        },
    }

    try:
        response = client.post(
            "/api/decisions/submit",
            json=payload,
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 200

        decision = response.json()["decision"]

        # Backend must use trusted server-side values.
        assert decision["shipment_id"] == "SHP-4092"
        assert decision["option_id"] == "opt-a"
        assert decision["option_name"] == "Option A: Air Freight Expedite"
        assert decision["cost"] == 24500
        assert decision["delay_days"] == 0
        assert decision["penalty"] == 180000
        assert decision["net_benefit"] == 155500
        assert decision["status"] == "pending"

    finally:
        delete_test_user(user_id)


def test_decision_submission_rejects_invalid_option():
    user_id, token = create_test_user()

    payload = {
        "shipment_id": "SHP-4092",
        "penalty": 180000,
        "current_delay_days": 4,
        "selected_option": {
            "id": "fake-option",
            "name": "Fake Option",
            "cost": 100,
            "delay_days": 1,
        },
    }

    try:
        response = client.post(
            "/api/decisions/submit",
            json=payload,
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 400

    finally:
        delete_test_user(user_id)


def test_decision_submission_rejects_invalid_shipment():
    user_id, token = create_test_user()

    payload = {
        "shipment_id": "SHP-INVALID",
        "penalty": 1000,
        "current_delay_days": 2,
        "selected_option": {
            "id": "opt-a",
            "name": "Option A",
            "cost": 100,
            "delay_days": 0,
        },
    }

    try:
        response = client.post(
            "/api/decisions/submit",
            json=payload,
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 404

    finally:
        delete_test_user(user_id)

def test_decision_submission_rejects_negative_cost():
    user_id, token = create_test_user()

    payload = {
        "shipment_id": "SHP-4092",
        "penalty": 180000,
        "current_delay_days": 4,
        "selected_option": {
            "id": "opt-a",
            "name": "Option A",
            "cost": -24500,
            "delay_days": 0,
        },
    }

    try:
        response = client.post(
            "/api/decisions/submit",
            json=payload,
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 422

    finally:
        delete_test_user(user_id)


def test_decision_submission_rejects_missing_fields():
    user_id, token = create_test_user()

    payload = {
        "shipment_id": "SHP-4092",
        "penalty": 180000,
        "current_delay_days": 4,
        # selected_option intentionally missing
    }

    try:
        response = client.post(
            "/api/decisions/submit",
            json=payload,
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 422

    finally:
        delete_test_user(user_id)
