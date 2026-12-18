"""Standards-compliant EPUB 3 builder for Syrjälä Sanomat.

Builds a true multi-page broadsheet newspaper experience compatible with both
Apple Books (macOS) and KOReader/CREngine (Kindle):
- Page 1 (frontpage.xhtml): Broadsheet Front Page with masthead, weather & edition
  ear-boxes, two-column lead + secondary stories, and clickable Inside Index.
- Section Pages (section_*.xhtml): Broadsheet-styled Economics, Tech, and Finland
  pages with clickable story cards and excerpts.
- Individual Articles (article_*.xhtml): Newspaper article layout with running
  header, ruled byline, floated drop cap, pull-quote callout, and section/front
  navigation.
"""

from datetime import datetime
from html import escape
from pathlib import Path
from typing import Dict, List, Tuple
import uuid
import zipfile

from .config import MASTHEAD_TITLE
from .curator import CuratedEdition
from .fetcher import Article, WeatherReport

NEWSPAPER_CSS = """
body {
  font-family: Georgia, "Palatino Linotype", Palatino, "Times New Roman", serif;
  color: #000000;
  background: #ffffff;
  margin: 0;
  padding: 0 3%;
  line-height: 1.46;
}
a {
  color: #000000;
  text-decoration: none;
}
a.action-link, .headline-link, .lead-link, .index-link {
  text-decoration: underline;
}

/* --- Broadsheet Masthead & Ear Boxes (table layout for CREngine + WebKit) --- */
.masthead-table {
  display: table;
  width: 100%;
  border-collapse: collapse;
  margin-top: 0.2em;
  margin-bottom: 0.35em;
}
.masthead-cell-ear {
  display: table-cell;
  width: 24%;
  vertical-align: middle;
  border: 1.5px solid #000000;
  padding: 0.35em 0.45em;
  font-family: "Helvetica Neue", Arial, sans-serif;
  font-size: 0.68em;
  line-height: 1.25;
}
.masthead-cell-center {
  display: table-cell;
  width: 52%;
  vertical-align: middle;
  text-align: center;
  padding: 0 0.4em;
}
.ear-label {
  font-weight: bold;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  font-size: 0.85em;
  margin-bottom: 0.15em;
}
.ear-big {
  font-size: 1.22em;
  font-weight: bold;
}
.masthead-title {
  font-size: 1.75em;
  font-weight: bold;
  letter-spacing: 0.05em;
  line-height: 1.05;
  text-transform: uppercase;
  margin: 0;
}
.masthead-sub {
  font-family: "Helvetica Neue", Arial, sans-serif;
  font-size: 0.62em;
  font-weight: bold;
  letter-spacing: 0.14em;
  margin-top: 0.25em;
}
.dateline-bar {
  display: table;
  width: 100%;
  border-top: 3px solid #000000;
  border-bottom: 1.5px solid #000000;
  padding: 0.3em 0;
  margin-bottom: 0.8em;
  font-family: "Helvetica Neue", Arial, sans-serif;
  font-size: 0.68em;
  font-weight: bold;
  text-transform: uppercase;
  letter-spacing: 0.05em;
}
.dateline-left { display: table-cell; text-align: left; }
.dateline-center { display: table-cell; text-align: center; }
.dateline-right { display: table-cell; text-align: right; }

/* --- Two-Column Broadsheet Grid (table layout for e-ink compatibility) --- */
.broadsheet-grid {
  display: table;
  width: 100%;
  table-layout: fixed;
  border-collapse: collapse;
}
.col-main {
  display: table-cell;
  width: 59%;
  vertical-align: top;
  padding-right: 0.8em;
  border-right: 1px solid #000000;
}
.col-side {
  display: table-cell;
  width: 41%;
  vertical-align: top;
  padding-left: 0.8em;
}
.col-half-left {
  display: table-cell;
  width: 50%;
  vertical-align: top;
  padding-right: 0.75em;
  border-right: 1px solid #000000;
}
.col-half-right {
  display: table-cell;
  width: 50%;
  vertical-align: top;
  padding-left: 0.75em;
}

.kicker {
  font-family: "Helvetica Neue", Arial, sans-serif;
  font-size: 0.66em;
  font-weight: bold;
  text-transform: uppercase;
  letter-spacing: 0.08em;
  margin-bottom: 0.2em;
}
.lead-link {
  display: block;
  font-size: 1.45em;
  font-weight: bold;
  line-height: 1.12;
  margin-bottom: 0.3em;
}
.second-link {
  display: block;
  font-size: 1.18em;
  font-weight: bold;
  line-height: 1.16;
  margin-bottom: 0.25em;
  text-decoration: underline;
}
.headline-link {
  display: block;
  font-size: 1.05em;
  font-weight: bold;
  line-height: 1.18;
  margin-bottom: 0.22em;
}
.deck {
  font-size: 0.92em;
  font-style: italic;
  line-height: 1.32;
  margin: 0.2em 0 0.35em 0;
}
.meta {
  font-family: "Helvetica Neue", Arial, sans-serif;
  font-size: 0.66em;
  font-weight: bold;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  margin-bottom: 0.45em;
}
.excerpt {
  font-size: 0.88em;
  line-height: 1.42;
  text-align: justify;
  margin: 0 0 0.55em 0;
}
.dropcap-float {
  float: left;
  font-size: 2.65em;
  line-height: 0.82;
  font-weight: bold;
  padding-right: 0.12em;
  padding-top: 0.04em;
}
.rule-thick {
  border-top: 2px solid #000000;
  margin: 0.65em 0;
}
.rule-thin {
  border-top: 1px solid #000000;
  margin: 0.6em 0;
}
.side-card {
  padding-bottom: 0.55em;
  margin-bottom: 0.55em;
  border-bottom: 1px solid #000000;
}
.index-box {
  border: 2px solid #000000;
  padding: 0.55em 0.65em;
  margin-top: 0.4em;
}
.index-header {
  font-family: "Helvetica Neue", Arial, sans-serif;
  font-size: 0.7em;
  font-weight: bold;
  text-transform: uppercase;
  letter-spacing: 0.08em;
  border-bottom: 1.5px solid #000000;
  padding-bottom: 0.25em;
  margin-bottom: 0.45em;
}
.index-item {
  font-size: 0.8em;
  line-height: 1.28;
  margin-bottom: 0.42em;
}
.index-tag {
  font-family: "Helvetica Neue", Arial, sans-serif;
  font-size: 0.78em;
  font-weight: bold;
  border: 1px solid #000000;
  padding: 0 0.25em;
  margin-right: 0.25em;
}

/* --- Section Navigation Bar --- */
.section-nav {
  border-top: 2.5px solid #000000;
  border-bottom: 1.5px solid #000000;
  padding: 0.38em 0;
  margin-top: 0.85em;
  font-family: "Helvetica Neue", Arial, sans-serif;
  font-size: 0.72em;
  font-weight: bold;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  text-align: center;
}
.section-nav a {
  text-decoration: underline;
  margin: 0 0.4em;
}

/* --- Section Page Header --- */
.section-banner {
  border-top: 3px solid #000000;
  border-bottom: 2px solid #000000;
  padding: 0.4em 0;
  margin-bottom: 0.75em;
  display: table;
  width: 100%;
}
.section-banner-title {
  display: table-cell;
  font-size: 1.35em;
  font-weight: bold;
  text-transform: uppercase;
  letter-spacing: 0.06em;
}
.section-banner-page {
  display: table-cell;
  text-align: right;
  vertical-align: middle;
  font-family: "Helvetica Neue", Arial, sans-serif;
  font-size: 0.72em;
  font-weight: bold;
  text-transform: uppercase;
}
.section-story-box {
  border-bottom: 1px solid #000000;
  padding-bottom: 0.65em;
  margin-bottom: 0.75em;
}

/* --- Individual Newspaper Article Page --- */
.running-header {
  display: table;
  width: 100%;
  border-bottom: 2px solid #000000;
  padding: 0.35em 0;
  margin-bottom: 0.75em;
  font-family: "Helvetica Neue", Arial, sans-serif;
  font-size: 0.72em;
  font-weight: bold;
  text-transform: uppercase;
  letter-spacing: 0.05em;
}
.running-left { display: table-cell; text-align: left; }
.running-right { display: table-cell; text-align: right; }
.running-header a { text-decoration: underline; }

.article-headline {
  font-size: 1.62em;
  font-weight: bold;
  line-height: 1.14;
  margin: 0.15em 0 0.3em 0;
}
.article-deck {
  font-size: 1.02em;
  font-style: italic;
  line-height: 1.35;
  margin: 0 0 0.6em 0;
}
.article-byline-bar {
  border-top: 2px solid #000000;
  border-bottom: 1px solid #000000;
  padding: 0.32em 0;
  margin-bottom: 0.9em;
  font-family: "Helvetica Neue", Arial, sans-serif;
  font-size: 0.72em;
  font-weight: bold;
  text-transform: uppercase;
  letter-spacing: 0.05em;
}
.article-body p {
  font-size: 0.98em;
  line-height: 1.54;
  text-align: justify;
  margin: 0 0 0.75em 0;
}
.article-body p.indented {
  text-indent: 1.3em;
}
.pull-quote {
  border-top: 2px solid #000000;
  border-bottom: 2px solid #000000;
  padding: 0.55em 0.6em;
  margin: 0.85em 0.4em;
  font-size: 1.05em;
  font-style: italic;
  font-weight: bold;
  line-height: 1.34;
  text-align: center;
}
.end-mark {
  text-align: center;
  font-family: "Helvetica Neue", Arial, sans-serif;
  font-size: 0.75em;
  font-weight: bold;
  letter-spacing: 0.15em;
  margin: 0.9em 0 0.4em 0;
}
.article-footer-nav {
  border-top: 2.5px solid #000000;
  border-bottom: 1.5px solid #000000;
  padding: 0.48em 0;
  margin-top: 0.75em;
  font-family: "Helvetica Neue", Arial, sans-serif;
  font-size: 0.76em;
  font-weight: bold;
}
.article-footer-nav a {
  text-decoration: underline;
}
"""

