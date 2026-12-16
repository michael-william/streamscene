#!/usr/bin/env python3
"""Make the larger TV pictures for posts from before they existed. Safe to run again.

Text on a background can be drawn again. Photos cannot, because they were not kept;
TVs go on showing the frame image for those.

--all also redraws the TV pictures that exist, for when their look has changed.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from streamscene.core import streams
from streamscene.core.database import get_db_session
from streamscene.core.models import Post


def main():
    redraw = "--all" in sys.argv[1:]
    made = there = impossible = failed = 0
    with get_db_session() as session:
        for post in session.query(Post).filter(Post.processed_image_path.isnot(None)):
            exists = streams.tv_image_path(post.processed_image_path).is_file()
            if exists and not (redraw and streams.can_rerender_post(post)):
                there += 1
            elif not streams.can_rerender_post(post):
                impossible += 1
            else:
                author = post.author
                name = author.display_name or author.name or author.username or "Anonymous"
                try:
                    streams.render_tv_image(post, post.stream.name, name, post.processed_image_path)
                    made += 1
                except Exception as e:
                    failed += 1
                    print(f"Post {post.id}: {e}")
    print(f"Made {made}, already there {there}, photos not kept {impossible}, failed {failed}")


if __name__ == "__main__":
    main()
