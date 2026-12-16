"""
PIL-based E Ink image renderer for StreamScene posts.

This module generates 800x480 PNG images for Waveshare 7.3" E Ink displays.
Supports two post types:
1. Picture posts - uploaded image + text comment
2. Meme posts - text overlay on background image

Inspired by InkyPi's PIL rendering approach.
"""

from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageFilter, ImageEnhance
from typing import Optional, Tuple, Literal
from pathlib import Path
import textwrap
import re
import logging
from datetime import datetime

from .paths import FONTS_DIR

logger = logging.getLogger(__name__)

# Import new modular image processing
from streamscene.core.image_processing import process_image_for_display, ImageFitMode

# Display constants
DISPLAY_WIDTH = 800
DISPLAY_HEIGHT = 480
BORDER_RADIUS = 20  # Rounded corner radius in pixels

# Layout constants
TOP_BAR_HEIGHT = 60
PADDING = 40
CONTENT_AREA_WIDTH = DISPLAY_WIDTH - (2 * PADDING)
CONTENT_AREA_HEIGHT = DISPLAY_HEIGHT - TOP_BAR_HEIGHT - PADDING

# Font size ranges
MIN_FONT_SIZE = 20
MAX_FONT_SIZE = 60  # Reduced from 72 for better proportions in narrow text column
TOP_BAR_FONT_SIZE = 24

# Font family mappings (regular, bold)
FONT_FILES = {
    "montserrat": ("Montserrat-Regular.ttf", "Montserrat-Bold.ttf"),
    "roboto": ("Roboto-Regular.ttf", "Roboto-Bold.ttf"),
    "pacifico": ("Pacifico-Regular.ttf", "Pacifico-Bold.ttf"),
}

# Portrait layout split (60/40)
PORTRAIT_IMAGE_WIDTH = 480
PORTRAIT_TEXT_WIDTH = 280  # Remaining space after padding


def parse_markdown_to_plain_text(text: str) -> str:
    """
    Convert markdown syntax to plain text for E Ink rendering.

    Removes markdown formatting characters while preserving content:
    - **bold** → bold
    - *italic* → italic
    - [link text](url) → link text

    Note: E Ink rendering currently uses single-font rendering.
    Future enhancement: Support actual bold/italic fonts with mixed text rendering.

    Args:
        text: Markdown-formatted text

    Returns:
        Plain text with markdown syntax removed
    """
    if not text:
        return ""

    # Remove bold: **text** → text
    text = re.sub(r'\*\*(.+?)\*\*', r'\1', text)

    # Remove italic: *text* → text (but not ** from bold)
    text = re.sub(r'(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)', r'\1', text)

    # Remove links: [text](url) → text
    text = re.sub(r'\[(.+?)\]\(.+?\)', r'\1', text)

    return text


