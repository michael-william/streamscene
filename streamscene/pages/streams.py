"""Stream management page."""

from typing import List
from uuid import UUID

import reflex as rx

from streamscene.core.database import get_db_session
from streamscene.core import streams as stream_ops
from streamscene.components.layout import authenticated_layout, messages, page, page_title
from streamscene.core.auth import is_stream_owner
from .base_state import BaseState


class StreamsState(BaseState):
    """State for stream management."""

    state_auto_setters = True  # Enable auto-generation of setter methods

    # user_id inherited from BaseState

    # Separate stream lists for better organization
    owned_streams: List[dict] = []
    subscribed_streams: List[dict] = []
    public_streams: List[dict] = []

    # Form fields
    new_stream_name: str = ""
    new_stream_description: str = ""
    new_stream_is_public: bool = False
    new_stream_theme: str = "classic"

    # Search functionality
    search_query: str = ""

    # Modal control
    is_create_modal_open: bool = False
    is_edit_modal_open: bool = False
    is_delete_dialog_open: bool = False

    # Edit stream fields
    edit_stream_id: str = ""
    edit_stream_name: str = ""
    edit_stream_description: str = ""
    edit_stream_is_public: bool = False
    edit_stream_theme: str = "classic"

    # Delete stream field
    delete_stream_id: str = ""
    delete_stream_name: str = ""

    # Unsubscribe dialog state
    is_unsubscribe_dialog_open: bool = False
    unsubscribe_stream_id: str = ""
    unsubscribe_stream_name: str = ""
    is_unsubscribing: bool = False

    # Loading states
    is_loading: bool = False
    is_creating: bool = False
    is_editing: bool = False
    is_deleting: bool = False

    error_message: str = ""
    success_message: str = ""

    def on_mount(self):
        """Load user's streams when page loads."""
        print(f"[STREAMS] on_mount() called")

        # Check if user is authenticated (cookie auto-loaded)
        if not self.user_id:
            print(f"[STREAMS] No user_id, redirecting to /")
            return rx.redirect("/")

        print(f"[STREAMS] Calling load_all_streams()")
        yield from self.load_all_streams()  # Properly consume the generator

    def load_owned_streams(self):
        """Load streams owned by the user."""

        if not self.user_id:
            print(f"[LOAD_OWNED] user_id is empty, returning")
            return

        try:
            user_uuid = UUID(self.user_id)
            print(f"[LOAD_OWNED] Converted to UUID: {user_uuid}")
        except ValueError as e:
            print(f"[LOAD_OWNED] UUID conversion failed: {e}")
            return

        try:
            with get_db_session() as session:
                print(f"[LOAD_OWNED] DB session opened, calling get_user_streams")
                user_streams = stream_ops.get_user_streams(session, user_uuid)
                print(f"[LOAD_OWNED] Query returned {len(user_streams)} streams")

                for i, stream in enumerate(user_streams):
                    print(f"[LOAD_OWNED]   Stream {i}: id={stream.id}, name={stream.name}")

                streams_data = [
                    {
                        "id": str(stream.id),
                        "name": stream.name,
                        "slug": stream.slug,
                        "description": stream.description,
                        "is_public": stream.is_public,
                        "theme_name": stream.theme_name,
                    }
                    for stream in user_streams
                ]
                print(f"[LOAD_OWNED] Converted to {len(streams_data)} dict objects")

                self.owned_streams = streams_data
                print(f"[LOAD_OWNED] Set self.owned_streams, length: {len(self.owned_streams)}")
                print(f"[LOAD_OWNED] self.owned_streams value: {self.owned_streams}")
                yield  # Force UI update
                print(f"[LOAD_OWNED] Yielded for UI update")
        except Exception as e:
            print(f"[LOAD_OWNED] Exception: {type(e).__name__}: {e}")
            import traceback
            traceback.print_exc()
            self.error_message = f"Error loading owned streams: {str(e)}"

    def load_subscribed_streams(self):
        """Load streams user is subscribed to."""

        if not self.user_id:
            print(f"[LOAD_SUBSCRIBED] user_id is empty, returning")
            return

        try:
            user_uuid = UUID(self.user_id)
            print(f"[LOAD_SUBSCRIBED] Converted to UUID: {user_uuid}")
        except ValueError as e:
            print(f"[LOAD_SUBSCRIBED] UUID conversion failed: {e}")
            return

        try:
            with get_db_session() as session:
                print(f"[LOAD_SUBSCRIBED] DB session opened, calling get_subscribed_streams")
                subscribed = stream_ops.get_subscribed_streams(session, user_uuid)
                print(f"[LOAD_SUBSCRIBED] Query returned {len(subscribed)} streams")

                for i, stream in enumerate(subscribed):
                    print(f"[LOAD_SUBSCRIBED]   Stream {i}: id={stream.id}, name={stream.name}")

                streams_data = [
                    {
                        "id": str(stream.id),
                        "name": stream.name,
                        "slug": stream.slug,
                        "description": stream.description,
                        "is_public": stream.is_public,
                        "owner_name": "Owner",  # TODO: Get actual owner name
                    }
                    for stream in subscribed
                ]
                print(f"[LOAD_SUBSCRIBED] Converted to {len(streams_data)} dict objects")

                self.subscribed_streams = streams_data
                print(f"[LOAD_SUBSCRIBED] Set self.subscribed_streams, length: {len(self.subscribed_streams)}")
                yield  # Force UI update
                print(f"[LOAD_SUBSCRIBED] Yielded for UI update")
        except Exception as e:
            print(f"[LOAD_SUBSCRIBED] Exception: {type(e).__name__}: {e}")
            import traceback
            traceback.print_exc()
            self.error_message = f"Error loading subscribed streams: {str(e)}"

    def load_public_streams(self):
        """Load public streams for discovery."""
        print(f"[LOAD_PUBLIC] Called")

        if not self.user_id:
            return

        try:
            # Get IDs of streams we already know about to exclude them
            known_ids = {s["id"] for s in self.owned_streams} | {s["id"] for s in self.subscribed_streams}

            from streamscene.core.models import Stream

            with get_db_session() as session:
                # Fetch all public streams
                public_streams = session.query(Stream).filter(Stream.is_public == True).all()

                # Filter out known streams and convert to dict
                self.public_streams = [
                    {
                        "id": str(stream.id),
                        "name": stream.name,
                        "slug": stream.slug,
                        "description": stream.description or "",
                        "is_public": True,
                        "owner_name": (stream.owner.display_name or stream.owner.name or "Unknown") if stream.owner else "Unknown",
                    }
                    for stream in public_streams
                    if str(stream.id) not in known_ids
                ]

                print(f"[LOAD_PUBLIC] Loaded {len(self.public_streams)} new public streams")
                yield

        except Exception as e:
            print(f"[LOAD_PUBLIC] Error: {e}")
            self.error_message = f"Error loading public streams: {str(e)}"

    def subscribe_to_stream(self, stream_id: str):
        """Subscribe to a public stream."""
        if not self.user_id:
            self.error_message = "You must be logged in to subscribe"
            return

        try:
            user_uuid = UUID(self.user_id)
            stream_uuid = UUID(stream_id)
        except ValueError:
            self.error_message = "Invalid ID"
            return

        self.error_message = ""
        yield

        try:
            with get_db_session() as session:
                # Private streams are joined by invitation, not by knowing their id
                stream = stream_ops.get_stream_by_id(session, stream_uuid)
                if not stream or not stream.is_public:
                    self.error_message = "Stream not found"
                    return

                stream_ops.subscribe_to_stream(session, user_uuid, stream_uuid)
                session.commit()

            self.success_message = "Subscribed successfully!"
            yield from self.load_all_streams()
            yield from self.auto_dismiss_success()

        except Exception as e:
            self.error_message = f"Error subscribing: {str(e)}"

    def open_unsubscribe_dialog(self, stream_id: str):
        """Open the unsubscribe confirmation dialog."""
        # Find the stream in subscribed_streams list
        stream = None
        for s in self.subscribed_streams:
            if s["id"] == stream_id:
                stream = s
                break

        if not stream:
            self.error_message = "Stream not found"
            return

        self.unsubscribe_stream_id = stream_id
        self.unsubscribe_stream_name = stream["name"]
        self.is_unsubscribe_dialog_open = True
        self.error_message = ""

    def close_unsubscribe_dialog(self):
        """Close the unsubscribe confirmation dialog."""
        self.is_unsubscribe_dialog_open = False
        self.unsubscribe_stream_id = ""
        self.unsubscribe_stream_name = ""

    def unsubscribe_from_stream(self):
        """Unsubscribe from a stream."""
        if not self.user_id or not self.unsubscribe_stream_id:
            return

        self.is_unsubscribing = True
        self.error_message = ""
        yield

        try:
            user_uuid = UUID(self.user_id)
            stream_uuid = UUID(self.unsubscribe_stream_id)

            with get_db_session() as session:
                stream_ops.unsubscribe_from_stream(session, user_uuid, stream_uuid)
                session.commit()

            self.success_message = f"Unsubscribed from '{self.unsubscribe_stream_name}'"
            self.close_unsubscribe_dialog()
            yield from self.load_all_streams()
            yield from self.auto_dismiss_success()

        except Exception as e:
            self.error_message = f"Error unsubscribing: {str(e)}"
        finally:
            self.is_unsubscribing = False
            yield

    def load_all_streams(self):
        """Load both owned and subscribed streams."""
        yield from self.load_owned_streams()
        yield from self.load_subscribed_streams()
        yield from self.load_public_streams()

    @rx.var
    def filtered_owned_streams(self) -> List[dict]:
        """Filter owned streams based on search query."""
        print(f"[FILTERED] Computing filtered_owned_streams")
        print(f"[FILTERED] owned_streams count: {len(self.owned_streams)}")
        print(f"[FILTERED] owned_streams: {self.owned_streams}")
        print(f"[FILTERED] search_query: '{self.search_query}'")

        if not self.search_query:
            print(f"[FILTERED] No search query, returning all {len(self.owned_streams)} streams")
            return self.owned_streams

        query = self.search_query.lower()
        filtered = [
            stream for stream in self.owned_streams
            if query in stream["name"].lower() or query in stream["description"].lower()
        ]
        print(f"[FILTERED] After filtering with '{query}': {len(filtered)} streams")
        return filtered

    @rx.var
    def filtered_subscribed_streams(self) -> List[dict]:
        """Filter subscribed streams based on search query."""
        if not self.search_query:
            return self.subscribed_streams

        query = self.search_query.lower()
        return [
            stream for stream in self.subscribed_streams
            if query in stream["name"].lower() or query in stream["description"].lower()
        ]

    @rx.var
    def filtered_public_streams(self) -> List[dict]:
        """Filter public streams based on search query."""
        if not self.search_query:
            return self.public_streams

        query = self.search_query.lower()
        return [
            stream for stream in self.public_streams
            if query in stream["name"].lower() or query in stream["description"].lower()
        ]

    def open_create_modal(self):
        """Open the create stream modal."""
        self.is_create_modal_open = True

    def close_create_modal(self):
        """Close the create stream modal and clear form."""
        self.is_create_modal_open = False
        self.new_stream_name = ""
        self.new_stream_description = ""
        self.new_stream_is_public = False
        self.new_stream_theme = "classic"
        self.error_message = ""

    def open_edit_modal(self, stream_id: str):
        """Open the edit stream modal with current stream data."""
        # Find the stream in owned_streams list
        stream = None
        for s in self.owned_streams:
            if s["id"] == stream_id:
                stream = s
                break

        if not stream:
            self.error_message = "Stream not found"
            return

        self.edit_stream_id = stream_id
        self.edit_stream_name = stream["name"]
        self.edit_stream_description = stream["description"]
        self.edit_stream_is_public = stream["is_public"]
        self.edit_stream_theme = stream.get("theme_name", "classic")
        self.is_edit_modal_open = True
        self.error_message = ""

    def close_edit_modal(self):
        """Close the edit stream modal and clear form."""
        self.is_edit_modal_open = False
        self.edit_stream_id = ""
        self.edit_stream_name = ""
        self.edit_stream_description = ""
        self.edit_stream_is_public = False
        self.edit_stream_theme = "classic"
        self.error_message = ""

    def open_delete_dialog(self, stream_id: str):
        """Open the delete confirmation dialog."""
        # Find the stream in owned_streams list
        stream = None
        for s in self.owned_streams:
            if s["id"] == stream_id:
                stream = s
                break

        if not stream:
            self.error_message = "Stream not found"
            return

        self.delete_stream_id = stream_id
        self.delete_stream_name = stream["name"]
        self.is_delete_dialog_open = True
        self.error_message = ""

    def close_delete_dialog(self):
        """Close the delete confirmation dialog."""
        self.is_delete_dialog_open = False
        self.delete_stream_id = ""
        self.delete_stream_name = ""

    def create_stream(self):
        """Create a new stream."""
        if not self.new_stream_name.strip():
            self.error_message = "Stream name is required"
            return

        # Validate user_id before attempting UUID conversion
        if not self.user_id:
            self.error_message = "You must be logged in to create a stream"
            return rx.redirect("/")

        try:
            owner_uuid = UUID(self.user_id)
        except ValueError:
            # Invalid UUID format - user needs to log in again
            self.error_message = "Invalid session. Please log in again."
            return rx.redirect("/")

        self.is_creating = True
        self.error_message = ""
        yield

        try:
            with get_db_session() as session:
                stream = stream_ops.create_stream(
                    session,
                    owner_id=owner_uuid,
                    name=self.new_stream_name,
                    description=self.new_stream_description,
                    is_public=self.new_stream_is_public,
                    theme_name=self.new_stream_theme,
                )
                session.commit()

                # Add to owned_streams for instant UI update
                self.owned_streams.append({
                    "id": str(stream.id),
                    "name": stream.name,
                    "slug": stream.slug,
                    "description": stream.description,
                    "is_public": stream.is_public,
                    "theme_name": stream.theme_name,
                })

                self.success_message = f"Stream '{self.new_stream_name}' created successfully!"
                self.close_create_modal()  # Close modal and clear form
                yield  # Force UI update

                # Auto-dismiss success message after 3 seconds
                yield from self.auto_dismiss_success()
        except Exception as e:
            self.error_message = f"Error creating stream: {str(e)}"
        finally:
            self.is_creating = False
            yield

    def edit_stream(self):
        """Edit an existing stream."""
        if not self.edit_stream_name.strip():
            self.error_message = "Stream name is required"
            return

        if not self.edit_stream_id:
            self.error_message = "No stream selected for editing"
            return

        try:
            stream_uuid = UUID(self.edit_stream_id)
        except ValueError:
            self.error_message = "Invalid stream ID"
            return

        self.is_editing = True
        self.error_message = ""
        yield

        try:
            with get_db_session() as session:
                if not self.user_id or not is_stream_owner(session, UUID(self.user_id), stream_uuid):
                    self.error_message = "Only the owner can edit this stream"
                    return

                stream = stream_ops.update_stream(
                    session,
                    stream_id=stream_uuid,
                    name=self.edit_stream_name,
                    description=self.edit_stream_description,
                    is_public=self.edit_stream_is_public,
                    theme_name=self.edit_stream_theme,
                )

                if not stream:
                    self.error_message = "Stream not found"
                    return

                session.commit()

                # Update the stream in owned_streams list for instant UI update
                for i, s in enumerate(self.owned_streams):
                    if s["id"] == self.edit_stream_id:
                        self.owned_streams[i] = {
                            "id": str(stream.id),
                            "name": stream.name,
                            "slug": stream.slug,
                            "description": stream.description,
                            "is_public": stream.is_public,
                            "theme_name": stream.theme_name,
                        }
                        break

                self.success_message = f"Stream '{self.edit_stream_name}' updated successfully!"
                self.close_edit_modal()
                yield

                # Auto-dismiss success message after 3 seconds
                yield from self.auto_dismiss_success()
        except Exception as e:
            self.error_message = f"Error updating stream: {str(e)}"
        finally:
            self.is_editing = False
            yield

    def delete_stream(self):
        """Delete a stream."""
        if not self.delete_stream_id:
            self.error_message = "No stream selected for deletion"
            return

        try:
            stream_uuid = UUID(self.delete_stream_id)
        except ValueError:
            self.error_message = "Invalid stream ID"
            return

        self.is_deleting = True
        self.error_message = ""
        yield

        try:
            with get_db_session() as session:
                if not self.user_id or not is_stream_owner(session, UUID(self.user_id), stream_uuid):
                    self.error_message = "Only the owner can delete this stream"
                    return

                success = stream_ops.delete_stream(session, stream_uuid)

                if not success:
                    self.error_message = "Stream not found"
                    return

                session.commit()

                # Remove from owned_streams list for instant UI update
                self.owned_streams = [
                    s for s in self.owned_streams if s["id"] != self.delete_stream_id
                ]

                stream_name = self.delete_stream_name
                self.success_message = f"Stream '{stream_name}' deleted successfully!"
                self.close_delete_dialog()
                yield

                # Auto-dismiss success message after 3 seconds
                yield from self.auto_dismiss_success()
        except Exception as e:
            self.error_message = f"Error deleting stream: {str(e)}"
        finally:
            self.is_deleting = False
            yield

    def auto_dismiss_success(self):
        """Auto-dismiss success message after 3 seconds."""
        import asyncio
        import time

        # Wait 3 seconds
        time.sleep(3)

        # Clear success message
        self.success_message = ""
        yield

    # logout() method inherited from BaseState


