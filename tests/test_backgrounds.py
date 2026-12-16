"""The post form must start on a background that exists."""

from contextlib import nullcontext

import streamscene.components.post_creator  # noqa: F401  first, or the state import is circular
from streamscene.core import streams
from streamscene.core.backgrounds import create_background, get_background_path, offered_or_first
from streamscene.state import post_creation_state
from streamscene.state.post_creation_state import PostCreationState


def test_untouched_form_starts_on_an_existing_background(session, monkeypatch):
    create_background(session, "black.png", "Black", sort_order=2)
    create_background(session, "bamboo.png", "Bamboo", sort_order=1)
    monkeypatch.setattr(post_creation_state, "get_db_session", lambda: nullcontext(session))
    state = PostCreationState(_reflex_internal_init=True)
    list(state.load_backgrounds())
    assert state.error_message == ""
    assert state.selected_background == "bamboo.png"
    assert get_background_path(state.selected_background).is_file()


def test_first_background_is_taken_when_none_is_chosen():
    assert offered_or_first("", ["bamboo.png", "black.png"]) == "bamboo.png"


def test_chosen_background_is_kept():
    assert offered_or_first("black.png", ["bamboo.png", "black.png"]) == "black.png"


def test_background_no_longer_on_offer_is_replaced():
    assert offered_or_first("white.png", ["bamboo.png", "black.png"]) == "bamboo.png"


def test_nothing_on_offer():
    assert offered_or_first("white.png", []) == ""


def test_old_posts_on_white_can_still_be_drawn(session, sample_user, tmp_path, monkeypatch):
    assert get_background_path("white.png").is_file()
    monkeypatch.setattr(streams, "RENDERED_DIR", tmp_path)
    stream = streams.create_stream(session, owner_id=sample_user.id, name="Family")
    post = streams.create_post(
        session=session, stream_id=stream.id, author_id=sample_user.id,
        text_content="Before", content_type="meme", background_name="white.png",
    )
    streams.update_post(session, post.id, "After")
    assert post.text_content == "After"
