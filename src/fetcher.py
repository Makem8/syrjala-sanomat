"""RSS feed parser, full-article extractor, and Helsinki weather fetcher."""

from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from html import unescape
from html.parser import HTMLParser
import json
import math
import re
import urllib.request
import xml.etree.ElementTree as ET
from typing import List, Optional

from .config import DEFAULT_FEEDS, FeedSource, HELSINKI_LAT, HELSINKI_LON

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

WMO_WEATHER_CODES = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Rime fog",
    51: "Light drizzle",
    53: "Drizzle",
    55: "Dense drizzle",
    61: "Light rain",
    63: "Rain",
    65: "Heavy rain",
    71: "Light snow",
    73: "Snow",
    75: "Heavy snow",
    77: "Snow grains",
    80: "Rain showers",
    85: "Snow showers",
    95: "Thunderstorm",
}


@dataclass
class WeatherReport:
    city: str = "Helsinki"
    temp_c: int = -2
    high_c: int = 0
    low_c: int = -5
    condition: str = "Overcast"

    @property
    def summary(self) -> str:
        return f"{self.city}: {self.temp_c}°C ({self.condition}, H:{self.high_c}° / L:{self.low_c}°)"


@dataclass
class Article:
    id: str
    title: str
    url: str
    source: str
    section: str  # "Finland", "Tech", "Economics"
    language: str  # "fi" or "en"
    summary: str
    paragraphs: List[str] = field(default_factory=list)
    published: str = ""
    deck: str = ""  # AI-polished subheadline

    @property
    def reading_minutes(self) -> int:
        words = sum(len(p.split()) for p in self.paragraphs) or len(self.summary.split())
        return max(1, round(words / 210))


def _http_get(url: str, timeout: int = 10) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def fetch_helsinki_weather() -> WeatherReport:
    """Fetch current Helsinki weather in Celsius from Open-Meteo (no API key required)."""
    url = (
        f"https://api.open-meteo.com/v1/forecast?"
        f"latitude={HELSINKI_LAT}&longitude={HELSINKI_LON}"
        f"&current=temperature_2m,weather_code"
        f"&daily=temperature_2m_max,temperature_2m_min"
        f"&timezone=Europe%2FHelsinki&forecast_days=1"
    )
    try:
        data = json.loads(_http_get(url, timeout=8).decode("utf-8"))
        current = data.get("current", {})
        daily = data.get("daily", {})
        code = int(current.get("weather_code", 3))
        return WeatherReport(
            city="Helsinki",
            temp_c=round(float(current.get("temperature_2m", -2))),
            high_c=round(float((daily.get("temperature_2m_max") or [0])[0])),
            low_c=round(float((daily.get("temperature_2m_min") or [-5])[0])),
            condition=WMO_WEATHER_CODES.get(code, "Cloudy"),
        )
    except Exception:
        return WeatherReport()