def _row_main(stream: dict, *extra) -> rx.Component:
    """Name and description; the whole block opens the stream."""
    return rx.link(
        rx.box(rx.el.span(stream["name"]), *extra, class_name="ss-row-name"),
        rx.box(stream["description"], class_name="ss-row-sub"),
        href=f"/stream-posts?id={stream['id']}",
        class_name="ss-row-main",
        underline="none",
    )


def _icon_action(icon: str, label: str, handler, **props) -> rx.Component:
    return rx.icon_button(
        rx.icon(icon, size=18),
        on_click=handler, variant="ghost", margin="0",
        aria_label=label, title=label, **{"color_scheme": "gray", **props},
    )


def owned_stream_row(stream: dict) -> rx.Component:
    return rx.box(
        _row_main(
            stream,
            rx.badge(
                rx.cond(stream["is_public"], "Public", "Private"),
                color_scheme=rx.cond(stream["is_public"], "green", "gray"),
            ),
        ),
        rx.box(
            _icon_action("pencil", "Edit stream", StreamsState.open_edit_modal(stream["id"])),
            _icon_action("trash_2", "Delete stream", StreamsState.open_delete_dialog(stream["id"]),
                         color_scheme="red"),
            class_name="ss-row-actions",
        ),
        class_name="ss-row",
    )


