"""Personal posting links."""

import pytest

from streamscene.core import invites, models, signing, streams


@pytest.fixture(autouse=True)
def environment(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "test-secret")
    monkeypatch.setenv("FRONTEND_URL", "https://example.com/")


def test_link_allows_posting_to_its_stream_only(session, sample_stream, sample_user):
    other = streams.create_stream(session, sample_user.id, "Other")
    invite = invites.create_invite(session, sample_stream.id, " Mom ")
    assert invite.user.name == "Mom"
    assert streams.can_user_post_to_stream(session, invite.user_id, sample_stream.id)
    assert not streams.can_user_post_to_stream(session, invite.user_id, other.id)


def test_link_round_trip(session, sample_stream):
    invite = invites.create_invite(session, sample_stream.id, "Mom")
    base, token = invites.invite_link(invite).split("?k=")
    assert base == "https://example.com/post"
    assert invites.read_invite(session, token).id == invite.id
    # A posting link must never work as a sign-in
    assert signing.read_session_token(token) == ""


def test_bad_tokens(session, sample_stream):
    mom = invites.create_invite(session, sample_stream.id, "Mom")
    dad = invites.create_invite(session, sample_stream.id, "Dad")
    signature = invites.invite_token(mom).split(".")[1]
    for token in ("", str(mom.id), f"{mom.id}.", f"{dad.id}.{signature}", "x.y.z"):
        assert invites.read_invite(session, token) is None


def test_turning_one_link_off(session, sample_stream):
    mom = invites.create_invite(session, sample_stream.id, "Mom")
    dad = invites.create_invite(session, sample_stream.id, "Dad")
    token = invites.invite_token(mom)
    assert invites.revoke_invite(session, sample_stream.id, mom.id)
    assert invites.read_invite(session, token) is None
    assert not streams.can_user_post_to_stream(session, mom.user_id, sample_stream.id)
    assert session.get(models.User, mom.user_id) is not None  # her posts keep their author
    assert [i.user.name for i in invites.get_active_invites(session, sample_stream.id)] == ["Dad"]
    assert invites.read_invite(session, invites.invite_token(dad))
    invites.create_invite(session, sample_stream.id, "Mom")  # the name is free again


def test_links_belong_to_their_stream(session, sample_stream, sample_user):
    other = streams.create_stream(session, sample_user.id, "Other")
    invite = invites.create_invite(session, sample_stream.id, "Mom")
    assert not invites.revoke_invite(session, other.id, invite.id)


def test_names(session, sample_stream):
    invites.create_invite(session, sample_stream.id, "Mom")
    for name in ("", "  ", "x" * 51, "mom"):
        with pytest.raises(ValueError):
            invites.create_invite(session, sample_stream.id, name)
