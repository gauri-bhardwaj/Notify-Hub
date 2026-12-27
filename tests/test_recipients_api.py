VALID_RECIPIENT = {
    "recipient_id": "merchant_001",
    "email": "merchant@example.com",
    "phone": "+15550001",
}


def test_recipient_registered(client, auth_headers):
    response = client.post(
        "/api/v1/recipients", json=VALID_RECIPIENT, headers=auth_headers
    )

    assert response.status_code == 201
    assert response.json() == {"recipient_id": "merchant_001"}


def test_recipient_with_only_phone_is_accepted(client, auth_headers):
    request = {
        "recipient_id": "merchant_002",
        "phone": "+15550002",
    }

    response = client.post(
        "/api/v1/recipients", json=request, headers=auth_headers
    )

    assert response.status_code == 201


def test_recipient_without_contact_returns_422(client, auth_headers):
    request = {"recipient_id": "merchant_003"}

    response = client.post(
        "/api/v1/recipients", json=request, headers=auth_headers
    )

    assert response.status_code == 422


def test_duplicate_recipient_returns_409(client, auth_headers):
    first_response = client.post(
        "/api/v1/recipients", json=VALID_RECIPIENT, headers=auth_headers
    )
    second_response = client.post(
        "/api/v1/recipients", json=VALID_RECIPIENT, headers=auth_headers
    )

    assert first_response.status_code == 201
    assert second_response.status_code == 409


def test_missing_api_key_returns_401(client):
    response = client.post("/api/v1/recipients", json=VALID_RECIPIENT)

    assert response.status_code == 401


def test_invalid_api_key_returns_401(client):
    response = client.post(
        "/api/v1/recipients",
        json=VALID_RECIPIENT,
        headers={"X-API-Key": "wrong-key"},
    )

    assert response.status_code == 401
