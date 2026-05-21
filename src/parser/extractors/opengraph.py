"""OpenGraph and standard meta tag extraction."""


def extract_opengraph(html: str) -> dict[str, str]:
    """
    Extract Open Graph meta tags from HTML.
    Returns a flat dict: {"title": "...", "description": "...", "image": "...", ...}
    """
    from selectolax.parser import HTMLParser

    tree = HTMLParser(html)
    og: dict[str, str] = {}

    for meta in tree.css("meta"):
        attrs = meta.attributes

        # og:* properties
        prop = attrs.get("property", "")
        if prop.startswith("og:"):
            key = prop[3:]  # strip "og:" prefix
            content = attrs.get("content", "").strip()
            if key and content:
                og[key] = content
            continue

        # twitter:* as fallback
        name = attrs.get("name", "")
        if name.startswith("twitter:"):
            key = name[8:]
            content = attrs.get("content", "").strip()
            if key and content and key not in og:
                og[key] = content

    return og
