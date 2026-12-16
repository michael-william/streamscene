"""StreamScene - Family E Ink Message Board."""

import os
from dotenv import load_dotenv
import reflex as rx

from streamscene.pages.index import index
from streamscene.pages.login import login
from streamscene.pages.callback import callback
from streamscene.pages.dashboard import dashboard
from streamscene.pages.streams import streams
from streamscene.pages.stream_posts import stream_posts_page
from streamscene.pages.guest_post import guest_post_page
from streamscene.pages.profile import profile
from streamscene.pages.setup import setup
from streamscene.pages.devices import devices
from streamscene.pages.admin_backgrounds import admin_backgrounds

# Import FastAPI app for device API
from streamscene.api import api

# Load environment variables from .env file
load_dotenv()


# Custom theme configuration
custom_theme = rx.theme(
    appearance="light",  # Default appearance
    has_background=True,
    radius="medium",
    accent_color="tomato",  # Remapped to Coral in custom_theme.css
    gray_color="slate",
    panel_background="solid",
)

# Create the app with API transformer and custom theme
app = rx.App(
    api_transformer=api,
    theme=custom_theme,
    stylesheets=[
        "/styles/custom_theme.css",  # Custom CSS for additional theming
    ],
)

# Register Reflex pages
app.add_page(index, route="/")
app.add_page(login, route="/login")
app.add_page(callback, route="/callback")
app.add_page(dashboard, route="/dashboard")
app.add_page(streams, route="/streams")
app.add_page(stream_posts_page, route="/stream-posts")
app.add_page(
    guest_post_page,
    route="/post",
    title="Post to StreamScene",
    # The address holds the person's link: keep it out of search and other sites' logs
    meta=[{"name": "robots", "content": "noindex"}, {"name": "referrer", "content": "no-referrer"}],
)
app.add_page(profile, route="/profile")
app.add_page(setup, route="/setup")
app.add_page(devices, route="/devices")
app.add_page(admin_backgrounds, route="/admin/backgrounds")
