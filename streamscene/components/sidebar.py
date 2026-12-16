"""Navigation: brand sidebar (desktop), brand header and bottom tabs (phone, tablet)."""

import reflex as rx
from streamscene.pages.base_state import BaseState

# label, route, icon
TABS = [
    ("Home", "/dashboard", "house"),
    ("Streams", "/streams", "radio"),
    ("Devices", "/devices", "monitor"),
    ("Profile", "/profile", "user"),
]
# Backgrounds is a rare job: sidebar on desktop, a row on the Profile page on phones.
SIDEBAR = TABS[:3] + [("Backgrounds", "/admin/backgrounds", "image")] + TABS[3:]


class SidebarState(BaseState):
    """Gives the navigation its logout handler."""


def _current(href: str, current_page: str) -> dict:
    if current_page != href.strip("/"):
        return {}
    return {"custom_attrs": {"aria-current": "page"}}


def brand(href: str = "/dashboard") -> rx.Component:
    """The watching eyes and the name."""
    return rx.link(
        rx.image(src="/brand/eyes.svg", alt=""),
        "StreamScene",
        href=href,
        class_name="ss-brand",
        underline="none",
    )


def sidebar(current_page: str = "") -> rx.Component:
    return rx.el.aside(
        brand(),
        rx.el.nav(
            *[
                rx.link(
                    rx.icon(icon), label, href=href, underline="none",
                    class_name="ss-nav-link", **_current(href, current_page),
                )
                for label, href, icon in SIDEBAR
            ],
            class_name="ss-nav",
            aria_label="Main",
        ),
        rx.box(
            rx.el.button(
                rx.color_mode_cond(rx.icon("moon"), rx.icon("sun")),
                rx.color_mode_cond("Dark mode", "Light mode"),
                on_click=rx.toggle_color_mode,
                type="button",
                class_name="ss-nav-link",
            ),
            rx.el.button(
                rx.icon("log_out"), "Log out",
                on_click=SidebarState.logout, type="button", class_name="ss-nav-link",
            ),
        ),
        class_name="ss-sidebar",
    )


def mobile_header() -> rx.Component:
    return rx.el.header(brand(), class_name="ss-header")


def bottom_tabs(current_page: str = "") -> rx.Component:
    # Backgrounds is reached from Profile, so keep that tab lit there.
    current = "profile" if current_page == "admin/backgrounds" else current_page
    return rx.el.nav(
        *[
            rx.link(
                rx.icon(icon), label, href=href, underline="none",
                class_name="ss-tab", **_current(href, current),
            )
            for label, href, icon in TABS
        ],
        class_name="ss-tabs",
        aria_label="Tabs",
    )
