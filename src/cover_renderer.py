"""Renders the 1072x1448 300-PPI e-ink broadsheet front cover (HTML -> Grayscale PNG)."""

from datetime import datetime
from html import escape
from pathlib import Path
import shutil
import subprocess
import tempfile
from typing import List, Optional

from .config import KINDLE_HEIGHT, KINDLE_WIDTH, MASTHEAD_TITLE
from .curator import CuratedEdition
from .fetcher import WeatherReport

FINNISH_WEEKDAYS = [
    "Maanantai",
    "Tiistai",
    "Keskiviikko",
    "Torstai",
    "Perjantai",
    "Lauantai",
    "Sunnuntai",
]


def _format_dateline(dt: datetime) -> str:
    fi_day = FINNISH_WEEKDAYS[dt.weekday()]
    en_date = dt.strftime("%A, %d %B %Y")
    return f"{fi_day}  •  {en_date}"


def build_cover_html(
    edition: CuratedEdition, weather: WeatherReport, edition_dt: datetime
) -> str:
    """Generate a pixel-exact 1072x1448 broadsheet front-page HTML document."""
    lead = edition.lead_story
    lead_p1 = escape(lead.paragraphs[0]) if lead.paragraphs else escape(lead.summary)
    lead_p2 = escape(lead.paragraphs[1]) if len(lead.paragraphs) > 1 else ""

    secondary = edition.front_page_stories[:3]
    left_bottom = secondary[0] if len(secondary) > 0 else None
    right_stories = secondary[1:3]

    total = len(edition.all_stories)
    fi_count = sum(1 for a in edition.all_stories if a.language == "fi")
    en_pct = round(((total - fi_count) / max(1, total)) * 100)
    fi_pct = 100 - en_pct
    mix_badge = (
        "FINLAND BREAKING EDITION"
        if edition.major_finland_news
        else f"{total} ARTICLES • {en_pct}% EN / {fi_pct}% FI"
    )

    inside_teasers = edition.inside_stories[:5]
    teaser_items_html = "".join(
        f"""
        <div class="index-item">
          <span class="index-sec">{escape(a.section.upper())}</span>
          <span class="index-title">{escape(a.title)}</span>
        </div>
        """
        for a in inside_teasers
    )

    right_cards_html = "".join(
        f"""
        <div class="side-story">
          <div class="kicker">{escape(s.section.upper())}  •  {escape(s.source.upper())}</div>
          <h3 class="side-headline">{escape(s.title)}</h3>
          <p class="side-deck">{escape(s.deck or s.summary[:160])}</p>
          <div class="meta">{s.reading_minutes} min read</div>
        </div>
        """
        for s in right_stories
    )

    left_bottom_html = ""
    if left_bottom:
        lb_deck = escape(left_bottom.deck) if left_bottom.deck else ""
        lb_p1 = escape(
            left_bottom.paragraphs[0] if left_bottom.paragraphs else left_bottom.summary
        )
        lb_p2 = (
            escape(left_bottom.paragraphs[1])
            if len(left_bottom.paragraphs) > 1
            else ""
        )
        left_bottom_html = f"""
        <div class="rule-thin"></div>
        <div class="second-lead">
          <div class="kicker">{escape(left_bottom.section.upper())}  •  {escape(left_bottom.source.upper())}</div>
          <h2 class="second-headline">{escape(left_bottom.title)}</h2>
          {f'<p class="second-deck" style="font-style:italic;">{lb_deck}</p>' if lb_deck else ''}
          <div class="meta">By {escape(left_bottom.source)}  •  {left_bottom.reading_minutes} min full article inside</div>
          <p class="lead-body">{lb_p1}</p>
          {f'<p class="lead-body">{lb_p2}</p>' if lb_p2 else ''}
        </div>
        """

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<style>
  * {{
    box-sizing: border-box;
    margin: 0;
    padding: 0;
  }}
  html, body {{
    width: {KINDLE_WIDTH}px;
    height: {KINDLE_HEIGHT}px;
    overflow: hidden;
    background: #ffffff;
    color: #000000;
    font-family: Georgia, "Times New Roman", Times, serif;
    -webkit-font-smoothing: antialiased;
  }}
  .page {{
    width: {KINDLE_WIDTH}px;
    height: {KINDLE_HEIGHT}px;
    padding: 34px 42px 30px 42px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
  }}
  /* Masthead & Ears */
  .masthead-row {{
    display: grid;
    grid-template-columns: 195px 1fr 195px;
    align-items: center;
    gap: 14px;
    padding-bottom: 12px;
  }}
  .ear-box {{
    border: 2px solid #000;
    padding: 8px 10px;
    font-family: "Helvetica Neue", Arial, sans-serif;
    font-size: 13px;
    line-height: 1.3;
  }}
  .ear-label {{
    font-size: 11px;
    font-weight: 800;
    letter-spacing: 1px;
    text-transform: uppercase;
    margin-bottom: 3px;
  }}
  .ear-temp {{
    font-size: 20px;
    font-weight: 800;
  }}
  .masthead-title {{
    text-align: center;
    font-size: 54px;
    font-weight: 900;
    letter-spacing: 2px;
    line-height: 1.0;
    text-transform: uppercase;
  }}
  .masthead-sub {{
    text-align: center;
    font-family: "Helvetica Neue", Arial, sans-serif;
    font-size: 12px;
    font-weight: 700;
    letter-spacing: 2.5px;
    margin-top: 6px;
  }}
  .dateline-bar {{
    border-top: 4px solid #000;
    border-bottom: 2px solid #000;
    padding: 7px 4px;
    margin-bottom: 18px;
    display: flex;
    justify-content: space-between;
    font-family: "Helvetica Neue", Arial, sans-serif;
    font-size: 13px;
    font-weight: 700;
    letter-spacing: 0.8px;
    text-transform: uppercase;
  }}
  /* Main Two-Column Broadsheet Grid */
  .grid {{
    flex: 1;
    display: grid;
    grid-template-columns: 60% 1px 1fr;
    gap: 24px;
    overflow: hidden;
  }}
  .col-divider {{
    background: #000;
    width: 1.5px;
  }}
  .left-col {{
    display: flex;
    flex-direction: column;
    overflow: hidden;
  }}
  .right-col {{
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    overflow: hidden;
  }}
  .kicker {{
    font-family: "Helvetica Neue", Arial, sans-serif;
    font-size: 13px;
    font-weight: 800;
    letter-spacing: 1.4px;
    margin-bottom: 6px;
  }}
  .lead-headline {{
    font-size: 40px;
    line-height: 1.08;
    font-weight: 800;
    margin-bottom: 12px;
  }}
  .lead-deck {{
    font-size: 20px;
    line-height: 1.32;
    font-style: italic;
    margin-bottom: 12px;
  }}
  .meta {{
    font-family: "Helvetica Neue", Arial, sans-serif;
    font-size: 12px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.8px;
    margin-bottom: 12px;
  }}
  .lead-body {{
    font-size: 18px;
    line-height: 1.42;
    text-align: justify;
    margin-bottom: 12px;
  }}
  .lead-body.dropcap::first-letter {{
    float: left;
    font-size: 56px;
    line-height: 0.82;
    font-weight: 900;
    padding-right: 8px;
    padding-top: 4px;
  }}
  .rule-thin {{
    border-top: 2px solid #000;
    margin: 14px 0;
  }}
  .second-headline {{
    font-size: 27px;
    line-height: 1.15;
    font-weight: 800;
    margin-bottom: 8px;
  }}
  .second-deck {{
    font-size: 17px;
    line-height: 1.36;
    margin-bottom: 8px;
  }}
  .side-story {{
    padding-bottom: 14px;
    margin-bottom: 14px;
    border-bottom: 1.5px solid #000;
  }}
  .side-headline {{
    font-size: 23px;
    line-height: 1.16;
    font-weight: 800;
    margin-bottom: 7px;
  }}
  .side-deck {{
    font-size: 16px;
    line-height: 1.34;
    margin-bottom: 6px;
  }}
  .index-box {{
    border: 2.5px solid #000;
    padding: 12px 14px;
    margin-top: auto;
  }}
  .index-header {{
    font-family: "Helvetica Neue", Arial, sans-serif;
    font-size: 13px;
    font-weight: 900;
    letter-spacing: 1.4px;
    text-transform: uppercase;
    border-bottom: 2px solid #000;
    padding-bottom: 5px;
    margin-bottom: 8px;
  }}
  .index-item {{
    font-size: 14.5px;
    line-height: 1.26;
    margin-bottom: 7px;
  }}
  .index-sec {{
    font-family: "Helvetica Neue", Arial, sans-serif;
    font-size: 11px;
    font-weight: 800;
    border: 1px solid #000;
    padding: 1px 4px;
    margin-right: 5px;
  }}
  .index-title {{
    font-weight: 700;
  }}
  .footer-bar {{
    border-top: 3px solid #000;
    margin-top: 14px;
    padding-top: 8px;
    display: flex;
    justify-content: space-between;
    font-family: "Helvetica Neue", Arial, sans-serif;
    font-size: 13px;
    font-weight: 800;
    letter-spacing: 1px;
    text-transform: uppercase;
  }}
