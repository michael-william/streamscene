"""Stream posts page - view and create posts for a specific stream."""

from datetime import timedelta
from typing import List
from uuid import UUID

import reflex as rx

from streamscene.core.database import get_db_session
from streamscene.core import streams as stream_ops
from streamscene.components.layout import authenticated_layout, messages, page, page_title
from streamscene.components.frame import frame
from streamscene.core.thumbnails import post_thumbnail
from streamscene.components.eink import eink_preview, get_text_warnings
from streamscene.components.post_creator import (
    post_type_selector,
    unified_form,
    live_preview,
    color_picker,
)
from streamscene.state.post_creation_state import PostCreationState, FONT_OPTIONS
from .base_state import BaseState


class StreamPostsState(BaseState):
    """State for viewing posts in a stream.

    Stream ID is passed via query parameter: /stream-posts?id={uuid}
    """

    state_auto_setters = True  # Enable auto-generation of setter methods

    # Stream info
    stream_id: str = ""
    stream_name: str = ""
    stream_description: str = ""
    stream_theme_name: str = "classic"

    # Posts
    posts: List[dict] = []

    # Form fields
    new_post_content: str = ""

    # Edit state
    editing_post_id: str = ""
    edit_post_content: str = ""
    is_edit_modal_open: bool = False

    # Delete state
    deleting_post_id: str = ""
    is_delete_confirm_open: bool = False

    # Composer, below 1024px (on desktop it is always visible)
    is_composer_open: bool = False

    def toggle_composer(self):
        """Show or hide the composer on phones and tablets."""
        self.is_composer_open = not self.is_composer_open

    # Loading states
    is_loading: bool = False
    is_posting: bool = False
    is_saving_edit: bool = False
    is_deleting: bool = False

    # Messages
    error_message: str = ""
    success_message: str = ""

    # E Ink preview
    show_preview: bool = False

    @rx.var
    def preview_warnings(self) -> List[str]:
        """Get warning messages for preview."""
        if not self.new_post_content:
            return []
        return get_text_warnings(self.new_post_content, 48)  # Use default font size for warning calc

    @rx.var
    def char_count(self) -> int:
        """Get character count of new post content."""
        return len(self.new_post_content)

    @rx.var
    def theme_background(self) -> str:
        """Get background color for current stream theme."""
        from streamscene.components.eink.theme import get_theme
        theme = get_theme(self.stream_theme_name)
        return theme.background_color

    @rx.var
    def theme_text_color(self) -> str:
        """Get text color for current stream theme."""
        from streamscene.components.eink.theme import get_theme
        theme = get_theme(self.stream_theme_name)
        return theme.text_color

    @rx.var
    def theme_header_color(self) -> str:
        """Get header color for current stream theme."""
        from streamscene.components.eink.theme import get_theme
        theme = get_theme(self.stream_theme_name)
        return theme.header_color

    @rx.var
    def theme_divider_color(self) -> str:
        """Get divider color for current stream theme."""
        from streamscene.components.eink.theme import get_theme
        theme = get_theme(self.stream_theme_name)
        return theme.divider_color

    def on_load(self):
        """Load stream and posts when page loads.

        Using on_load (page-level) instead of on_mount (component-level)
        to ensure router.url.query_parameters is populated. See DEBUGGING_HISTORY.md.
        """
        # Check authentication first
        if redirect := self.require_auth():
            return redirect

        # Clear any previous error messages
        self.error_message = ""

        # Method 1: Get stream ID from router.url.query_parameters (new API)
        stream_id = self.router.url.query_parameters.get("id", "") if self.router.url.query_parameters else ""

        print(f"[STREAM_POSTS] on_load called (page-level lifecycle)")
        print(f"[STREAM_POSTS] Method 1 (router.url.query_parameters): '{stream_id}'")

        print(f"[STREAM_POSTS] Final stream_id: '{stream_id}'")
        print(f"[STREAM_POSTS] User ID: {self.user_id}")

        if not stream_id:
            self.error_message = "No stream specified"
            print(f"[STREAM_POSTS] ERROR: No stream_id found via any method")
            return

        # "New post" on Home links here with compose=1
        params = self.router.url.query_parameters or {}
        self.is_composer_open = params.get("compose") == "1"

        # Load stream data using the UUID from the query parameter
        yield from self.load_stream_and_posts(stream_id)

    def load_stream_and_posts(self, stream_id: str):
        """Load stream info and its posts by UUID."""
        print(f"[STREAM_POSTS] Loading stream with ID: {stream_id}")
        print(f"[STREAM_POSTS] User ID: {self.user_id}")

        try:
            user_uuid = UUID(self.user_id)
            stream_uuid = UUID(stream_id)
        except ValueError as e:
            print(f"[STREAM_POSTS] Invalid UUID: {e}")
            self.error_message = "Invalid stream ID or session. Please log in again."
            return

        try:
            with get_db_session() as session:
                # Get stream by ID
                stream = stream_ops.get_stream_by_id(session, stream_uuid)
                if not stream:
                    self.error_message = f"Stream not found: {stream_id}"
                    return

                # Store the stream UUID for later use (e.g., in create_post)
                self.stream_id = str(stream.id)

                # Check if user can view this stream
                if not stream_ops.can_user_view_stream(session, user_uuid, stream.id):
                    self.error_message = "You don't have permission to view this stream"
                    return

                self.stream_name = stream.name
                self.stream_description = stream.description
                self.stream_theme_name = stream.theme_name

                print(f"[STREAM_POSTS] Loaded stream theme: '{self.stream_theme_name}'")

                # Load posts
                posts = stream_ops.get_stream_posts(session, stream.id, limit=10)
                self.posts = [
                    {
                        "id": str(post.id),
                        "text_content": post.text_content,
                        "author_id": str(post.author_id),
                        "created_at": post.created_at.strftime("%-d %b %Y"),
                        "thumb": post_thumbnail(post.processed_image_path),
                        "author_name": (
                            post.author.display_name or
                            post.author.name or
                            post.author.username or
                            post.author.email or
                            "Unknown"
                        ) if post.author else "Unknown",
                        # Saving a new post touches updated_at too, moments after created_at
                        "is_edited": post.updated_at - post.created_at > timedelta(seconds=10),
                        "can_edit": stream_ops.can_rerender_post(post),
                    }
                    for post in posts
                ]

                print(f"[STREAM_POSTS] Loaded stream '{self.stream_name}' with {len(self.posts)} posts")
                yield

        except Exception as e:
            print(f"[STREAM_POSTS] Error: {e}")
            import traceback
            traceback.print_exc()
            self.error_message = f"Error loading stream: {str(e)}"

    def create_post(self):
        """Create a new post in this stream."""
        if not self.new_post_content.strip():
            self.error_message = "Post content is required"
            return

        if not self.user_id:
            self.error_message = "You must be logged in to post. Please refresh the page."
            return

        if not self.stream_id:
            self.error_message = "No stream selected"
            return

        try:
            author_uuid = UUID(self.user_id)
            stream_uuid = UUID(self.stream_id)
        except ValueError:
            self.error_message = "Invalid session. Please refresh the page."
            return

        self.is_posting = True
        self.error_message = ""
        yield

        try:
            with get_db_session() as session:
                stream_ops.create_post(
                    session,
                    stream_id=stream_uuid,
                    author_id=author_uuid,
                    text_content=self.new_post_content,
                )
                session.commit()

                self.success_message = "Post created successfully!"
                self.new_post_content = ""

                # Reload posts using the current stream_id
                if self.stream_id:
                    yield from self.load_stream_and_posts(self.stream_id)

                # Auto-dismiss success message after 3 seconds
                yield from self.auto_dismiss_success()

        except Exception as e:
            self.error_message = f"Error creating post: {str(e)}"
        finally:
            self.is_posting = False
            yield

    def auto_dismiss_success(self):
        """Auto-dismiss success message after 3 seconds."""
        import time

        # Wait 3 seconds
        time.sleep(3)

        # Clear success message
        self.success_message = ""
        yield

    def open_edit_modal(self, post_data: dict):
        """Open edit modal with post content."""
        self.editing_post_id = post_data["id"]
        self.edit_post_content = post_data["text_content"]
        self.is_edit_modal_open = True
        self.error_message = ""

    def cancel_edit(self):
        """Close edit modal and clear state."""
        self.is_edit_modal_open = False
        self.editing_post_id = ""
        self.edit_post_content = ""
        self.error_message = ""

    def save_edit(self):
        """Save edited post content."""
        if not self.edit_post_content.strip():
            self.error_message = "Post content cannot be empty"
            return

        if not self.user_id or not self.editing_post_id:
            self.error_message = "Invalid session. Please refresh the page."
            return

        try:
            user_uuid = UUID(self.user_id)
            post_uuid = UUID(self.editing_post_id)
        except ValueError:
            self.error_message = "Invalid session. Please refresh the page."
            return

        self.is_saving_edit = True
        self.error_message = ""
        yield

        try:
            with get_db_session() as session:
                # Check permission
                if not stream_ops.can_user_edit_post(session, user_uuid, post_uuid):
                    self.error_message = "You don't have permission to edit this post"
                    self.is_saving_edit = False
                    return

                # Update post
                updated_post = stream_ops.update_post(
                    session,
                    post_id=post_uuid,
                    text_content=self.edit_post_content,
                )

                if not updated_post:
                    self.error_message = "Post not found"
                    self.is_saving_edit = False
                    return

                session.commit()

                self.success_message = "Post updated successfully!"
                self.cancel_edit()  # Close modal

                # Reload posts
                if self.stream_id:
                    yield from self.load_stream_and_posts(self.stream_id)

                # Auto-dismiss success message
                yield from self.auto_dismiss_success()

        except Exception as e:
            self.error_message = f"Error updating post: {str(e)}"
        finally:
            self.is_saving_edit = False
            yield

    def open_delete_dialog(self, post_data: dict):
        """Open delete confirmation dialog."""
        self.deleting_post_id = post_data["id"]
        self.is_delete_confirm_open = True
        self.error_message = ""

    def cancel_delete(self):
        """Close delete confirmation dialog."""
        self.is_delete_confirm_open = False
        self.deleting_post_id = ""
        self.error_message = ""

    def confirm_delete(self):
        """Delete the post after confirmation."""
        if not self.user_id or not self.deleting_post_id:
            self.error_message = "Invalid session. Please refresh the page."
            return

        try:
            user_uuid = UUID(self.user_id)
            post_uuid = UUID(self.deleting_post_id)
        except ValueError:
            self.error_message = "Invalid session. Please refresh the page."
            return

        self.is_deleting = True
        self.error_message = ""
        yield

        try:
            with get_db_session() as session:
                # Check permission
                if not stream_ops.can_user_delete_post(session, user_uuid, post_uuid):
                    self.error_message = "You don't have permission to delete this post"
                    self.is_deleting = False
                    return

                # Delete post
                deleted = stream_ops.delete_post(session, post_uuid)

                if not deleted:
                    self.error_message = "Post not found"
                    self.is_deleting = False
                    return

                session.commit()

                self.success_message = "Post deleted successfully!"
                self.cancel_delete()  # Close dialog

                # Reload posts
                if self.stream_id:
                    yield from self.load_stream_and_posts(self.stream_id)

                # Auto-dismiss success message
                yield from self.auto_dismiss_success()

        except Exception as e:
            self.error_message = f"Error deleting post: {str(e)}"
        finally:
            self.is_deleting = False
            yield


