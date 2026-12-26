from datetime import timedelta

import pytest
from sqlalchemy import select
from werkzeug.security import generate_password_hash

from app import create_app, db
from app.models import LAFPost, Post, Role, User, now

TEST_PASSWORD = "local-example-passphrase"


@pytest.fixture(scope="session")
def password_hash():
    return generate_password_hash(TEST_PASSWORD)


@pytest.fixture(scope="session")
def data_dir(tmp_path_factory):
    return str(tmp_path_factory.mktemp("campus"))


@pytest.fixture
def app(data_dir, password_hash):
    app = create_app("testing", {"INSTANCE_PATH": data_dir})
    with app.app_context():
        roles = {r.name: r for r in db.session.scalars(select(Role))}
        for name, role in [
            ("alice", "User"),
            ("bob", "User"),
            ("admin", "Administrator"),
            ("moderator", "Moderator"),
            ("pending", "User"),
        ]:
            db.session.add(
                User(
                    email=name + "@example.com",
                    username=name,
                    role=roles[role],
                    password_hash=password_hash,
                    confirmed=name != "pending",
                )
            )
        db.session.flush()
        db.session.add_all(
            [
                Post(
                    title="图书馆自习",
                    body="图书馆三层有**插座**。",
                    category_id=9,
                    author_id=1,
                ),
                Post(title="数据库与课程", body="SQL 语句", category_id=7, author_id=2),
                Post(
                    title="校园地图",
                    body="一起去图书馆",
                    category_id=9,
                    author_id=1,
                    timestamp=now() - timedelta(days=9),
                ),
                LAFPost(
                    title="蓝色笔袋",
                    details="笔袋内有两支笔",
                    lorf="lost",
                    location="图书馆",
                    contact="private-marker@example.invalid",
                    author_id=1,
                ),
            ]
        )
        db.session.commit()
    yield app
    with app.app_context():
        db.session.remove()
        db.engine.dispose()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def login():
    def authenticate(client, name="alice", target=""):
        result = client.post(
            "/auth/login" + target,
            data={"email": name + "@example.com", "password": TEST_PASSWORD},
        )
        assert result.status_code == 302
        return result

    return authenticate
