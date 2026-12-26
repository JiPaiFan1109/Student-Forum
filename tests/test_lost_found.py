from io import BytesIO

import pytest
from PIL import Image

from app import db
from app.models import LAFPost

CONTACT = "private-marker@example.invalid"
FORM = {
    "title": "黑色水杯",
    "lorf": "found",
    "location": "体育场",
    "details": "杯底有姓名贴。",
    "contact": "recipient@example.invalid",
}


def picture():
    data = BytesIO()
    image = Image.new("RGB", (1600, 800), "#145dcb")
    image.save(data, format="PNG")
    data.seek(0)
    return data


def test_contact_visibility_changes_when_owner_resolves(app, client, login):
    assert CONTACT not in client.get("/lpost/1").text
    assert CONTACT not in client.get("/lost&found").text
    assert CONTACT not in client.get("/user/alice").text
    login(client, "pending")
    assert CONTACT not in client.get("/lpost/1").text
    reader = app.test_client()
    login(reader, "bob")
    assert CONTACT in reader.get("/lpost/1").text
    assert reader.post("/lpost/1/resolve", data={"active": "1"}).status_code == 403
    admin = app.test_client()
    login(admin, "admin")
    assert admin.post("/lpost/1/resolve", data={"active": "1"}).status_code == 403
    owner = app.test_client()
    login(owner)
    assert owner.post("/lpost/1/resolve", data={"active": "1"}).status_code == 302
    assert CONTACT not in reader.get("/lpost/1").text
    assert CONTACT not in admin.get("/lpost/1").text
    assert CONTACT in owner.get("/lpost/1").text
    assert "蓝色笔袋" not in reader.get("/lost&found").text
    assert "蓝色笔袋" in reader.get("/lost&found?status=resolved").text
    owner.post("/lpost/1/resolve", data={"active": "0"})
    assert CONTACT in reader.get("/lpost/1").text


def test_contact_is_not_a_public_search_key(client):
    assert "蓝色笔袋" not in client.get("/lost&found?status=all&q=private-marker").text
    assert "蓝色笔袋" in client.get("/lost&found?q=图书馆").text


def test_file_is_reencoded_and_served_by_record_id(client, login):
    login(client)
    response = client.post(
        "/lost/new", data={**FORM, "photo": (picture(), "camera.png")}
    )
    assert response.location.endswith("/lpost/2")
    image = client.get("/lpost/2/photo")
    assert image.content_type == "image/jpeg"
    with Image.open(BytesIO(image.data)) as photo:
        assert photo.size == (1440, 720)
        assert not photo.getexif()
    assert client.get("/lpost/1/photo").status_code == 404
    assert "黑色水杯" in client.get("/lost&found?kind=found").text
    assert "黑色水杯" not in client.get("/lost&found?kind=lost").text
    assert (
        client.post(
            "/edit-profile", data={"avatar": (picture(), "portrait.png")}
        ).status_code
        == 302
    )
    with Image.open(BytesIO(client.get("/avatar/1").data)) as avatar:
        assert avatar.size == (448, 224)


@pytest.mark.parametrize(
    "filename,content",
    [
        ("bad.png", b"not an image"),
        ("doc.txt", b"text"),
        ("big.jpg", b"a" * (4 * 1024 * 1024 + 1)),
    ],
)
def test_invalid_file_never_publishes(app, client, login, filename, content):
    login(client)
    response = client.post(
        "/lost/new", data={**FORM, "photo": (BytesIO(content), filename)}
    )
    assert response.status_code == 200 and "validation" in response.text
    with app.app_context():
        assert db.session.query(LAFPost).count() == 1


def test_oversized_form_and_missing_fields(app, client, login):
    login(client)
    assert (
        client.post(
            "/lost/new", data={"photo": (BytesIO(b"a" * 5 * 1024 * 1024), "file.jpg")}
        ).status_code
        == 413
    )
    assert client.post("/lost/new", data={**FORM, "contact": "   "}).status_code == 200
    assert client.post("/lost/new", data={**FORM, "lorf": "unknown"}).status_code == 200
    assert client.get("/lpost/1/resolve").status_code == 405
    assert client.post("/lpost/1/resolve", data={"active": "maybe"}).status_code == 400
    with app.app_context():
        assert db.session.query(LAFPost).count() == 1
