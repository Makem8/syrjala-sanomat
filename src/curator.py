"""AI Editor-in-Chief using Gemini API (with smart deterministic fallback).

Enforces the Syrjälä Sanomat editorial charter:
- Focus on Tech, Economics, and Finland/Helsinki news.
- ~70% English / ~30% Finnish on normal days.
- Automatically shifts toward higher Finnish/Finland weight if major national
  breaking news occurs in Finland that day.
"""

from dataclasses import dataclass
import json
import os
import urllib.request
from typing import List, Optional

from .config import TARGET_ENGLISH_RATIO, TOTAL_ARTICLES
from .fetcher import Article


@dataclass
class CuratedEdition:
    lead_story: Article
    front_page_stories: List[Article]  # 3 secondary stories shown on the 1072x1448 cover
    inside_stories: List[Article]  # Remaining stories inside the clickable EPUB
    major_finland_news: bool = False
    editors_note: str = ""

    @property
    def all_stories(self) -> List[Article]:
        return [self.lead_story] + self.front_page_stories + self.inside_stories


def _call_gemini_curator(
    candidates: List[Article], api_key: str, total: int = TOTAL_ARTICLES
) -> Optional[CuratedEdition]:
    """Use Gemini 2.5 Flash to curate, deduplicate, and write crisp broadsheet decks."""
    compact_pool = [
        {
            "id": a.id,
            "title": a.title,
            "source": a.source,
            "section": a.section,
            "lang": a.language,
            "summary": a.summary[:260],
        }
        for a in candidates[:45]
    ]

    prompt = f"""You are the Editor-in-Chief of "Syrjälä Sanomat", a personalized broadsheet morning newspaper for a reader living in Helsinki, Finland who follows Technology, Economics, and Finland news.

Select up to {total} distinct, high-substance stories from the candidate pool below (avoid clickbait, duplicates, or trivial blurbs).

LANGUAGE & EDITORIAL RULES:
1. Check whether there is MAJOR breaking news in Finland today (e.g., major government/economic decision, national crisis/security event, nationwide strike, historic domestic event). Set "major_finland_news" accordingly.
2. If "major_finland_news" is FALSE (normal day): stick to roughly 70% English articles (~{round(total * TARGET_ENGLISH_RATIO)} English across Economics, Tech, and English Finland news) and ~30% Finnish articles (~{total - round(total * TARGET_ENGLISH_RATIO)} Finnish from Yle/HS/Kauppalehti).
3. If "major_finland_news" is TRUE: make the biggest Finland story the Lead Story and allow Finnish/Finland coverage to rise to 50-60% of the paper.
4. SOURCE PRIORITY: For English articles, strongly prefer **The Economist** and **The New York Times** (aim for at least half of all English stories to come from The Economist and NYT whenever available in the pool), supplemented by Hacker News / Ars Technica / Financial Times / Yle News.
5. For the top 4 stories (1 lead + 3 front-page secondary stories, ideally spanning Economics, Tech, and Finland), write a crisp 1-2 sentence newspaper subheadline ("deck") in the SAME language as that article's headline.

Return STRICT JSON matching this exact structure:
{{
  "major_finland_news": false,
  "editors_note": "Short 1-line edition tagline (e.g. 'Tech, Markets & Helsinki Morning Briefing')",
  "selected": [
    {{"id": "art_01", "role": "lead", "section": "Economics", "deck": "Two-sentence broadsheet subheadline..."}},
    {{"id": "art_02", "role": "front", "section": "Tech", "deck": "One-sentence subheadline..."}},
    {{"id": "art_03", "role": "front", "section": "Finland", "deck": "One-sentence subheadline..."}},
    {{"id": "art_04", "role": "front", "section": "Economics", "deck": "One-sentence subheadline..."}},
    {{"id": "art_05", "role": "inside", "section": "Tech", "deck": ""}}
  ]
}}

CANDIDATE POOL:
{json.dumps(compact_pool, ensure_ascii=False)}
"""

    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"gemini-2.5-flash:generateContent?key={api_key}"
    )
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.25,
            "responseMimeType": "application/json",
        },
    }

    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        body = json.loads(resp.read().decode("utf-8"))

    raw_text = body["candidates"][0]["content"]["parts"][0]["text"]
    parsed = json.loads(raw_text)

    by_id = {a.id: a for a in candidates}
    chosen: List[Article] = []
    for item in parsed.get("selected", []):
        art = by_id.get(item.get("id", ""))
        if art and art not in chosen:
            if item.get("deck"):
                art.deck = item["deck"].strip()
            if item.get("section") in ("Finland", "Tech", "Economics"):
                art.section = item["section"]
            chosen.append(art)

    if len(chosen) < 4:
        return None

    return CuratedEdition(
        lead_story=chosen[0],
        front_page_stories=chosen[1:4],
        inside_stories=chosen[4:total],
        major_finland_news=bool(parsed.get("major_finland_news", False)),
        editors_note=parsed.get("editors_note", ""),
    )


def _fallback_curate(
    candidates: List[Article], total: int = TOTAL_ARTICLES
) -> CuratedEdition:
    """Deterministic ~70% English / ~30% Finnish curator when GEMINI_API_KEY is unset."""
    # Prioritize The Economist & The New York Times among English candidates
    def _en_priority(a: Article) -> int:
        if a.source == "The Economist":
            return 0
        if a.source == "The New York Times":
            return 1
        return 2

    en_pool = sorted([a for a in candidates if a.language == "en"], key=_en_priority)
    fi_pool = [a for a in candidates if a.language == "fi"]

    target_en = min(len(en_pool), round(total * TARGET_ENGLISH_RATIO))
    target_fi = min(len(fi_pool), total - target_en)

    # Round-robin English across Economics, Tech, and English Finland news
    # while preserving Economist & NYT priority within each section
    sections = ["Economics", "Tech", "Finland"]
    by_sec = {s: [a for a in en_pool if a.section == s] for s in sections}
    picked_en: List[Article] = []
    while len(picked_en) < target_en and any(by_sec.values()):
        for s in sections:
            if by_sec[s] and len(picked_en) < target_en:
                picked_en.append(by_sec[s].pop(0))

    picked_fi = fi_pool[:target_fi]

    # Interleave so the front page has variety across Tech, Economics, and Finland
    combined: List[Article] = []
    e_idx, f_idx = 0, 0
    while e_idx < len(picked_en) or f_idx < len(picked_fi):
        for _ in range(2):
            if e_idx < len(picked_en):
                combined.append(picked_en[e_idx])
                e_idx += 1
        if f_idx < len(picked_fi):
            combined.append(picked_fi[f_idx])
            f_idx += 1

    if not combined:
        combined = candidates[:total]

    for art in combined[:4]:
        if not art.deck:
            base = art.summary or (art.paragraphs[0] if art.paragraphs else "")
            art.deck = base[:185].rsplit(" ", 1)[0] + ("..." if len(base) > 185 else "")

    return CuratedEdition(
        lead_story=combined[0],
        front_page_stories=combined[1:4],
        inside_stories=combined[4:total],
        major_finland_news=False,
        editors_note="Helsinki • Tech • Economics • Kotimaa",
    )


def curate_edition(
    candidates: List[Article], total: int = TOTAL_ARTICLES
) -> CuratedEdition:
    """Curate today's edition with Gemini if GEMINI_API_KEY is available, else fallback."""
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if api_key:
        try:
            edition = _call_gemini_curator(candidates, api_key=api_key, total=total)
            if edition:
                return edition
        except Exception as exc:
            print(f"[curator] Gemini curation failed ({exc}); using deterministic curator.")
    return _fallback_curate(candidates, total=total)
