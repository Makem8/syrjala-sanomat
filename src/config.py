"""Configuration for Syrjälä Sanomat — Personalized Kindle Morning Newspaper."""

from dataclasses import dataclass, field
from typing import List, Dict

# Kindle Paperwhite 10th Generation (PW4) native resolution (300 PPI)
KINDLE_WIDTH = 1072
KINDLE_HEIGHT = 1448

MASTHEAD_TITLE = "SYRJÄLÄ SANOMAT"
MASTHEAD_TAGLINE = "HELSINKI  •  TECHNOLOGY  •  ECONOMICS  •  KOTIMAA"

# Helsinki coordinates for Open-Meteo weather
HELSINKI_LAT = 60.1699
HELSINKI_LON = 24.9384
TIMEZONE = "Europe/Helsinki"

# Target edition size & language balance
TOTAL_ARTICLES = 12
TARGET_ENGLISH_RATIO = 0.70  # ~70% English, ~30% Finnish unless major Finland news breaks


@dataclass
class FeedSource:
    name: str
    url: str
    section: str  # "Finland", "Tech", "Economics"
    language: str  # "fi" or "en"


DEFAULT_FEEDS: List[FeedSource] = [
    # --- Finland / Kotimaa (Finnish & English) ---
    FeedSource(
        name="Yle Uutiset",
        url="https://feeds.yle.fi/uutiset/v1/majorHeadlines/YLE_UUTISET.rss",
        section="Finland",
        language="fi",
    ),
    FeedSource(
        name="Helsingin Sanomat",
        url="https://www.hs.fi/rss/teasers/etusivu.xml",
        section="Finland",
        language="fi",
    ),
    FeedSource(
        name="Kauppalehti",
        url="https://feeds.kauppalehti.fi/rss/main",
        section="Economics",
        language="fi",
    ),
    FeedSource(
        name="Yle News",
        url="https://feeds.yle.fi/uutiset/v1/recent.rss?publisherIds=YLE_NEWS",
        section="Finland",
        language="en",
    ),
    # --- The Economist (Primary English Source) ---
    FeedSource(
        name="The Economist",
        url="https://www.economist.com/finance-and-economics/rss.xml",
        section="Economics",
        language="en",
    ),
    FeedSource(
        name="The Economist",
        url="https://www.economist.com/business/rss.xml",
        section="Economics",
        language="en",
    ),
    FeedSource(
        name="The Economist",
        url="https://www.economist.com/science-and-technology/rss.xml",
        section="Tech",
        language="en",
    ),
    FeedSource(
        name="The Economist",
        url="https://www.economist.com/leaders/rss.xml",
        section="Economics",
        language="en",
    ),
    # --- The New York Times (Primary English Source) ---
    FeedSource(
        name="The New York Times",
        url="https://rss.nytimes.com/services/xml/rss/nyt/Economy.xml",
        section="Economics",
        language="en",
    ),
    FeedSource(
        name="The New York Times",
        url="https://rss.nytimes.com/services/xml/rss/nyt/Technology.xml",
        section="Tech",
        language="en",
    ),
    FeedSource(
        name="The New York Times",
        url="https://rss.nytimes.com/services/xml/rss/nyt/Europe.xml",
        section="Economics",
        language="en",
    ),
    # --- Additional Technology & Economics ---
    FeedSource(
        name="Hacker News",
        url="https://hnrss.org/frontpage?points=150",
        section="Tech",
        language="en",
    ),
    FeedSource(
        name="Ars Technica",
        url="https://feeds.arstechnica.com/arstechnica/index",
        section="Tech",
        language="en",
    ),
    FeedSource(
        name="Financial Times",
        url="https://www.ft.com/global-economy?format=rss",
        section="Economics",
        language="en",
    ),
]
