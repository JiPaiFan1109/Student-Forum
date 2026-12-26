import re
from unittest.mock import Mock

import pytest
from sqlalchemy import select

from app import create_app, db, mail
from app.models import User
from config import settings


def signup(name="测试同学"):
    return dict(
        username=name,
        email="student@example.com",
        password="guest-register-test",
        password2="guest-register-test",
    )


def test_signup_is_unprivileged_and_requires_confirmation(app, client):
    data = signup()
    response = client.post(
        "/auth/register",
        data={**data, "role_id": 3, "confirmed": True},
        follow_redirects=True,
    )
    assert "模拟确认邮箱" in response.text
    with app.app_context():
        user = db.session.scalar(select(User).filter_by(username=data["username"]))
        assert not user.confirmed and user.role.name == "User"
        assert user.password_hash != data["password"] and user.verify_password(
            data["password"]
        )
        token = user.generate_confirmation_token()
    assert client.get("/new").location.endswith("/auth/unconfirmed")
    assert client.post("/auth/confirm/invalid").location.endswith("/auth/unconfirmed")
    assert "确认" in client.get("/auth/confirm/" + token).text
    assert client.get("/new").status_code == 302
    result = client.post("/auth/confirm/" + token)
    assert result.status_code == 302
    assert client.get("/new").status_code == 200
    assert client.get("/administrator").status_code == 403
    assert client.get("/auth/logout").status_code == 405
    assert client.post("/auth/logout").status_code == 302
    assert "已被使用" in client.post("/auth/register", data=signup("未使用昵称")).text
    assert (
        client.post(
            "/auth/register", data={**data, "password2": "mismatch"}
        ).status_code
        == 200
    )


def test_confirmation_bound_to_account_and_time(app, client, login):
    login(client, "pending")
    with app.app_context():
        other = db.session.get(User, 2).generate_confirmation_token()
        token = db.session.get(User, 5).generate_confirmation_token()
    assert client.post("/auth/confirm/" + other).location.endswith("/auth/unconfirmed")
    app.config["CONFIRM_MAX_AGE"] = -1
    assert client.post("/auth/confirm/" + token).location.endswith("/auth/unconfirmed")
    with app.app_context():
        assert not db.session.get(User, 5).confirmed


def test_production_guards(monkeypatch):
    for key in (
        "FORUM_SECRET_KEY",
        "FORUM_PUBLIC_URL",
        "MAIL_SERVER",
        "MAIL_DEFAULT_SENDER",
    ):
        monkeypatch.delenv(key, raising=False)
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        settings("production")
    monkeypatch.setenv("FORUM_SECRET_KEY", "x" * 36)
    with pytest.raises(RuntimeError, match="HTTPS"):
        settings("production")
    monkeypatch.setenv("FORUM_PUBLIC_URL", "https://forum.example.com")
    with pytest.raises(RuntimeError, match="SMTP"):
        settings("production")
    monkeypatch.setenv("MAIL_SERVER", "mail.example.com")
    monkeypatch.setenv("MAIL_DEFAULT_SENDER", "noreply@example.com")
    assert not settings("production")["MAIL_SUPPRESS_SEND"]
    with pytest.raises(RuntimeError, match="Demo accounts"):
        create_app("production", {"DEMO": True})


def test_confirmation_mail_uses_configured_origin_and_cooldown(
    app, client, monkeypatch
):
    app.config.update(MAIL_SUPPRESS_SEND=False, PUBLIC_URL="https://forum.example.com")
    sent = Mock()
    monkeypatch.setattr(mail, "send", sent)
    client.post("/auth/register", data=signup())
    msg = sent.call_args.args[0]
    assert msg.recipients == ["student@example.com"]
    assert "https://forum.example.com/auth/confirm/" in msg.body
    assert "模拟确认邮箱" not in client.get("/auth/unconfirmed").text
    client.post("/auth/confirm")
    sent.assert_called_once()


def test_mail_failure_allows_retry(app, client, monkeypatch):
    app.config.update(MAIL_SUPPRESS_SEND=False, PUBLIC_URL="https://forum.example.com")
    sent = Mock(side_effect=[OSError("network"), None])
    monkeypatch.setattr(mail, "send", sent)
    response = client.post("/auth/register", data=signup(), follow_redirects=True)
    assert "邮件暂时发送失败" in response.text
    assert client.post("/auth/confirm").status_code == 302
    assert sent.call_count == 2


def test_demo_is_not_an_auth_shortcut(client, login):
    assert client.post("/auth/demo/admin").status_code == 404
    assert client.post("/auth/demo/student").status_code == 404
    assert login(client, target="?next=https://example.com/").location == "/"
    client.post("/auth/logout")
    assert login(client, target="?next=/post/2").location == "/post/2"


def test_csrf_rejects_missing_token_and_accepts_matching_session(app, client):
    app.config["WTF_CSRF_ENABLED"] = True
    page = client.get("/auth/login").text
    token = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', page).group(1)
    assert client.post("/auth/login", data={}).status_code == 400
    assert client.post("/auth/login", data={"csrf_token": token}).status_code == 200
    assert (
        app.test_client().post("/auth/login", data={"csrf_token": token}).status_code
        == 400
    )


def test_profile_shows_public_fields_only(client, login):
    login(client)
    assert (
        client.post(
            "/edit-profile",
            data={"about_me": "我爱骑行", "institute": "骑行社", "role_id": 3},
        ).status_code
        == 302
    )
    page = client.get("/user/alice").text
    assert "骑行社" in page and "我爱骑行" in page and "alice@example.com" not in page
    assert client.get("/administrator").status_code == 403
    assert client.get("/user/pending").status_code == 404


def test_cache_distinguishes_assets_from_private_responses(client, login):
    page = client.get("/")
    assert "forum.css?v=" in page.text
    sheet = client.get("/static/forum.css")
    assert sheet.cache_control.max_age == 3600 and sheet.cache_control.public
    login(client)
    for path in ("/", "/inbox", "/lpost/1", "/bookmarks"):
        page = client.get(path)
        assert page.cache_control.private and page.cache_control.no_store
