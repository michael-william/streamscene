"""Page shell and shared page pieces.

Below 1024px: brand header and a bottom tab bar. From 1024px: brand sidebar.
Styles live in assets/styles/custom_theme.css (sections 5 and 6).
"""

import reflex as rx
from .sidebar import sidebar, mobile_header, bottom_tabs


def authenticated_layout(content: rx.Component, current_page: str = "") -> rx.Component:
    """Wrap a signed-in page in the app shell.

    Args:
        content: The main page content to display
        current_page: Route without the leading slash, marks the current nav item
    """
    return rx.box(
        mobile_header(),
        sidebar(current_page),
        rx.el.main(content, class_name="ss-main"),
        bottom_tabs(current_page),
    )


def page(*children, **props) -> rx.Component:
    """The content column: one width, one pair of margins, one gap."""
    return rx.box(*children, class_name="ss-page", **props)


def page_title(title, subtitle=None, *actions) -> rx.Component:
    """Page heading with an optional line under it and actions on the right."""
    return rx.box(
        rx.box(
            rx.heading(title, as_="h1"),
            rx.text(subtitle) if subtitle is not None else rx.fragment(),
            min_width="0",
        ),
        rx.box(*actions, class_name="ss-title-actions") if actions else rx.fragment(),
        class_name="ss-title",
    )


def messages(error, success=None) -> rx.Component:
    """Error and success callouts; nothing is rendered while both are empty."""
    return rx.fragment(
        rx.cond(error, rx.callout(error, icon="triangle_alert", color_scheme="red", role="alert")),
        rx.cond(success, rx.callout(success, icon="check", color_scheme="green", role="status"))
        if success is not None
        else rx.fragment(),
    )
