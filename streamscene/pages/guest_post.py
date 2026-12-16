"""Posting page for someone with a personal link and no account (core/invites.py)."""

import reflex as rx

from streamscene.components.layout import page, page_title
from streamscene.core.database import get_db_session
from streamscene.core.invites import read_invite
from .stream_posts import post_composer


class GuestPostState(rx.State):
    """Who the link belongs to. Posting checks the link again (PostCreationState)."""

    token: str = ""
    stream_name: str = ""
    guest_name: str = ""
    is_checked: bool = False

    def on_load(self):
        params = self.router.url.query_parameters or {}
        self.token = params.get("k", "")
        self.stream_name = self.guest_name = ""
        with get_db_session() as session:
            if invite := read_invite(session, self.token):
                self.stream_name = invite.stream.name
                self.guest_name = invite.user.name
        self.is_checked = True


def guest_post_page() -> rx.Component:
    form = page(
        page_title(
            rx.fragment("Post to ", GuestPostState.stream_name),
            rx.fragment("Posting as ", GuestPostState.guest_name),
        ),
        post_composer(invite_token=GuestPostState.token),
        style={"maxWidth": "620px"},
    )
    dead_link = page(
        page_title("This link doesn't work", "Ask the person who sent it to you for a new one."),
        style={"maxWidth": "620px"},
    )
    return rx.box(
        rx.el.header(
            rx.box(rx.image(src="/brand/eyes.svg", alt=""), "StreamScene", class_name="ss-brand"),
            class_name="ss-header ss-header-always",
        ),
        rx.el.main(
            rx.cond(GuestPostState.is_checked, rx.cond(GuestPostState.guest_name, form, dead_link)),
        ),
        on_mount=GuestPostState.on_load,
    )
