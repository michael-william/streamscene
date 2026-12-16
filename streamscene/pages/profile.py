"""User profile page with settings."""

from uuid import UUID

import reflex as rx

from streamscene.components.layout import authenticated_layout, messages, page, page_title
from ..core.auth import get_user_by_id
from ..core.database import get_db_session
from .base_state import BaseState


class ProfileState(BaseState):
    """State for profile page."""

    state_auto_setters = True  # Enable auto-generation of setter methods

    # User information
    email: str = ""
    username: str = ""
    name: str = ""
    display_name: str = ""
    profile_picture: str = ""

    # Form state
    edit_name: str = ""

    # UI state
    is_loading: bool = False
    error_message: str = ""
    success_message: str = ""
    upload_progress: int = 0

    @rx.var
    def avatar_initial(self) -> str:
        """Get first letter for avatar fallback."""
        if self.display_name:
            return self.display_name[0].upper()
        if self.name:
            return self.name[0].upper()
        if self.username:
            return self.username[0].upper()
        if self.email:
            return self.email[0].upper()
        return "U"

    def on_mount(self):
        """Load user profile data when page mounts."""
        # Check authentication
        if not self.user_id:
            return rx.redirect("/")

        yield from self.load_profile()

    def load_profile(self):
        """Load user profile from database."""
        try:
            user_uuid = UUID(self.user_id)
        except (ValueError, TypeError):
            self.error_message = "Invalid user ID"
            return

        try:
            with get_db_session() as session:
                user = get_user_by_id(session, user_uuid)

                if not user:
                    self.error_message = "User not found"
                    return

                # Load user data
                self.email = user.email or "No email"
                self.username = user.username or ""
                self.name = user.name or ""
                self.display_name = user.display_name or ""
                self.profile_picture = user.profile_picture or ""

                # Initialize edit field (username is read-only, managed by Authentik)
                # Prefer display_name, fallback to name from Authentik
                self.edit_name = self.display_name or self.name

                yield

        except Exception as e:
            self.error_message = f"Error loading profile: {str(e)}"
            yield

    def save_profile(self):
        """Save profile changes (display name only)."""
        self.error_message = ""
        self.success_message = ""

        # Validate name
        if self.edit_name and len(self.edit_name) > 100:
            self.error_message = "Name must be 100 characters or less"
            return

        try:
            user_uuid = UUID(self.user_id)

            with get_db_session() as session:
                user = get_user_by_id(session, user_uuid)

                if not user:
                    self.error_message = "User not found"
                    return

                # Update display name only (username is managed by Authentik)
                user.display_name = self.edit_name if self.edit_name else None
                session.commit()

                # Update state
                self.display_name = self.edit_name
                self.success_message = "Profile updated successfully!"
                yield

        except Exception as e:
            self.error_message = f"Error saving profile: {str(e)}"
            yield


def _field(label: str, control: rx.Component, note: str = "") -> rx.Component:
    return rx.el.label(
        rx.text(label, weight="medium", margin_bottom="6px"),
        control,
        rx.text(note, size="2", color="var(--gray-11)", margin_top="6px") if note else rx.fragment(),
        style={"display": "block", "width": "100%"},
    )


def profile_form() -> rx.Component:
    """Profile edit form. Email and username are managed by Authentik."""
    return rx.vstack(
        rx.hstack(
            rx.avatar(size="5", radius="full", fallback=ProfileState.avatar_initial, color_scheme="blue"),
            rx.box(
                rx.text(ProfileState.username, weight="bold"),
                rx.text(ProfileState.email, color="var(--gray-11)", overflow_wrap="anywhere"),
                min_width="0",
            ),
            align="center",
            spacing="4",
            width="100%",
        ),
        _field(
            "Display name",
            rx.input(
                value=ProfileState.edit_name,
                on_change=ProfileState.set_edit_name,
                placeholder="Your name",
                size="3",
                width="100%",
            ),
            "Shown next to your posts.",
        ),
        rx.button("Save changes", on_click=ProfileState.save_profile, size="3", width="100%"),
        spacing="5",
        width="100%",
        class_name="ss-panel ss-pad",
    )


def _more() -> rx.Component:
    """What the desktop sidebar holds and the phone tab bar has no room for."""
    row = {"class_name": "ss-row", "style": {"width": "100%", "textAlign": "left", "textDecoration": "none",
                                             "color": "var(--gray-12)", "cursor": "pointer", "background": "none"}}
    return rx.box(
        rx.link(rx.icon("image", size=20), "Backgrounds", rx.spacer(), rx.icon("chevron_right", size=18),
                href="/admin/backgrounds", underline="none", **row),
        rx.el.button(
            rx.color_mode_cond(rx.icon("moon", size=20), rx.icon("sun", size=20)),
            rx.color_mode_cond("Dark mode", "Light mode"),
            on_click=rx.toggle_color_mode, type="button", **row,
        ),
        rx.el.button(rx.icon("log_out", size=20), "Log out", on_click=ProfileState.logout, type="button", **row),
        class_name="ss-panel ss-mobile-only",
    )


def profile() -> rx.Component:
    """Profile page component."""
    content = page(
        page_title("Profile"),
        messages(ProfileState.error_message, ProfileState.success_message),
        rx.box(profile_form(), _more(),
               style={"display": "flex", "flexDirection": "column", "gap": "24px", "maxWidth": "560px"}),
        on_mount=ProfileState.on_mount,
    )
    return authenticated_layout(content, current_page="profile")
