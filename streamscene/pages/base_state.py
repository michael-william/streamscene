"""Base state with shared authentication for all pages."""

import os
from uuid import UUID

import reflex as rx

from streamscene.core.signing import SESSION_MAX_AGE, create_session_token, read_session_token


def is_valid_uuid(value: str) -> bool:
    """True if value is a UUID. Guards device IDs taken from URLs and cookies
    before they are stored or put back into a redirect."""
    try:
        UUID(value)
        return True
    except (ValueError, TypeError, AttributeError):
        return False


class BaseState(rx.State):
    """Base state class with shared authentication cookie.

    All page states should inherit from this to share the sign-in cookie
    across the entire application.
    """

    # The browser can send any cookie it likes, so only user_id below, which checks
    # the signature, says who is signed in.
    session_token: str = rx.Cookie(
        "",
        name="ss_session",
        max_age=SESSION_MAX_AGE,
        same_site="lax",
        secure=os.getenv("FRONTEND_URL", "").startswith("https://"),
    )
    # Device UUID from a scanned QR, kept while the user logs in so the OAuth
    # callback can send them back to /setup for it. Short-lived.
    pending_setup_device: str = rx.Cookie("", max_age=1800)

    @rx.var(cache=False)
    def user_id(self) -> str:
        """Signed-in user's id, or empty. Not cached, so an expired session ends."""
        return read_session_token(self.session_token)

    def _sign_in(self, user_id: UUID):
        """Start a session. The underscore keeps it from being a browser-callable event."""
        self.session_token = create_session_token(user_id)

    @rx.var(cache=False)
    def is_authenticated(self) -> bool:
        """Check if user is authenticated."""
        return bool(self.user_id)

    def require_auth(self):
        """Redirect to login if not authenticated.

        Usage in page on_mount():
            def on_mount(self):
                if redirect := self.require_auth():
                    return redirect
                # ... rest of page logic
        """
        if not self.user_id:
            return rx.redirect("/")
        return None

    def logout(self):
        """Log out the user by clearing the cookie."""
        self.session_token = ""
        return rx.redirect("/")