def _owner(stream: dict) -> rx.Component:
    return rx.el.span("by ", stream["owner_name"], class_name="ss-row-sub",
                      style={"fontFamily": "var(--default-font-family)"})


def subscribed_stream_row(stream: dict) -> rx.Component:
    return rx.box(
        _row_main(stream, _owner(stream)),
        rx.button("Unsubscribe", variant="soft", color_scheme="red", size="2",
                  on_click=StreamsState.open_unsubscribe_dialog(stream["id"])),
        class_name="ss-row",
    )


def public_stream_row(stream: dict) -> rx.Component:
    return rx.box(
        _row_main(stream, _owner(stream)),
        rx.button("Subscribe", variant="soft", size="2",
                  on_click=StreamsState.subscribe_to_stream(stream["id"])),
        class_name="ss-row",
    )


def stream_section(title: str, streams_var, row, empty: str) -> rx.Component:
    """A titled list of streams, with a line of text when it is empty."""
    return rx.el.section(
        rx.heading(title, as_="h2"),
        rx.box(
            rx.cond(
                streams_var.length() > 0,
                rx.foreach(streams_var, row),
                rx.box(empty, class_name="ss-empty"),
            ),
            class_name="ss-panel",
        ),
        class_name="ss-section",
    )


def create_stream_modal() -> rx.Component:
    """Modal dialog for creating a new stream."""
    return rx.dialog.root(
        rx.dialog.content(
            rx.vstack(
                rx.dialog.title("Create New Stream"),
                rx.dialog.description(
                    "Create a new stream to share messages with family and friends."
                ),
                rx.input(
                    placeholder="Stream name",
                    value=StreamsState.new_stream_name,
                    on_change=StreamsState.set_new_stream_name,
                    size="3",
                ),
                rx.text_area(
                    placeholder="Description (optional)",
                    value=StreamsState.new_stream_description,
                    on_change=StreamsState.set_new_stream_description,
                    size="3",
                    rows="3",
                ),
                rx.checkbox(
                    "Make this stream public",
                    checked=StreamsState.new_stream_is_public,
                    on_change=StreamsState.set_new_stream_is_public,
                    size="3",
                ),
                rx.cond(
                    StreamsState.error_message,
                    rx.callout(
                        StreamsState.error_message,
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
                            on_click=StreamsState.close_create_modal,
                            disabled=StreamsState.is_creating,
                        )
                    ),
                    rx.button(
                        rx.cond(
                            StreamsState.is_creating,
                            rx.spinner(size="3"),
                            "Create Stream",
                        ),
                        on_click=StreamsState.create_stream,
                        size="3",
                        disabled=StreamsState.is_creating,
                    ),
                    spacing="3",
                    justify="end",
                    width="100%",
                ),
                spacing="4",
                width="100%",
            ),
            size="3",
            max_width="500px",
        ),
        open=StreamsState.is_create_modal_open,
        on_open_change=StreamsState.set_is_create_modal_open,
    )


