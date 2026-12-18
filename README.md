# Syrjälä Sanomat — Personalized Kindle Morning Broadsheet

Automated daily morning newspaper tailored for **Kindle Paperwhite 10th Generation (`1072 × 1448`, 300 PPI)** running **KOReader (`kindlehf`)**.

- **Topics:** Helsinki & Finland (*Yle Uutiset*, *Helsingin Sanomat*, *Kauppalehti*, *Yle News*), Technology (*Hacker News*, *Ars Technica*, *The Verge*), and Economics (*The Economist*, *Financial Times*, *CNBC Economy*, *Marginal Revolution*).
- **Editorial Language Balance:** Curated by Gemini (`gemini-2.5-flash`) to maintain **~70% English / ~30% Finnish** on normal days, automatically shifting to Finland-led coverage if major national news breaks in Finland.
- **Zero Library Clutter:** The included `morningpaper.koplugin` overwrites `/mnt/us/Newspaper/today.epub` and resets KOReader's `.sdr` state every morning so old issues never pile up and the paper always opens on **Page 1 (Clickable Front Page)** while displaying the `1072 × 1448` broadsheet front cover on the sleep screen.

---

## 1. Local Test Run

```bash
# Live RSS + Helsinki weather (optionally export GEMINI_API_KEY="..." first):
python3 build_edition.py --output-dir dist

# Offline layout preview:
python3 build_edition.py --demo --output-dir dist
```

Outputs in `dist/`:
- `cover.png` — Exact `1072 × 1448` grayscale 300-PPI front cover
- `today.epub` — Interactive newspaper EPUB with clickable front-page headlines & full articles
- `edition.json` — Edition metadata

---

## 2. Free Automated Cloud Hosting (GitHub Actions + Pages)

1. Push this folder to a GitHub repository (e.g., `syrjala-sanomat`).
2. In GitHub **Settings → Secrets and variables → Actions**, add `GEMINI_API_KEY` (get a free key at [aistudio.google.com](https://aistudio.google.com)).
3. In GitHub **Settings → Pages**, set **Source** to **GitHub Actions**.
4. Open the **Actions** tab and click **Run workflow** once to verify. Your paper is now live every morning at:
   `https://<your-username>.github.io/syrjala-sanomat/today.epub`

---

## 3. Install on Your Jailbroken Kindle (`kindlehf` KOReader)

1. Plug your Kindle into your Mac via USB.
2. Copy `kindle/morningpaper.koplugin` into `/Volumes/Kindle/koreader/plugins/morningpaper.koplugin`.
3. Create `/Volumes/Kindle/Newspaper/url.txt` containing your single GitHub Pages URL:
   ```text
   https://<your-username>.github.io/syrjala-sanomat
   ```
4. In KOReader, enable **Top Bar → ⚙️ → Screen → Sleep screen → Wallpaper → Show book cover on sleep screen**.
5. Tap **Top Bar → 🔧 (Tools) → Syrjälä Sanomat → Refresh Today's Edition Now** once to load your first issue. Every morning after 06:00, opening your Kindle will automatically pull today's edition, delete yesterday's state, update the front cover, and open Page 1!
