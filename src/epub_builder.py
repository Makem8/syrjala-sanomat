"""Standards-compliant EPUB 3 builder for Syrjälä Sanomat using stdlib zipfile.

Features:
- Embeds the 1072x1448 front-page broadsheet PNG as the official book cover
  (so KOReader displays it automatically on the Kindle lock/sleep screen).
- Opens directly to Page 1: an interactive, clickable Front Page grouped by
  Lead Story, Finland / Kotimaa, Technology, and Economics.
- Tapping any headline jumps immediately to the full offline newspaper-styled
  article with drop caps and one-tap '← Back to Front Page' / 'Next Story →' links.
"""

from datetime import datetime
from html import escape
from pathlib import Path
from typing import Dict, List
import uuid
import zipfile

from .config import MASTHEAD_TITLE
from .curator import CuratedEdition
from .fetcher import Article, WeatherReport

NEWSPAPER_CSS = """
body {
  font-family: Georgia, "Palatino Linotype", Palatino, serif;
  color: #000000;
  background: #ffffff;
  margin: 0;
  padding: 0 4%;
  line-height: 1.52;
}
a {
  color: #000000;
  text-decoration: none;
}
.masthead {
  text-align: center;
  border-bottom: 3px solid #000000;
  padding-bottom: 0.45em;
  margin-bottom: 0.35em;
}
.masthead h1 {
  font-size: 1.9em;
  letter-spacing: 0.06em;
  margin: 0.15em 0 0.1em 0;
  text-transform: uppercase;
}
.dateline {
  font-family: sans-serif;
  font-size: 0.75em;
  font-weight: bold;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  border-bottom: 1px solid #000000;
  padding-bottom: 0.45em;
  margin-bottom: 1em;
  text-align: center;
}
.lead-card {
  border-bottom: 2px solid #000000;
  padding-bottom: 0.9em;
  margin-bottom: 1.1em;
}
.kicker {
  font-family: sans-serif;
  font-size: 0.72em;
  font-weight: bold;
  text-transform: uppercase;
  letter-spacing: 0.08em;
  margin-bottom: 0.25em;
}
.lead-link {
  display: block;
  font-size: 1.38em;
  font-weight: bold;
  line-height: 1.18;
  margin-bottom: 0.35em;
  text-decoration: underline;
}
.deck {
  font-size: 0.96em;
  font-style: italic;
  margin: 0.25em 0 0.4em 0;
}
.meta {
  font-family: sans-serif;
  font-size: 0.72em;
  font-weight: bold;
  text-transform: uppercase;
}
.section-heading {
  font-family: sans-serif;
  font-size: 0.85em;
  font-weight: bold;
  letter-spacing: 0.1em;
  text-transform: uppercase;
  border-top: 2px solid #000000;
  border-bottom: 1px solid #000000;
  padding: 0.3em 0;
  margin: 1.1em 0 0.6em 0;
}
.headline-item {
  margin-bottom: 0.85em;
  padding-bottom: 0.65em;
  border-bottom: 1px dotted #000000;
}
.headline-link {
  display: block;
  font-size: 1.08em;
  font-weight: bold;
  line-height: 1.24;
  text-decoration: underline;
  margin-bottom: 0.2em;
}
.headline-summary {
  font-size: 0.88em;
  margin: 0.15em 0 0.2em 0;
}
/* Article View */
.nav-bar {
  font-family: sans-serif;
  font-size: 0.78em;
  font-weight: bold;
  border-bottom: 2px solid #000000;
  padding: 0.45em 0;
  margin-bottom: 1em;
}
.nav-bar a {
  text-decoration: underline;
}
.article-title {
  font-size: 1.5em;
  line-height: 1.16;
  margin: 0.2em 0 0.4em 0;
}
.article-byline {
  font-family: sans-serif;
  font-size: 0.76em;
  font-weight: bold;
  text-transform: uppercase;
  border-top: 1px solid #000000;
  border-bottom: 1px solid #000000;
  padding: 0.35em 0;
  margin-bottom: 1em;
}
.article-body p {
  margin: 0 0 0.85em 0;
  text-align: justify;
}
.dropcap {
  font-size: 1.18em;
  font-weight: bold;
}
.footer-nav {
  font-family: sans-serif;
  font-size: 0.82em;
  font-weight: bold;
  border-top: 2px solid #000000;
  padding-top: 0.7em;
  margin-top: 1.5em;
}
.footer-nav a {
  text-decoration: underline;
}
"""


def _xhtml_wrap(title: str, body_html: str) -> str:
    return f"""<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xml:lang="en" lang="en">
<head>
  <meta charset="utf-8" />
  <title>{escape(title)}</title>
  <link rel="stylesheet" type="text/css" href="styles/newspaper.css" />
</head>
<body>
{body_html}
</body>
</html>
"""