SECTIONS_META: List[Tuple[str, str, str, str]] = [
    ("Economics", "section_economics.xhtml", "ECONOMICS & MARKETS • TALOUS", "Page 2"),
    ("Tech", "section_tech.xhtml", "TECHNOLOGY • TEKNIIKKA", "Page 3"),
    ("Finland", "section_finland.xhtml", "FINLAND & HELSINKI • KOTIMAA", "Page 4"),
]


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


def _dropcap_paragraph(text: str, extra_class: str = "excerpt") -> str:
    escaped = escape(text)
    if len(escaped) > 1:
        return f'<p class="{extra_class}"><span class="dropcap-float">{escaped[0]}</span>{escaped[1:]}</p>'
    return f'<p class="{extra_class}">{escaped}</p>'


def _build_frontpage_xhtml(
    edition: CuratedEdition,
    weather: WeatherReport,
    edition_dt: datetime,
    href_map: Dict[str, str],
) -> str:
    lead = edition.lead_story
    lead_href = href_map[lead.id]
    lead_p1 = lead.paragraphs[0] if lead.paragraphs else lead.summary
    lead_p2 = lead.paragraphs[1] if len(lead.paragraphs) > 1 else ""

    secondary = edition.front_page_stories[:3]
    left_second = secondary[0] if len(secondary) > 0 else None
    right_stories = secondary[1:3]

    total = len(edition.all_stories)
    fi_count = sum(1 for a in edition.all_stories if a.language == "fi")
    en_pct = round(((total - fi_count) / max(1, total)) * 100)
    fi_pct = 100 - en_pct
    edition_badge = (
        "FINLAND BREAKING"
        if edition.major_finland_news
        else f"{total} STORIES • {en_pct}% EN / {fi_pct}% FI"
    )

    left_second_html = ""
    if left_second:
        ls_href = href_map[left_second.id]
        ls_p1 = left_second.paragraphs[0] if left_second.paragraphs else left_second.summary
        left_second_html = f"""
        <div class="rule-thick"></div>
        <div class="kicker">{escape(left_second.section.upper())} • {escape(left_second.source.upper())}</div>
        <a class="second-link" href="{ls_href}">{escape(left_second.title)}</a>
        {f'<p class="deck">{escape(left_second.deck)}</p>' if left_second.deck else ''}
        <div class="meta">By {escape(left_second.source)} • {left_second.reading_minutes} min • <a class="action-link" href="{ls_href}">Read full story →</a></div>
        <p class="excerpt">{escape(ls_p1[:260])}{'...' if len(ls_p1) > 260 else ''}</p>
        """

    right_cards_html = "".join(
        f"""
        <div class="side-card">
          <div class="kicker">{escape(s.section.upper())} • {escape(s.source.upper())}</div>
          <a class="headline-link" href="{href_map[s.id]}">{escape(s.title)}</a>
          <p class="deck">{escape((s.deck or s.summary)[:155])}</p>
          <div class="meta">{s.reading_minutes} min read • <a class="action-link" href="{href_map[s.id]}">Open →</a></div>
        </div>
        """
        for s in right_stories
    )

    inside_items_html = "".join(
        f"""
        <div class="index-item">
          <span class="index-tag">{escape(a.section.upper())}</span>
          <a class="index-link" href="{href_map[a.id]}"><strong>{escape(a.title)}</strong></a>
          <span class="meta"> ({escape(a.source)}, {a.reading_minutes}m)</span>
        </div>
        """
        for a in edition.inside_stories
    )

    sec_links = " &#160;•&#160; ".join(
        f'<a href="{fname}">{escape(sec)} ({page})</a>'
        for sec, fname, _, page in SECTIONS_META
        if any(a.section == sec for a in edition.all_stories)
    )

    body = f"""
    <div class="masthead-table">
      <div class="masthead-cell-ear">
        <div class="ear-label">{escape(weather.city)} Weather</div>
        <div class="ear-big">{weather.temp_c}°C • {escape(weather.condition)}</div>
        <div>H:{weather.high_c}°C / L:{weather.low_c}°C</div>
      </div>
      <div class="masthead-cell-center">
        <h1 class="masthead-title">{escape(MASTHEAD_TITLE)}</h1>
        <div class="masthead-sub">HELSINKI • TECH • ECONOMICS • KOTIMAA</div>
      </div>
      <div class="masthead-cell-ear" style="text-align:right;">
        <div class="ear-label">Morning Edition</div>
        <div><strong>{escape(edition_badge)}</strong></div>
        <div>{edition_dt.strftime("%H:%M")} EET</div>
      </div>
    </div>

    <div class="dateline-bar">
      <span class="dateline-left">{escape(edition_dt.strftime("%A, %d %B %Y"))}</span>
      <span class="dateline-center">HELSINKI, SUOMI</span>
      <span class="dateline-right">PAGE 1 • FRONT PAGE</span>
    </div>

    <div class="broadsheet-grid">
      <div class="col-main">
        <div class="kicker">LEAD STORY • {escape(lead.section.upper())} • {escape(lead.source.upper())}</div>
        <a class="lead-link" href="{lead_href}">{escape(lead.title)}</a>
        <p class="deck">{escape(lead.deck or lead.summary)}</p>
        <div class="meta">By {escape(lead.source)} • {lead.reading_minutes} min • <a class="action-link" href="{lead_href}">Read full article →</a></div>
        {_dropcap_paragraph(lead_p1, "excerpt")}
        {f'<p class="excerpt">{escape(lead_p2[:280])}{"..." if len(lead_p2) > 280 else ""}</p>' if lead_p2 else ''}
        {left_second_html}
      </div>

      <div class="col-side">
        {right_cards_html}
        <div class="index-box">
          <div class="index-header">Inside Today's Paper • Tap Any Headline</div>
          {inside_items_html}
        </div>
      </div>
    </div>

    <div class="section-nav">
      Sections: {sec_links}
    </div>
    """
    return _xhtml_wrap(f"{MASTHEAD_TITLE} — Front Page", body)


