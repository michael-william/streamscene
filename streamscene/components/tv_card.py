"""The TV card on the Devices page: the address, what it shows, and which TVs may show it."""

from typing import List
from uuid import UUID

import reflex as rx
from pydantic import BaseModel

from streamscene.core import streams as stream_ops
from streamscene.core import tv
from streamscene.core.database import get_db_session
from streamscene.components.layout import messages
from streamscene.pages.base_state import BaseState

SPEEDS = {15: "15 seconds", 30: "30 seconds", 60: "1 minute", 300: "5 minutes", 900: "15 minutes", 3600: "1 hour"}
COUNTS = {1: "Latest post only", 5: "Last 5 posts", 10: "Last 10 posts", 20: "Last 20 posts"}


class TvInfo(BaseModel):
    """One TV, waiting or connected."""
    id: str
    name: str
    number: int
    last_seen: str = ""
    until: str = ""


class TvStreamOption(BaseModel):
    id: str
    name: str


class TvState(BaseState):
    """Every handler looks up the signed-in person's own screen, so ids sent by the
    browser can only ever reach their own TVs."""

    is_ready: bool = False
    address: str = ""  # Empty until set up
    stream_id: str = ""
    interval: str = "30"
    post_count: str = "10"
    waiting: List[TvInfo] = []
    connected: List[TvInfo] = []
    stream_options: List[TvStreamOption] = []
    error: str = ""
    confirm_open: bool = False

    def _screen(self, session):
        return tv.get_screen(session, UUID(self.user_id)) if self.user_id else None

    def _show(self, session, screen):
        self.address = tv.screen_url(screen).split("://", 1)[-1]
        self.stream_id = str(screen.stream_id or "")
        self.interval = str(screen.interval)
        self.post_count = str(screen.post_count)
        self._show_tvs(session, screen)

    def _show_tvs(self, session, screen):
        def info(c):
            return TvInfo(
                id=str(c.id), name=c.name, number=c.number,
                last_seen=c.last_seen.isoformat() if c.last_seen else "",
                until=c.expires_at.isoformat() if c.expires_at else "",
            )
        self.waiting = [info(c) for c in tv.get_connections(session, screen, allowed=False)]
        self.connected = [info(c) for c in tv.get_connections(session, screen, allowed=True)]

    @rx.event
    def load(self):
        if not self.user_id:
            return
        self.error = ""
        with get_db_session() as session:
            user_id = UUID(self.user_id)
            streams = {
                str(s.id): s.name
                for s in stream_ops.get_user_streams(session, user_id)
                + stream_ops.get_subscribed_streams(session, user_id)
            }
            self.stream_options = [
                TvStreamOption(id=i, name=n) for i, n in sorted(streams.items(), key=lambda x: x[1].lower())
            ]
            if screen := self._screen(session):
                self._show(session, screen)
            else:
                self.address = ""
        self.is_ready = True

    @rx.event
    def check(self, _: str = ""):
        """Runs every few seconds while the page is open, so a waiting TV appears by itself."""
        with get_db_session() as session:
            if screen := self._screen(session):
                self._show_tvs(session, screen)

    @rx.event
    def set_up(self):
        if not self.user_id:
            return
        with get_db_session() as session:
            self._show(session, tv.create_screen(session, UUID(self.user_id)))

    def _change(self, **settings):
        self.error = ""
        try:
            with get_db_session() as session:
                if screen := self._screen(session):
                    tv.update_screen(session, screen, **settings)
                    self._show(session, screen)
        except (PermissionError, ValueError) as e:
            self.error = str(e)

    @rx.event
    def choose_stream(self, value: str):
        self._change(stream_id=UUID(value))

    @rx.event
    def choose_interval(self, value: str):
        self._change(interval=int(value))

    @rx.event
    def choose_post_count(self, value: str):
        self._change(post_count=int(value))

    @rx.event
    def allow(self, connection_id: str, keep: bool):
        self.error = ""
        with get_db_session() as session:
            if screen := self._screen(session):
                if not tv.allow_connection(session, screen, UUID(connection_id), keep):
                    self.error = "That TV is no longer waiting. Open the address on it again."
                self._show_tvs(session, screen)

    @rx.event
    def remove(self, connection_id: str):
        self.error = ""
        with get_db_session() as session:
            if screen := self._screen(session):
                tv.remove_connection(session, screen, UUID(connection_id))
                self._show_tvs(session, screen)

    @rx.event
    def set_confirm_open(self, value: bool):
        self.confirm_open = value

    @rx.event
    def new_address(self):
        self.confirm_open = False
        with get_db_session() as session:
            if screen := self._screen(session):
                tv.replace_code(session, screen)
                self._show(session, screen)


