"""Trend scraper: what's trending in the Hindi romantic reel niche right now.

Sources
  1. YouTube India — yt-dlp search (no auth needed; reliable)
  2. Instagram hashtag explore pages — Chrome CDP (uses the same logged-in session as gemini_web.py)

Both are fed to Gemini which synthesises actionable song + visual-style insights.
Result cached at work/trend_cache.json and refreshed every CACHE_HOURS hours.

CLI:
  python src/trend_check.py                     # print summary
  python src/trend_check.py --force             # re-scrape even if cache is fresh
  python src/trend_check.py --context           # print the string injected into pick_song
  python src/trend_check.py --no-instagram      # skip Chrome (useful when Chrome isn't running)
"""
import argparse
import base64
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gemini  # noqa: E402

ROOT = gemini.ROOT
CACHE_PATH = ROOT / 'work' / 'trend_cache.json'
CACHE_HOURS = 6

# Instagram hashtag pages — tightly scoped to the AI couple illustration + Hindi lyric reel niche
IG_HASHTAGS = [
    'coupleillustration',       # flat painterly couple art — exact competitor niche
    'aicoupleillustration',     # AI-generated Indian couple illustrations
    'hindilovelyrics',          # Hindi lyric reel content (songs visible on thumbnails)
    'hindilyricsvideo',         # Hindi lyrics video format
    'lyricreel',                # lyric-over-art reel format
]

# YouTube queries to find what's currently getting views
YT_QUERIES = [
    'trending hindi love songs India 2026 reels',
    'best hindi romantic songs viral Instagram 2026',
    'new hindi songs 2026 official audio',
]


# ---------------------------------------------------------------- helpers

def _age_hours(cache: dict) -> float:
    try:
        ts = datetime.fromisoformat(cache.get('scraped_at', '')).timestamp()
        return (time.time() - ts) / 3600
    except (ValueError, TypeError):
        return 999.0


def _run(cmd, timeout=120):
    r = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=timeout)
    if r.returncode != 0:
        raise RuntimeError(r.stderr[-400:])
    return r.stdout


# ---------------------------------------------------------------- source 1: YouTube

def _scrape_youtube(n_per_query=20) -> list[dict]:
    """Return raw list of {title, channel, views, duration} dicts from YouTube search."""
    songs = []
    seen_ids = set()
    for q in YT_QUERIES:
        try:
            out = _run([sys.executable, '-m', 'yt_dlp', '--flat-playlist', '-J', '--no-warnings',
                        f'ytsearch{n_per_query}:{q}'], timeout=90)
            entries = json.loads(out).get('entries') or []
            for e in entries:
                vid = e.get('id', '')
                if vid in seen_ids:
                    continue
                seen_ids.add(vid)
                title = (e.get('title') or '').strip()
                dur = e.get('duration') or 0
                if 90 <= dur <= 500 and title:
                    songs.append({
                        'title': title,
                        'channel': (e.get('channel') or '').strip(),
                        'views': e.get('view_count') or 0,
                        'duration': dur,
                    })
        except Exception as ex:
            print(f'  [trend] YT query "{q[:50]}": {ex}')
    # sort by view count
    return sorted(songs, key=lambda x: -x['views'])


# ---------------------------------------------------------------- source 2: Instagram (Chrome CDP)