def _build_frontpage_xhtml(
    edition: CuratedEdition,
    weather: WeatherReport,
    edition_dt: datetime,
    href_map: Dict[str, str],
) -> str:
    lead = edition.lead_story
    lead_href = href_map[lead.id]

    sections_order = [
        ("Finland", "FINLAND & HELSINKI  •  KOTIMAA"),
        ("Tech", "TECHNOLOGY  •  TEKNIIKKA"),
        ("Economics", "ECONOMICS & MARKETS  •  TALOUS"),
    ]
    remaining = [a for a in edition.all_stories if a.id != lead.id]

    sections_html = []
    for sec_key, sec_label in sections_order:
        sec_stories = [a for a in remaining if a.section == sec_key]
        if not sec_stories:
            continue
        items_html = []
        for art in sec_stories:
            lang_tag = " [FI]" if art.language == "fi" else ""
            blurb = art.deck or art.summary
            if len(blurb) > 175:
                blurb = blurb[:172].rsplit(" ", 1)[0] + "..."
            items_html.append(
                f"""
                <div class="headline-item">
                  <a class="headline-link" href="{href_map[art.id]}">{escape(art.title)}</a>
                  <div class="headline-summary">{escape(blurb)}</div>
                  <div class="meta">{escape(art.source)}{lang_tag}  •  {art.reading_minutes} min read</div>
                </div>
                """
            )
        sections_html.append(
            f'<div class="section-heading">{escape(sec_label)}</div>'
            + "".join(items_html)
        )

    body = f"""
    <div class="masthead">
      <h1>{escape(MASTHEAD_TITLE)}</h1>
    </div>
    <div class="dateline">
      {escape(edition_dt.strftime("%A, %d %B %Y"))}  •  {escape(weather.summary)}
    </div>

    <div class="lead-card">
      <div class="kicker">LEAD STORY  •  {escape(lead.section.upper())}  •  {escape(lead.source.upper())}</div>
      <a class="lead-link" href="{lead_href}">{escape(lead.title)}</a>
      <div class="deck">{escape(lead.deck or lead.summary)}</div>
      <div class="meta"><a href="{lead_href}">Tap to read full article ({lead.reading_minutes} min) →</a></div>
    </div>

    {''.join(sections_html)}
    """
    return _xhtml_wrap(f"{MASTHEAD_TITLE} — Front Page", body)


def _build_article_xhtml(
    article: Article,
    idx: int,
    all_stories: List[Article],
    href_map: Dict[str, str],
) -> str:
    back_label = (
        "← Takaisin etusivulle (Front Page)"
        if article.language == "fi"
        else "← Back to Front Page"
    )
    paras = article.paragraphs or [article.summary]
    paras_html = []
    for p_i, p in enumerate(paras):
        escaped = escape(p)
        if p_i == 0 and len(escaped) > 1:
            escaped = f'<span class="dropcap">{escaped[0]}</span>{escaped[1:]}'
        paras_html.append(f"<p>{escaped}</p>")

    next_html = ""
    if idx + 1 < len(all_stories):
        nxt = all_stories[idx + 1]
        next_html = (
            f' &#160;|&#160; <a href="{href_map[nxt.id]}">'
            f"Next: {escape(nxt.title[:52])}{'...' if len(nxt.title) > 52 else ''} →</a>"
        )

    deck_html = f'<p class="deck">{escape(article.deck)}</p>' if article.deck else ""
    body = f"""
    <div class="nav-bar">
      <a href="frontpage.xhtml">{escape(back_label)}</a>
    </div>
    <div class="kicker">{escape(article.section.upper())}</div>
    <h1 class="article-title">{escape(article.title)}</h1>
    {deck_html}
    <div class="article-byline">
      {escape(article.source)}  •  {article.reading_minutes} min read
    </div>
    <div class="article-body">
      {''.join(paras_html)}
    </div>
    <div class="footer-nav">
      <a href="frontpage.xhtml">{escape(back_label)}</a>{next_html}
    </div>
    """
    return _xhtml_wrap(article.title, body)