def _choice(label: str, value, on_change, options) -> rx.Component:
    return rx.box(
        rx.text(label, color="var(--gray-11)", margin_bottom="6px"),
        rx.select.root(
            rx.select.trigger(placeholder="Choose", width="100%", aria_label=label),
            rx.select.content(options),
            value=value, on_change=on_change, size="3",
        ),
        width="100%", min_width="0",
    )


def _waiting(item: TvInfo) -> rx.Component:
    return rx.box(
        rx.text(item.name, " wants to connect", weight="medium"),
        rx.text(item.number, class_name="ss-tv-number"),
        rx.text("Only allow it if this number is on the TV in front of you.", margin_bottom="14px"),
        rx.flex(
            rx.button("Keep connected", on_click=TvState.allow(item.id, True), size="3"),
            rx.button("For 24 hours", on_click=TvState.allow(item.id, False), variant="soft", size="3"),
            rx.button("Don't allow", on_click=TvState.remove(item.id), variant="ghost", size="3", margin="0",
                      height="40px"),
            wrap="wrap", gap="10px",
        ),
        class_name="ss-tv-ask", role="alert",
    )


def _connected(item: TvInfo) -> rx.Component:
    return rx.hstack(
        rx.box(
            rx.text(item.name, weight="medium"),
            rx.text(
                rx.cond(item.last_seen != "", rx.fragment("Seen ", rx.moment(item.last_seen, from_now=True)),
                        "Press Start on the TV"),
                rx.cond(item.until != "", rx.fragment(", ends ", rx.moment(item.until, from_now=True)), ""),
                size="2", color="var(--gray-11)",
            ),
            flex="1", min_width="0",
        ),
        rx.button("Remove", on_click=TvState.remove(item.id), variant="soft", size="3",
                  aria_label="Remove " + item.name),
        align="center", width="100%", spacing="3",
    )


def _new_address() -> rx.Component:
    return rx.alert_dialog.root(
        rx.alert_dialog.trigger(rx.button("New address", variant="soft", size="3")),
        rx.alert_dialog.content(
            rx.alert_dialog.title("Get a new address?"),
            rx.alert_dialog.description(
                "The old address stops working and every connected TV is disconnected. "
                "Open the new address on each TV to connect it again."
            ),
            rx.flex(
                rx.alert_dialog.cancel(rx.button("Cancel", variant="soft", color_scheme="gray", size="3")),
                rx.button("Get new address", on_click=TvState.new_address, size="3"),
                gap="12px", justify="end", margin_top="20px", wrap="wrap",
            ),
            max_width="450px",
        ),
        open=TvState.confirm_open,
        on_open_change=TvState.set_confirm_open,
    )


def _set_up() -> rx.Component:
    return rx.fragment(
        rx.text("Show a stream on any TV with a web browser. You get an address to open on the TV, "
                "and nothing appears until you allow that TV here."),
        rx.button("Set up", on_click=TvState.set_up, size="3", align_self="start"),
    )


def _in_use() -> rx.Component:
    return rx.fragment(
        rx.box(
            rx.text("Open this in the TV's web browser", color="var(--gray-11)", margin_bottom="4px"),
            rx.text(TvState.address, class_name="ss-tv-address"),
            rx.text(
                "No web browser on the TV but Chromecast built in? ",
                rx.link("Start it from Chrome", href="https://" + TvState.address + "/cast",
                        is_external=True),
                size="2", color="var(--gray-11)", margin_top="6px",
            ),
        ),
        _choice("Shows", TvState.stream_id, TvState.choose_stream,
                rx.foreach(TvState.stream_options, lambda s: rx.select.item(s.name, value=s.id))),
        rx.grid(
            _choice("Posts", TvState.post_count, TvState.choose_post_count,
                    rx.fragment(*[rx.select.item(n, value=str(v)) for v, n in COUNTS.items()])),
            _choice("New picture every", TvState.interval, TvState.choose_interval,
                    rx.fragment(*[rx.select.item(n, value=str(v)) for v, n in SPEEDS.items()])),
            columns="2", gap="12px", width="100%",
        ),
        rx.cond(
            TvState.connected.length() > 0,
            rx.vstack(rx.foreach(TvState.connected, _connected), width="100%", spacing="4"),
            rx.text("No TVs connected.", color="var(--gray-11)"),
        ),
        _new_address(),
        # Not shown: its clock is what looks for waiting TVs
        rx.box(rx.moment(interval=4000, on_change=TvState.check), display="none"),
    )


def tv_requests() -> rx.Component:
    """TVs waiting for an answer. Goes above the frames, where it is seen without scrolling."""
    return rx.foreach(TvState.waiting, _waiting)


def tv_card() -> rx.Component:
    return rx.el.article(
        rx.heading("TV", as_="h2", class_name="ss-h2"),
        messages(TvState.error),
        rx.cond(TvState.is_ready, rx.cond(TvState.address != "", _in_use(), _set_up()), rx.spinner(size="3")),
        class_name="ss-panel ss-pad ss-tv",
        on_mount=TvState.load,
    )
