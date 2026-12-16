"""Editing a post must never lose the rendered image, which may be the only copy."""

import pytest

from streamscene.core import models, streams


@pytest.fixture
def make_post(session, sample_user, tmp_path, monkeypatch):
    monkeypatch.setattr(streams, "RENDERED_DIR", tmp_path)
    stream = streams.create_stream(session, owner_id=sample_user.id, name="Family")

    def _make(**fields):
        render = tmp_path / "old.png"
        render.write_bytes(b"the only copy")
        post = models.Post(
            stream_id=stream.id, author_id=sample_user.id, text_content="Before",
            processed_image_path=str(render), **fields,
        )
        session.add(post)
        session.commit()
        return post, render

    return _make


def test_picture_without_source_keeps_its_image_and_text(session, make_post):
    post, render = make_post(content_type="picture")
    with pytest.raises(ValueError):
        streams.update_post(session, post.id, "After")
    assert render.read_bytes() == b"the only copy"
    assert post.text_content == "Before"


def test_failed_render_keeps_the_old_image(session, make_post):
    post, render = make_post(content_type="meme", background_name="does-not-exist.png")
    with pytest.raises(Exception):
        streams.update_post(session, post.id, "After")
    assert render.exists()


def test_meme_edit_replaces_the_image(session, make_post):
    post, render = make_post(content_type="meme", background_name="black.png")
    streams.update_post(session, post.id, "After")
    assert post.processed_image_path != str(render)
    assert not render.exists()