def _build_section_xhtml(
    sec_key: str,
    sec_banner: str,
    page_label: str,
    stories: List[Article],
    edition_dt: datetime,
    href_map: Dict[str, str],
) -> str:
    left_stories = [s for i, s in enumerate(stories) if i % 2 == 0]
    right_stories = [s for i, s in enumerate(stories) if i % 2 == 1]

    def _render_card(art: Article, is_first: bool = False) -> str:
        href = href_map[art.id]
        lang_tag = " [FI]" if art.language == "fi" else ""
        p1 = art.paragraphs[0] if art.paragraphs else art.summary
        excerpt_html = (
            _dropcap_paragraph(p1[:300] + ("..." if len(p1) > 300 else ""), "excerpt")
            if is_first
            else f'<p class="excerpt">{escape(p1[:240])}{"..." if len(p1) > 240 else ""}</p>'
        )
        return f"""
        <div class="section-story-box">
          <div class="kicker">{escape(art.source.upper())}{lang_tag} • {art.reading_minutes} MIN READ</div>
          <a class="second-link" href="{href}">{escape(art.title)}</a>
          {f'<p class="deck">{escape(art.deck)}</p>' if art.deck else ''}
          {excerpt_html}
          <div class="meta"><a class="action-link" href="{href}">Read full article →</a></div>
        </div>
        """

    left_html = "".join(_render_card(s, is_first=(i == 0)) for i, s in enumerate(left_stories))
    right_html = "".join(_render_card(s, is_first=False) for s in right_stories)

    other_links = " &#160;•&#160; ".join(
        f'<a href="{fname}">{escape(s)} ({pg})</a>'
        for s, fname, _, pg in SECTIONS_META
        if s != sec_key
    )

    body = f"""
    <div class="running-header">
      <span class="running-left"><a href="frontpage.xhtml">← Back to Front Page</a></span>
      <span class="running-right">{escape(MASTHEAD_TITLE)} • {escape(edition_dt.strftime("%d %b %Y"))}</span>
    </div>

    <div class="section-banner">
      <span class="section-banner-title">{escape(sec_banner)}</span>
      <span class="section-banner-page">{escape(page_label)}</span>
    </div>

    <div class="broadsheet-grid">
      <div class="col-half-left">
        {left_html}
      </div>
      <div class="col-half-right">
        {right_html if right_html else '<p class="excerpt">More dispatches inside.</p>'}
      </div>
    </div>

    <div class="section-nav">
      <a href="frontpage.xhtml">Page 1: Front Page</a> &#160;•&#160; {other_links}
    </div>
    """
    return _xhtml_wrap(f"{MASTHEAD_TITLE} — {sec_key}", body)


