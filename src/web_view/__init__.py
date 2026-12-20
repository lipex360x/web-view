"""web-view: reusable CDP / Playwright toolkit for driving Chrome.

The helpers live in the `cdp` subpackage:

    from web_view import cdp

    with cdp.connect(port=9222) as (_, context):
        page = cdp.find_page(context, url_contains="example.com")
        cdp.click(page, "button", "Submit")
"""

from . import cdp

__all__ = ["cdp"]