def _scrape_instagram(hashtags=None) -> list[dict]:
    """
    Navigate to Instagram hashtag explore pages in the pipeline Chrome (already logged in).
    Extracts song names from page text (Instagram shows "♪ Song - Artist" on reel cards)
    and uses Gemini vision to read the visual style of top thumbnails.
    """
    hashtags = hashtags or IG_HASHTAGS[:3]
    results = []
    try:
        import gemini_web
        from playwright.sync_api import sync_playwright
        from PIL import Image
    except ImportError as e:
        print(f'  [trend] Instagram scrape skipped (missing dep): {e}')
        return results

    try:
        gemini_web.ensure_chrome()
    except Exception as ex:
        print(f'  [trend] Chrome not running, skipping Instagram: {ex}')
        return results

    try:
        with sync_playwright() as pw:
            b = pw.chromium.connect_over_cdp(f'http://127.0.0.1:{gemini_web.PORT}')
            ctx = b.contexts[0]
            pg = ctx.new_page()
            pg.set_viewport_size({'width': 1080, 'height': 1920})
            for tag in hashtags:
                try:
                    url = f'https://www.instagram.com/explore/tags/{tag}/'
                    pg.goto(url, wait_until='domcontentloaded', timeout=25000)
                    pg.wait_for_timeout(3000)  # let JS render

                    # --- extract visible text (contains "♪ Song - Artist" labels on reel cards)
                    page_text = pg.evaluate('() => document.body.innerText') or ''

                    # --- screenshot for visual style analysis
                    png_bytes = pg.screenshot(full_page=False)
                    img = Image.open(BytesIO(png_bytes)).resize((540, 960))
                    buf = BytesIO()
                    img.save(buf, 'PNG')
                    b64_img = base64.b64encode(buf.getvalue()).decode()

                    # --- ask Gemini to parse both
                    prompt = (
                        f'Instagram hashtag page for #{tag}. This account posts flat painterly AI couple '
                        f'illustrations with Hindi song lyrics — we are checking what competitors and trending '
                        f'content in this niche look like right now.\n\n'
                        f'PAGE TEXT (visible text; may contain "♪ Song - Artist" audio labels on reel cards):\n'
                        f'{page_text[:3000]}\n\n'
                        'Also look at the screenshot.\n\n'
                        'Extract:\n'
                        '1. Song names and artists visible (♪ symbol, or lyrics text written on thumbnails). '
                        'List every one you find.\n'
                        '2. Illustration style of top thumbnails: flat/cel-shaded vs painterly/realistic, '
                        'Korean webtoon vs Indian art style, colour palettes, face visibility, background style.\n'
                        '3. Clothing style visible on illustrated couples: Western/casual or Indian traditional '
                        '(saree, kurta, dupatta)? What is dominating?\n'
                        '4. What emotional mood/moment type is performing: longing, reunion, daily domestic, '
                        'wedding, rain scene, etc.?\n'
                        'Return JSON: {"songs": [{"title": str, "artist": str}], '
                        '"visual_style": str, "clothing_trend": str, "mood_trend": str}'
                    )
                    payload = {
                        'contents': [{'parts': [
                            {'text': prompt},
                            {'inlineData': {'mimeType': 'image/png', 'data': b64_img}},
                        ]}],
                        'generationConfig': {'temperature': 0, 'responseMimeType': 'application/json'},
                    }
                    r = gemini.parse_json(gemini.text_of(gemini.generate(gemini.ranked_models(), payload, timeout=60)))
                    n_songs = len(r.get('songs') or [])
                    print(f'  [trend] #{tag}: {n_songs} songs, style: {str(r.get("visual_style", ""))[:80]}')
                    results.append({'tag': tag, **r})
                except Exception as ex:
                    print(f'  [trend] #{tag} failed: {str(ex)[:120]}')
            pg.close()
            b.close()
    except Exception as ex:
        print(f'  [trend] Instagram scrape error: {str(ex)[:200]}')
    return results


# ---------------------------------------------------------------- synthesis

def _summarise(yt_songs: list, ig_results: list) -> dict:
    """Gemini synthesises raw data → actionable trend insights."""
    yt_lines = '\n'.join(
        f'- "{s["title"]}" | {s["channel"]} | {s["views"]:,} views'
        for s in yt_songs[:40]
    ) or '(no data)'
    def _ig_song(s):
        return (s.get('title', '?') + ' - ' + s.get('artist', '?')).strip(' -')
    ig_lines = '\n'.join(
        '#{}: songs={}, style={}, clothing={}, mood={}'.format(
            r['tag'],
            [_ig_song(s) for s in (r.get('songs') or [])[:6]],
            str(r.get('visual_style', ''))[:80],
            str(r.get('clothing_trend', ''))[:60],
            str(r.get('mood_trend', ''))[:60],
        )
        for r in ig_results
    ) or '(no data)'

    prompt = (
        'You are a social media trend analyst for a very specific Instagram niche: '
        'flat painterly AI couple illustrations with Hindi song lyrics overlaid (India, 2026). '
        'Accounts in this niche post 30-second lyric reels where an illustrated Indian couple is shown '
        'while Hindi song lyrics appear line by line on screen.\n\n'
        'YOUTUBE INDIA — currently trending Hindi romantic/love songs:\n' + yt_lines + '\n\n'
        'INSTAGRAM HASHTAG SCRAPE (from #coupleillustration, #aicoupleillustration, #hindilovelyrics etc.):\n'
        + ig_lines + '\n\n'
        'Based on this data, give me:\n'
        '1. Top 15 specific song+artist names CURRENTLY trending for Hindi lyric illustration reels. '
        'Real songs from the data — the ones people are saving and using as status RIGHT NOW.\n'
        '2. Top 5 artists dominating this niche right now.\n'
        '3. What illustration visual style is winning: colour palette, background style, face visibility, '
        'level of detail (flat/anime vs painterly/realistic).\n'
        '4. What clothing style on the illustrated couples is performing best: Western/casual or '
        'Indian traditional (saree, kurta, dupatta)? What specific garments appear most.\n'
        '5. What emotional moment/mood theme is resonating most (longing, rain scene, domestic cosy, '
        'wedding/ritual, reunion, etc.).\n'
        'Return JSON: {"trending_songs": [{"title": str, "artist": str, "why": str}], '
        '"hot_artists": [str], "visual_trend": str, "clothing_trend": str, "mood_trend": str}'
    )
    try:
        payload = {
            'contents': [{'parts': [{'text': prompt}]}],
            'generationConfig': {'temperature': 0.3, 'responseMimeType': 'application/json'},
        }
        return gemini.parse_json(gemini.text_of(gemini.generate(gemini.ranked_models(), payload, timeout=90)))
    except Exception as ex:
        print(f'  [trend] summarise failed: {ex}')
        return {}