def _build_article_xhtml(
    article: Article,
    idx: int,
    all_stories: List[Article],
    edition_dt: datetime,
    href_map: Dict[str, str],
    section_href_map: Dict[str, str],
) -> str:
    is_fi = article.language == "fi"
    back_front = "← Etusivu (Front Page)" if is_fi else "← Front Page"
    sec_href = section_href_map.get(article.section, "frontpage.xhtml")
    back_sec = f"← {article.section}"

    paras = article.paragraphs or [article.summary]
    paras_html: List[str] = []
    # Insert a classic newspaper pull-quote from paragraph 2 if article has >= 4 paragraphs
    pull_quote_idx = 2 if len(paras) >= 4 else -1

    for p_i, p in enumerate(paras):
        if p_i == 0:
            paras_html.append(_dropcap_paragraph(p, extra_class=""))
        else:
            cls = ' class="indented"' if p_i != pull_quote_idx else ""
            paras_html.append(f"<p{cls}>{escape(p)}</p>")
        if p_i == pull_quote_idx:
            snippet = p.split(". ")[0].strip()
            if 35 <= len(snippet) <= 180:
                if not snippet.endswith((".", "!", "?")):
                    snippet += "."
                paras_html.append(f'<div class="pull-quote">“{escape(snippet)}”</div>')

    next_html = ""
    if idx + 1 < len(all_stories):
        nxt = all_stories[idx + 1]
        next_html = (
            f' &#160;|&#160; <a href="{href_map[nxt.id]}">'
            f"Next: {escape(nxt.title[:46])}{'...' if len(nxt.title) > 46 else ''} →</a>"
        )

    deck_html = f'<p class="article-deck">{escape(article.deck)}</p>' if article.deck else ""
    body = f"""
    <div class="running-header">
      <span class="running-left">
        <a href="frontpage.xhtml">{escape(back_front)}</a> &#160;|&#160; <a href="{sec_href}">{escape(back_sec)}</a>
      </span>
      <span class="running-right">{escape(MASTHEAD_TITLE)} • {escape(article.section.upper())}</span>
    </div>

    <div class="kicker">{escape(article.section.upper())} • {escape(edition_dt.strftime("%A, %d %B %Y"))}</div>
    <h1 class="article-headline">{escape(article.title)}</h1>
    {deck_html}
    <div class="article-byline-bar">
      By {escape(article.source)} &#160;•&#160; {article.reading_minutes} min read
    </div>

    <div class="article-body">
      {''.join(paras_html)}
    </div>

    <div class="end-mark">■ ■ ■</div>

    <div class="article-footer-nav">
      <a href="frontpage.xhtml">{escape(back_front)}</a> &#160;|&#160; <a href="{sec_href}">{escape(back_sec)}</a>{next_html}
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
    """Package cover.png, broadsheet Front Page, Section Pages, and full Articles into today.epub."""
    output_epub.parent.mkdir(parents=True, exist_ok=True)
    stories = edition.all_stories
    book_uuid = f"urn:uuid:{uuid.uuid4()}"
    date_str = edition_dt.strftime("%Y-%m-%d")

    href_map = {art.id: f"article_{i+1:02d}.xhtml" for i, art in enumerate(stories)}
    section_href_map = {sec: fname for sec, fname, _, _ in SECTIONS_META}

    manifest_items = [
        '<item id="css" href="styles/newspaper.css" media-type="text/css"/>',
        '<item id="cover-img" href="images/cover.png" media-type="image/png" properties="cover-image"/>',
        '<item id="cover-page" href="cover.xhtml" media-type="application/xhtml+xml"/>',
        '<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>',
        '<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>',
        '<item id="frontpage" href="frontpage.xhtml" media-type="application/xhtml+xml"/>',
    ]
    spine_items = [
        '<itemref idref="cover-page" linear="no"/>',
        '<itemref idref="frontpage" linear="yes"/>',
    ]
    nav_lis = ['<li><a href="frontpage.xhtml">Page 1: Front Page • Etusivu</a></li>']
    ncx_points = [
        """<navPoint id="navPoint-0" playOrder="1">
             <navLabel><text>Page 1: Front Page • Etusivu</text></navLabel>
             <content src="frontpage.xhtml"/>
           </navPoint>"""
    ]

    play_order = 2
    active_sections: List[Tuple[str, str, str, str, List[Article]]] = []
    for sec_key, fname, banner, pg_label in SECTIONS_META:
        sec_stories = [a for a in stories if a.section == sec_key]
        if not sec_stories:
            continue
        sec_id = f"sec_{sec_key.lower()}"
        manifest_items.append(
            f'<item id="{sec_id}" href="{fname}" media-type="application/xhtml+xml"/>'
        )
        spine_items.append(f'<itemref idref="{sec_id}" linear="yes"/>')
        nav_lis.append(f'<li><a href="{fname}">{escape(pg_label)}: {escape(sec_key)}</a></li>')
        ncx_points.append(
            f"""<navPoint id="navPoint-{play_order}" playOrder="{play_order}">
                  <navLabel><text>{escape(pg_label)}: {escape(sec_key)}</text></navLabel>
                  <content src="{fname}"/>
                </navPoint>"""
        )
        play_order += 1
        active_sections.append((sec_key, fname, banner, pg_label, sec_stories))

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
            f"""<navPoint id="navPoint-{play_order}" playOrder="{play_order}">
                  <navLabel><text>{label}</text></navLabel>
                  <content src="{href}"/>
                </navPoint>"""
        )
        play_order += 1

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
        for sec_key, fname, banner, pg_label, sec_stories in active_sections:
            zf.writestr(
                f"OEBPS/{fname}",
                _build_section_xhtml(
                    sec_key, banner, pg_label, sec_stories, edition_dt, href_map
                ),
                compress_type=zipfile.ZIP_DEFLATED,
            )
        for i, art in enumerate(stories):
            zf.writestr(
                f"OEBPS/{href_map[art.id]}",
                _build_article_xhtml(
                    art, i, stories, edition_dt, href_map, section_href_map
                ),
                compress_type=zipfile.ZIP_DEFLATED,
            )

    return output_epub
