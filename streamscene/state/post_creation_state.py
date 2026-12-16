"""State management for post creation forms."""

import logging
import base64
import io
from pathlib import Path
from typing import List, Optional
from uuid import UUID

import reflex as rx
from PIL import Image

from streamscene.core.database import get_db_session
from streamscene.core import streams as stream_ops
from streamscene.core.backgrounds import get_all_backgrounds, get_background_path, offered_or_first
from streamscene.core.invites import read_invite
from streamscene.core.image_renderer import ImageRenderer, hex_to_rgb
from streamscene.core.uploads import delete_photo, is_photo_name
from streamscene.core.paths import WEB_BUILD_DIR
from streamscene.pages.base_state import BaseState
from streamscene.components.post_creator.utils import validate_hex_color, format_file_size

logger = logging.getLogger(__name__)

# Font options for dropdown selector
FONT_OPTIONS = [
    {"value": "montserrat", "label": "Montserrat"},
    {"value": "roboto", "label": "Roboto"},
    {"value": "pacifico", "label": "Pacifico"},
]


class PostCreationState(BaseState):
    """
    State for creating Picture and Meme posts.

    Handles:
    - Post type selection (picture/meme)
    - Image uploads (Picture posts)
    - Background selection (Meme posts)
    - Color customization (text + outline)
    - Live preview generation
    - Form validation
    - Post submission
    """

    state_auto_setters = True

    # ========================================
    # FORM STATE
    # ========================================

    # Post type: "picture" or "meme"
    post_type: str = "meme"

    # Common fields
    text_content: str = ""
    text_color: str = "#000000"  # Black
    outline_color: str = "#FFFFFF"  # White
    outline_enabled: bool = True  # Toggle for outline
    outline_width: int = 2  # Outline thickness (1-5)
    selected_font: str = "pacifico"  # Font family

    # Picture post fields
    uploaded_files: list[str] = []  # Filenames of uploaded images
    image_preview_url: str = ""  # URL to preview uploaded image
    image_bytes: bytes = b""  # Stored for submission
    upload_error: str = ""  # Upload error message

    # JavaScript upload sync (hidden inputs)
    js_uploaded_filename: str = ""
    js_uploaded_url: str = ""

    # Picture background (optional, defaults to white)
    picture_background: str = ""  # Empty = white, else filename like "blue.png"
    is_picture_bg_modal_open: bool = False

    # Meme post fields
    selected_background: str = ""  # load_backgrounds picks the first one
    available_backgrounds: List[dict] = []

    # ========================================
    # UI STATE
    # ========================================

    show_preview: bool = False
    preview_image_data: str = ""  # Base64 data URL

    # Loading states
    is_loading_backgrounds: bool = False
    is_uploading_image: bool = False
    is_generating_preview: bool = False
    is_submitting: bool = False

    # Validation & messages
    error_message: str = ""
    validation_errors: List[str] = []
    success_message: str = ""

    # ========================================
    # COMPUTED PROPERTIES
    # ========================================

    @rx.var
    def char_count(self) -> int:
        """Get character count of text content."""
        return len(self.text_content)

    @rx.var
    def is_valid(self) -> bool:
        """Check if form is valid for submission."""
        if not self.text_content.strip():
            return False
        if self.char_count > 160:
            return False
        if self.post_type == "picture" and not self.uploaded_files:
            return False
        if self.post_type == "meme" and not self.selected_background:
            return False
        if not validate_hex_color(self.text_color):
            return False
        if not validate_hex_color(self.outline_color):
            return False
        return True

    @rx.var
    def char_count_color(self) -> str:
        """Get color for character counter."""
        if self.char_count > 160:
            return "red"
        elif self.char_count > 140:
            return "yellow"
        return "gray"

    @rx.var
    def has_uploaded_image(self) -> bool:
        """Check if image has been uploaded."""
        return len(self.uploaded_files) > 0

    @rx.var
    def upload_button_text(self) -> str:
        """Get text for upload button based on state."""
        if self.is_uploading_image:
            return "Uploading..."
        elif self.has_uploaded_image:
            return "Change Image"
        else:
            return "Upload Image"

    # ========================================
    # LIFECYCLE METHODS
    # ========================================

    def on_load(self):
        """Load backgrounds when component mounts."""
        logger.info("[POST_CREATE] Component mounted, loading backgrounds")
        yield from self.load_backgrounds()

    # ========================================
    # POST TYPE SELECTION
    # ========================================

    def select_post_type(self, post_type: str):
        """
        Switch between picture and meme post types.

        Args:
            post_type: "picture" or "meme"
        """
        if post_type not in ["picture", "meme"]:
            logger.error(f"[POST_CREATE] Invalid post type: {post_type}")
            return

        logger.info(f"[POST_CREATE] Switching post type: {self.post_type} -> {post_type}")
        self.post_type = post_type
        self.error_message = ""
        self.validation_errors = []

        # Clear preview when switching types
        self.preview_image_data = ""

        # Clear uploaded image when switching to Meme (free memory)
        if post_type == "meme":
            self.image_bytes = b""
            self.image_preview_url = ""
            logger.info("[POST_CREATE] Cleared uploaded image (switched to Meme)")

    # ========================================
    # BACKGROUND MANAGEMENT
    # ========================================

    def load_backgrounds(self):
        """Load available backgrounds from database."""
        logger.info("[POST_CREATE] Loading backgrounds from database")
        self.is_loading_backgrounds = True
        yield

        try:
            with get_db_session() as session:
                backgrounds = get_all_backgrounds(session, active_only=True)

                self.available_backgrounds = [
                    {
                        "filename": bg.filename,
                        "display_name": bg.display_name,
                    }
                    for bg in backgrounds
                ]

                logger.info(f"[POST_CREATE] Loaded {len(self.available_backgrounds)} backgrounds")

                # Start with a background that is really on offer
                self.selected_background = offered_or_first(
                    self.selected_background,
                    [bg["filename"] for bg in self.available_backgrounds],
                )

        except Exception as e:
            logger.error(f"[POST_CREATE] Error loading backgrounds: {e}", exc_info=True)
            self.error_message = f"Error loading backgrounds: {str(e)}"

        finally:
            self.is_loading_backgrounds = False
            yield

    def select_background(self, filename: str):
        """
        Select a background for meme posts.

        Args:
            filename: Background image filename
        """
        logger.info(f"[POST_CREATE] Background selected: {filename}")
        self.selected_background = filename

        # Clear preview so user re-toggles to regenerate
        self.preview_image_data = ""

    # ========================================
    # IMAGE UPLOAD (Picture posts) - photo_editor.js posts to /api/custom-upload
    # ========================================

    def set_js_uploaded_url(self, url: str):
        """
        Set the uploaded URL from JavaScript and trigger sync.

        This is called when JavaScript updates the hidden input.
        When both filename and URL are set, we sync to the main state.
        """
        self.js_uploaded_url = url

        # If both filename and URL are now set, sync to main state
        if self.js_uploaded_filename and self.js_uploaded_url:
            logger.info(f"[POST_CREATE] Both JS values set, syncing: {self.js_uploaded_filename} -> {self.js_uploaded_url}")
            self.on_upload_success(self.js_uploaded_filename, self.js_uploaded_url)

            # Clear JS values after syncing
            self.js_uploaded_filename = ""
            self.js_uploaded_url = ""

    def on_upload_success(self, filename: str, file_url: str):
        """
        Called after successful upload to /api/custom-upload.

        This handler immediately syncs the uploaded file to Reflex state,
        enabling the submit button and displaying the preview.

        Args:
            filename: Uploaded filename (with extension)
            file_url: URL to access the uploaded file (extensionless for Nginx compatibility)
        """
        logger.info(f"[POST_CREATE] Upload success callback: {filename}")

        if not is_photo_name(filename):
            self.error_message = "Upload failed. Please try again."
            return

        # Update state immediately (no need to wait for submit)
        self.uploaded_files = [filename]
        self.image_preview_url = file_url
        self.preview_image_data = ""  # it shows the photo as it was before
        self.is_uploading_image = False
        self.upload_error = ""

        logger.info(f"[POST_CREATE] File synced to state - preview URL: {file_url}")

    def _photo_path(self) -> Optional[Path]:
        """Uploaded photo on disk. uploaded_files can be set from the browser, so
        the name is checked every time it is used."""
        if not self.uploaded_files or not is_photo_name(self.uploaded_files[0]):
            return None
        return WEB_BUILD_DIR / "uploads" / self.uploaded_files[0]

    def clear_uploaded_image(self):
        """Clear uploaded image and delete from disk."""
        logger.info("[POST_CREATE] Clearing uploaded image")

        if self.uploaded_files:
            delete_photo(self.uploaded_files[0])

        # Clear state
        self.image_preview_url = ""
        self.uploaded_files = []
        self.preview_image_data = ""
        self.picture_background = ""  # Reset background when image removed

    # ========================================
    # PICTURE BACKGROUND MODAL
    # ========================================

    def open_picture_bg_modal(self):
        """Open the picture background selector modal."""
        self.is_picture_bg_modal_open = True

    def close_picture_bg_modal(self):
        """Close the picture background selector modal."""
        self.is_picture_bg_modal_open = False

    def select_picture_background(self, filename: str):
        """Select a background for the picture post."""
        self.picture_background = filename
        self.is_picture_bg_modal_open = False
        self.preview_image_data = ""  # Clear preview for regeneration

    def clear_picture_background(self):
        """Reset picture background to white (default)."""
        self.picture_background = ""
        self.preview_image_data = ""  # Clear preview for regeneration

    # ========================================
    # COLOR CUSTOMIZATION
    # ========================================

    def update_text_color(self, color: str):
        """
        Update text color.

        Args:
            color: Hex color code (e.g., "#000000")
        """
        # Validate hex format
        if not validate_hex_color(color):
            logger.warning(f"[POST_CREATE] Invalid text color format: {color}")
            return

        logger.info(f"[POST_CREATE] Text color updated: {self.text_color} -> {color}")
        self.text_color = color

        # Clear preview so user re-toggles to regenerate
        self.preview_image_data = ""

    def update_outline_color(self, color: str):
        """
        Update outline color.

        Args:
            color: Hex color code (e.g., "#FFFFFF")
        """
        # Validate hex format
        if not validate_hex_color(color):
            logger.warning(f"[POST_CREATE] Invalid outline color format: {color}")
            return

        logger.info(f"[POST_CREATE] Outline color updated: {self.outline_color} -> {color}")
        self.outline_color = color

        # Clear preview so user re-toggles to regenerate
        self.preview_image_data = ""

    def toggle_outline(self):
        """Toggle outline on/off."""
        self.outline_enabled = not self.outline_enabled
        logger.info(f"[POST_CREATE] Outline toggled: {self.outline_enabled}")
        self.preview_image_data = ""

    def update_outline_width(self, width):
        """Update outline width (1-5)."""
        try:
            w = int(width) if isinstance(width, str) else width
            if 1 <= w <= 5:
                logger.info(f"[POST_CREATE] Outline width updated: {self.outline_width} -> {w}")
                self.outline_width = w
                self.preview_image_data = ""
        except (ValueError, TypeError):
            pass

    def update_font(self, font: str):
        """Update font family and invalidate preview."""
        valid_fonts = ["montserrat", "roboto", "pacifico"]
        if font in valid_fonts:
            logger.info(f"[POST_CREATE] Font updated: {self.selected_font} -> {font}")
            self.selected_font = font
            self.preview_image_data = ""

    # ========================================
    # LIVE PREVIEW
    # ========================================

    def toggle_preview(self):
        """Toggle live preview visibility."""
        self.show_preview = not self.show_preview
        logger.info(f"[POST_CREATE] Preview toggled: {self.show_preview}")

        # Always generate preview when showing (to reflect current state)
        if self.show_preview:
            yield from self.generate_preview()

    def generate_preview(self):
        """
        Generate live preview using PIL renderer.

        Creates a base64 data URL of the rendered post.
        """
        logger.info("[POST_CREATE] Generating preview...")
        logger.info(f"[POST_CREATE] outline_enabled={self.outline_enabled}, outline_width={self.outline_width}")
        self.is_generating_preview = True
        self.error_message = ""
        yield

        try:
            renderer = ImageRenderer()

            # Parse colors
            text_color = hex_to_rgb(self.text_color)
            outline_color = hex_to_rgb(self.outline_color)
            effective_outline_width = self.outline_width if self.outline_enabled else 0
            logger.info(f"[POST_CREATE] Effective outline_width={effective_outline_width}")

            # Get metadata (from parent state if available)
            stream_name = getattr(self, "stream_name", "Preview Stream")
            author_name = "You"
            from datetime import datetime
            post_date = datetime.now()

            # Render based on post type
            if self.post_type == "picture":
                uploaded_file_path = self._photo_path()
                if not uploaded_file_path:
                    logger.warning("[POST_CREATE] No image to preview")
                    self.error_message = "Please upload an image to see preview"
                    self.preview_image_data = ""
                    self.is_generating_preview = False
                    yield
                    return

                # Get background path if selected
                picture_bg_path = None
                if self.picture_background:
                    try:
                        picture_bg_path = str(get_background_path(self.picture_background))
                    except FileNotFoundError:
                        logger.warning(f"[POST_CREATE] Picture background not found: {self.picture_background}")

                rendered = renderer.render_picture_post(
                    image_path=str(uploaded_file_path),
                    text_content=self.text_content or "",
                    stream_name=stream_name,
                    author_name=author_name,
                    post_date=post_date,
                    text_color=text_color,
                    outline_color=outline_color,
                    outline_width=effective_outline_width,
                    font_family=self.selected_font,
                    background_path=picture_bg_path
                )

            elif self.post_type == "meme":
                if not self.selected_background:
                    logger.warning("[POST_CREATE] No background selected")
                    self.preview_image_data = ""
                    self.is_generating_preview = False
                    yield
                    return

                background_path = str(get_background_path(self.selected_background))

                rendered = renderer.render_meme_post(
                    background_image_path=background_path,
                    text_content=self.text_content or "",
                    stream_name=stream_name,
                    author_name=author_name,
                    post_date=post_date,
                    text_color=text_color,
                    outline_color=outline_color,
                    outline_width=effective_outline_width,
                    font_family=self.selected_font
                )

            # Convert to base64 data URL
            buffer = io.BytesIO()
            rendered.save(buffer, format="PNG")
            b64_data = base64.b64encode(buffer.getvalue()).decode()
            self.preview_image_data = f"data:image/png;base64,{b64_data}"

            logger.info("[POST_CREATE] Preview generated successfully")

        except Exception as e:
            logger.error(f"[POST_CREATE] Error generating preview: {e}", exc_info=True)
            self.error_message = f"Preview error: {str(e)}"
            self.preview_image_data = ""

        finally:
            self.is_generating_preview = False
            yield

    # ========================================
    # FORM VALIDATION
    # ========================================

    def validate_form(self) -> bool:
        """
        Validate form before submission.

        Returns:
            True if valid, False otherwise (sets validation_errors)
        """
        self.validation_errors = []

        # Check text content
        if not self.text_content.strip():
            self.validation_errors.append("Text content is required")

        if self.char_count > 160:
            self.validation_errors.append("Text is too long (max 160 characters)")

        # Check post-type specific requirements
        if self.post_type == "picture":
            if not self.uploaded_files:
                self.validation_errors.append("Please upload an image")

        elif self.post_type == "meme":
            if not self.selected_background:
                self.validation_errors.append("Please select a background")

        # Check colors
        if not validate_hex_color(self.text_color):
            self.validation_errors.append("Invalid text color")

        if not validate_hex_color(self.outline_color):
            self.validation_errors.append("Invalid outline color")

        is_valid = len(self.validation_errors) == 0

        if not is_valid:
            logger.warning(f"[POST_CREATE] Form validation failed: {self.validation_errors}")
        else:
            logger.info("[POST_CREATE] Form validation passed")

        return is_valid

    # ========================================
    # POST SUBMISSION
    # ========================================

    def submit_post(self, stream_id: str, invite_token: str = ""):
        """
        Submit the post to the database.

        Args:
            stream_id: Stream UUID string
            invite_token: Token from a personal link; it decides the stream and author
        """
        logger.info(f"[POST_CREATE] Submitting {self.post_type} post to stream {stream_id}")

        # Validate form
        if not self.validate_form():
            self.error_message = "Please fix the errors above"
            return

        # Check authentication
        if not self.user_id and not invite_token:
            self.error_message = "You must be logged in to post"
            logger.error("[POST_CREATE] No user_id in state")
            return

        self.is_submitting = True
        self.error_message = ""
        self.success_message = ""
        yield

        uploaded_file_path = None
        try:
            if invite_token:
                with get_db_session() as session:
                    invite = read_invite(session, invite_token)
                    if not invite:
                        raise PermissionError("This link doesn't work any more. Ask for a new one.")
                    user_uuid, stream_uuid = invite.user_id, invite.stream_id
            else:
                user_uuid = UUID(self.user_id)
                stream_uuid = UUID(stream_id)

            # Read image bytes from uploaded file if picture post
            image_bytes = b""
            if self.post_type == "picture":
                uploaded_file_path = self._photo_path()
                if not uploaded_file_path:
                    self.error_message = "Please choose the photo again"
                    return

                logger.info(f"[POST_CREATE] Reading uploaded file: {uploaded_file_path}")
                with open(uploaded_file_path, 'rb') as f:
                    image_bytes = f.read()

                # Validate image
                try:
                    img = Image.open(io.BytesIO(image_bytes))
                    img.verify()
                    logger.info(f"[POST_CREATE] Image validated: {img.size}, mode: {img.mode}")
                except Exception as e:
                    self.error_message = "Invalid image file"
                    logger.error(f"[POST_CREATE] Image validation failed: {e}")
                    return

            with get_db_session() as session:
                # Create post with appropriate parameters
                # Calculate effective outline width (0 if disabled)
                effective_outline_width = self.outline_width if self.outline_enabled else 0

                if self.post_type == "picture":
                    post = stream_ops.create_post(
                        session=session,
                        stream_id=stream_uuid,
                        author_id=user_uuid,
                        text_content=self.text_content,
                        content_type="picture",
                        image_bytes=image_bytes,
                        background_name=self.picture_background if self.picture_background else None,
                        text_color=self.text_color,
                        outline_color=self.outline_color,
                        outline_width=effective_outline_width,
                        font_family=self.selected_font,
                    )

                elif self.post_type == "meme":
                    post = stream_ops.create_post(
                        session=session,
                        stream_id=stream_uuid,
                        author_id=user_uuid,
                        text_content=self.text_content,
                        content_type="meme",
                        background_name=self.selected_background,
                        text_color=self.text_color,
                        outline_color=self.outline_color,
                        outline_width=effective_outline_width,
                        font_family=self.selected_font,
                    )

                session.commit()

                logger.info(f"[POST_CREATE] Post created successfully: {post.id}")

                # Delete uploaded file after successful post creation
                if uploaded_file_path:
                    delete_photo(uploaded_file_path.name)

                # Set success message
                self.success_message = (
                    "Posted! It will be on the frame soon." if invite_token else "Post created successfully!"
                )

                # Clear form
                self.text_content = ""
                self.uploaded_files = []
                self.image_preview_url = ""
                self.preview_image_data = ""
                self.show_preview = False

                if invite_token:
                    return  # no list of posts to reload; the message stays until the next post

                # Trigger reload of stream posts (late import to avoid circular dependency)
                from streamscene.pages.stream_posts import StreamPostsState
                yield StreamPostsState.load_stream_and_posts(stream_id)

                # Auto-dismiss success message after 5 seconds
                yield from self.auto_dismiss_success()

        except PermissionError as e:
            self.error_message = str(e)

        except Exception as e:
            logger.error(f"[POST_CREATE] Error creating post: {e}", exc_info=True)
            self.error_message = f"Error creating post: {str(e)}"

        finally:
            self.is_submitting = False
            yield

    # ========================================
    # AUTO-DISMISS
    # ========================================

    def auto_dismiss_success(self):
        """Auto-dismiss success message after 5 seconds."""
        import time
        time.sleep(5)
        self.success_message = ""
        yield