</style>
</head>
<body>
  <div class="page">
    <div>
      <div class="masthead-row">
        <div class="ear-box">
          <div class="ear-label">{escape(weather.city)} Weather</div>
          <div class="ear-temp">{weather.temp_c}°C • {escape(weather.condition)}</div>
          <div>High {weather.high_c}°C / Low {weather.low_c}°C</div>
        </div>
        <div>
          <div class="masthead-title">{escape(MASTHEAD_TITLE)}</div>
          <div class="masthead-sub">HELSINKI  •  TECH  •  ECONOMICS  •  KOTIMAA</div>
        </div>
        <div class="ear-box" style="text-align:right;">
          <div class="ear-label">Morning Edition</div>
          <div style="font-weight:800; font-size:14px;">{escape(mix_badge)}</div>
          <div>Updated {edition_dt.strftime("%H:%M")} EET</div>
        </div>
      </div>

      <div class="dateline-bar">
        <span>{escape(_format_dateline(edition_dt))}</span>
        <span>HELSINKI, SUOMI</span>
        <span>KINDLE PAPERWHITE EDITION</span>
      </div>
    </div>

    <div class="grid">
      <div class="left-col">
        <div class="kicker">LEAD STORY  •  {escape(lead.section.upper())}  •  {escape(lead.source.upper())}</div>
        <h1 class="lead-headline">{escape(lead.title)}</h1>
        <p class="lead-deck">{escape(lead.deck or lead.summary)}</p>
        <div class="meta">By {escape(lead.source)}  •  {lead.reading_minutes} min full article inside</div>
        <p class="lead-body dropcap">{lead_p1}</p>
        {f'<p class="lead-body">{lead_p2}</p>' if lead_p2 else ''}
        {left_bottom_html}
      </div>

      <div class="col-divider"></div>

      <div class="right-col">
        <div>
          {right_cards_html}
        </div>
        <div class="index-box">
          <div class="index-header">Inside Today's Paper • Sisällä Lehdessä</div>
          {teaser_items_html}
        </div>
      </div>
    </div>

    <div class="footer-bar">
      <span>Syrjälä Sanomat • Personal Broadsheet</span>
      <span>Open Kindle &amp; Tap Any Headline For Full Article →</span>
    </div>
  </div>
