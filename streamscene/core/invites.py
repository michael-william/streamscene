"""Posting links: let someone post to one stream without an account.

Each link belongs to one named person. They get a User of their own, so posts carry
their name, and an ordinary subscription, which is what allows posting. The link only
opens the posting page; it never signs anyone in.

The token in the link is the invite id plus a signature, so the database holds nothing
that could be used to post, and the owner can copy the same link again later.
"""

import os
import uuid
from typing import List, Optional
from urllib.parse import quote
from uuid import UUID

from sqlalchemy.orm import Session, joinedload

from .models import StreamInvite, User, utc_now
from .signing import is_signed, sign
from .streams import get_subscription, subscribe_to_stream

MAX_NAME = 50

_INVITE = "invite"


def create_invite(session: Session, stream_id: UUID, name: str) -> StreamInvite:
    """Create a posting link for a person. The caller checks who owns the stream.

    Raises:
        ValueError: If the name is empty, too long or already has a link
    """
    name = name.strip()
    if not name:
        raise ValueError("Enter a name")
    if len(name) > MAX_NAME:
        raise ValueError(f"Names can be up to {MAX_NAME} characters")
    if any(i.user.name.lower() == name.lower() for i in get_active_invites(session, stream_id)):
        raise ValueError(f"{name} already has a link")

    invite_id = uuid.uuid4()
    # Not an Authentik id, which never has this prefix: nobody can sign in as this user
    user = User(authentik_user_id=f"invite:{invite_id}", name=name)
    session.add(user)
    session.flush()
    subscribe_to_stream(session, user.id, stream_id)
    invite = StreamInvite(id=invite_id, stream_id=stream_id, user_id=user.id)
    session.add(invite)
    session.flush()
    return invite


def get_active_invites(session: Session, stream_id: UUID) -> List[StreamInvite]:
    """Working links for a stream, oldest first."""
    return (
        session.query(StreamInvite)
        .options(joinedload(StreamInvite.user))
        .filter(StreamInvite.stream_id == stream_id, StreamInvite.revoked_at.is_(None))
        .order_by(StreamInvite.created_at)
        .all()
    )


def revoke_invite(session: Session, stream_id: UUID, invite_id: UUID) -> bool:
    """Turn a link off for good. Posts already made stay, with the person's name."""
    invite = (
        session.query(StreamInvite)
        .filter(StreamInvite.id == invite_id, StreamInvite.stream_id == stream_id)
        .first()
    )
    if not invite or invite.revoked_at:
        return False
    invite.revoked_at = utc_now()
    subscription = get_subscription(session, invite.user_id, stream_id)
    if subscription:
        session.delete(subscription)
    session.flush()
    return True


def invite_token(invite: StreamInvite) -> str:
    return f"{invite.id}.{sign(_INVITE, str(invite.id))}"


def invite_link(invite: StreamInvite) -> str:
    """Full address to send to the person."""
    base = os.getenv("FRONTEND_URL", "").rstrip("/")
    return f"{base}/post?k={invite_token(invite)}"


def invite_text_link(invite: StreamInvite, stream_name: str) -> str:
    """Opens the phone's messages app with the link filled in."""
    body = f"Post to {stream_name} on StreamScene: {invite_link(invite)}"
    return f"sms:?&body={quote(body, safe='')}"


def read_invite(session: Session, token: str) -> Optional[StreamInvite]:
    """The invite a link belongs to, or None if it is wrong or turned off."""
    try:
        invite_id, signature = token.split(".")
        if not is_signed(_INVITE, invite_id, signature):
            return None
        return (
            session.query(StreamInvite)
            .filter(StreamInvite.id == UUID(invite_id), StreamInvite.revoked_at.is_(None))
            .first()
        )
    except (ValueError, AttributeError):
        return None
