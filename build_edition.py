#!/usr/bin/env python3
"""Main entry point to build today's Syrjälä Sanomat edition (cover.png + today.epub)."""

import argparse
from datetime import datetime
import json
from pathlib import Path

from src.config import KINDLE_HEIGHT, KINDLE_WIDTH, MASTHEAD_TITLE, TOTAL_ARTICLES
from src.cover_renderer import render_front_cover
from src.curator import CuratedEdition, curate_edition
from src.epub_builder import build_newspaper_epub
from src.fetcher import (
    build_demo_edition_data,
    enrich_selected_articles,
    fetch_all_candidates,
    fetch_helsinki_weather,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=f"Build {MASTHEAD_TITLE} Kindle Edition")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("dist"),
        help="Directory to write today.epub, cover.png, and metadata.json",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Build using offline sample articles if running without internet",
    )
    args = parser.parse_args()

    now = datetime.now()
    out_dir: Path = args.output_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.demo:
        print("[1/4] Loading offline Helsinki/Tech/Economics sample articles...")
        weather, candidates = build_demo_edition_data()
        edition = curate_edition(candidates, total=min(TOTAL_ARTICLES, len(candidates)))
    else:
        print("[1/4] Fetching Helsinki weather and RSS feeds (Finland, Tech, Economics)...")
        weather = fetch_helsinki_weather()
        candidates = fetch_all_candidates(per_feed=6)
        if len(candidates) < 4:
            print("[warn] Network unreachable or <4 RSS items fetched; falling back to sample data.")
            weather, candidates = build_demo_edition_data()

        print(f"[2/4] Curating {len(candidates)} candidate stories (~70% EN / ~30% FI charter)...")
        edition = curate_edition(candidates, total=TOTAL_ARTICLES)
        print("[2.5/4] Extracting full offline article bodies...")
        enrich_selected_articles(edition.all_stories)

    cover_png = out_dir / "cover.png"
    epub_path = out_dir / "today.epub"
    meta_path = out_dir / "edition.json"

    print(f"[3/4] Rendering {KINDLE_WIDTH}x{KINDLE_HEIGHT} e-ink broadsheet cover -> {cover_png}")
    render_front_cover(edition, weather, cover_png, edition_dt=now)

    print(f"[4/4] Packaging clickable newspaper EPUB -> {epub_path}")
    build_newspaper_epub(edition, weather, cover_png, epub_path, edition_dt=now)

    stories = edition.all_stories
    fi_count = sum(1 for a in stories if a.language == "fi")
    meta = {
        "title": MASTHEAD_TITLE,
        "generated_at": now.isoformat(),
        "date": now.strftime("%Y-%m-%d"),
        "weather": weather.summary,
        "total_articles": len(stories),
        "english_articles": len(stories) - fi_count,
        "finnish_articles": fi_count,
        "major_finland_news": edition.major_finland_news,
        "lead_headline": edition.lead_story.title,
    }
    meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    print(
        f"Done! Built {MASTHEAD_TITLE} ({len(stories)} stories: "
        f"{len(stories) - fi_count} EN / {fi_count} FI)."
    )


if __name__ == "__main__":
    main()
