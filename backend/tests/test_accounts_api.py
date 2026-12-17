from datetime import timedelta
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import select

from app.accounts import PasswordToken, RolePermission, User, UserRole
from app.models import AgentConversation, Booking, Customer
from app.operations import Notification
from app.routers import auth
from app.security import ROLE_DEFAULTS, hash_password, now


ORIGIN = {"Origin": "http://localhost:5173"}
PASSWORD = "test password unique safe"


def account(db, role, label):
    customer = Customer(display_name=label) if role == "customer" else None
    if customer:
        db.add(customer)
        db.flush()
    user = User(
        email=f"{label}-{uuid4().hex[:8]}@example.com",
        password_hash=hash_password(PASSWORD), active=True, verified_at=now(),
        customer_id=customer.id if customer else None,
    )
    db.add(user)
    db.flush()
    db.add(UserRole(user_id=user.id, role=role))
    db.commit()
    return user


def sign_in(client, user):
    response = client.post("/auth/login", headers=ORIGIN, json={"email": user.email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def test_admin_login_refresh_and_revocation(anonymous_client, db_session):
    client = anonymous_client
    user = account(db_session, "admin", "admin")
    headers = sign_in(client, user)
    assert client.get("/auth/me", headers=headers).json()["role"] == "admin"
    assert client.get("/admin/dashboard", headers=headers).status_code == 200
    cookie = client.cookies.get("airline_refresh")
    assert cookie
    assert client.post("/auth/refresh", headers={"Origin": "https://elsewhere.example"}).status_code == 403
    refreshed = client.post("/auth/refresh", headers=ORIGIN)
    assert refreshed.status_code == 200
    assert "HttpOnly" in refreshed.headers["set-cookie"]
    assert "SameSite=lax" in refreshed.headers["set-cookie"]
    assert client.cookies.get("airline_refresh") != cookie
    assert client.get("/auth/me", headers=headers).status_code == 401
    headers["Authorization"] = "Bearer " + refreshed.json()["access_token"]
    assert client.post("/auth/logout", headers=ORIGIN).status_code == 204
    assert client.get("/auth/me", headers=headers).status_code == 401


def test_customer_registration_verifies_address_without_claiming_legacy_rows(anonymous_client, db_session, monkeypatch):
    client = anonymous_client
    email = f"register-{uuid4().hex[:8]}@example.com"
    legacy = Customer(display_name="Legacy passenger", email=email)
    db_session.add(legacy)
    db_session.commit()
    sent = []
    monkeypatch.setattr(auth, "require_mail", lambda: None)
    monkeypatch.setattr(auth, "send_account_link", lambda *values: sent.append(values))

    rejected = client.post("/auth/register", json={"email": email, "display_name": "Passenger", "role": "admin"})
    assert rejected.status_code == 422
    assert client.post("/auth/register", json={"email": email, "display_name": "Passenger"}).status_code == 202
    user = db_session.scalar(select(User).where(User.email == email))
    assert user.customer_id != legacy.id
    assert user.verified_at is None
    assert user.password_hash is None
    assert db_session.get(UserRole, user.id).role == "customer"
    assert sent[-1][0] == email

    token = sent[-1][1]
    reset = {"token": token, "password": PASSWORD}
    assert client.post("/auth/reset-password", json=reset).status_code == 204
    assert client.post("/auth/reset-password", json=reset).status_code == 400
    headers = sign_in(client, user)
    assert client.get("/auth/me", headers=headers).json()["role"] == "customer"

    assert client.post("/auth/forgot-password", json={"email": email}).status_code == 202
    assert sent[-1][2] == "reset"
    assert client.post("/auth/reset-password", json={"token": sent[-1][1], "password": PASSWORD + " new"}).status_code == 204
    assert client.get("/auth/me", headers=headers).status_code == 401


def test_reset_email_delivery_failure_does_not_disclose_accounts(anonymous_client, db_session, monkeypatch):
    user = account(db_session, "customer", "reset")
    monkeypatch.setattr(auth, "require_mail", lambda: None)

    def fail_delivery(*args):
        raise HTTPException(503, "Account email delivery is unavailable.")

    monkeypatch.setattr(auth, "send_account_link", fail_delivery)
    known = anonymous_client.post("/auth/forgot-password", json={"email": user.email})
    unknown = anonymous_client.post("/auth/forgot-password", json={"email": "absent@example.com"})
    assert known.status_code == unknown.status_code == 202
    assert known.json() == unknown.json() == {"accepted": True}


def test_customer_bookings_profile_notifications_and_conversation_are_scoped(anonymous_client, db_session):
    client = anonymous_client
    alice = account(db_session, "customer", "alice")
    bob = account(db_session, "customer", "bob")
    alice_booking = Booking(customer_id=alice.customer_id, offer_id="off_test_a", provider_reference="REF-A")
    bob_booking = Booking(customer_id=bob.customer_id, offer_id="off_test_b", provider_reference="REF-B")
    conversation = AgentConversation(owner_id=bob.id, messages=[])
    own_chat = AgentConversation(owner_id=alice.id, messages=[
        {"type": "user_input", "content": [{"type": "text", "text": "Plan a trip"}]},
        {"type": "thought", "content": [{"type": "text", "text": "Internal provider step"}]},
    ])
    notification = Notification(user_id=bob.id, subject="Private", message="Other customer's message")
    db_session.add_all([alice_booking, bob_booking, conversation, own_chat, notification])
    db_session.commit()

    assert client.get("/bookings").status_code == 401
    headers = sign_in(client, alice)
    rows = client.get("/bookings", headers=headers).json()
    assert [row["id"] for row in rows] == [str(alice_booking.id)]
    for suffix in ("", "/itinerary", "/itinerary.pdf", "/history", "/cancellation"):
        assert client.get(f"/bookings/{bob_booking.id}{suffix}", headers=headers).status_code == 404
    assert client.get(f"/bookings/{bob_booking.id}/reconcile", headers=headers).status_code == 403
    assert client.post(f"/bookings/{bob_booking.id}/recover", headers=headers).status_code == 403
    assert client.post(f"/bookings/{alice_booking.id}/cancellation", headers=headers, json={"reason": "Change of plans"}).status_code == 202
    assert client.get(f"/bookings/{alice_booking.id}/cancellation", headers=headers).json()["status"] == "requested"
    assert client.get(f"/agent/conversations/{conversation.id}", headers=headers).status_code == 404
    chats = client.get("/agent/conversations", headers=headers).json()
    assert [chat["id"] for chat in chats] == [str(own_chat.id)]
    chat = client.get(f"/agent/conversations/{own_chat.id}", headers=headers).json()
    assert chat["messages"] == [{"role": "user", "content": "Plan a trip"}]
    assert client.post("/agent/chat", headers=headers, json={
        "message": "Continue", "conversation_id": str(conversation.id),
    }).status_code == 404
    assert client.post(f"/customer/notifications/{notification.id}/read", headers=headers).status_code == 404
    assert client.get("/customer/notifications", headers=headers).json() == []
    assert client.get("/customer/dashboard", headers=headers).json()["total_bookings"] == 1
    profile = client.get("/customer/profile", headers=headers).json()
    assert profile["id"] == str(alice.customer_id)
    assert client.patch("/customer/profile", headers=headers, json={
        "id": str(bob.customer_id), "display_name": "Another person",
    }).status_code == 422
    assert client.get("/customers", headers=headers).status_code == 403
    assert client.get("/admin/dashboard", headers=headers).status_code == 403


def test_staff_permissions_and_deactivation(anonymous_client, db_session):
    client = anonymous_client
    admin = account(db_session, "admin", "admin")
    support = account(db_session, "support_agent", "support")
    support_headers = sign_in(client, support)
    assert client.get("/bookings", headers=support_headers).status_code == 200
    assert client.get("/admin/finance/payments", headers=support_headers).status_code == 403
    admin_headers = sign_in(client, admin)
    assert client.put("/admin/roles/support_agent", headers=admin_headers,
                      json={"permissions": ["employee.manage"]}).status_code == 422
    assert client.patch(f"/admin/employees/{support.id}", headers=admin_headers,
                        json={"role": "support_agent", "active": False}).status_code == 200
    assert client.get("/bookings", headers=support_headers).status_code == 401


def test_permission_seed_matches_runtime_defaults(db_session):
    rows = db_session.execute(select(RolePermission.role, RolePermission.permission))
    assert set(rows) == {(role, permission) for role, permissions in ROLE_DEFAULTS.items() for permission in permissions}


def test_expired_account_token_is_rejected(anonymous_client, db_session):
    user = account(db_session, "customer", "expired")
    raw_token = auth.account_token(db_session, user, "reset")
    db_session.flush()
    row = db_session.get(PasswordToken, auth.digest(raw_token))
    row.expires_at = now() - timedelta(seconds=1)
    db_session.commit()
    response = anonymous_client.post("/auth/reset-password", json={"token": raw_token, "password": PASSWORD})
    assert response.status_code == 400
