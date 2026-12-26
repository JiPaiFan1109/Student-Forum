from datetime import timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app import db
from app.main.queries import hot, prepare_posts, recent_topics, recommended
from app.models import Bookmark, Comment, Follow, Post, PostLike, User, now


def test_public_read_is_counted_once_but_not_a_vote(app, client):
    assert client.get("/post/1").status_code == 200
    assert "<strong>插座</strong>" in client.get("/post/1").text
    assert client.get("/lpost/1").status_code == 200
    assert app.test_client().get("/post/1").status_code == 200
    with app.app_context():
        assert db.session.get(Post, 1).read_count == 2
        assert db.session.scalars(hot(select(Post))).all() == []


def test_search_and_category_filters_are_literal(client, app):
    result = client.get("/?q=数据库&category=7")
    assert "数据库与课程" in result.text and "图书馆自习" not in result.text
    assert "没有匹配" in client.get("/?q=数据库&category=9").text
    assert "没有匹配" in client.get("/?q=%25").text
    assert client.get("/?category=100001").status_code == 404
    app.config["PAGE_SIZE"] = 1
    page = client.get("/?q=图书馆&page=1")
    assert "下一页" in page.text
    assert "校园地图" in client.get("/?q=图书馆&page=2").text


def test_publishing_preserves_markdown_but_not_unwanted_markup(app, client, login):
    login(client)
    post = {
        "title": "校内图书馆的自习地图",
        "category_id": "9",
        "body": "**主馆** 的插座。\n\n<iframe>embedded</iframe>\n\n[参考](https://example.com)",
    }
    response = client.post("/new", data=post, follow_redirects=True)
    assert "<strong>主馆</strong>" in response.text
    assert "<iframe>" not in response.text
    assert "https://example.com" in response.text
    with app.app_context():
        item = db.session.get(Post, 4)
        assert item.author_id == 1 and item.keyA
        assert recent_topics()
        original = item.keywords
    assert client.post("/new", data={**post, "category_id": "999"}).status_code == 200
    assert client.post("/edit/2", data=post).status_code == 403
    edit = {
        "title": "运动会摄影征集",
        "category_id": "6",
        "body": "相机、镜头和摄影作品",
    }
    assert client.post("/edit/4", data=edit).status_code == 302
    with app.app_context():
        item = db.session.get(Post, 4)
        assert item.category_id == 6 and item.edited_at and item.keywords != original
        assert db.session.query(Post).count() == 4
    before = client.get("/?q=仅查询的词").text
    assert "仅查询的词" in before
    assert "仅查询的词" not in client.get("/").text


@pytest.mark.parametrize(
    "path",
    [
        "/new",
        "/bookmarks",
        "/recommended",
        "/inbox",
        "/edit-profile",
        "/lost/new",
        "/administrator",
    ],
)
def test_guest_write_and_private_pages_require_login(client, path):
    response = client.get(path)
    assert response.status_code == 302 and "/auth/login" in response.location


def test_voting_and_saving_are_independent_idempotent_choices(app, client, login):
    login(client, "bob")
    assert client.post("/post/1/like").status_code == 400
    assert client.post("/post/2/like", data={"active": "1"}).status_code == 403
    for _ in range(2):
        assert client.post("/post/1/like", data={"active": "1"}).status_code == 302
        saved = client.post(
            "/post/1/bookmark",
            data={"active": "1"},
            headers={"Accept": "application/json"},
        )
        assert saved.json == {"saved": True}
    assert "图书馆自习" in client.get("/bookmarks").text
    with app.app_context():
        assert db.session.query(PostLike).count() == 1
        assert db.session.query(Bookmark).count() == 1
        stmt, personal = recommended(db.session.get(User, 2))
        assert personal and [p.id for p in db.session.scalars(stmt)] == [3]
    for _ in range(2):
        client.post("/post/1/like", data={"active": "0"})
    assert "图书馆自习" in client.get("/bookmarks").text
    assert client.get("/post/1/like").status_code == 405
    client.post("/post/1/bookmark", data={"active": "0"})
    assert "还没有收藏" in client.get("/bookmarks").text