def post_card(post: dict) -> rx.Component:
    """A framed post with its text, author and, for the author, edit and delete."""
    return rx.el.article(
        frame(post["thumb"], post["text_content"]),
        rx.box(
            rx.box(
                rx.box(post["text_content"], class_name="ss-post-text"),
                rx.box(
                    rx.el.span(post["author_name"]),
                    rx.el.span(post["created_at"]),
                    rx.cond(post["is_edited"], rx.el.span("Edited")),
                    class_name="ss-post-meta",
                ),
                min_width="0",
            ),
            rx.cond(
                post["author_id"] == StreamPostsState.user_id,
                rx.box(
                    rx.cond(
                        post["can_edit"],
                        rx.icon_button(
                            rx.icon("pencil", size=17), on_click=StreamPostsState.open_edit_modal(post),
                            variant="ghost", color_scheme="gray", margin="0", aria_label="Edit post", title="Edit post",
                        ),
                    ),
                    rx.icon_button(
                        rx.icon("trash_2", size=17), on_click=StreamPostsState.open_delete_dialog(post),
                        variant="ghost", color_scheme="red", margin="0", aria_label="Delete post", title="Delete post",
                    ),
                    class_name="ss-row-actions",
                ),
            ),
            class_name="ss-post-foot",
        ),
        class_name="ss-post",
    )