def edit_stream_modal() -> rx.Component:
    """Modal dialog for editing a stream."""
    return rx.dialog.root(
        rx.dialog.content(
            rx.vstack(
                rx.dialog.title("Edit Stream"),
                rx.dialog.description(
                    "Update your stream's name, description, or visibility."
                ),
                rx.input(
                    placeholder="Stream name",
                    value=StreamsState.edit_stream_name,
                    on_change=StreamsState.set_edit_stream_name,
                    size="3",
                ),
                rx.text_area(
                    placeholder="Description (optional)",
                    value=StreamsState.edit_stream_description,
                    on_change=StreamsState.set_edit_stream_description,
                    size="3",
                    rows="3",
                ),
                rx.checkbox(
                    "Make this stream public",
                    checked=StreamsState.edit_stream_is_public,
                    on_change=StreamsState.set_edit_stream_is_public,
                    size="3",
                ),
                rx.cond(
                    StreamsState.error_message,
                    rx.callout(
                        StreamsState.error_message,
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
                            on_click=StreamsState.close_edit_modal,
                            disabled=StreamsState.is_editing,
                        )
                    ),
                    rx.button(
                        rx.cond(
                            StreamsState.is_editing,
                            rx.spinner(size="3"),
                            "Save Changes",
                        ),
                        on_click=StreamsState.edit_stream,
                        size="3",
                        disabled=StreamsState.is_editing,
                    ),
                    spacing="3",
                    justify="end",
                    width="100%",
                ),
                spacing="4",
                width="100%",
            ),
            size="3",
            max_width="500px",
        ),
        open=StreamsState.is_edit_modal_open,
        on_open_change=StreamsState.set_is_edit_modal_open,
    )


