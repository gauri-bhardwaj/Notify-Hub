VALID_REQUEST = {
    "recipient_id": "merchant_001",
    "template_id": "payment_received",
    "channel": "email",
    "category": "transactional",
    "idempotency_key": "payment_123_sms",
    "data": {"amount": 500, "transaction_id": "payment_123"},
}

SECOND_REQUEST = {
    **VALID_REQUEST,
    "idempotency_key": "payment_124_email",
}


def test_valid_request_accepted(client, auth_headers):
    response = client.post(
        "/api/v1/notifications", json=VALID_REQUEST, headers=auth_headers
    )

    assert response.status_code == 202
    body = response.json()
    assert set(body) == {"notification_id", "status"}
    assert body["notification_id"].startswith("ntf_")
    assert body["status"] == "QUEUED"


def test_missing_required_field_returns_422(client, auth_headers):
    request = VALID_REQUEST.copy()
    request.pop("recipient_id")

    response = client.post(
        "/api/v1/notifications", json=request, headers=auth_headers
    )

    assert response.status_code == 422


def test_unknown_channel_returns_422(client, auth_headers):
    request = {**VALID_REQUEST, "channel": "fax"}

    response = client.post(
        "/api/v1/notifications", json=request, headers=auth_headers
    )

    assert response.status_code == 422


def test_unknown_extra_field_returns_422(client, auth_headers):
    request = {**VALID_REQUEST, "unexpected_field": "not allowed"}

    response = client.post(
        "/api/v1/notifications", json=request, headers=auth_headers
    )

    assert response.status_code == 422


def test_missing_api_key_returns_401(client):
    response = client.post("/api/v1/notifications", json=VALID_REQUEST)

    assert response.status_code == 401


def test_invalid_api_key_returns_401(client):
    response = client.post(
        "/api/v1/notifications",
        json=VALID_REQUEST,
        headers={"X-API-Key": "wrong-key"},
    )

    assert response.status_code == 401


def test_two_requests_receive_different_ids(client, auth_headers):
    first_response = client.post(
        "/api/v1/notifications", json=VALID_REQUEST, headers=auth_headers
    )
    second_response = client.post(
        "/api/v1/notifications", json=SECOND_REQUEST, headers=auth_headers
    )

    assert first_response.status_code == 202
    assert second_response.status_code == 202
    assert (
        first_response.json()["notification_id"]
        != second_response.json()["notification_id"]
    )


def test_existing_notification_returns_id_and_status(client, auth_headers):
    create_response = client.post(
        "/api/v1/notifications", json=VALID_REQUEST, headers=auth_headers
    )
    notification_id = create_response.json()["notification_id"]

    response = client.get(
        f"/api/v1/notifications/{notification_id}", headers=auth_headers
    )

    assert response.status_code == 200
    assert response.json() == {
        "notification_id": notification_id,
        "status": "QUEUED",
    }


def test_unknown_notification_returns_404(client, auth_headers):
    response = client.get(
        "/api/v1/notifications/ntf_does_not_exist", headers=auth_headers
    )

    assert response.status_code == 404


def test_health_returns_200(client):
    response = client.get("/health")

    assert response.status_code == 200


def test_duplicate_request_returns_same_notification(client, auth_headers):
    first_response = client.post(
        "/api/v1/notifications", json=VALID_REQUEST, headers=auth_headers
    )
    second_response = client.post(
        "/api/v1/notifications", json=VALID_REQUEST, headers=auth_headers
    )

    assert first_response.status_code == 202
    assert second_response.status_code == 202
    assert (
        second_response.json()["notification_id"]
        == first_response.json()["notification_id"]
    )


def test_same_idempotency_key_with_different_payload_returns_409(client, auth_headers):
    first_response = client.post(
        "/api/v1/notifications", json=VALID_REQUEST, headers=auth_headers
    )
    different_request = {
        **VALID_REQUEST,
        "data": {"amount": 999, "transaction_id": "payment_123"},
    }
    second_response = client.post(
        "/api/v1/notifications", json=different_request, headers=auth_headers
    )

    assert first_response.status_code == 202
    assert second_response.status_code == 409