</body>
</html>
"""


def _find_chrome_binary() -> Optional[str]:
    candidates = [
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
        "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
        shutil.which("google-chrome") or "",
        shutil.which("google-chrome-stable") or "",
        shutil.which("chromium-browser") or "",
        shutil.which("chromium") or "",
    ]
    for path in candidates:
        if path and Path(path).exists():
            return path
    return None


def _convert_to_eink_grayscale(png_path: Path) -> None:
    """Ensure exact 1072x1448 dimensions and 8-bit grayscale PNG for Kindle e-ink."""
    try:
        from PIL import Image, ImageOps

        with Image.open(png_path) as im:
            gray = ImageOps.grayscale(im)
            if gray.size != (KINDLE_WIDTH, KINDLE_HEIGHT):
                gray = gray.resize((KINDLE_WIDTH, KINDLE_HEIGHT), Image.Resampling.LANCZOS)
            gray.save(png_path, format="PNG", optimize=True)
        return
    except ImportError:
        pass

    # macOS built-in `sips` fallback when Pillow isn't installed locally
    sips = shutil.which("sips")
    gray_icc = Path("/System/Library/ColorSync/Profiles/Generic Gray Gamma 2.2 Profile.icc")
    if sips:
        subprocess.run(
            [sips, "-z", str(KINDLE_HEIGHT), str(KINDLE_WIDTH), str(png_path)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        if gray_icc.exists():
            subprocess.run(
                [sips, "-m", str(gray_icc), str(png_path)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )


def render_front_cover(
    edition: CuratedEdition,
    weather: WeatherReport,
    output_png: Path,
    edition_dt: Optional[datetime] = None,
) -> Path:
    """Render cover.html and screenshot it at 1072x1448 grayscale PNG."""
    edition_dt = edition_dt or datetime.now()
    output_png.parent.mkdir(parents=True, exist_ok=True)
    html_path = output_png.with_suffix(".html")
    html_path.write_text(
        build_cover_html(edition, weather, edition_dt), encoding="utf-8"
    )

    chrome_bin = _find_chrome_binary()
    if not chrome_bin:
        raise RuntimeError(
            "Chrome/Chromium binary not found for rendering 1072x1448 cover PNG."
        )

    with tempfile.TemporaryDirectory(prefix="syrjala-chrome-") as profile_dir:
        cmd = [
            chrome_bin,
            "--headless=new",
            f"--user-data-dir={profile_dir}",
            "--disable-gpu",
            "--no-sandbox",
            "--hide-scrollbars",
            "--force-device-scale-factor=1",
            f"--window-size={KINDLE_WIDTH},{KINDLE_HEIGHT}",
            "--default-background-color=ffffffff",
            f"--screenshot={output_png.resolve()}",
            html_path.resolve().as_uri(),
        ]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    _convert_to_eink_grayscale(output_png)
    return output_png