def stream_posts_page() -> rx.Component:
    """Page for viewing and creating posts in a stream."""

    content = page(
        rx.box(
            rx.link(rx.icon("chevron_left", size=18), "Streams", href="/streams", underline="hover",
                    color="var(--gray-11)", style={"display": "inline-flex", "alignItems": "center", "gap": "4px",
                                                   "minHeight": "32px", "marginBottom": "4px"}),
            page_title(
                StreamPostsState.stream_name,
                StreamPostsState.stream_description,
                rx.button(
                    rx.cond(StreamPostsState.is_composer_open, rx.icon("x", size=18), rx.icon("plus", size=18)),
                    rx.cond(StreamPostsState.is_composer_open, "Close", "New post"),
                    on_click=StreamPostsState.toggle_composer,
                    variant=rx.cond(StreamPostsState.is_composer_open, "soft", "solid"),
                    aria_expanded=StreamPostsState.is_composer_open,
                    size="3",
                    class_name="ss-compose-toggle",
                ),
            ),
        ),
        messages(StreamPostsState.error_message, StreamPostsState.success_message),
        rx.box(
            # Post creation form (new modular design)
            rx.box(
                rx.vstack(
                    # Header
                    rx.heading("New post", as_="h2", class_name="ss-h2"),

                    # Post type selector
                    post_type_selector(
                        current_type=PostCreationState.post_type,
                        on_change=PostCreationState.select_post_type,
                    ),

                    # Error messages
                    rx.cond(
                        PostCreationState.error_message,
                        rx.callout(
                            PostCreationState.error_message,
                            icon="triangle_alert",
                            color_scheme="red",
                            size="2",
                        ),
                    ),

                    # Success messages
                    rx.cond(
                        PostCreationState.success_message,
                        rx.callout(
                            PostCreationState.success_message,
                            icon="check",
                            color_scheme="green",
                            size="2",
                        ),
                    ),

                    # Unified form (layout adapts based on post type)
                    unified_form(PostCreationState),

                    # Preview toggle + manual refresh button
                    rx.hstack(
                        rx.switch(
                            checked=PostCreationState.show_preview,
                            on_change=PostCreationState.toggle_preview,
                            aria_label="Preview on the frame",
                        ),
                        rx.text(
                            "Preview on the frame",
                            size="2",
                            color="var(--gray-11)",
                        ),
                        rx.spacer(),
                        rx.cond(
                            PostCreationState.show_preview,
                            rx.button(
                                rx.icon("refresh-cw", size=16),
                                "Refresh",
                                on_click=PostCreationState.generate_preview,
                                size="2",
                                variant="soft",
                                disabled=PostCreationState.is_generating_preview,
                            ),
                        ),
                        spacing="2",
                        align="center",
                        width="100%",
                    ),

                    # Live preview + Styling (2-column grid, conditional)
                    rx.cond(
                        PostCreationState.show_preview,
                        rx.grid(
                            # Left column: Live preview
                            live_preview(
                                preview_data=PostCreationState.preview_image_data,
                                is_generating=PostCreationState.is_generating_preview,
                                show=True,  # Always show when parent is visible
                            ),

                            # Right column: Styling options
                            rx.vstack(
                                rx.text(
                                    "Styling",
                                    size="3",
                                    weight="medium",
                                ),
                                # Font and Text Color side by side
                                rx.hstack(
                                    # Font selector
                                    rx.vstack(
                                        rx.text("Font", size="2", weight="medium"),
                                        rx.select(
                                            [option["label"] for option in FONT_OPTIONS],
                                            value=rx.match(
                                                PostCreationState.selected_font,
                                                ("montserrat", "Montserrat"),
                                                ("roboto", "Roboto"),
                                                ("pacifico", "Pacifico"),
                                                "Montserrat",
                                            ),
                                            on_change=lambda v: PostCreationState.update_font(
                                                rx.match(
                                                    v,
                                                    ("Montserrat", "montserrat"),
                                                    ("Roboto", "roboto"),
                                                    ("Pacifico", "pacifico"),
                                                    "montserrat",
                                                )
                                            ),
                                            size="2",
                                        ),
                                        spacing="1",
                                        align="start",
                                    ),
                                    # Text color picker
                                    color_picker(
                                        label="Text Color",
                                        value=PostCreationState.text_color,
                                        on_change=PostCreationState.update_text_color,
                                    ),
                                    spacing="4",
                                    align="end",
                                    width="100%",
                                ),
                                # Outline toggle
                                rx.hstack(
                                    rx.text("Text Outline", size="2", weight="medium"),
                                    rx.switch(
                                        checked=PostCreationState.outline_enabled,
                                        on_change=PostCreationState.toggle_outline,
                            aria_label="Text outline",
                                    ),
                                    spacing="2",
                                    align="center",
                                    width="100%",
                                ),
                                # Outline controls (shown when enabled)
                                rx.cond(
                                    PostCreationState.outline_enabled,
                                    rx.hstack(
                                        color_picker(
                                            label="Outline Color",
                                            value=PostCreationState.outline_color,
                                            on_change=PostCreationState.update_outline_color,
                                        ),
                                        rx.vstack(
                                            rx.text("Width", size="2", weight="medium"),
                                            rx.input(
                                                value=PostCreationState.outline_width.to_string(),
                                                type="number",
                                                min="1",
                                                max="5",
                                                on_change=PostCreationState.update_outline_width,
                                                width="70px",
                                                size="2",
                                            ),
                                            spacing="1",
                                            align="start",
                                        ),
                                        spacing="4",
                                        align="end",
                                        width="100%",
                                    ),
                                ),
                                spacing="3",
                                width="100%",
                                align="start",
                            ),

                            # Grid configuration - responsive 2-column layout
                            columns="1",
                            spacing="5",
                            width="100%",
                        ),
                    ),

                    # Validation errors
                    rx.cond(
                        PostCreationState.validation_errors.length() > 0,
                        rx.vstack(
                            rx.foreach(
                                PostCreationState.validation_errors,
                                lambda error: rx.callout(
                                    error,
                                    icon="triangle_alert",
                                    color_scheme="yellow",
                                    size="2",
                                ),
                            ),
                            spacing="2",
                            width="100%",
                        ),
                    ),

                    # Submit button
                    rx.button(
                        rx.cond(
                            PostCreationState.is_submitting,
                            rx.hstack(
                                rx.spinner(size="2"),
                                rx.text("Posting"),
                                spacing="2",
                            ),
                            "Post to the frame",
                        ),
                        on_click=lambda: PostCreationState.submit_post(StreamPostsState.stream_id),
                        size="3",
                        disabled=rx.cond(
                            PostCreationState.is_valid,
                            PostCreationState.is_submitting,
                            True,
                        ),
                        width="100%",
                    ),

                    spacing="4",
                    width="100%",
                ),
                class_name="ss-panel ss-pad ss-composer",
                custom_attrs={"data-open": rx.cond(StreamPostsState.is_composer_open, "true", "false")},
                on_mount=PostCreationState.on_load,  # Load backgrounds on mount
            ),

            # Posts
            rx.cond(
                StreamPostsState.posts.length() > 0,
                rx.box(rx.foreach(StreamPostsState.posts, post_card), class_name="ss-wall"),
                rx.box("No posts yet. The first one goes straight to the frame.", class_name="ss-panel ss-empty"),
            ),
            class_name="ss-stream",
        ),

            # Edit Modal
            rx.dialog.root(
                rx.dialog.content(
                    rx.vstack(
                        rx.dialog.title("Edit Post"),
                        rx.dialog.description(
                            "Update your post content below."
                        ),
                        rx.text_area(
                            placeholder="Edit your message...",
                            value=StreamPostsState.edit_post_content,
                            on_change=StreamPostsState.set_edit_post_content,
                            size="3",
                            rows="6",
                            max_length=160,  # Maximum character limit for E Ink display
                        ),
                        rx.cond(
                            StreamPostsState.error_message,
                            rx.callout(
                                StreamPostsState.error_message,
                                icon="triangle_alert",
                                color_scheme="red",
                                size="1",
                            ),
                        ),
                        rx.hstack(
                            rx.dialog.close(
                                rx.button(
                                    "Cancel",
                                    variant="soft",
                                    color_scheme="gray",
                                    size="3",
                                    on_click=StreamPostsState.cancel_edit,
                                )
                            ),
                            rx.button(
                                rx.cond(
                                    StreamPostsState.is_saving_edit,
                                    rx.spinner(size="3"),
                                    "Save Changes",
                                ),
                                on_click=StreamPostsState.save_edit,
                                size="3",
                                disabled=StreamPostsState.is_saving_edit,
                            ),
                            spacing="3",
                            justify="end",
                            width="100%",
                        ),
                        spacing="4",
                        width="100%",
                    ),
                    size="3",
                    max_width=["95vw", "500px"],
                ),
                open=StreamPostsState.is_edit_modal_open,
                on_open_change=StreamPostsState.set_is_edit_modal_open,
            ),

            # Delete Confirmation Dialog
            rx.alert_dialog.root(
                rx.alert_dialog.content(
                    rx.vstack(
                        rx.alert_dialog.title("Delete Post"),
                        rx.alert_dialog.description(
                            "Are you sure you want to delete this post? This action cannot be undone."
                        ),
                        rx.cond(
                            StreamPostsState.error_message,
                            rx.callout(
                                StreamPostsState.error_message,
                                icon="triangle_alert",
                                color_scheme="red",
                                size="1",
                            ),
                        ),
                        rx.hstack(
                            rx.alert_dialog.cancel(
                                rx.button(
                                    "Cancel",
                                    variant="soft",
                                    color_scheme="gray",
                                    size="3",
                                    on_click=StreamPostsState.cancel_delete,
                                )
                            ),
                            rx.alert_dialog.action(
                                rx.button(
                                    rx.cond(
                                        StreamPostsState.is_deleting,
                                        rx.spinner(size="3"),
                                        "Delete",
                                    ),
                                    on_click=StreamPostsState.confirm_delete,
                                    color_scheme="red",
                                    size="3",
                                    disabled=StreamPostsState.is_deleting,
                                )
                            ),
                            spacing="3",
                            justify="end",
                            width="100%",
                        ),
                        spacing="4",
                        width="100%",
                    ),
                    size="3",
                    max_width=["95vw", "450px"],
                ),
                open=StreamPostsState.is_delete_confirm_open,
                on_open_change=StreamPostsState.set_is_delete_confirm_open,
            ),

        on_mount=StreamPostsState.on_load,  # Method named on_load, triggered by on_mount
    )

    return authenticated_layout(content, current_page="streams")
