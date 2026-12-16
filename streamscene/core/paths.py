"""Folders the app reads and writes, worked out from where the code lives.

A second checkout (a design preview, a test copy) therefore keeps to its own files
instead of writing into the live ones.
"""

from pathlib import Path

APP_ROOT = Path(__file__).resolve().parents[2]

FONTS_DIR = APP_ROOT / "fonts"
BACKGROUNDS_DIR = APP_ROOT / "backgrounds"
POST_UPLOADS_DIR = APP_ROOT / "uploads" / "posts"
RENDERED_DIR = APP_ROOT / "cache" / "rendered"

# Reflex serves .web/build/client; .web/public is copied into it at the next build
WEB_PUBLIC_DIR = APP_ROOT / ".web" / "public"
WEB_BUILD_DIR = APP_ROOT / ".web" / "build" / "client"
