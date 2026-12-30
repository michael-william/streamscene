"""A TV shows a feed only after its owner allows it, and only while it is allowed."""

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from streamscene.api import api
from streamscene.api.dependencies import get_db
from streamscene.core import models, streams, tv


@pytest.fixture
def engine():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    models.Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def new_tv(session, monkeypatch):
    """Makes browsers that share nothing with each other."""
    monkeypatch.setenv("FRONTEND_URL", "http://testserver")
    factory = sessionmaker(bind=session.get_bind())

    def db():
        s = factory()
        try:
            yield s
        finally:
            s.close()

    api.dependency_overrides[get_db] = db
    yield lambda: TestClient(api, headers={"User-Agent": "Tizen 6.5"}, follow_redirects=False)
    api.dependency_overrides.clear()


@pytest.fixture
def screen(session, sample_user, sample_stream):
    screen = tv.create_screen(session, sample_user.id)
    session.commit()
    return screen


@pytest.fixture
def post(session, sample_stream, tmp_path):
    return add_post(session, sample_stream, tmp_path)


def add_post(session, stream, folder):
    picture = folder / f"{uuid4()}.png"
    picture.write_bytes(b"picture")
    post = models.Post(stream_id=stream.id, author_id=stream.owner_id, processed_image_path=str(picture))
    session.add(post)
    session.commit()
    return post


def allow(session, screen, number, keep=True):
    session.expire_all()
    waiting = tv.get_connections(session, screen, allowed=False)
    match = next(c for c in waiting if c.number == number)
    assert tv.allow_connection(session, screen, match.id, keep)
    session.commit()
    return match


def test_screen_is_made_once_with_a_stream(session, sample_user, sample_stream, screen):
    assert tv.create_screen(session, sample_user.id).id == screen.id
    assert screen.stream_id == sample_stream.id
    assert len(screen.code) == tv.CODE_LENGTH


def test_nothing_is_shown_before_the_owner_allows_it(session, new_tv, screen, post):
    client, url = new_tv(), f"/tv/{screen.code}"
    assert client.get(url).status_code == 200
    assert client.get(f"{url}/feed").status_code == 401
    asked = client.post(f"{url}/connect")
    number = asked.json()["number"]
    assert asked.json()["status"] == "waiting"
    cookie = asked.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and f"path={url}" in cookie
    assert client.post(f"{url}/connect").json()["number"] == number  # reloading keeps the request
    assert client.get(f"{url}/feed").status_code == 401
    assert client.get(f"{url}/image/{post.id}").status_code == 401

    assert allow(session, screen, number).name == "Samsung TV"
    assert client.post(f"{url}/connect").json() == {"status": "allowed"}
    assert [p["id"] for p in client.get(f"{url}/feed").json()["posts"]] == [str(post.id)]
    picture = client.get(f"{url}/image/{post.id}")
    assert picture.content == b"picture"
    assert picture.headers["cache-control"] == "private, no-store"
    # Allowing one TV lets in no other, even with the same address
    assert new_tv().get(f"{url}/feed").status_code == 401


def test_removed_and_expired_tvs_are_cut_off(session, new_tv, screen, post):
    url = f"/tv/{screen.code}"
    kept, visit = new_tv(), new_tv()
    kept_row = allow(session, screen, kept.post(f"{url}/connect").json()["number"])
    visit_row = allow(session, screen, visit.post(f"{url}/connect").json()["number"], keep=False)
    assert kept_row.expires_at is None and visit_row.expires_at is not None
    assert visit.get(f"{url}/feed").status_code == 200

    visit_row.expires_at = models.utc_now() - tv.SHORT_VISIT
    assert tv.remove_connection(session, screen, kept_row.id)
    session.commit()
    for client in (kept, visit):
        assert client.get(f"{url}/feed").status_code == 401
        assert client.get(f"{url}/image/{post.id}").status_code == 401


def test_old_requests_cannot_be_allowed(session, screen):
    connection, _ = tv.request_connection(session, screen, "TV")
    connection.expires_at = models.utc_now() - tv.REQUEST_LIFETIME
    session.flush()
    assert not tv.allow_connection(session, screen, connection.id, keep=True)