def delete_confirmation_dialog() -> rx.Component:
    """Dialog for confirming stream deletion."""
    return rx.alert_dialog.root(
        rx.alert_dialog.content(
            rx.alert_dialog.title("Delete Stream"),
            rx.alert_dialog.description(
                rx.vstack(
                    rx.text(
                        f"Are you sure you want to delete this stream?",
                        size="3",
                    ),
                    rx.text(
                        rx.text.strong(StreamsState.delete_stream_name),
                        size="3",
                    ),
                    rx.text(
                        "This action cannot be undone. All posts in this stream will be permanently deleted.",
                        size="2",
                        color="var(--red-11)",
                    ),
                    spacing="2",
                    align="start",
                ),
            ),
            rx.hstack(
                rx.alert_dialog.cancel(
                    rx.button(
                        "Cancel",
                        variant="soft",
                        color_scheme="gray",
                        size="3",
                        disabled=StreamsState.is_deleting,
                    )
                ),
                rx.alert_dialog.action(
                    rx.button(
                        rx.cond(
                            StreamsState.is_deleting,
                            rx.spinner(size="3"),
                            "Delete Stream",
                        ),
                        on_click=StreamsState.delete_stream,
                        color_scheme="red",
                        size="3",
                        disabled=StreamsState.is_deleting,
                    )
                ),
                spacing="3",
                justify="end",
                width="100%",
            ),
        ),
        open=StreamsState.is_delete_dialog_open,
        on_open_change=StreamsState.set_is_delete_dialog_open,
    )