class ImageRenderer:
    """Renders StreamScene posts using PIL: 800x480 for frames, or the same layout enlarged."""

    def __init__(self, fonts_dir: str | Path = FONTS_DIR, scale: float = 1, soft_shadow: bool = False):
        """Initialize renderer. soft_shadow replaces the text outline, for screens that can show it."""
        self.soft_shadow = soft_shadow
        self.fonts_dir = Path(fonts_dir)
        self._font_cache = {}
        self.scale = scale
        self.width = self._px(DISPLAY_WIDTH)
        self.height = self._px(DISPLAY_HEIGHT)
        self.top_bar = self._px(TOP_BAR_HEIGHT)
        self.padding = self._px(PADDING)
        self.image_column = self._px(PORTRAIT_IMAGE_WIDTH)
        self.text_column = self._px(PORTRAIT_TEXT_WIDTH)

    def _px(self, size: int) -> int:
        """A size from the 800x480 layout in this renderer's pixels."""
        return round(size * self.scale)

    def _get_font(self, size: int, bold: bool = False, family: str = "montserrat") -> ImageFont.FreeTypeFont:
        """Get cached font at a size from the 800x480 layout."""
        font_regular, font_bold = FONT_FILES.get(family, FONT_FILES["montserrat"])
        font_name = font_bold if bold else font_regular
        cache_key = (font_name, size)

        if cache_key not in self._font_cache:
            font_path = self.fonts_dir / font_name
            if not font_path.exists():
                # Fallback to default font if custom font not found
                logger.warning(f"Font not found: {font_path}, using default")
                self._font_cache[cache_key] = ImageFont.load_default()
            else:
                self._font_cache[cache_key] = ImageFont.truetype(str(font_path), self._px(size))

        return self._font_cache[cache_key]

    def _apply_rounded_corners(self, image: Image.Image, radius: Optional[int] = None) -> Tuple[Image.Image, Image.Image]:
        """
        Apply rounded corners to an image, returning image and mask for compositing.

        Args:
            image: PIL Image to process
            radius: Corner radius in pixels, or None for the standard one

        Returns:
            Tuple of (RGBA image with rounded corners, mask for pasting)
        """
        if radius is None:
            radius = self._px(BORDER_RADIUS)

        # Convert to RGBA if needed
        if image.mode != "RGBA":
            image = image.convert("RGBA")

        # Create a rounded rectangle mask
        mask = Image.new("L", image.size, 0)
        draw = ImageDraw.Draw(mask)
        draw.rounded_rectangle(
            [(0, 0), (image.width - 1, image.height - 1)],
            radius=radius,
            fill=255
        )

        return image, mask

    def _wrap_text(self, text: str, font: ImageFont.FreeTypeFont, max_width: int) -> str:
        """
        Wrap text to fit within max_width, breaking at word boundaries.

        Returns multiline string with newlines.
        """
        words = text.split()
        lines = []
        current_line = []

        # Use a temporary draw object for text measurement
        temp_img = Image.new("RGB", (1, 1))
        draw = ImageDraw.Draw(temp_img)

        for word in words:
            test_line = " ".join(current_line + [word])
            bbox = draw.textbbox((0, 0), test_line, font=font)
            width = bbox[2] - bbox[0]

            if width <= max_width:
                current_line.append(word)
            else:
                if current_line:
                    lines.append(" ".join(current_line))
                current_line = [word]

                # DEBUG: Check if single word exceeds max_width
                word_bbox = draw.textbbox((0, 0), word, font=font)
                word_width = word_bbox[2] - word_bbox[0]
                if word_width > max_width:
                    logger.warning(f"[WRAP] Word '{word}' width {word_width}px exceeds max_width {max_width}px")

        if current_line:
            lines.append(" ".join(current_line))

        return "\n".join(lines)

    def _calculate_optimal_font_size(
        self,
        text: str,
        max_width: int,
        max_height: int,
        min_size: int = MIN_FONT_SIZE,
        max_size: int = MAX_FONT_SIZE,
        font_family: str = "montserrat"
    ) -> Tuple[ImageFont.FreeTypeFont, str]:
        """
        Binary search for largest font size that fits text within constraints.

        Returns (font, wrapped_text) tuple.
        """
        temp_img = Image.new("RGB", (1, 1))
        draw = ImageDraw.Draw(temp_img)

        best_font = None
        best_wrapped = ""
        best_size = min_size

        # Binary search for optimal size
        low, high = min_size, max_size

        while low <= high:
            mid = (low + high) // 2
            font = self._get_font(mid, family=font_family)

            # Wrap text at this font size
            wrapped = self._wrap_text(text, font, max_width)

            # Measure wrapped text
            bbox = draw.multiline_textbbox((0, 0), wrapped, font=font)
            text_width = bbox[2] - bbox[0]
            text_height = bbox[3] - bbox[1]

            # DEBUG: Check individual line widths
            max_line_width = 0
            for line in wrapped.split('\n'):
                line_bbox = draw.textbbox((0, 0), line, font=font)
                line_width = line_bbox[2] - line_bbox[0]
                max_line_width = max(max_line_width, line_width)

            logger.info(f"[SIZE] Font {mid}: multiline_bbox_width={text_width}, max_line_width={max_line_width}, height={text_height}, fits={max_line_width <= max_width and text_height <= max_height}")

            # Check if it fits
            if max_line_width <= max_width and text_height <= max_height:
                # This size works, try larger
                best_font = font
                best_wrapped = wrapped
                best_size = mid
                low = mid + 1
            else:
                # Too large, try smaller
                high = mid - 1

        # Return best fit (or minimum if nothing fits)
        if best_font is None:
            best_font = self._get_font(min_size, family=font_family)
            best_wrapped = self._wrap_text(text, best_font, max_width)

        return best_font, best_wrapped

    def _draw_top_bar(
        self,
        draw: ImageDraw.Draw,
        stream_name: str,
        author_name: str,
        date: datetime,
        text_color: Tuple[int, int, int] = (0, 0, 0),
        outline_color: Optional[Tuple[int, int, int]] = None,
        outline_width: int = 0,
        font_family: str = "montserrat"
    ):
        """
        Draw top info bar: Stream name (left), Author (center), Date (right).

        Supports optional outline for visibility on background images.
        """
        font = self._get_font(TOP_BAR_FONT_SIZE, bold=True, family=font_family)

        # Handle None values
        stream_name = stream_name or "Stream"
        author_name = author_name or "Anonymous"
        date_str = date.strftime("%b %d, %Y")

        # Use outline if width > 0 and color provided
        use_outline = outline_width > 0 and outline_color is not None

        if use_outline:
            # Stream name (left)
            self._draw_text_with_outline(
                draw,
                position=(self.padding, self.top_bar // 2),
                text=stream_name,
                font=font,
                text_color=text_color,
                outline_color=outline_color,
                outline_width=outline_width,
                anchor="lm"
            )
            # Author name (center)
            self._draw_text_with_outline(
                draw,
                position=(self.width // 2, self.top_bar // 2),
                text=author_name,
                font=font,
                text_color=text_color,
                outline_color=outline_color,
                outline_width=outline_width,
                anchor="mm"
            )
            # Date (right)
            self._draw_text_with_outline(
                draw,
                position=(self.width - self.padding, self.top_bar // 2),
                text=date_str,
                font=font,
                text_color=text_color,
                outline_color=outline_color,
                outline_width=outline_width,
                anchor="rm"
            )
        else:
            # Stream name (left)
            draw.text(
                (self.padding, self.top_bar // 2),
                stream_name,
                font=font,
                anchor="lm",
                fill=text_color
            )
            # Author name (center)
            draw.text(
                (self.width // 2, self.top_bar // 2),
                author_name,
                font=font,
                anchor="mm",
                fill=text_color
            )
            # Date (right)
            draw.text(
                (self.width - self.padding, self.top_bar // 2),
                date_str,
                font=font,
                anchor="rm",
                fill=text_color
            )

    def _draw_text_with_outline(
        self,
        draw: ImageDraw.Draw,
        position: Tuple[int, int],
        text: str,
        font: ImageFont.FreeTypeFont,
        text_color: Tuple[int, int, int],
        outline_color: Tuple[int, int, int],
        outline_width: int = 2,
        anchor: str = "mm"
    ):
        """
        Draw text with outline for better visibility on backgrounds.
        """
        # Handle None or empty text
        if not text:
            text = ""

        x, y = position
        outline_width = self._px(outline_width)

        if self.soft_shadow:
            self._draw_soft_shadow(draw, position, text, font, text_color, anchor)
            outline_width = 0

        # Draw outline (8-directional)
        for dx in [-outline_width, 0, outline_width]:
            for dy in [-outline_width, 0, outline_width]:
                if dx != 0 or dy != 0:
                    draw.multiline_text(
                        (x + dx, y + dy),
                        text,
                        font=font,
                        anchor=anchor,
                        fill=outline_color,
                        align="center"
                    )

        # Draw main text on top
        draw.multiline_text(
            position,
            text,
            font=font,
            anchor=anchor,
            fill=text_color,
            align="center"
        )

    def _draw_soft_shadow(
        self,
        draw: ImageDraw.Draw,
        position: Tuple[int, int],
        text: str,
        font: ImageFont.FreeTypeFont,
        text_color: Tuple[int, int, int],
        anchor: str
    ):
        """Blur a shadow behind text: dark for light text, light for dark text."""
        if not text.strip():
            return
        room = self._px(24)  # for the blur to fade out in
        left, top, right, bottom = draw.multiline_textbbox(position, text, font=font, anchor=anchor, align="center")
        left, top = int(left) - room, int(top) - room
        shape = Image.new("L", (int(right) + room - left, int(bottom) + room - top), 0)
        ImageDraw.Draw(shape).multiline_text(
            (position[0] - left, position[1] - top),
            text,
            font=font,
            anchor=anchor,
            fill=255,
            align="center",
            stroke_width=self._px(1)
        )
        color = shadow_color(text_color)
        # A wide, faint layer for busy backgrounds and a tight one for the letter edges
        for blur, strength in ((8, 1.2), (2, 0.7)):
            layer = shape.filter(ImageFilter.GaussianBlur(self._px(blur)))
            draw.bitmap((left, top), layer.point(lambda v: min(255, round(v * strength))), fill=color)

    def render_picture_post(
        self,
        image_path: Optional[str] = None,
        image: Optional[Image.Image] = None,
        text_content: str = "",
        stream_name: str = "",
        author_name: str = "",
        post_date: Optional[datetime] = None,
        text_color: Tuple[int, int, int] = (0, 0, 0),
        outline_color: Tuple[int, int, int] = (255, 255, 255),
        outline_width: int = 2,
        font_family: str = "montserrat",
        background_path: Optional[str] = None
    ) -> Image.Image:
        """
        Render 'Post a Picture' type post.

        Supports both file path (backward compat) and PIL Image (new flow).

        Layout (unified for all image orientations):
        - Left container (60%): Image centered within 480px wide area
        - Right container (40%): Text centered within 280px wide area
        - White background (or custom background if provided)
        - Top bar with stream/author/date
        """
        # Load image from either path or provided PIL Image
        if image is not None:
            uploaded_img = image
        elif image_path is not None:
            uploaded_img = Image.open(image_path)
        else:
            raise ValueError("Must provide either image_path or image parameter")

        # Phones store portrait photos sideways plus an EXIF "rotate me" tag
        uploaded_img = ImageOps.exif_transpose(uploaded_img)

        # Create canvas - use background if provided, else white
        if background_path:
            canvas = Image.open(background_path).convert("RGB")
            canvas = canvas.resize((self.width, self.height), Image.Resampling.LANCZOS)
        else:
            canvas = Image.new("RGB", (self.width, self.height), "white")
        draw = ImageDraw.Draw(canvas)

        # Draw top bar
        if post_date is None:
            post_date = datetime.now()
        self._draw_top_bar(
            draw, stream_name, author_name, post_date,
            text_color=text_color,
            outline_color=outline_color,
            outline_width=outline_width,
            font_family=font_family
        )

        # Parse markdown to plain text for E Ink rendering
        plain_text = parse_markdown_to_plain_text(text_content)

        # Use unified layout for all image orientations
        self._render_unified_layout(
            canvas, draw, uploaded_img, plain_text,
            text_color, outline_color, outline_width, font_family
        )

        return canvas

    def _render_unified_layout(
        self,
        canvas: Image.Image,
        draw: ImageDraw.Draw,
        uploaded_img: Image.Image,
        text_content: str,
        text_color: Tuple[int, int, int],
        outline_color: Tuple[int, int, int],
        outline_width: int = 2,
        font_family: str = "montserrat"
    ):
        """
        Unified layout for all image orientations (landscape, portrait, square).

        Layout:
        - Left container (60%): 480px wide, image centered within it
        - Right container (40%): 280px wide, text centered within it
        - 20px gap between containers
        """
        content_top = self.top_bar + self.padding
        content_height = self.height - content_top - self.padding

        # Left container: 480px wide (60% of display)
        image_container_width = self.image_column
        image_area_width = image_container_width - self.padding  # 440px for image with padding

        # Resize image to fit within left container
        resized_img = ImageOps.contain(uploaded_img, (image_area_width, content_height))

        # Apply rounded corners to the uploaded image
        rounded_img, mask = self._apply_rounded_corners(resized_img)

        # Center image within left container (both horizontally and vertically)
        img_x = self.padding + (image_area_width - resized_img.width) // 2
        img_y = content_top + (content_height - resized_img.height) // 2

        canvas.paste(rounded_img, (img_x, img_y), mask)

        # Right container: Text (280px wide with 20px gap)
        text_x = self.image_column + self._px(20)
        text_max_width = self.text_column - self._px(40)  # 240px for text with padding

        font, wrapped_text = self._calculate_optimal_font_size(
            text_content,
            max_width=text_max_width,
            max_height=content_height,
            font_family=font_family
        )

        # Center text vertically in right container
        self._draw_text_with_outline(
            draw,
            position=(text_x + text_max_width // 2, content_top + content_height // 2),
            text=wrapped_text,
            font=font,
            text_color=text_color,
            outline_color=outline_color,
            outline_width=outline_width,
            anchor="mm"
        )

    def render_meme_post(
        self,
        background_image_path: str,
        text_content: str,
        stream_name: str,
        author_name: str,
        post_date: datetime,
        text_color: Tuple[int, int, int] = (255, 255, 255),
        outline_color: Tuple[int, int, int] = (0, 0, 0),
        outline_width: int = 3,
        font_family: str = "montserrat"
    ) -> Image.Image:
        """
        Render 'Meme It' type post.

        Layout:
        - Background image fills entire screen (800x480)
        - Text overlaid in center with outline
        - Top bar with stream/author/date (with outline for visibility)
        """
        # Load and resize background to fill display
        background = Image.open(background_image_path)
        background = ImageOps.fit(background, (self.width, self.height), Image.LANCZOS)

        # Convert to RGB if needed (some backgrounds might be RGBA/P)
        if background.mode != "RGB":
            background = background.convert("RGB")

        draw = ImageDraw.Draw(background)

        # Draw top bar with outline for visibility
        top_bar_font = self._get_font(TOP_BAR_FONT_SIZE, bold=True, family=font_family)

        # Stream name (left)
        self._draw_text_with_outline(
            draw,
            position=(self.padding, self.top_bar // 2),
            text=stream_name,
            font=top_bar_font,
            text_color=text_color,
            outline_color=outline_color,
            outline_width=outline_width,
            anchor="lm"
        )

        # Author name (center)
        self._draw_text_with_outline(
            draw,
            position=(self.width // 2, self.top_bar // 2),
            text=author_name,
            font=top_bar_font,
            text_color=text_color,
            outline_color=outline_color,
            outline_width=outline_width,
            anchor="mm"
        )

        # Date (right)
        date_str = post_date.strftime("%b %d, %Y")
        self._draw_text_with_outline(
            draw,
            position=(self.width - self.padding, self.top_bar // 2),
            text=date_str,
            font=top_bar_font,
            text_color=text_color,
            outline_color=outline_color,
            outline_width=outline_width,
            anchor="rm"
        )

        # Calculate text area (center of screen, below top bar)
        text_area_top = self.top_bar + self.padding
        text_area_height = self.height - text_area_top - self.padding
        text_area_width = self.width - (2 * self.padding)

        # Parse markdown to plain text for E Ink rendering
        plain_text = parse_markdown_to_plain_text(text_content)

        # Calculate optimal font size for main text
        font, wrapped_text = self._calculate_optimal_font_size(
            plain_text,
            max_width=text_area_width,
            max_height=text_area_height,
            font_family=font_family
        )

        # Draw main text in center with outline
        self._draw_text_with_outline(
            draw,
            position=(self.width // 2, text_area_top + text_area_height // 2),
            text=wrapped_text,
            font=font,
            text_color=text_color,
            outline_color=outline_color,
            outline_width=outline_width,
            anchor="mm"
        )

        return background

    def render_post(
        self,
        post_type: Literal["picture", "meme"],
        text_content: str,
        stream_name: str,
        author_name: str,
        post_date: datetime,
        image_path: Optional[str] = None,
        background_path: Optional[str] = None,
        text_color: Tuple[int, int, int] = (0, 0, 0),
        outline_color: Tuple[int, int, int] = (255, 255, 255),
        font_family: str = "montserrat"
    ) -> Image.Image:
        """
        Main entry point for rendering any post type.

        Args:
            post_type: "picture" or "meme"
            text_content: Post text (max 160 chars)
            stream_name: Name of the stream
            author_name: Post author display name
            post_date: When post was created
            image_path: Path to uploaded image (required for picture posts)
            background_path: Path to background image (required for meme posts)
            text_color: RGB tuple for text color
            outline_color: RGB tuple for outline color
            font_family: Font family name (montserrat, roboto, pacifico)

        Returns:
            PIL Image object (800x480 RGB)
        """
        if post_type == "picture":
            if not image_path:
                raise ValueError("image_path required for picture posts")
            return self.render_picture_post(
                image_path, text_content, stream_name, author_name,
                post_date, text_color, outline_color, font_family=font_family,
                background_path=background_path  # Optional background for picture posts
            )
        elif post_type == "meme":
            if not background_path:
                raise ValueError("background_path required for meme posts")
            return self.render_meme_post(
                background_path, text_content, stream_name, author_name,
                post_date, text_color, outline_color, font_family=font_family
            )
        else:
            raise ValueError(f"Unknown post_type: {post_type}")


# Utility functions for color conversion

def shadow_color(text_color: Tuple[int, int, int]) -> Tuple[int, int, int]:
    """Black or white, whichever contrasts more with the text (WCAG relative luminance)."""
    r, g, b = (
        c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
        for c in (v / 255 for v in text_color)
    )
    # 0.179 is where black and white contrast equally
    return (0, 0, 0) if 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.179 else (255, 255, 255)


def hex_to_rgb(hex_color: str) -> Tuple[int, int, int]:
    """Convert hex color (#RRGGBB) to RGB tuple."""
    hex_color = hex_color.lstrip("#")
    return tuple(int(hex_color[i:i+2], 16) for i in (0, 2, 4))


def rgb_to_hex(rgb: Tuple[int, int, int]) -> str:
    """Convert RGB tuple to hex color (#RRGGBB)."""
    return "#{:02x}{:02x}{:02x}".format(*rgb)
