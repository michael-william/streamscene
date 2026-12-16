"""Who the server believes is signed in, and what they are allowed to change."""

import io
from uuid import uuid4

import pytest
from PIL import Image

from streamscene.core import models, signing, streams, uploads


@pytest.fixture(autouse=True)
def secret_key(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "test-secret")


def test_session_token_round_trip():
    user_id = uuid4()
    assert signing.read_session_token(signing.create_session_token(user_id)) == str(user_id)


def test_session_token_rejects_bare_user_id_and_junk():
    for token in ("", str(uuid4()), "a.b.c", f"{uuid4()}.9999999999.", f"{uuid4()}.9999999999.é"):
        assert signing.read_session_token(token) == ""


def test_session_token_rejects_changes():
    _, expires, signature = signing.create_session_token(uuid4()).split(".")
    assert signing.read_session_token(f"{uuid4()}.{expires}.{signature}") == ""
    user_id, expires, signature = signing.create_session_token(uuid4()).split(".")
    assert signing.read_session_token(f"{user_id}.{int(expires) + 1}.{signature}") == ""


def test_session_token_expires():
    token = signing.create_session_token(uuid4(), now=1000)
    assert signing.read_session_token(token, now=1000 + signing.SESSION_MAX_AGE - 1)
    assert signing.read_session_token(token, now=1000 + signing.SESSION_MAX_AGE) == ""


def test_session_token_needs_the_same_secret(monkeypatch):
    token = signing.create_session_token(uuid4())
    monkeypatch.setenv("SECRET_KEY", "another-secret")
    assert signing.read_session_token(token) == ""
    monkeypatch.delenv("SECRET_KEY")
    with pytest.raises(RuntimeError):
        signing.create_session_token(uuid4())


def test_only_members_can_post(session, sample_stream, sample_user2):
    sample_stream.is_public = True  # being able to see a stream is not enough
    session.commit()
    with pytest.raises(PermissionError):
        streams.create_post(session, sample_stream.id, sample_user2.id, "hello")
    assert session.query(models.Post).count() == 0

    streams.subscribe_to_stream(session, sample_user2.id, sample_stream.id)
    assert streams.can_user_post_to_stream(session, sample_user2.id, sample_stream.id)


def test_only_the_owner_manages_a_device(session, sample_user, sample_user2):
    device, _ = streams.register_device(session, uuid4(), sample_user.id)
    assert streams.can_user_manage_device(session, sample_user.id, device.id)
    assert not streams.can_user_manage_device(session, sample_user2.id, device.id)
    assert not streams.can_user_manage_device(session, sample_user.id, uuid4())


def test_photo_names():
    assert uploads.is_photo_name(f"{uuid4()}.jpg")
    for name in ("", "a.jpg", "../.env", f"../{uuid4()}.jpg", f"{uuid4()}.html", f"{uuid4()}.jpg\n"):
        assert not uploads.is_photo_name(name)


def test_photo_extension_comes_from_the_contents():
    buffer = io.BytesIO()
    Image.new("RGB", (4, 4)).save(buffer, format="PNG")
    assert uploads.photo_extension(buffer.getvalue()) == ".png"
    assert uploads.photo_extension(b"<script>alert(1)</script>") is None


def test_delete_photo_removes_both_copies(tmp_path, monkeypatch):
    build, public = tmp_path / "build", tmp_path / "public"
    monkeypatch.setattr(uploads, "WEB_BUILD_DIR", build)
    monkeypatch.setattr(uploads, "WEB_PUBLIC_DIR", public)
    name = f"{uuid4()}.jpg"
    for folder in (build, public):
        (folder / "uploads").mkdir(parents=True)
        (folder / "uploads" / name).write_bytes(b"x")
        (folder / "secret").write_bytes(b"x")
    uploads.delete_photo(name)
    uploads.delete_photo("../secret")
    for folder in (build, public):
        assert not (folder / "uploads" / name).exists()
        assert (folder / "secret").exists()


def test_device_stops_showing_a_stream_its_owner_lost(session, sample_stream, sample_user2):
    sample_stream.is_public = False
    device, _ = streams.register_device(session, uuid4(), sample_user2.id)
    device.current_stream_id = sample_stream.id
    streams.subscribe_to_stream(session, sample_user2.id, sample_stream.id)
    post = models.Post(
        stream_id=sample_stream.id, author_id=sample_stream.owner_id, text_content="private"
    )
    session.add(post)
    session.commit()

    for rotation in (False, True):
        device.rotation_enabled = rotation
        assert streams.get_device_content(session, device.id)["text_content"] == "private"

    streams.unsubscribe_from_stream(session, sample_user2.id, sample_stream.id)
    for rotation in (False, True):
        device.rotation_enabled = rotation
        content = streams.get_device_content(session, device.id)
        assert not content["has_content"]
        assert "private" not in str(content)
        assert content["stream_name"] == "System"


def test_other_websites_cannot_call_the_server(monkeypatch):
    import runpy

    from streamscene.api import api

    assert not api.user_middleware  # an extra CORS rule here would widen the one below
    monkeypatch.delenv("ALLOWED_ORIGINS", raising=False)
    config = runpy.run_path("rxconfig.py")["config"]
    assert set(config.cors_allowed_origins) == {
        "https://streamscene.dataandstories.com",
        "http://streamscene.dataandstories.com",
    }
