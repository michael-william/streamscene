import os

import reflex as rx

SITE_URL = "https://streamscene.dataandstories.com"
# The site still answers on http without redirecting. Drop the http entry once it redirects.
SITE_ORIGINS = f"{SITE_URL},http://streamscene.dataandstories.com"

config = rx.Config(
    app_name="streamscene",
    backend_host="0.0.0.0",
    backend_port=8000,
    frontend_port=3000,
    api_url=SITE_URL,
    deploy_url=SITE_URL,
    # Only our own pages may call the server with a visitor's cookies. Reflex applies this
    # to the device API and the live connection too. A preview sets ALLOWED_ORIGINS (comma separated).
    cors_allowed_origins=os.getenv("ALLOWED_ORIGINS", SITE_ORIGINS).split(","),
    # Serve uploaded files from the uploads directory
    uploaded_files_dir="/var/lib/streamscene/uploads",
    plugins=[
        rx.plugins.SitemapPlugin(),
        rx.plugins.TailwindV4Plugin(),
    ]
)