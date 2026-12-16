"""Post type selector component - toggle between Picture and Meme posts."""

import reflex as rx
from typing import Callable


def post_type_selector(
    current_type: rx.Var[str],
    on_change: Callable[[str], None]
) -> rx.Component:
    """
    Toggle selector for post type (Picture or Meme).

    Args:
        current_type: Current post type ("picture" or "meme")
        on_change: Callback when type changes

    Returns:
        Reflex component with two toggle buttons
    """
    def segment(value: str, icon: str, label: str) -> rx.Component:
        return rx.el.button(
            rx.icon(icon), label,
            type="button",
            on_click=lambda: on_change(value),
            aria_pressed=rx.cond(current_type == value, "true", "false"),
            class_name="ss-segment",
        )

    return rx.box(
        segment("picture", "image", "Picture"),
        segment("meme", "palette", "Meme"),
        class_name="ss-segments",
        role="group",
        aria_label="Kind of post",
    )