def test_only_a_few_requests_wait_at_once(session, new_tv, screen):
    url = f"/tv/{screen.code}/connect"
    numbers = {new_tv().post(url).json()["number"] for _ in range(tv.MAX_WAITING)}
    assert len(numbers) == tv.MAX_WAITING
    assert new_tv().post(url).json() == {"status": "busy"}


def test_other_people_cannot_answer_for_you(session, screen, sample_user2):
    connection, _ = tv.request_connection(session, screen, "TV")
    theirs = tv.create_screen(session, sample_user2.id)
    assert not tv.allow_connection(session, theirs, connection.id, keep=True)
    assert not tv.remove_connection(session, theirs, connection.id)


def test_a_tv_only_reaches_posts_in_its_own_feed(session, new_tv, screen, post, sample_user2, tmp_path):
    url = f"/tv/{screen.code}"
    other = models.Stream(owner_id=sample_user2.id, name="Other", slug="other")
    session.add(other)
    session.commit()
    secret = add_post(session, other, tmp_path)
    client = new_tv()
    allow(session, screen, client.post(f"{url}/connect").json()["number"])
    assert client.get(f"{url}/image/{secret.id}").status_code == 404
    with pytest.raises(PermissionError):
        tv.update_screen(session, screen, stream_id=other.id)

    # Choosing a shared stream works until the sharing ends
    streams.subscribe_to_stream(session, screen.user_id, other.id)
    tv.update_screen(session, screen, stream_id=other.id)
    session.commit()
    assert client.get(f"{url}/image/{secret.id}").status_code == 200
    streams.unsubscribe_from_stream(session, screen.user_id, other.id)
    session.commit()
    assert client.get(f"{url}/image/{secret.id}").status_code == 404
    assert client.get(f"{url}/feed").json()["posts"] == []


def test_new_address_disconnects_everything(session, new_tv, screen):
    old = f"/tv/{screen.code}"
    client = new_tv()
    allow(session, screen, client.post(f"{old}/connect").json()["number"])
    tv.replace_code(session, screen)
    session.commit()
    assert client.get(old).status_code == 404
    assert client.get(f"{old}/feed").status_code == 404
    assert client.get(f"/tv/{screen.code}/feed").status_code == 401


def test_settings_are_limited_to_the_choices(session, screen):
    tv.update_screen(session, screen, interval=15, post_count=1)
    assert (screen.interval, screen.post_count) == (15, 1)
    for bad in ({"interval": 1}, {"post_count": 500}):
        with pytest.raises(ValueError):
            tv.update_screen(session, screen, **bad)


def test_address_moves_to_https_and_lower_case(new_tv, screen, monkeypatch):
    client = new_tv()
    assert client.get(f"/tv/{screen.code.upper()}").headers["location"].endswith(f"/tv/{screen.code}")
    monkeypatch.setenv("FRONTEND_URL", "https://example.test")
    moved = client.get(f"/tv/{screen.code}", headers={"X-Forwarded-Proto": "http"})
    assert moved.headers["location"] == f"https://example.test/tv/{screen.code}"
    assert "secure" in client.post(f"/tv/{screen.code}/connect").headers["set-cookie"].lower()


def test_chromecast_pages(new_tv, screen):
    client = new_tv()
    receiver = client.get("/tv/cast/receiver")
    assert receiver.status_code == 200 and "CastReceiverContext" in receiver.text
    assert client.get(f"/tv/{screen.code}/cast").status_code == 200
    assert client.get("/tv/nosuchcode/cast").status_code == 404
    # The receiver shows the TV page in a frame of the same site, and only that
    assert "frame-ancestors 'self'" in client.get(f"/tv/{screen.code}").headers["content-security-policy"]


def test_the_apple_tv_app_is_recognised(session, new_tv, screen):
    new_tv().post(f"/tv/{screen.code}/connect", headers={"User-Agent": "StreamScene/1.0 (Apple TV)"})
    assert tv.get_connections(session, screen, allowed=False)[0].name == "Apple TV"
