"""A post shown the way it hangs on the wall: inside a picture frame."""

import reflex as rx


def frame(thumb: rx.Var[str], text: rx.Var[str]) -> rx.Component:
    """Frame around the rendered post. Falls back to the text when there is no render."""
    return rx.box(
        rx.box(
            rx.cond(
                thumb,
                rx.el.img(src=thumb, alt=text, loading="lazy"),
                rx.box(text, class_name="ss-frame-text"),
            ),
            class_name="ss-frame-mat",
        ),
        class_name="ss-frame",
    )
