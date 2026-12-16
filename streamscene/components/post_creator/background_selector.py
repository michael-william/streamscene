"""Background selector component - thumbnail grid for meme backgrounds."""

import reflex as rx
from typing import Callable, List


def background_selector(
    backgrounds: rx.Var[List[dict]],
    selected: rx.Var[str],
    on_select: Callable[[str], None],
    is_loading: rx.Var[bool] = False
) -> rx.Component:
    """
    Grid of background thumbnails for meme posts.

    Three across at every width, at the frame's 5:3 proportions.

    Args:
        backgrounds: List of background dicts with filename and display_name
        selected: Currently selected background filename
        on_select: Callback when background clicked
        is_loading: Loading state

    Returns:
        Reflex component with background grid
    """

    def background_card(bg: dict) -> rx.Component:
        """Individual background card with selection indicator."""
        return rx.el.button(
            rx.el.img(src=f"/backgrounds/{bg['filename']}", alt="", loading="lazy"),
            bg["display_name"],
            type="button",
            on_click=lambda: on_select(bg["filename"]),
            aria_pressed=rx.cond(bg["filename"] == selected, "true", "false"),
            class_name="ss-swatch",
        )

    return rx.vstack(
        # Header
        rx.hstack(
            rx.text(
                "Background",
                size="3",
                weight="medium",
            ),
            rx.spacer(),
            rx.cond(
                is_loading,
                rx.spinner(size="1"),
            ),
            width="100%",
            align="center",
        ),

        # Background grid
        rx.cond(
            backgrounds.length() > 0,
            # Grid of backgrounds
            rx.box(
                rx.foreach(backgrounds, background_card),
                class_name="ss-swatches",
            ),
            # Loading/empty state
            rx.card(
                rx.vstack(
                    rx.cond(
                        is_loading,
                        rx.vstack(
                            rx.spinner(size="3"),
                            rx.text("Loading backgrounds...", size="2", color="var(--gray-11)"),
                            spacing="2",
                            align="center",
                        ),
                        rx.text("No backgrounds available", size="2", color="var(--gray-11)"),
                    ),
                    padding="8",
                    align="center",
                ),
                width="100%",
            ),
        ),

        spacing="3",
        width="100%",
        align="start",
    )
