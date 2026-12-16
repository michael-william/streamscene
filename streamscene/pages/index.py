"""Landing page for StreamScene with interactive watching eyes."""

import os
from urllib.parse import urlencode
import reflex as rx

from .base_state import BaseState


class IndexState(BaseState):
    """State for landing page."""

    def on_mount(self):
        """Redirect authenticated users to dashboard."""
        if self.user_id:
            return rx.redirect("/dashboard")


# JavaScript for eye tracking and blinking
EYE_TRACKING_SCRIPT = """
(function() {
    const still = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    // Move the pupil toward the pointer, staying inside the white
    function look(eye, pupil, x, y) {
        const r = eye.getBoundingClientRect();
        const dx = x - (r.left + r.width / 2);
        const dy = y - (r.top + r.height / 2);
        const reach = Math.min(r.width * 0.22, Math.hypot(dx, dy) / 6);
        const angle = Math.atan2(dy, dx);
        pupil.style.transform = `translate(${Math.cos(angle) * reach}px, ${Math.sin(angle) * reach}px)`;
    }

    function setupTracking() {
        const eyes = ['left', 'right'].map((side) => [
            document.getElementById('eye-' + side),
            document.getElementById('pupil-' + side),
        ]);
        if (eyes.some(([eye, pupil]) => !eye || !pupil)) {
            setTimeout(setupTracking, 100);
            return;
        }

        const lookAt = (x, y) => eyes.forEach(([eye, pupil]) => look(eye, pupil, x, y));
        document.addEventListener('mousemove', (e) => lookAt(e.clientX, e.clientY));
        document.addEventListener('touchmove', (e) => {
            if (e.touches.length > 0) lookAt(e.touches[0].clientX, e.touches[0].clientY);
        }, { passive: true });

        // Until the pointer moves, they look at the sign-in button
        lookAt(window.innerWidth / 2, window.innerHeight);

        if (still) return;
        (function blink() {
            setTimeout(() => {
                eyes.forEach(([eye]) => eye.animate(
                    [{ transform: 'scaleY(1)' }, { transform: 'scaleY(0.06)' }, { transform: 'scaleY(1)' }],
                    { duration: 180 }
                ));
                blink();
            }, Math.random() * 3000 + 2000);
        })();
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', setupTracking);
    } else {
        setupTracking();
    }
})();
"""


def index() -> rx.Component:
    """Landing page with watching eyes effect."""
    # Build OAuth URL directly (no WebSocket needed)
    client_id = os.getenv("OAUTH_CLIENT_ID")
    redirect_uri = os.getenv("OAUTH_REDIRECT_URI")
    auth_url = os.getenv("OAUTH_AUTHORIZATION_URL")

    # Build OAuth authorization URL
    params = {
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "scope": "openid profile email",
    }
    oauth_url = f"{auth_url}?{urlencode(params)}"

    return rx.el.main(
        # The eyes follow the pointer and blink (EYE_TRACKING_SCRIPT moves the pupils)
        rx.box(
            rx.box(rx.box(id="pupil-left", class_name="ss-pupil"), id="eye-left", class_name="ss-eye"),
            rx.box(rx.box(id="pupil-right", class_name="ss-pupil"), id="eye-right", class_name="ss-eye"),
            class_name="ss-eyes",
            aria_hidden="true",
        ),
        rx.box(
            rx.heading("StreamScene", as_="h1"),
            rx.text("Your semi-invasive message board. They are watching."),
            rx.link(rx.button("Sign in", size="4"), href=oauth_url, is_external=True),
        ),
        rx.script(EYE_TRACKING_SCRIPT),
        class_name="ss-landing",
        on_mount=IndexState.on_mount,
    )