# ---------------------------------------------------------------- public API

def fetch_trending(max_age_hours=CACHE_HOURS, force=False, skip_instagram=False) -> dict:
    """Return trend data (cached if fresh). Scrapes fresh when cache is old or force=True."""
    CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    if not force and CACHE_PATH.exists():
        try:
            cache = json.loads(CACHE_PATH.read_text(encoding='utf-8'))
            if _age_hours(cache) < max_age_hours:
                return cache
        except Exception:
            pass

    print('  [trend] scraping trends (YouTube + Instagram)...', flush=True)
    yt_songs = _scrape_youtube()
    ig_results = [] if skip_instagram else _scrape_instagram()
    summary = _summarise(yt_songs, ig_results)

    cache = {
        'scraped_at': datetime.now(timezone.utc).isoformat(),
        'summary': summary,
        'yt_raw': yt_songs[:60],
        'ig_raw': ig_results,
    }
    CACHE_PATH.write_text(json.dumps(cache, indent=2, ensure_ascii=False), encoding='utf-8')
    ts = len(summary.get('trending_songs') or [])
    print(f'  [trend] done — {ts} trending songs | visual: {str(summary.get("visual_trend", ""))[:80]}')
    return cache


def get_trending_context(max_age_hours=CACHE_HOURS) -> str:
    """Compact string injected into pick_song() prompt. Returns '' on any failure."""
    try:
        cache = fetch_trending(max_age_hours)
        s = cache.get('summary') or {}
        songs = s.get('trending_songs') or []
        artists = s.get('hot_artists') or []
        mood = s.get('mood_trend', '')
        if not songs and not artists:
            return ''
        lines = ['CURRENT TRENDS (Hindi romantic Reels India — prioritise these when they fit the moment):']
        if songs:
            lines.append('Trending songs right now: ' +
                         ', '.join(f'"{t["title"]}" by {t.get("artist", "?")}' for t in songs[:12]))
        if artists:
            lines.append('Hot artists right now: ' + ', '.join(artists[:5]))
        if mood:
            lines.append(f'Top-performing mood: {mood}')
        return '\n'.join(lines)
    except Exception as ex:
        print(f'  [trend] get_trending_context failed: {ex}')
        return ''


def get_visual_trend() -> str:
    """Current visual style trend — injected into image_gen for style guidance."""
    try:
        cache = fetch_trending()
        return (cache.get('summary') or {}).get('visual_trend', '')
    except Exception:
        return ''


# ---------------------------------------------------------------- CLI

if __name__ == '__main__':
    ap = argparse.ArgumentParser(description='Scrape trending Hindi romantic reel data')
    ap.add_argument('--force', action='store_true', help='re-scrape even if cache is fresh')
    ap.add_argument('--context', action='store_true', help='print the pick_song context string only')
    ap.add_argument('--no-instagram', action='store_true', help='skip Chrome / Instagram (YouTube only)')
    a = ap.parse_args()
    if a.context:
        print(get_trending_context(max_age_hours=0 if a.force else CACHE_HOURS))
    else:
        result = fetch_trending(force=a.force, skip_instagram=a.no_instagram)
        print(json.dumps(result.get('summary', {}), indent=2, ensure_ascii=False))
