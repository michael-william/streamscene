"""Invite dialog on a stream's page, for its owner."""

from uuid import UUID

import reflex as rx

from streamscene.components.layout import messages
from streamscene.core import invites
from streamscene.core.auth import is_stream_owner
from streamscene.core.database import get_db_session
from streamscene.core.streams import get_stream_by_id
from streamscene.pages.base_state import BaseState


class InviteState(BaseState):
    """Posting links for one stream. Every handler checks the owner: the browser
    chooses the stream id."""

    is_open: bool = False
    stream_id: str = ""
    name: str = ""
    links: list[dict[str, str]] = []
    revoking_id: str = ""  # row asking "turn off?"
    copied_id: str = ""
    error: str = ""

    @rx.event
    def set_name(self, value: str):
        self.name = value

    @rx.event
    def set_open(self, is_open: bool):
        self.is_open = is_open

    @rx.event
    def open_for(self, stream_id: str):
        self.stream_id = stream_id
        self.name = self.error = self.revoking_id = self.copied_id = ""
        self.links = []
        self.is_open = True
        self._change(lambda session, stream_uuid: None)

    @rx.event
    def create(self, _form: dict):
        if self._change(lambda session, stream_uuid: invites.create_invite(session, stream_uuid, self.name)):
            self.name = ""

    @rx.event
    def ask_revoke(self, invite_id: str):
        self.revoking_id = invite_id

    @rx.event
    def revoke(self, invite_id: str):
        self._change(lambda session, stream_uuid: invites.revoke_invite(session, stream_uuid, UUID(invite_id)))
        self.revoking_id = ""

    @rx.event
    def copy(self, invite_id: str, link: str):
        self.copied_id = invite_id
        return rx.set_clipboard(link)

    def _change(self, action) -> bool:
        """Run action as the stream's owner, then reload the list."""
        self.error = ""
        try:
            with get_db_session() as session:
                stream_uuid = UUID(self.stream_id)
                if not self.user_id or not is_stream_owner(session, UUID(self.user_id), stream_uuid):
                    self.error = "Only the owner can invite people to this stream"
                    self.links = []
                    return False
                action(session, stream_uuid)
                stream = get_stream_by_id(session, stream_uuid)
                self.links = [
                    {
                        "id": str(invite.id),
                        "name": invite.user.name,
                        "link": invites.invite_link(invite),
                        "sms": invites.invite_text_link(invite, stream.name),
                    }
                    for invite in invites.get_active_invites(session, stream_uuid)
                ]
            return True
        except ValueError as e:
            self.error = str(e)
            return False


def _link_row(invite: dict) -> rx.Component:
    return rx.box(
        rx.box(
            rx.box(invite["name"], class_name="ss-row-name"),
            rx.input(value=invite["link"], read_only=True, size="2", width="100%", margin_top="6px",
                     aria_label=rx.Var.create("Link for ") + invite["name"]),
            width="100%",
        ),
        rx.cond(
            InviteState.revoking_id == invite["id"],
            rx.box(
                rx.text("Turn this link off? It can't be turned back on.", size="2", width="100%"),
                rx.button("Turn off", color_scheme="red", variant="soft", size="2",
                          on_click=InviteState.revoke(invite["id"])),
                rx.button("Keep", color_scheme="gray", variant="soft", size="2",
                          on_click=InviteState.ask_revoke("")),
                class_name="ss-invite-actions",
            ),
            rx.box(
                rx.link(rx.button(rx.icon("message_circle", size=16), "Text it", size="2"),
                        href=invite["sms"], class_name="ss-mobile-only"),
                rx.button(
                    rx.cond(InviteState.copied_id == invite["id"], rx.icon("check", size=16), rx.icon("copy", size=16)),
                    rx.cond(InviteState.copied_id == invite["id"], "Copied", "Copy link"),
                    variant="soft", size="2", on_click=InviteState.copy(invite["id"], invite["link"]),
                ),
                rx.button("Turn off", variant="soft", color_scheme="red", size="2",
                          on_click=InviteState.ask_revoke(invite["id"])),
                class_name="ss-invite-actions",
            ),
        ),
        class_name="ss-invite",
    )


def invite_button(stream_id) -> rx.Component:
    """Button and dialog. Show it to the stream's owner only."""
    return rx.fragment(
        rx.button(rx.icon("user_plus", size=18), "Invite", variant="soft", size="3",
                  on_click=InviteState.open_for(stream_id),
                  on_mount=InviteState.set_open(False)),  # state outlives a page reload
        rx.dialog.root(
            rx.dialog.content(
                rx.vstack(
                    rx.dialog.title("Invite someone to post", margin="0"),
                    rx.dialog.description(
                        "They get their own link and don't need an account. Anyone who has the link "
                        "can post as them, so send it only to that person."
                    ),
                    messages(InviteState.error),
                    rx.form(
                        rx.hstack(
                            rx.input(value=InviteState.name, on_change=InviteState.set_name, placeholder="Mom",
                                     aria_label="Name", max_length=50, size="3", flex="1", min_width="0"),
                            rx.button("Create link", type="submit", size="3"),
                            width="100%",
                        ),
                        on_submit=InviteState.create,
                        width="100%",
                    ),
                    rx.cond(
                        InviteState.links.length() > 0,
                        rx.box(rx.foreach(InviteState.links, _link_row), width="100%"),
                    ),
                    rx.dialog.close(rx.button("Done", variant="soft", color_scheme="gray", size="3")),
                    spacing="4", width="100%", align="stretch",
                ),
                max_width="520px",
            ),
            open=InviteState.is_open,
            on_open_change=InviteState.set_open,
        ),
    )
