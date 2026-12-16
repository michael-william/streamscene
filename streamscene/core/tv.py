"""A stream on a TV's web browser, without signing in on the TV.

Each person can have one TV address. Opening it only asks to connect: the TV shows a
number, and nothing else until the owner allows that number on the Devices page. An
allowed TV holds a secret of its own that can only read this one feed. The database
keeps a hash of it, and removing the TV ends it.
"""

import hashlib
import os
import secrets
from datetime import timedelta
from pathlib import Path
from typing import List, Optional, Tuple
from uuid import UUID, uuid4

from sqlalchemy import or_
from sqlalchemy.orm import Session

from .models import Post, TvConnection, TvScreen, User, utc_now
from .streams import _default_stream_id, can_user_view_stream, get_stream_by_id, tv_image_path

CODE_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"  # no look-alikes: typed with a TV remote
CODE_LENGTH = 8
REQUEST_LIFETIME = timedelta(minutes=10)
SHORT_VISIT = timedelta(hours=24)
MAX_WAITING = 3

INTERVALS = (15, 30, 60, 300, 900, 3600)  # seconds per post
POST_COUNTS = (1, 5, 10, 20)


def get_screen(session: Session, user_id: UUID) -> Optional[TvScreen]:
    return session.query(TvScreen).filter(TvScreen.user_id == user_id).first()


def get_screen_by_code(session: Session, code: str) -> Optional[TvScreen]:
    return session.query(TvScreen).filter(TvScreen.code == code.lower()).first()


def _new_code() -> str:
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))


def create_screen(session: Session, user_id: UUID) -> TvScreen:
    """The person's TV address, made on first use."""
    # Locks the user so two clicks at once cannot both create one
    session.query(User).filter(User.id == user_id).with_for_update().one()
    screen = get_screen(session, user_id)
    if not screen:
        screen = TvScreen(
            user_id=user_id, code=_new_code(), stream_id=_default_stream_id(session, user_id, uuid4())
        )
        session.add(screen)
        session.flush()
    return screen


def replace_code(session: Session, screen: TvScreen) -> None:
    """New address. The old one stops working and every TV has to ask again."""
    session.query(TvConnection).filter(TvConnection.screen_id == screen.id).delete()
    screen.code = _new_code()
    session.flush()


def screen_url(screen: TvScreen) -> str:
    return f"{os.getenv('FRONTEND_URL', '').rstrip('/')}/tv/{screen.code}"


def update_screen(
    session: Session,
    screen: TvScreen,
    *,
    stream_id: Optional[UUID] = None,
    interval: Optional[int] = None,
    post_count: Optional[int] = None,
) -> None:
    """Change the given settings.

    Raises:
        PermissionError: If the owner may not view the stream
        ValueError: If a setting is not one of the choices
    """
    if stream_id is not None:
        if not can_user_view_stream(session, screen.user_id, stream_id):
            raise PermissionError("You don't have permission to view this stream")
        screen.stream_id = stream_id
    if interval is not None:
        if interval not in INTERVALS:
            raise ValueError("Choose one of the listed speeds")
        screen.interval = interval
    if post_count is not None:
        if post_count not in POST_COUNTS:
            raise ValueError("Choose one of the listed numbers of posts")
        screen.post_count = post_count
    session.flush()


# ----------------------------------------------------------------------------
# Connecting a TV
# ----------------------------------------------------------------------------


def _hash(token: str) -> str:
    # The token is 32 random bytes, so a plain hash is enough and can be looked up directly
    return hashlib.sha256(token.encode()).hexdigest()


def _current(query):
    """Leaves out requests nobody answered in time and visits that are over."""
    return query.filter(or_(TvConnection.expires_at.is_(None), TvConnection.expires_at > utc_now()))


def get_connections(session: Session, screen: TvScreen, allowed: bool) -> List[TvConnection]:
    """TVs that are connected, or the ones waiting for an answer. Oldest first."""
    query = session.query(TvConnection).filter(
        TvConnection.screen_id == screen.id,
        TvConnection.allowed_at.isnot(None) if allowed else TvConnection.allowed_at.is_(None),
    )
    return _current(query).order_by(TvConnection.created_at).all()


def find_connection(session: Session, screen: TvScreen, token: str) -> Optional[TvConnection]:
    """The connection this TV's secret belongs to, if it is still good for this screen."""
    if not token:
        return None
    return _current(
        session.query(TvConnection).filter(
            TvConnection.token_hash == _hash(token), TvConnection.screen_id == screen.id
        )
    ).first()


def request_connection(
    session: Session, screen: TvScreen, name: str
) -> Optional[Tuple[TvConnection, str]]:
    """Ask to connect a TV. Returns the request and the TV's secret, or None if too many wait."""
    # One at a time per screen, so the limit and the unique numbers hold
    session.query(TvScreen).filter(TvScreen.id == screen.id).with_for_update().one()
    session.query(TvConnection).filter(
        TvConnection.screen_id == screen.id, TvConnection.expires_at <= utc_now()
    ).delete()
    waiting = get_connections(session, screen, allowed=False)
    if len(waiting) >= MAX_WAITING:
        return None
    taken = {c.number for c in waiting}
    token = secrets.token_urlsafe(32)
    connection = TvConnection(
        screen_id=screen.id,
        token_hash=_hash(token),
        number=secrets.choice([n for n in range(10, 100) if n not in taken]),
        name=name[:50],
        expires_at=utc_now() + REQUEST_LIFETIME,
    )
    session.add(connection)
    session.flush()
    return connection, token


def allow_connection(session: Session, screen: TvScreen, connection_id: UUID, keep: bool) -> bool:
    """Let a waiting TV in, for good or for a day. The caller passes the owner's own screen."""
    connection = next(
        (c for c in get_connections(session, screen, allowed=False) if c.id == connection_id), None
    )
    if not connection:
        return False
    connection.allowed_at = utc_now()
    connection.expires_at = None if keep else utc_now() + SHORT_VISIT
    session.flush()
    return True


def remove_connection(session: Session, screen: TvScreen, connection_id: UUID) -> bool:
    """Refuse a waiting TV or disconnect an allowed one."""
    return bool(
        session.query(TvConnection)
        .filter(TvConnection.id == connection_id, TvConnection.screen_id == screen.id)
        .delete()
    )


# ----------------------------------------------------------------------------
# What an allowed TV shows
# ----------------------------------------------------------------------------


def get_feed(session: Session, screen: TvScreen) -> Tuple[List[Post], str]:
    """Newest posts first, and a message to show when there are none."""
    stream = get_stream_by_id(session, screen.stream_id) if screen.stream_id else None
    if not stream:
        return [], "Choose a stream for your TV on the Devices page."
    # Checked every time: the owner may have lost access since choosing this stream
    if not can_user_view_stream(session, screen.user_id, stream.id):
        return [], "This stream is no longer shared with you. Choose another on the Devices page."
    posts = (
        session.query(Post)
        .filter(Post.stream_id == stream.id, Post.processed_image_path.isnot(None))
        .order_by(Post.created_at.desc())
        .limit(screen.post_count)
        .all()
    )
    posts = [p for p in posts if Path(p.processed_image_path).is_file()]
    return posts, "" if posts else f"No posts in {stream.name} yet."


def get_picture(post: Post) -> Path:
    """The larger picture, or the frame image for posts from before there was one."""
    larger = tv_image_path(post.processed_image_path)
    return larger if larger.is_file() else Path(post.processed_image_path)