def build_newspaper_epub(
    edition: CuratedEdition,
    weather: WeatherReport,
    cover_png: Path,
    output_epub: Path,
    edition_dt: datetime,
) -> Path:
    """Package cover.png, clickable frontpage.xhtml, and full articles into today.epub."""
    output_epub.parent.mkdir(parents=True, exist_ok=True)
    stories = edition.all_stories
    book_uuid = f"urn:uuid:{uuid.uuid4()}"
    date_str = edition_dt.strftime("%Y-%m-%d")

    href_map = {art.id: f"article_{i+1:02d}.xhtml" for i, art in enumerate(stories)}

    manifest_items = [
        '<item id="css" href="styles/newspaper.css" media-type="text/css"/>',
        '<item id="cover-img" href="images/cover.png" media-type="image/png" properties="cover-image"/>',
        '<item id="cover-page" href="cover.xhtml" media-type="application/xhtml+xml"/>',
        '<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>',
        '<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>',
        '<item id="frontpage" href="frontpage.xhtml" media-type="application/xhtml+xml"/>',
    ]
    # Note: cover-page is linear="no" so KOReader uses cover.png for the sleep screen
    # while opening the book lands straight on Page 1: the clickable Front Page!
    spine_items = [
        '<itemref idref="cover-page" linear="no"/>',
        '<itemref idref="frontpage" linear="yes"/>',
    ]
    nav_lis = ['<li><a href="frontpage.xhtml">Front Page • Etusivu</a></li>']
    ncx_points = [
        """<navPoint id="navPoint-0" playOrder="1">
             <navLabel><text>Front Page • Etusivu</text></navLabel>
             <content src="frontpage.xhtml"/>
           </navPoint>"""
    ]

    for i, art in enumerate(stories):
        item_id = f"art_{i+1:02d}"
        href = href_map[art.id]
        manifest_items.append(
            f'<item id="{item_id}" href="{href}" media-type="application/xhtml+xml"/>'
        )
        spine_items.append(f'<itemref idref="{item_id}" linear="yes"/>')
        label = escape(f"[{art.section}] {art.title}")
        nav_lis.append(f'<li><a href="{href}">{label}</a></li>')
        ncx_points.append(
            f"""<navPoint id="navPoint-{i+1}" playOrder="{i+2}">
                  <navLabel><text>{label}</text></navLabel>
                  <content src="{href}"/>
                </navPoint>"""
        )

    content_opf = f"""<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" unique-identifier="BookId" version="3.0">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:identifier id="BookId">{book_uuid}</dc:identifier>
    <dc:title>{escape(MASTHEAD_TITLE)} — {date_str}</dc:title>
    <dc:language>en</dc:language>
    <dc:language>fi</dc:language>
    <dc:creator>Syrjälä Sanomat Automated Desk</dc:creator>
    <dc:date>{edition_dt.strftime("%Y-%m-%dT%H:%M:%SZ")}</dc:date>
    <meta property="dcterms:modified">{edition_dt.strftime("%Y-%m-%dT%H:%M:%SZ")}</meta>
    <meta name="cover" content="cover-img"/>
  </metadata>
  <manifest>
    {''.join(manifest_items)}
  </manifest>
  <spine toc="ncx">
    {''.join(spine_items)}
  </spine>
</package>
"""

    cover_xhtml = _xhtml_wrap(
        "Cover",
        '<div style="text-align:center;margin:0;padding:0;">'
        '<img src="images/cover.png" alt="Front Cover" style="max-width:100%;height:auto;"/>'
        "</div>",
    )

    nav_xhtml = _xhtml_wrap(
        "Table of Contents",
        f'<nav xmlns:epub="http://www.idpf.org/2007/ops" epub:type="toc" id="toc">'
        f"<h1>{escape(MASTHEAD_TITLE)}</h1><ol>{''.join(nav_lis)}</ol></nav>",
    )

    toc_ncx = f"""<?xml version="1.0" encoding="utf-8"?>
<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">
  <head>
    <meta name="dtb:uid" content="{book_uuid}"/>
  </head>
  <docTitle><text>{escape(MASTHEAD_TITLE)} — {date_str}</text></docTitle>
  <navMap>
    {''.join(ncx_points)}
  </navMap>
</ncx>
"""

    container_xml = """<?xml version="1.0" encoding="UTF-8"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
  <rootfiles>
    <rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>
  </rootfiles>
</container>
"""

    with zipfile.ZipFile(output_epub, "w") as zf:
        # EPUB spec requires uncompressed 'mimetype' as the very first entry
        zf.writestr(
            "mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED
        )
        zf.writestr(
            "META-INF/container.xml", container_xml, compress_type=zipfile.ZIP_DEFLATED
        )
        zf.writestr(
            "OEBPS/content.opf", content_opf, compress_type=zipfile.ZIP_DEFLATED
        )
        zf.writestr("OEBPS/toc.ncx", toc_ncx, compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("OEBPS/nav.xhtml", nav_xhtml, compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr(
            "OEBPS/cover.xhtml", cover_xhtml, compress_type=zipfile.ZIP_DEFLATED
        )
        zf.writestr(
            "OEBPS/styles/newspaper.css",
            NEWSPAPER_CSS,
            compress_type=zipfile.ZIP_DEFLATED,
        )
        zf.write(
            cover_png, "OEBPS/images/cover.png", compress_type=zipfile.ZIP_DEFLATED
        )
        zf.writestr(
            "OEBPS/frontpage.xhtml",
            _build_frontpage_xhtml(edition, weather, edition_dt, href_map),
            compress_type=zipfile.ZIP_DEFLATED,
        )
        for i, art in enumerate(stories):
            zf.writestr(
                f"OEBPS/{href_map[art.id]}",
                _build_article_xhtml(art, i, stories, href_map),
                compress_type=zipfile.ZIP_DEFLATED,
            )

    return output_epub
