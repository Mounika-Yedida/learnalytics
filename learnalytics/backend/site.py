"""Public address, search engine files and the home page."""
import html
import os

from flask import Blueprint, Response, request

bp = Blueprint("site", __name__)


def public_url():
    """The address users see. Set APP_URL in production; Render also provides its own."""
    url = os.environ.get("APP_URL") or os.environ.get("RENDER_EXTERNAL_URL")
    if url:
        return url.rstrip("/")
    return request.host_url.rstrip("/")


@bp.get("/robots.txt")
def robots():
    return Response("User-agent: *\nAllow: /api/me\nAllow: /api/config\nDisallow: /api/\n"
                    f"Sitemap: {public_url()}/sitemap.xml\n", mimetype="text/plain")


@bp.get("/sitemap.xml")
def sitemap():
    return Response('<?xml version="1.0" encoding="UTF-8"?>\n'
                    '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                    f"<url><loc>{html.escape(public_url())}/</loc></url></urlset>\n",
                    mimetype="application/xml")


def home(static):
    """index.html with the canonical address and, if set, the Search Console verification tag."""
    page = (static / "index.html").read_text(encoding="utf-8")
    tags = f'<link rel="canonical" href="{html.escape(public_url())}/">'
    code = os.environ.get("GOOGLE_SITE_VERIFICATION")
    if code:
        tags += f'\n  <meta name="google-site-verification" content="{html.escape(code)}">'
    return Response(page.replace("</head>", f"  {tags}\n</head>"), mimetype="text/html")