class _StripHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: List[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def strip_html(raw_html: str) -> str:
    if not raw_html:
        return ""
    parser = _StripHTMLParser()
    parser.feed(raw_html)
    text = unescape("".join(parser.parts))
    return re.sub(r"\s+", " ", text).strip()


def _extract_paragraphs_from_html(html_bytes: bytes) -> List[str]:
    """Extract clean article body paragraphs using lxml.html (with regex fallback)."""
    try:
        import lxml.html

        doc = lxml.html.fromstring(html_bytes)
        for bad in doc.xpath(
            "//script|//style|//nav|//header|//footer|//aside|//form|//figure//figcaption|//noscript"
        ):
            if bad.getparent() is not None:
                bad.getparent().remove(bad)

        containers = doc.xpath("//article") or doc.xpath("//main") or [doc]
        best_paras: List[str] = []
        for container in containers:
            paras = []
            for p in container.xpath(".//p"):
                txt = re.sub(r"\s+", " ", p.text_content() or "").strip()
                # Filter out short UI crumbs, cookie notices, or newsletter prompts
                if len(txt) >= 55 and not any(
                    noise in txt.lower()
                    for noise in (
                        "cookies",
                        "eväste",
                        "subscribe to our newsletter",
                        "all rights reserved",
                        "kirjaudu sisään",
                    )
                ):
                    paras.append(txt)
            if len(paras) > len(best_paras):
                best_paras = paras
        return best_paras[:28]
    except Exception:
        text = html_bytes.decode("utf-8", errors="ignore")
        raw_ps = re.findall(r"<p[^>]*>(.*?)</p>", text, flags=re.I | re.S)
        cleaned = [strip_html(p) for p in raw_ps]
        return [p for p in cleaned if len(p) >= 55][:24]


def _local_name(tag: str) -> str:
    return tag.split("}")[-1] if "}" in tag else tag


def parse_feed(feed: FeedSource, max_items: int = 5) -> List[Article]:
    """Download and parse an RSS 2.0 or Atom feed."""
    articles: List[Article] = []
    try:
        xml_bytes = _http_get(feed.url, timeout=10)
        root = ET.fromstring(xml_bytes)
    except Exception:
        return articles

    items = [el for el in root.iter() if _local_name(el.tag) in ("item", "entry")]
    for idx, item in enumerate(items[:max_items]):
        title = ""
        link = ""
        desc = ""
        content_encoded = ""
        pub_date = ""

        for child in item:
            cname = _local_name(child.tag)
            if cname == "title" and child.text:
                title = strip_html(child.text)
            elif cname == "link":
                href = child.attrib.get("href")
                if href and child.attrib.get("rel", "alternate") == "alternate":
                    link = href.strip()
                elif child.text and not link:
                    link = child.text.strip()
            elif cname in ("description", "summary") and child.text:
                desc = child.text
            elif cname in ("encoded", "content") and child.text:
                content_encoded = child.text
            elif cname in ("pubDate", "published", "updated") and child.text:
                pub_date = child.text.strip()

        if not title or not link:
            continue

        clean_summary = strip_html(desc or content_encoded)
        if len(clean_summary) > 420:
            clean_summary = clean_summary[:417].rsplit(" ", 1)[0] + "..."

        inline_paras = []
        if content_encoded and "<p" in content_encoded.lower():
            inline_paras = _extract_paragraphs_from_html(content_encoded.encode("utf-8"))

        articles.append(
            Article(
                id=f"{feed.section.lower()}_{feed.language}_{idx}",
                title=title,
                url=link,
                source=feed.name,
                section=feed.section,
                language=feed.language,
                summary=clean_summary,
                paragraphs=inline_paras,
                published=pub_date,
            )
        )
    return articles


def enrich_article_full_text(article: Article) -> Article:
    """Fetch full article body paragraphs if the RSS feed only had a teaser."""
    if len(article.paragraphs) >= 4:
        return article
    try:
        html_bytes = _http_get(article.url, timeout=9)
        paras = _extract_paragraphs_from_html(html_bytes)
        if paras:
            article.paragraphs = paras
    except Exception:
        pass

    if not article.paragraphs and article.summary:
        article.paragraphs = [article.summary]
    if not article.summary and article.paragraphs:
        article.summary = article.paragraphs[0][:320]
    return article


def fetch_all_candidates(
    feeds: Optional[List[FeedSource]] = None, per_feed: int = 5
) -> List[Article]:
    """Concurrently fetch RSS feeds from Finland, Tech, and Economics."""
    feeds = feeds or DEFAULT_FEEDS
    candidates: List[Article] = []

    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(parse_feed, f, per_feed) for f in feeds]
        for fut in as_completed(futures):
            candidates.extend(fut.result())

    # Deduplicate by normalized headline
    seen = set()
    unique: List[Article] = []
    for idx, art in enumerate(candidates):
        norm = re.sub(r"\W+", "", art.title.lower())[:45]
        if norm and norm not in seen:
            seen.add(norm)
            art.id = f"art_{idx:02d}"
            unique.append(art)
    return unique


def enrich_selected_articles(articles: List[Article]) -> List[Article]:
    """Fetch full article bodies concurrently for the curated final lineup."""
    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(enrich_article_full_text, articles))
    return articles


