from datetime import datetime

import pytest

from app import create_app, db
from app.main import echarts
from app.models import Announcement, Comment, LAFPost, Post, User
from app.seed import seed_demo


@pytest.mark.parametrize(
    "path",
    [
        "/administrator",
        "/administrator2",
        "/administrator3",
        "/admin/stats",
        "/moderate",
    ],
)
def test_student_has_no_dashboard_or_moderation_access(client, login, path):
    login(client)
    assert client.get(path).status_code == 403
    assert (
        client.post(
            "/announcement", data={"title": "新公告", "body": "提醒"}
        ).status_code
        == 403
    )
    assert client.post("/moderate/1", data={"hidden": "1"}).status_code == 403


def test_moderator_can_hide_and_restore_but_not_manage(app, client, login):
    login(client, "alice")
    client.post("/post/2", data={"body": "只有这条私测内容"})
    mod = app.test_client()
    login(mod, "moderator")
    assert mod.get("/administrator").status_code == 403
    assert mod.get("/moderate").status_code == 200
    assert mod.post("/moderate/1", data={"hidden": "1"}).status_code == 302
    assert "只有这条私测内容" not in client.get("/post/2").text
    assert "只有这条私测内容" not in client.get("/ucomments/alice").text
    assert client.get("/comment/1").status_code == 404
    assert (
        client.post("/post/2", data={"parent": "1", "body": "跟帖"}).status_code == 400
    )
    mod.post("/moderate/1", data={"hidden": "0"})
    assert "只有这条私测内容" in client.get("/post/2").text


def test_dashboard_buckets_campus_midnight_and_never_exposes_contacts(
    app, client, login, monkeypatch
):
    login(client, "admin")
    monkeypatch.setattr(echarts, "now", lambda: datetime(2025, 3, 7, 18))
    with app.app_context():
        db.session.add_all(
            [
                Comment(
                    body="before",
                    author_id=1,
                    post_id=1,
                    timestamp=datetime(2025, 3, 7, 15, 59),
                ),
                Comment(
                    body="after",
                    author_id=1,
                    lafpost_id=1,
                    timestamp=datetime(2025, 3, 7, 16, 0),
                ),
                Comment(
                    body="hidden",
                    author_id=2,
                    post_id=1,
                    disabled=True,
                    timestamp=datetime(2025, 3, 7, 16, 1),
                ),
            ]
        )
        db.session.commit()
    response = client.get("/admin/stats")
    assert "private-marker" not in response.text
    assert "alice@example" not in response.text
    data = response.json
    assert data["days"][-2:] == ["03/07", "03/08"]
    assert data["daily_comments"] == [0, 0, 0, 0, 0, 1, 1]
    assert data["comments"] == 2
    assert data["open"] == 1 and data["resolved"] == 0
    assert sum(data["distribution"]) == data["posts"] == 3
    assert data["students"] == 4
    assert client.get("/administrator").status_code == 200


def test_announcement_is_visible_on_feed(app, client, login):
    login(client, "admin")
    client.post("/announcement", data={"title": "校内通知", "body": "周末开放时间"})
    assert "校内通知" in app.test_client().get("/").text
    assert "周末开放时间" in app.test_client().get("/announcement").text
    with app.app_context():
        assert db.session.query(Announcement).count() == 1


def test_demo_seed_is_repeatable_and_uses_its_own_cookie(data_dir):
    app = create_app("testing", {"DEMO": True, "INSTANCE_PATH": data_dir})
    with app.app_context():
        seed_demo()
        assert db.session.query(Post).count() == 14
        assert db.session.query(User).count() == 10
        assert db.session.query(LAFPost).count() == 4
    assert app.config["SESSION_COOKIE_NAME"] == "forum_demo"
    client = app.test_client()
    assert client.post("/auth/demo/student").location == "/"
    assert client.get("/administrator").status_code == 403
    assert client.post("/auth/demo/admin").location == "/administrator"
    assert client.get("/admin/stats").json["comments"] == 14
