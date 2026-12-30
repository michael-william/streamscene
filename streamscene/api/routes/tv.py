"""The page a TV opens, and the feed behind it. Rules live in core/tv.py.

The page is plain HTML instead of Reflex because TVs run old browsers.
"""

import base64
import hashlib
import os
import re
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from sqlalchemy.orm import Session

from streamscene.api.dependencies import get_db
from streamscene.core import tv
from streamscene.core.models import utc_now

router = APIRouter()

COOKIE = "ss_tv"
COOKIE_AGE = 400 * 24 * 3600  # The longest browsers allow; renewed whenever the page opens

PAGE = (Path(__file__).parent.parent / "tv.html").read_text()
CAST_RECEIVER = (Path(__file__).parent.parent / "tv_cast_receiver.html").read_text()
CAST_SENDER = (Path(__file__).parent.parent / "tv_cast_sender.html").read_text()


def _csp_hash(tag: str) -> str:
    inline = re.search(rf"<{tag}>(.*?)</{tag}>", PAGE, re.S).group(1)
    return "'sha256-" + base64.b64encode(hashlib.sha256(inline.encode()).digest()).decode() + "'"


PAGE_HEADERS = {
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
    "X-Robots-Tag": "noindex",
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": (
        "default-src 'none'; img-src 'self'; media-src 'self'; font-src 'self'; connect-src 'self'; "
        f"style-src {_csp_hash('style')}; script-src {_csp_hash('script')}; "
        "base-uri 'none'; form-action 'none'; frame-ancestors 'self'"
    ),
}
# The Cast pages load Google's Cast library, so they get no script rules of their own
CAST_HEADERS = {
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
    "X-Robots-Tag": "noindex",
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": "base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
}
PRIVATE = {"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"}


def _site() -> str:
    return os.getenv("FRONTEND_URL", "").rstrip("/")


def _set_cookie(response, code: str, token: str) -> None:
    response.set_cookie(
        COOKIE, token, max_age=COOKIE_AGE, path=f"/tv/{code}",
        httponly=True, samesite="strict", secure=_site().startswith("https://"),
    )


def _screen(db: Session, code: str):
    screen = tv.get_screen_by_code(db, code)
    if not screen:
        raise HTTPException(status_code=404, detail="Unknown address")
    return screen


def _allowed(db: Session, code: str, token: str):
    """The screen and connection of a TV that may see the feed, else 401."""
    screen = _screen(db, code)
    connection = tv.find_connection(db, screen, token)
    if not connection or not connection.allowed_at:
        raise HTTPException(status_code=401, detail="Not connected")
    return screen, connection


def _tv_name(agent: str) -> str:
    for mark, name in (("Tizen", "Samsung TV"), ("Web0S", "LG TV"), ("webOS", "LG TV"), ("AFT", "Fire TV"),
                       ("CrKey", "Chromecast"), ("Apple TV", "Apple TV"), ("Android TV", "Android TV"), ("iPhone", "iPhone"),
                       ("iPad", "iPad"), ("Macintosh", "Mac"), ("Windows", "Windows computer")):
        if mark in agent:
            return name
    return "Web browser"


@router.get("/cast/receiver", response_class=HTMLResponse)
def cast_receiver():
    """The app a TV with Chromecast built in runs (Cast app 367C10A9). Holds nothing private."""
    return HTMLResponse(CAST_RECEIVER, headers=CAST_HEADERS)


@router.get("/{code}", response_class=HTMLResponse)
def tv_page(code: str, request: Request, ss_tv: str = Cookie(""), db: Session = Depends(get_db)):
    """The page itself. It is the same for everyone and holds nothing private."""
    # The TV's cookie only works on https, and on one spelling of the address
    insecure = _site().startswith("https://") and request.headers.get("x-forwarded-proto") == "http"
    if insecure or code != code.lower():
        if not re.fullmatch(r"[A-Za-z0-9]{1,16}", code):
            raise HTTPException(status_code=404)
        return RedirectResponse(f"{_site()}/tv/{code.lower()}", status_code=307)
    screen = tv.get_screen_by_code(db, code)
    response = HTMLResponse(PAGE, status_code=200 if screen else 404, headers=PAGE_HEADERS)
    if screen and tv.find_connection(db, screen, ss_tv):
        _set_cookie(response, code, ss_tv)
    return response


@router.post("/{code}/connect")
def connect(code: str, request: Request, ss_tv: str = Cookie(""), db: Session = Depends(get_db)):
    """Ask to connect, or pick up the request or connection this TV already has."""
    screen = _screen(db, code)
    connection = tv.find_connection(db, screen, ss_tv)
    token = None
    if not connection:
        asked = tv.request_connection(db, screen, _tv_name(request.headers.get("user-agent", "")))
        if not asked:
            db.rollback()
            return JSONResponse({"status": "busy"}, headers=PRIVATE)
        connection, token = asked
        db.commit()
    body = {"status": "allowed"} if connection.allowed_at else {"status": "waiting", "number": connection.number}
    response = JSONResponse(body, headers=PRIVATE)
    if token:
        _set_cookie(response, code, token)
    return response


@router.get("/{code}/cast", response_class=HTMLResponse)
def cast_sender(code: str, db: Session = Depends(get_db)):
    """Starts the receiver on a Chromecast TV from Chrome, and tells it this address."""
    if code != code.lower():
        raise HTTPException(status_code=404)
    _screen(db, code)
    return HTMLResponse(CAST_SENDER, headers=CAST_HEADERS)


@router.get("/{code}/feed")
def feed(code: str, ss_tv: str = Cookie(""), db: Session = Depends(get_db)):
    """What to show now. Also how the owner sees that a TV is on."""
    screen, connection = _allowed(db, code, ss_tv)
    posts, message = tv.get_feed(db, screen)
    body = {
        "interval": screen.interval,
        "message": message,
        # The file name changes when a post is edited, so the TV knows to load it again
        "posts": [
            {"id": str(p.id), "version": hashlib.sha256(tv.get_picture(p).name.encode()).hexdigest()[:12]}
            for p in posts
        ],
    }
    connection.last_seen = utc_now()
    db.commit()
    return JSONResponse(body, headers=PRIVATE)


@router.get("/{code}/image/{post_id}")
def image(code: str, post_id: UUID, ss_tv: str = Cookie(""), db: Session = Depends(get_db)):
    """One picture, only while it is part of this TV's feed."""
    screen, _ = _allowed(db, code, ss_tv)
    post = next((p for p in tv.get_feed(db, screen)[0] if p.id == post_id), None)
    if not post:
        raise HTTPException(status_code=404, detail="Not in this feed")
    return FileResponse(tv.get_picture(post), headers=PRIVATE)
