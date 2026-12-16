"""Every post gets a larger picture for TVs, which comes and goes with the frame image."""

import io

import pytest
from PIL import Image

from streamscene.core import models, streams, tv


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setattr(streams, "RENDERED_DIR", tmp_path)
    return tmp_path


def photo():
    buffer = io.BytesIO()
    Image.effect_noise((1600, 1200), 80).convert("RGB").save(buffer, "JPEG")
    return buffer.getvalue()


def share(session, stream, **fields):
    post = streams.create_post(session, stream.id, stream.owner_id, "Hello", **fields)
    session.commit()
    return post


def test_both_sizes_are_made(session, sample_stream, folder):
    for fields in ({"content_type": "picture", "image_bytes": photo()}, {"background_name": "black.png"}):
        post = share(session, sample_stream, **fields)
        assert Image.open(post.processed_image_path).size == (800, 480)
        assert Image.open(tv.get_picture(post)).size == (1800, 1080)
    assert not list(folder.glob("*.part"))


def test_editing_and_deleting_leave_no_files_behind(session, sample_stream, folder):
    post = share(session, sample_stream, background_name="black.png")
    before = tv.get_picture(post)
    streams.update_post(session, post.id, "Changed")
    assert tv.get_picture(post) != before and len(list(folder.iterdir())) == 2
    streams.update_post(session, post.id, "Changed")  # same text, same file names
    assert len(list(folder.iterdir())) == 2
    streams.delete_post(session, post.id)
    assert not list(folder.iterdir())


def test_old_posts_are_cleaned_up_in_both_sizes(session, sample_stream, folder):
    sample_stream.max_history_items = 1
    for _ in range(2):
        share(session, sample_stream, background_name="black.png")
    assert len(list(folder.iterdir())) == 2


def test_a_failed_tv_picture_does_not_lose_the_post(session, sample_stream, folder, monkeypatch):
    def fail(*args):
        raise OSError("disk full")

    monkeypatch.setattr(streams, "render_tv_image", fail)
    post = share(session, sample_stream, background_name="black.png")
    assert tv.get_picture(post).name.endswith(".png")
    assert session.query(models.Post).count() == 1
