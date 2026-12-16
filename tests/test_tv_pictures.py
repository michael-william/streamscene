"""Every post gets a larger picture for TVs, which comes and goes with the frame image."""

import io

import pytest
from PIL import Image

from streamscene.core import models, streams, tv
from streamscene.core.image_renderer import hex_to_rgb, rgb_to_hex, shadow_color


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


def test_only_the_tv_picture_swaps_the_outline_for_a_shadow(session, sample_stream, folder):
    post = share(
        session, sample_stream, background_name="black.png", text_color="#FFFFFF", outline_color="#FF0000"
    )

    def has_red(path):
        pixels = Image.open(path).convert("RGB").resize((800, 480)).tobytes()
        return any(r > 150 and g < 80 and b < 80 for r, g, b in zip(pixels[::3], pixels[1::3], pixels[2::3]))

    assert has_red(post.processed_image_path)
    assert not has_red(tv.get_picture(post))


@pytest.mark.parametrize("text, shadow", [
    ("#FFFFFF", "#000000"), ("#FFFF00", "#000000"), ("#FF0000", "#000000"),
    ("#000000", "#ffffff"), ("#0000FF", "#ffffff"),
])
def test_shadow_contrasts_with_the_text(text, shadow):
    assert rgb_to_hex(shadow_color(hex_to_rgb(text))) == shadow