def test_follow_has_no_self_link_or_duplicate(app, client, login):
    login(client)
    assert client.get("/follow/bob").status_code == 405
    assert client.post("/follow/alice").status_code == 400
    for _ in range(2):
        assert client.post("/follow/bob").status_code == 302
    assert "数据库与课程" in client.get("/followed").text
    assert "图书馆自习" not in client.get("/followed").text
    assert "alice" in client.get("/followers/bob").text
    assert "bob" in client.get("/followed_by/alice").text
    with app.app_context():
        assert db.session.query(Follow).count() == 1
    client.post("/unfollow/bob")
    assert "数据库与课程" not in client.get("/followed").text


def test_scoped_replies_and_notifications(client, login, app):
    login(client, "bob")
    first = client.post("/post/1", data={"body": "到三层找找看"}, follow_redirects=True)
    assert "到三层找找看" in first.text
    for path in ["/post/2", "/lpost/1"]:
        assert (
            client.post(path, data={"body": "reply", "parent": "1"}).status_code == 400
        )
    assert (
        client.post("/post/1", data={"body": "reply", "parent": "missing"}).status_code
        == 400
    )
    alice = app.test_client()
    login(alice)
    assert "未读" in alice.get("/inbox").text
    assert alice.post("/inbox/read").status_code == 302
    assert "未读" not in alice.get("/inbox").text
    alice.post("/post/1", data={"body": "谢谢你！", "parent": "1"})
    assert "谢谢你！" in client.get("/inbox").text
    assert (
        client.post("/post/1", data={"body": "超过两级", "parent": "2"}).status_code
        == 400
    )
    with app.app_context():
        assert db.session.get(Comment, 2).parent_id == 1
        assert db.session.query(Comment).count() == 2


def test_database_requires_exactly_one_target(app):
    with app.app_context():
        for fields in ({}, {"post_id": 1, "lafpost_id": 1}):
            db.session.add(Comment(author_id=1, body="test", **fields))
            with pytest.raises(IntegrityError):
                db.session.commit()
            db.session.rollback()


def test_reply_jump_uses_parent_page(app, client):
    with app.app_context():
        db.session.add_all(
            Comment(author_id=1, post_id=1, body=f"楼层 {i}") for i in range(16)
        )
        db.session.flush()
        db.session.add(
            Comment(author_id=2, post_id=1, parent_id=16, body="第二页的子回复")
        )
        db.session.commit()
    assert client.get("/comment/17").location.endswith("/post/1?page=2#c-17")
    assert "第二页的子回复" in client.get("/comment/17", follow_redirects=True).text


def test_heat_uses_recent_visible_events_without_join_multiplication(app):
    with app.test_request_context():
        past = now() - timedelta(days=8)
        for uid in (2, 3, 4):
            db.session.add(PostLike(post_id=1, user_id=uid))
        for i in range(2):
            db.session.add(Comment(post_id=1, author_id=2, body=f"话题一 {i}"))
        for i in range(4):
            db.session.add(Comment(post_id=2, author_id=1, body=f"话题二 {i}"))
        db.session.add_all(
            [
                Comment(post_id=3, author_id=1, body="隐藏", disabled=True),
                Comment(post_id=3, author_id=1, body="旧回复", timestamp=past),
                PostLike(post_id=3, user_id=4, timestamp=past),
            ]
        )
        db.session.commit()
        # Post 2 has 8 points, post 1 has 7. An ungrouped join would reverse them.
        posts = db.session.scalars(hot(select(Post))).all()
        assert [p.id for p in posts] == [2, 1]
        prepare_posts(posts)
        assert (posts[1].n_likes, posts[1].n_comments) == (3, 2)
