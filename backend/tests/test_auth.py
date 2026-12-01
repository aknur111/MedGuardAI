from datetime import UTC, datetime, timedelta

import jwt
from sqlalchemy import select, update

from app.api.auth import LOGIN_FAILED
from app.config import get_settings
from app.models import AuditEvent, User


def test_sign_in_gives_a_token_that_opens_the_session(world):
    response = world.sign_in("doctor_a")

    assert response.status_code == 200
    assert response.json()["role"] == "doctor"
    me = world.client.get("/auth/me", headers=world.bearer(response.json()["access_token"]))
    assert me.json()["login"] == "doctor_a"
    assert me.headers["X-Session-Token"]


def test_wrong_password_and_unknown_login_get_the_same_answer(world):
    wrong = world.sign_in("doctor_a", password="wrong")
    unknown = world.sign_in("nobody")

    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json() == {"detail": LOGIN_FAILED}


def test_five_failures_lock_the_account_for_15_minutes(world):
    for _ in range(5):
        assert world.sign_in("doctor_a", password="wrong").status_code == 401

    assert world.sign_in("doctor_a").status_code == 401
    with world.session() as session:
        user = session.scalar(select(User).where(User.login == "doctor_a"))
        left = user.locked_until - datetime.now(UTC)
        assert timedelta(minutes=14) < left <= timedelta(minutes=15)
        user.locked_until = datetime.now(UTC) - timedelta(seconds=1)
        session.commit()
    assert world.sign_in("doctor_a").status_code == 200


def test_a_successful_sign_in_resets_the_counter(world):
    for _ in range(2):
        for _ in range(4):
            world.sign_in("doctor_a", password="wrong")
        assert world.sign_in("doctor_a").status_code == 200


def test_sign_out_revokes_the_token(world):
    headers = world.headers("doctor_a")

    assert world.client.post("/auth/logout", headers=headers).status_code == 204
    assert world.client.get("/auth/me", headers=headers).status_code == 401


def test_expired_and_forged_tokens_are_refused(world):
    claims = {"sub": "1", "ver": 0, "exp": datetime.now(UTC) - timedelta(seconds=1)}
    expired = jwt.encode(claims, get_settings().jwt_secret, algorithm="HS256")
    claims["exp"] = datetime.now(UTC) + timedelta(minutes=5)
    forged = jwt.encode(claims, "another-secret-of-32-characters!!", algorithm="HS256")

    for token in (expired, forged, "not-a-token"):
        assert world.client.get("/auth/me", headers=world.bearer(token)).status_code == 401


def test_a_deactivated_account_cannot_work(world):
    headers = world.headers("doctor_a")
    with world.session() as session:
        session.execute(update(User).where(User.login == "doctor_a").values(is_active=False))
        session.commit()

    assert world.client.get("/auth/me", headers=headers).status_code == 401
    assert world.sign_in("doctor_a").status_code == 401


def test_every_sign_in_is_journalled(world):
    world.sign_in("doctor_a")
    world.sign_in("doctor_a", password="wrong")
    world.sign_in("nobody")

    with world.session() as session:
        events = session.scalars(select(AuditEvent).order_by(AuditEvent.id)).all()
    assert [(e.action, e.success, e.user_id is None) for e in events] == [
        ("sign_in", True, False),
        ("sign_in", False, False),
        ("sign_in", False, True),
    ]
