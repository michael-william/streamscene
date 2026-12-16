"""Dashboard home page for authenticated users."""

from typing import List
from uuid import UUID

import reflex as rx

from streamscene.core.database import get_db_session
from streamscene.core import streams as stream_ops
from streamscene.components.layout import authenticated_layout, messages, page, page_title
from streamscene.components.frame import frame
from streamscene.core.thumbnails import post_thumbnail
from .base_state import BaseState


class DashboardState(BaseState):
    """State for the dashboard page."""

    state_auto_setters = True  # Enable auto-generation of setter methods

    stream_count: int = 0
    recent_posts_count: int = 0
    recent_streams: List[dict] = []
    recent_activity: List[dict] = []  # Recent posts across all streams
    error_message: str = ""

    # Getting Started modal state
    is_getting_started_open: bool = False

    @rx.var
    def new_post_href(self) -> str:
        """Compose in the stream that was posted to last, else the first one."""
        source = self.recent_activity[0]["stream_id"] if self.recent_activity else (
            self.recent_streams[0]["id"] if self.recent_streams else "")
        return f"/stream-posts?id={source}&compose=1"

    def on_mount(self):
        """Load dashboard data when page loads."""
        # Check authentication
        if redirect := self.require_auth():
            return redirect

        yield from self.load_dashboard_stats()

    def open_getting_started(self):
        """Open the Getting Started modal."""
        self.is_getting_started_open = True

    def close_getting_started(self):
        """Close the Getting Started modal."""
        self.is_getting_started_open = False

    def load_dashboard_stats(self):
        """Load statistics for the dashboard."""
        # Validate user_id before proceeding
        if not self.user_id:
            self.error_message = "Not authenticated - please log in"
            return

        # Convert user_id to UUID with error handling
        try:
            user_uuid = UUID(self.user_id)
        except (ValueError, AttributeError) as e:
            self.error_message = f"Invalid user session: {str(e)}"
            return

        try:
            with get_db_session() as session:
                # Get stream count
                user_streams = stream_ops.get_user_streams(session, user_uuid)
                self.stream_count = len(user_streams)

                # Collect all recent posts across streams for activity feed
                all_posts = []
                total_posts = 0
                for stream in user_streams:
                    posts = stream_ops.get_stream_posts(session, stream.id, limit=10)
                    total_posts += len(posts)

                    # Add stream context to each post
                    for post in posts:
                        all_posts.append({
                            "post": post,
                            "stream_name": stream.name,
                            "stream_id": str(stream.id),
                        })

                self.recent_posts_count = total_posts

                # Sort all posts by creation time (newest first) and take top 10
                all_posts.sort(key=lambda x: x["post"].created_at, reverse=True)
                self.recent_activity = [
                    {
                        "id": str(item["post"].id),
                        "text_content": item["post"].text_content,
                        "created_at": item["post"].created_at.strftime("%-d %b %Y"),
                        "thumb": post_thumbnail(item["post"].processed_image_path, width=960 if i == 0 else 480),
                        "author_name": (
                            item["post"].author.display_name or
                            item["post"].author.name or
                            item["post"].author.username or
                            item["post"].author.email or
                            "Unknown"
                        ) if item["post"].author else "Unknown",
                        "stream_name": item["stream_name"],
                        "stream_id": item["stream_id"],
                    }
                    for i, item in enumerate(all_posts[:7])
                ]

                # Store recent streams for display (top 5)
                self.recent_streams = [
                    {
                        "id": str(stream.id),
                        "name": stream.name,
                        "description": stream.description or "",
                        "is_public": stream.is_public,
                    }
                    for stream in user_streams[:5]
                ]

                yield  # Force UI update

        except Exception as e:
            self.error_message = f"Error loading dashboard: {str(e)}"


def _stream_row(stream: dict) -> rx.Component:
    return rx.box(
        rx.link(
            rx.box(rx.el.span(stream["name"]), class_name="ss-row-name"),
            rx.box(stream["description"], class_name="ss-row-sub"),
            href=f"/stream-posts?id={stream['id']}",
            class_name="ss-row-main",
            underline="none",
        ),
        rx.icon("chevron_right", size=18, color="var(--gray-11)"),
        class_name="ss-row",
    )


def _post(activity: dict) -> rx.Component:
    """A framed post that links to its stream."""
    return rx.link(
        frame(activity["thumb"], activity["text_content"]),
        rx.box(
            rx.box(activity["text_content"], class_name="ss-post-text"),
            rx.box(
                rx.el.span(activity["author_name"]),
                rx.el.span(activity["created_at"]),
                class_name="ss-post-meta",
            ),
        ),
        href=f"/stream-posts?id={activity['stream_id']}",
        class_name="ss-post ss-post-link",
        underline="none",
    )


def _getting_started() -> rx.Component:
    return rx.dialog.root(
        rx.dialog.content(
            rx.vstack(
                rx.dialog.title("Getting started", id="dashboard-getting-started-title"),
                rx.dialog.description("Four steps to a frame on the wall:"),
                rx.list.ordered(
                    rx.list_item("Create a stream for your family or friends"),
                    rx.list_item("Post a picture or a meme to it"),
                    rx.list_item("Switch on your frame and scan the QR code on its screen"),
                    rx.list_item("Choose which stream the frame shows"),
                    spacing="2",
                ),
                rx.dialog.close(rx.button("Got it", size="3", width="100%")),
                spacing="4",
                width="100%",
            ),
            id="dashboard-getting-started-modal",
            size="3",
            max_width="450px",
        ),
        open=DashboardState.is_getting_started_open,
        on_open_change=DashboardState.set_is_getting_started_open,
    )


def dashboard() -> rx.Component:
    """Home: the newest post large, the ones before it, and the streams."""
    content = page(
        page_title(
            "Latest posts",
            None,
            rx.button("How it works", on_click=DashboardState.open_getting_started,
                      variant="soft", size="3", id="dashboard-info-button"),
            rx.cond(
                DashboardState.stream_count > 0,
                rx.link(rx.button(rx.icon("plus", size=18), "New post", size="3"),
                        href=DashboardState.new_post_href),
            ),
        ),
        messages(DashboardState.error_message),
        rx.box(
            rx.cond(
                DashboardState.recent_activity.length() > 0,
                rx.box(
                    rx.box(
                        rx.foreach(DashboardState.recent_activity[:1], _post),
                        class_name="ss-hero",
                    ),
                    rx.box(
                        rx.foreach(DashboardState.recent_activity[1:], _post),
                        class_name="ss-wall-small",
                    ),
                    class_name="ss-section",
                    style={"gap": "32px"},
                    id="dashboard-activity-feed",
                ),
                rx.box(
                    rx.text("Nothing posted yet. The first post shows up here and on the frame."),
                    class_name="ss-panel ss-empty",
                ),
            ),
            rx.el.section(
                rx.heading("Your streams", as_="h2", id="dashboard-streams-heading"),
                rx.cond(
                    DashboardState.stream_count > 0,
                    rx.box(
                        rx.foreach(DashboardState.recent_streams, _stream_row),
                        class_name="ss-panel",
                    ),
                    rx.box(
                        rx.text("You have no streams yet."),
                        rx.link(rx.button("Create a stream", size="3", margin_top="14px"), href="/streams"),
                        class_name="ss-panel ss-empty",
                    ),
                ),
                class_name="ss-section",
                id="dashboard-streams-list",
            ),
            class_name="ss-home",
        ),
        _getting_started(),
        on_mount=DashboardState.on_mount,
        id="dashboard-container",
    )
    return authenticated_layout(content, current_page="dashboard")