def build_demo_edition_data() -> tuple[WeatherReport, List[Article]]:
    """Realistic offline sample data for local layout previewing when offline."""
    weather = WeatherReport(
        city="Helsinki", temp_c=-3, high_c=-1, low_c=-6, condition="Light snow"
    )
    sample_articles = [
        Article(
            id="art_01",
            title="Nordic Grid Operators Unveil Cross-Border Battery Reserve Ahead of Peak Winter Demand",
            deck="Fingrid and Baltic counterparts add fast-response storage around Helsinki and Ostrobothnia as wind share climbs past 40 percent.",
            url="https://yle.fi/news",
            source="Yle News",
            section="Finland",
            language="en",
            summary="Finland's transmission operator Fingrid and Nordic partners announced a coordinated grid-scale battery reserve aimed at smoothing winter price spikes across southern Finland.",
            paragraphs=[
                "HELSINKI — Finland's national transmission system operator Fingrid, working alongside Nordic and Baltic counterparts, has unveiled a coordinated fast-frequency battery reserve designed to cushion sub-zero winter demand peaks across the region.",
                "Over the past three years, wind power capacity along Finland's western coast has surged dramatically, turning calm, freezing January mornings into a sharper balancing test for domestic industrial users and district-heating utilities in Greater Helsinki.",
                "Under the new procurement mechanism, grid-connected battery parks near Espoo, Porvoo, and Ostrobothnia will bid millisecond-scale reserve capacity directly into the Nordic balancing market, reducing reliance on imported fossil peaking power.",
                "Energy economists in Helsinki noted that while nuclear baseload from Olkiluoto 3 anchors overall supply, intraday volatility remains one of the primary concerns for electro-intensive manufacturing and data-center investments planned across southern Finland.",
            ],
        ),
        Article(
            id="art_02",
            title="Open-Weights Compilers Cut Local Inference Memory by Half on Consumer Silicon",
            deck="New quantization-aware graph passes run 30B-class coding and reasoning models inside 16 GB unified memory budgets.",
            url="https://news.ycombinator.com",
            source="Hacker News",
            section="Tech",
            language="en",
            summary="Systems researchers released an open-source tensor compiler pass that fuses 4-bit KV-cache paging with speculative decoding on everyday laptops.",
            paragraphs=[
                "A team of systems engineers has open-sourced a lightweight tensor-compiler pass that cuts runtime memory overhead nearly in half for 30-billion-parameter language models running locally on laptop-class unified memory.",
                "Rather than uniformly quantizing every attention head, the runtime profiles activation outliers during prompt prefill and dynamically assigns mixed precision to sensitive layers while keeping bulk KV-cache pages compressed.",
                "Benchmarks across Apple Silicon and modern Linux workstations showed sustained generation speeds above 38 tokens per second with negligible perplexity loss on software-engineering and long-context summarization tasks.",
                "Developers on Hacker News quickly adapted the kernel patches into mainstream local inference engines, highlighting how much headroom still remains in memory-bandwidth optimization over raw parameter scaling.",
            ],
        ),
        Article(
            id="art_03",
            title="ECB Signals Patience on Neutral Rate as Eurozone Services Inflation Cools Unevenly",
            deck="Policymakers weigh sluggish industrial investment in Germany against resilient wage growth across northern Europe.",
            url="https://www.ft.com",
            source="Financial Times",
            section="Economics",
            language="en",
            summary="European Central Bank officials indicated borrowing costs are approaching a neutral band, though divergence between manufacturing and services complicates the path ahead.",
            paragraphs=[
                "FRANKFURT — Senior European Central Bank policymakers signaled a more measured pace of rate adjustments this quarter as headline eurozone inflation hovers near target while domestic services prices cool only gradually.",
                "Bond yields across the euro area edged lower following remarks emphasizing that restrictive credit conditions have already filtered through to mortgage lending and capital expenditure—particularly in variable-rate economies such as Finland.",
                "For Finnish households, whose mortgages are predominantly tied to the 12-month Euribor, every quarter-point shift translates rapidly into disposable income, offering modest tailwinds for Helsinki retail and housing transactions heading into spring.",
                "Economists cautioned, however, that export demand from Germany—Finland's largest industrial trading partner—remains subdued, keeping capital-goods order books cautious through the first half of the year.",
            ],
        ),
        Article(
            id="art_04",
            title="Helsingin seudun asuntokauppa piristyi selvästi korkojen laskun myötä",
            deck="Kaksioiden ja perheasuntojen kauppamäärät kasvoivat pääkaupunkiseudulla erityisesti hyvien raideyhteyksien varrella.",
            url="https://www.hs.fi",
            source="Helsingin Sanomat",
            section="Finland",
            language="fi",
            summary="Pääkaupunkiseudun käytettyjen asuntojen kauppa vilkastui loppuvuonna, kun kahdentoista kuukauden euribor vakiintui aiempaa matalammalle tasolle.",
            paragraphs=[
                "HELSINKI — Käytettyjen asuntojen kauppamäärät kääntyivät selvään kasvuun Helsingissä, Espoossa ja Vantaalla, kun asuntovelallisten tarkoin seuraama kahdentoista kuukauden euribor laski huipputasoiltaan.",
                "Kiinteistönvälittäjien tilastojen mukaan patoutunut kysyntä purkautuu nyt erityisesti perheasunnoissa kantakaupungin reunamilla sekä Raide-Jokerin ja metron varrella sijaitsevissa kaupunginosissa.",
                "Uudiskohteiden varovainen aloitustahti viimeisen kahden vuoden ajalta näkyy markkinoilla siten, että valmistuvien asuntojen ylitarjonta sulaa vähitellen, vaikka hintataso onkin noussut vasta maltillisesti.",
                "Pankkien ekonomistit arvioivat kotitalouksien luottamuksen vahvistuvan asteittain kevään aikana, mikä tukee myös yksityistä kulutusta ja palvelualojen työllisyyttä pääkaupunkiseudulla.",
            ],
        ),
        Article(
            id="art_05",
            title="Suomalaiset syväteknologiayritykset keräsivät ennätysmäärän kasvurahoitusta kvantti- ja puolijohdealalle",
            deck="Espoon Otaniemen ympärille syntynyt ekosysteemi houkuttelee nyt eurooppalaisia teollisia sijoittajia.",
            url="https://www.kauppalehti.fi",
            source="Kauppalehti",
            section="Economics",
            language="fi",
            summary="Kvanttilaskentaan, mikroelektroniikkaan ja fotoniikkaan erikoistuneet suomalaisyhtiöt ovat nousseet pääomasijoittajien kärkikohteiksi Pohjoismaissa.",
            paragraphs=[
                "Suomalaiset syväteknologiayhtiöt keräsivät kuluneen vuoden aikana poikkeuksellisen vahvan rahoituspotin kansainvälisiltä pääomasijoittajilta huolimatta eurooppalaisen kasvurahoitusmarkkinan yleisestä varovaisuudesta.",
                "Rahoituskierrokset painottuivat erityisesti Otaniemen ja Tampereen tutkimusklustereista ponnistaviin puolijohde-, fotoniikka- ja kvanttiteknologiayrityksiin, joiden tuotteilla on suora kysyntä teollisissa toimitusketjuissa.",
                "Sijoittajien mukaan Suomen kilpailuetuna on harvinainen yhdistelmä puhdastilainfrastruktuuria, kokeneita laitesuunnittelijoita sekä kohtuullisia tuotekehityskustannuksia verrattuna Piilaaksoon tai Keski-Eurooppaan.",
            ],
        ),
        Article(
            id="art_06",
            title="Why Global Shipping Bottlenecks No Longer Trigger 2021-Style Goods Inflation",
            url="https://www.economist.com",
            source="The Economist",
            section="Economics",
            language="en",
            summary="Fleet expansion and leaner retail inventory models have absorbed rerouting shocks far more smoothly than four years ago.",
            paragraphs=[
                "When container vessels began taking longer maritime detours, many forecasters braced for a repeat of the supply-chain inflation spike that rattled consumers in 2021 and 2022.",
                "Instead, core goods prices across advanced economies have stayed remarkably flat. The decisive difference lies on the supply side: record deliveries of newly built container ships added substantial carrying capacity just as global goods demand normalized.",
                "At the same time, European and North American importers shifted away from panic double-ordering toward diversified regional sourcing and automated port scheduling, preventing temporary transit delays from cascading into factory shutdowns.",
            ],
        ),
        Article(
            id="art_07",
            title="Linux Kernel Mainlines Rust Drivers for Next-Generation NVMe and Network Queues",
            url="https://arstechnica.com",
            source="Ars Technica",
            section="Tech",
            language="en",
            summary="Storage and networking maintainers merged key abstractions allowing production high-throughput drivers to avoid memory-safety bugs.",
            paragraphs=[
                "Kernel maintainers have merged a major set of Rust driver abstractions covering PCI, DMA mappings, and high-throughput block storage queues, marking a milestone from experimental scaffolding to real production hardware support.",
                "Cloud infrastructure teams backing the work pointed out that driver initialization and error-recovery paths account for a disproportionate share of kernel memory-corruption vulnerabilities.",
                "Performance testing on modern NVMe arrays showed identical throughput and tail-latency profiles compared to reference C implementations while eliminating manual reference-counting bugs at compile time.",
            ],
        ),
        Article(
            id="art_08",
            title="E-Ink Manufacturing Advances Push 300-PPI Panels Toward Faster Page Refresh Without Ghosting",
            url="https://www.theverge.com",
            source="The Verge",
            section="Tech",
            language="en",
            summary="Updated waveform controllers reduce full-screen black flashes while preserving weeks-long standby battery life.",
            paragraphs=[
                "Digital paper displays are quietly undergoing a controller overhaul, with new microcapsule driving waveforms cutting page-turn latency by nearly 25 percent without requiring jarring full-black screen flashes.",
                "Unlike tablets that refresh 60 to 120 times every second and drain power continuously, bistable electrophoretic ink consumes zero power once pigment particles settle into place—making e-readers uniquely suited to calm morning reading.",
                "Hardware modders have simultaneously embraced older e-readers, showing that crisp typography and automated morning briefings breathe years of fresh utility into classic 300-PPI Kindle hardware.",
            ],
        ),
        Article(
            id="art_09",
            title="Yle: Länsimetron ja lähijunien talvikunnossapitoon lisätään kalustoa lumimyräköiden varalta",
            url="https://yle.fi",
            source="Yle Uutiset",
            section="Finland",
            language="fi",
            summary="HSL ja Väylävirasto varautuvat sydäntalven pakkasjaksoihin tehostetulla vaihteiden lämmityksellä ja ennakoidulla kalustokierrolla.",
            paragraphs=[
                "Pääkaupunkiseudun joukkoliikenteen talvivarmuutta parannetaan tänä talvena uusituilla vaihteiden sulatusjärjestelmillä sekä tihennetyllä yöaikaisella ratapihan aurauksella.",
                "Viime talvien kokemusten perusteella pahimmat myöhästymisketjut syntyivät tilanteissa, joissa pöllyävä pakkaslumi jäätyi ratavaihteisiin aamuruuhkan kynnyksellä.",
                "Matkustajille uudistukset näkyvät myös tarkempina poikkeustiedotteina, kun liikenteenohjaus pystyy siirtämään vuoroja vararaiteille aiempaa nopeammin.",
            ],
        ),
        Article(
            id="art_10",
            title="Productivity Puzzles: Where AI Coding Tools Show Up in Software Output Metrics",
            url="https://marginalrevolution.com",
            source="Marginal Revolution",
            section="Economics",
            language="en",
            summary="Empirical studies suggest small autonomous teams and solo builders capture the steepest gains by collapsing prototyping costs.",
            paragraphs=[
                "Macroeconomists have long joked that new general-purpose technologies show up everywhere except in aggregate productivity statistics—at least during their first decade of adoption.",
                "Micro-level data from software repositories tells a more nuanced story: while large bureaucratic organizations often bottleneck gains in review queues and legacy coordination, small teams and individual engineers are shipping complete tools in hours rather than weeks.",
                "In economic terms, the biggest welfare gain may come not just from faster enterprise ticket throughput, but from bespoke personal and niche software that previously would never have cleared the fixed cost of development.",
            ],
        ),
    ]
    return weather, sample_articles