def unsubscribe_confirmation_dialog() -> rx.Component:
    """Dialog for confirming unsubscription."""
    return rx.alert_dialog.root(
        rx.alert_dialog.content(
            rx.alert_dialog.title("Unsubscribe from Stream"),
            rx.alert_dialog.description(
                rx.vstack(
                    rx.text(
                        f"Are you sure you want to unsubscribe from this stream?",
                        size="3",
                    ),
                    rx.text(
                        rx.text.strong(StreamsState.unsubscribe_stream_name),
                        size="3",
                    ),
                    rx.text(
                        "You will no longer see posts from this stream.",
                        size="2",
                        color="var(--gray-11)",
                    ),
                    spacing="2",
                    align="start",
                ),
            ),
            rx.hstack(
                rx.alert_dialog.cancel(
                    rx.button(
                        "Cancel",
                        variant="soft",
                        color_scheme="gray",
                        size="3",
                        disabled=StreamsState.is_unsubscribing,
                    )
                ),
                rx.alert_dialog.action(
                    rx.button(
                        rx.cond(
                            StreamsState.is_unsubscribing,
                            rx.spinner(size="3"),
                            "Unsubscribe",
                        ),
                        on_click=StreamsState.unsubscribe_from_stream,
                        color_scheme="red",
                        size="3",
                        disabled=StreamsState.is_unsubscribing,
                    )
                ),
                spacing="3",
                justify="end",
                width="100%",
            ),
        ),
        open=StreamsState.is_unsubscribe_dialog_open,
        on_open_change=StreamsState.set_is_unsubscribe_dialog_open,
    )


def streams() -> rx.Component:
    """Streams: yours, the ones you follow, and public ones to join."""
    content = page(
        page_title(
            "Streams",
            "Each frame shows one stream. Anyone who follows a stream can see its posts.",
            rx.button(rx.icon("plus", size=18), "New stream",
                      on_click=StreamsState.open_create_modal, size="3"),
        ),
        messages(StreamsState.error_message, StreamsState.success_message),
        rx.input(
            rx.input.slot(rx.icon("search", size=18)),
            placeholder="Search streams",
            aria_label="Search streams",
            value=StreamsState.search_query,
            on_change=StreamsState.set_search_query,
            size="3",
            width="100%",
        ),
        stream_section("Yours", StreamsState.filtered_owned_streams, owned_stream_row,
                       "You have no streams yet. Create one to start posting."),
        stream_section("Following", StreamsState.filtered_subscribed_streams, subscribed_stream_row,
                       "Streams you subscribe to show up here."),
        stream_section("Public streams", StreamsState.filtered_public_streams, public_stream_row,
                       "No other public streams right now."),
        create_stream_modal(),
        edit_stream_modal(),
        delete_confirmation_dialog(),
        unsubscribe_confirmation_dialog(),
        on_mount=StreamsState.on_mount,
    )
    return authenticated_layout(content, current_page="streams")
