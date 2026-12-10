"""Image agent: Gemini scene prompt + Nano Banana (Gemini image model) -> 1440x2560 PNG in the reference style.

generate_image(song, out_path, seed_hint=None) -> out_path
CLI: python src/image_gen.py --title "Mere Naam Tu" --mood "tender romantic" --out work/test_image/image.png
"""
import argparse
import base64
import io
import json
import os
import random
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gemini  # noqa: E402

ROOT = gemini.ROOT
REF_FRAME = ROOT / 'reference' / 'frames' / 'f_01.png'
OUT_W, OUT_H = 1440, 2560

TEXT_MODEL_PREFS = ['gemini-3.8-flash', 'gemini-3.5-flash', 'gemini-3.1-pro-preview', 'gemini-3-flash-preview',
                    'gemini-flash-latest', 'gemini-2.5-flash']
IMAGE_MODEL_PREFS = ['gemini-3-pro-image', 'gemini-3-pro-image-preview', 'nano-banana-pro-preview',
                     'gemini-3.1-flash-image', 'gemini-3.1-flash-image-preview', 'gemini-2.5-flash-image']
VISION_MODEL_PREFS = ['gemini-3.8-flash', 'gemini-3.5-flash', 'gemini-3-flash-preview', 'gemini-flash-latest',
                      'gemini-2.5-flash']

POSES = [
    'hug from behind, his arms wrapped around her waist, her hands resting on his',
    'foreheads touching, eyes hidden under hair, hands clasped between them',
    'walking away side by side holding hands, seen from behind / three-quarter back',
    'sitting close together on a terrace ledge, her head on his shoulder',
    'sharing one umbrella in light rain, standing shoulder to shoulder',
    'tight embrace, her face buried in his chest, his chin resting on her head',
    'she rides piggyback on him, arms around his neck, both heads turned away',
    'slow dance, her hands on his shoulders, faces turned down and hidden by hair',
    'sitting back to back on the floor, heads tilted toward each other',
    'he kisses the top of her head while she leans into his chest',
    'lying in grass seen from above, heads touching, hair covering faces',
    'she holds his face in her hands, both faces turned away from the viewer',
]
PALETTES = {
    # warm / classic
    'deep maroon': '#560006',
    'burnt orange': '#7A2E0B',
    'oxblood brown': '#3A1410',
    'plum': '#3D1430',
    # cool jewel tones (added Nov 2026 — trending on dark-interface reels)
    'midnight navy': '#0E1A33',
    'slate blue': '#1A2B45',
    'deep teal': '#0B3036',
    'midnight teal': '#062A30',
    # dark naturals
    'bottle green': '#0F2E1F',
    'forest green': '#1A3320',
    'charcoal indigo': '#1C1C2E',
    # earthy / muted (anti-trend sophistication)
    'dark ochre': '#4A2F0A',
    'wine': '#4A0E2E',
    'deep sage': '#1E2E1A',
}

MOVIE_STYLE_PROMPT = """Create a digital illustration in this exact art style:

IMPORTANT: These are entirely FICTIONAL illustrated characters. They are NOT based on, and do not \
depict, any real person, celebrity, public figure or specific actor. Draw generic fictional archetypes only.

SCENE: {scene}
LOCATION BACKGROUND: {location}

BACKGROUND: A flat stylized illustration of the location above. Same flat painterly style as the figures — \
simplified 2-3 tone shapes, no photorealism, matte paper grain texture. The location fills the top 35% of \
the image; the couple fills the lower 60-65%.

STYLE (follow precisely):
- flat painterly digital illustration, like a modern Korean webtoon / aesthetic couple poster; \
soft matte paper grain over everything
- warm caramel / golden-brown skin with simple 2-3 tone cel shading; no gradients, no airbrush
- HIS hair: {he_hair} — dark near-black, painted as a flat mass with fine strands at edges; NEVER neat or structured
- HER hair: {she_hair} — dark near-black, same flat painterly treatment
- clothes exactly as described in the scene — big flat colour shapes, muted tones, paper grain texture
- faces are HIDDEN: her hair falls forward completely veiling her eyes, or faces turned away / in profile; \
NO visible eyes, NO eyebrows, NO detailed facial features
- {color_grade} colour grading throughout; muted, cinematic palette; low saturation

COMPOSITION (critical):
- vertical 9:16 portrait poster
- the couple occupies ONLY the lower 60-65% of the frame, {framing}
- the TOP 35% shows the illustrated location / background — sky, mountains, rooftop, forest — NOTHING else
- the highest point of the figures starts at roughly 35-40% down from the top edge

ABSOLUTELY NO text, letters, words, numbers, captions, logos, signatures or watermarks anywhere."""

STYLE_PROMPT = """Create a digital illustration in this exact art style:

SCENE: {scene}
BACKGROUND: one solid, flat, deep {palette_name} colour (around {palette_hex}), uniform, with only a very subtle \
paper / canvas grain texture. No environment details, no gradient, no vignette, no props except what the scene \
strictly needs (drawn flat, low contrast).

STYLE (follow precisely):
- flat painterly digital illustration, like a modern Korean webtoon / aesthetic couple poster; soft matte paper \
grain over everything
- warm caramel / golden-brown skin with simple 2-3 tone cel shading; no gradients, no airbrush, no glossy highlights
- hair is a dark near-black mass with fine painterly strands at the edges; long on her, shorter on him
- clothes are traditional South Asian — salwar kameez, anarkali, kurti with churidar/leggings, kurta-pyjama, \
lehenga-choli, saree draped over shoulder, dupatta — rendered as big flat colour shapes in muted tones \
(deep maroon, mustard yellow, teal, cobalt blue, sage green, dusty rose, ivory, plum) with soft folds and \
the same paper grain texture; NO crop tops, NO bralettes, NO revealing Western clothes, NO short shorts, \
NO mini skirts, NO bare midriff, NO cleavage
- faces are HIDDEN: her hair falls forward completely veiling her eyes, or faces are turned away / in profile; \
NO visible eyes, NO eyebrows, NO detailed facial features (at most the faint silhouette of a nose or lips — \
nothing more)
- muted, warm, cinematic colour palette; low saturation except the rich solid background

COMPOSITION (critical):
- vertical 9:16 portrait poster
- the couple occupies ONLY the lower 60-65% of the frame, {framing}
- the TOP 35% of the image is completely EMPTY plain background colour: no heads, no hair, no objects, nothing
- the highest point of the figures starts at roughly 35-40% down from the top edge

ABSOLUTELY NO text, letters, words, numbers, captions, logos, signatures or watermarks anywhere."""


_model_cache = {}
_dead = {'gemini-2.5-pro'}  # permanently dead: 404 for new users; also catches hard quota 429


def _gen(models, payload, timeout=300):
    """Like gemini.generate but fails fast: a quota-exhausted model is skipped at once (and remembered),
    a transient 429/5xx gets one short retry."""
    import requests
    last = None
    for model in [m for m in models if m not in _dead and m not in gemini._DEAD]:
        for attempt in range(2):
            t = time.time()
            try:
                r = requests.post(f'{gemini.BASE}/v1beta/models/{model}:generateContent',
                                  headers=gemini._headers(), json=payload, timeout=timeout)
            except requests.RequestException as e:
                last = f'{model}: {e}'
                continue
            if r.ok:
                print(f'  [image_gen] {model} ok in {time.time() - t:.0f}s', flush=True)
                return r.json(), model
            last = f'{model}: {r.status_code} {r.text[:200]}'
            if r.status_code == 429 and ('limit: 0' in r.text or 'PerDay' in r.text or 'exceeded your current quota' in r.text):  # quota gone: next model
                _dead.add(model); gemini._DEAD.add(model)
                _model_cache.setdefault('zero_quota', []).append(model)
                break
            if r.status_code in (429, 500, 503) and attempt == 0:
                time.sleep(8)
                continue
            break
        print(f'  [image_gen] skip {last[:160]!r}', flush=True)
    raise RuntimeError(f'All models failed. Last: {last}')


def _available():
    if 'names' not in _model_cache:
        try:
            _model_cache['names'] = {m['name'].split('/', 1)[1] for m in gemini.list_models()}
        except Exception as e:  # network hiccup: just use prefs as-is
            print(f'  [image_gen] list_models failed ({e}); using static fallback list')
            _model_cache['names'] = None
    return _model_cache['names']


def pick(prefs):
    names = _available()
    if not names:
        return list(prefs)
    chosen = [m for m in prefs if m in names]
    return chosen or list(prefs)


def _b64(img: Image.Image, fmt='PNG'):
    buf = io.BytesIO()
    img.save(buf, fmt)
    return base64.b64encode(buf.getvalue()).decode()


def reference_image():
    """f_01 with the lyric line painted out (copy a clean background band over it), downsized."""
    im = Image.open(REF_FRAME).convert('RGB')
    w, h = im.size
    y0, y1 = int(h * 0.185), int(h * 0.245)  # lyric band (~y 470-630 on 2560)
    band = im.crop((0, int(h * 0.06), w, int(h * 0.06) + (y1 - y0)))
    im.paste(band, (0, y0))
    return im.resize((w // 2, h // 2), Image.LANCZOS)


# ---------------------------------------------------------------- step 1: scene
def _moment(song):
    try:
        import moments
        return moments.BY_KEY.get(song.get('moment'))
    except Exception:
        return None


def write_scene(song, seed_hint=None):
    rng = random.Random(seed_hint)
    poses = rng.sample(POSES, 4)
    palette_names = list(PALETTES)
    mo = _moment(song)
    story = (song.get('story') or '').strip()
    if mo:
        story_line = f'\nSong story context: {story}' if story else ''
        task = (f'The illustration MUST show this exact moment: "{mo["name"]}" - {mo["scene"]}\n'
                'Keep that moment and its body language exactly; add concrete details (clothes, hair, small props '
                f'it needs, hand positions) so it reads instantly and feels true to this song.{story_line} Small props are '
                'allowed only if the moment needs them; never draw background scenery.')
    elif story:
        task = (f'This song captures this specific moment: "{story}"\n'
                f'The scene MUST reflect this narrative — the setting, clothes, body language, and atmosphere '
                f'must visually tell this story. If it is a wedding, show bridal/groom attire and that setting. '
                f'If it is heartbreak, show the ache in the body language. If it is carefree joy, show that energy. '
                f'Pose ideas (adapt to the story): {poses}.')
    else:
        task = (f'Pick ONE intimate moment that fits this song\'s mood. Some ideas (you may use one or invent a '
                f'similar one): {poses}.')

    # pull live visual + clothing trends from the trend scraper (6-hr cache, fails silently)
    _trend_ctx = ''
    try:
        from trend_check import fetch_trending
        _cache = fetch_trending()
        _s = _cache.get('summary') or {}
        _vt = (_s.get('visual_trend') or '').strip()
        _ct = (_s.get('clothing_trend') or '').strip()
        if _vt or _ct:
            parts = []
            if _vt:
                # strip face-visibility note — we always hide faces (intentional differentiator)
                _vt = _vt.split('Face visibility')[0].strip().rstrip(';,.')
                parts.append(f'Visual style: {_vt[:220]}')
            if _ct:
                parts.append(f'Clothing trend: {_ct[:180]}')
            _trend_ctx = '\nNICHE TREND (competitor accounts right now — use to inform mood, lighting, garments):\n' + '\n'.join(parts)
    except Exception:
        pass

    prompt = f"""You art-direct a single illustration for an Instagram lyric reel of the song \
"{song.get('title')}" by {song.get('artist') or 'unknown'} (film: {song.get('film') or '-'}), mood: "{song.get('mood')}".
The illustration shows one young couple (South Asian / warm caramel skin). Faces are ALWAYS hidden: \
her long dark hair falls forward veiling her eyes, or faces are turned away / in profile — NO visible eyes, \
no eyebrows, no detailed face. Emotions shown only through body language. Plain solid dark background.
{task}{_trend_ctx}
CLOTHING: always traditional South Asian — salwar kameez, anarkali, kurti with churidar, kurta-pyjama, \
lehenga-choli, saree with draped dupatta, simple cotton/silk kurta. Garments in rich muted tones \
(deep maroon, mustard, teal, cobalt blue, sage green, dusty rose, ivory, plum, saffron). \
NO crop tops, NO bralettes, NO short shorts, NO revealing Western clothes, NO bare midriff, NO cleavage.
Pick a background colour from {palette_names} that suits the mood:
deep maroon/wine = intense longing, passion; plum/charcoal indigo = soft romantic, late-night;
midnight navy/slate blue = calm, dreamy, 3am; deep teal/midnight teal = rainy, moody;
bottle green/deep sage = earthy, grounded; dark ochre = nostalgic.
Vary the palette — don't default to deep maroon unless the mood truly calls for it.
Return JSON only: {{"scene": "<2-3 sentences: pose, body positions, specific traditional South Asian clothes \
(salwar kameez / kurta / anarkali / lehenga / saree / dupatta), hair; faces hidden; no background scenery>", \
"palette": "<one of the palette names>"}}"""
    payload = {'contents': [{'parts': [{'text': prompt}]}],
               'generationConfig': {'temperature': 1.1, 'responseMimeType': 'application/json'}}
    try:
        data = gemini.parse_json(gemini.text_of(_gen(gemini.ranked_models(), payload)[0]))
        scene, pal = data['scene'].strip(), data.get('palette', 'deep maroon').strip().lower()
    except Exception as e:
        print(f'  [image_gen] scene writer failed ({e}); using random fallback')
        scene = (mo['scene'] if mo else poses[0]) + ' Simple muted clothes, faces hidden by hair.'
        pal = 'deep maroon'
    if pal not in PALETTES:
        pal = 'deep maroon'
    return scene, pal


# ---------------------------------------------------------------- step 2: image
WEB_WATERMARK_PX = 185  # Gemini web sparkle sits in the bottom ~150 px (bottom-right) at 1K and 2K: cut that strip


def _call_image_web(prompt):
    """Generate through gemini.google.com in the pipeline Chrome profile (src/gemini_web.py)."""
    import tempfile
    import gemini_web
    tmp = Path(tempfile.mkdtemp())
    out = gemini_web.generate(prompt, tmp / 'web.png')
    im = Image.open(out).convert('RGB')
    w, h = im.size
    im = im.crop((0, 0, w, h - WEB_WATERMARK_PX))  # watermark gone; _fit_9x16 re-crops width
    _model_cache['used'] = f'gemini-web {w}x{h}'
    return im


def _call_image(prompt):
    if os.environ.get('IMAGE_BACKEND', 'web').lower() == 'web':
        return _call_image_web(prompt)
    parts = [{'text': prompt}]
    models = pick(IMAGE_MODEL_PREFS)
    last = None
    for size in ('4K', '2K', None):
        img_cfg = {'aspectRatio': '9:16', **({'imageSize': size} if size else {})}
        payload = {'contents': [{'parts': parts}],
                   'generationConfig': {'responseModalities': ['TEXT', 'IMAGE'], 'imageConfig': img_cfg}}
        try:
            resp, used = _gen(models, payload, timeout=400)
        except RuntimeError as e:
            last = e
            continue
        for p in resp.get('candidates', [{}])[0].get('content', {}).get('parts', []):
            d = p.get('inlineData') or p.get('inline_data')
            if d and not p.get('thought'):
                _model_cache['used'] = f'{used} imageSize={size}'
                return Image.open(io.BytesIO(base64.b64decode(d['data']))).convert('RGB')
        last = RuntimeError(f'no image in response: {json.dumps(resp)[:300]}')
    raise RuntimeError(f'image generation failed: {last}')


def _fit_9x16(im):
    w, h = im.size
    target = 9 / 16
    if abs(w / h - target) > 0.005:  # centre-crop width or crop from the top-bottom (keep bottom anchored)
        if w / h > target:
            nw = round(h * target)
            im = im.crop(((w - nw) // 2, 0, (w - nw) // 2 + nw, h))
        else:
            nh = round(w / target)
            im = im.crop((0, h - nh, w, h))
    return im.resize((OUT_W, OUT_H), Image.LANCZOS)


def _add_grain(im, strength=3.0, seed=0):
    """Very subtle paper grain: low-freq blotches + fine noise, luminance only."""
    rng = np.random.default_rng(seed)
    a = np.asarray(im).astype(np.float32)
    fine = rng.normal(0, 1, (OUT_H, OUT_W)).astype(np.float32)
    coarse = Image.fromarray(((rng.normal(0, 1, (OUT_H // 8, OUT_W // 8)) * 40 + 128).clip(0, 255)).astype(np.uint8))
    coarse = np.asarray(coarse.resize((OUT_W, OUT_H), Image.BICUBIC).filter(ImageFilter.GaussianBlur(3)),
                        np.float32) - 128
    lum = a.mean(axis=2) / 255.0
    g = (fine * 0.5 + coarse / 40 * 0.7) * strength * (0.25 + 0.75 * lum)  # keep darks clean like the reference
    return Image.fromarray((a + g[..., None]).clip(0, 255).astype(np.uint8))


# ---------------------------------------------------------------- QA
def _pixel_qa(im):
    """Top 30% must be near-uniform background."""
    a = np.asarray(im.resize((180, 320))).astype(np.float32)
    top = a[: int(320 * 0.30)]
    med = np.median(top.reshape(-1, 3), axis=0)
    dev = np.abs(top - med).max(axis=2)
    frac = float((dev > 40).mean())
    return frac < 0.01, f'top30 non-bg fraction={frac:.3f}'


def _vision_qa(im):
    q = """Judge this illustration strictly. It should be a flat painterly couple illustration: \
solid dark background, caramel-skin figures in traditional South Asian clothes (salwar kameez, kurta, \
anarkali, lehenga, saree, dupatta — no revealing Western clothes), faces hidden by hair \
or angle, no detailed facial features, matte paper grain texture, top 30% empty background.
Return JSON: {"has_text": bool (any letters/words/numbers/watermark/signature anywhere),
"top_empty": bool (top 30% is plain empty solid background colour, nothing intruding),
"faces_hidden": bool (no visible eyes, eyebrows, or detailed facial features — faint lip/nose silhouette is fine),
"style_match": int 1-10 (flat painterly, paper grain, cel-shaded skin, solid background, no photorealism),
"notes": "short"}"""
    payload = {'contents': [{'parts': [{'text': q},
                                       {'inlineData': {'mimeType': 'image/png',
                                                       'data': _b64(im.resize((360, 640)))}}]}],
               'generationConfig': {'temperature': 0, 'responseMimeType': 'application/json'}}
    try:
        r = gemini.parse_json(gemini.text_of(_gen(gemini.ranked_models(), payload)[0]))
    except Exception as e:
        print(f'  [image_gen] vision QA unavailable ({e}); accepting')
        return True, {'error': str(e)}
    ok = (not r.get('has_text')) and r.get('top_empty') and r.get('faces_hidden') and int(r.get('style_match', 0)) >= 7
    return bool(ok), r


# ---------------------------------------------------------------- main entry
def generate_image(song: dict, out_path, seed_hint=None, max_retries=2, grain=True, movie: dict = None):
    """Generate one illustration.

    If *movie* is given, uses MOVIE_STYLE_PROMPT with the film's character descriptions and a
    location background (top 35% illustrated scene). Otherwise uses the standard solid-background
    STYLE_PROMPT.
    """
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    best = None
    prompt_built = None  # built once, reused across retries

    for attempt in range(max_retries + 1):
        if prompt_built is None:
            if movie:
                # Build a single movie-style scene
                scenes = write_movie_scenes(song, movie, n=1, seed_hint=seed_hint)
                sd = scenes[0]
                pose = sd.get('pose', '')
                location = sd.get('location', movie['locations'][0])
                framing = sd.get('framing', 'mid-shot')
                he_desc = movie.get('he', '')
                she_desc = movie.get('she', '')
                he_hair = next((s.strip() for s in he_desc.split(';') if 'hair' in s.lower()),
                               'slightly overgrown and tousled')
                she_hair = next((s.strip() for s in she_desc.split(';') if 'hair' in s.lower()),
                                'long dark hair, loose or ponytail')
                full_scene = f'{he_desc} and {she_desc}. Pose: {pose}'
                prompt_built = MOVIE_STYLE_PROMPT.format(
                    scene=full_scene, location=location, color_grade=movie['color_grade'],
                    framing=framing, he_hair=he_hair, she_hair=she_hair,
                )
                scene_meta = {'scene': full_scene, 'location': location, 'palette': movie.get('palette', '')}
            else:
                seed = None if seed_hint is None else f'{seed_hint}-0'
                scene, pal = write_scene(song, seed)
                import moments
                prompt_built = STYLE_PROMPT.format(scene=scene, palette_name=pal, palette_hex=PALETTES[pal],
                                                   framing=moments.framing(_moment(song)))
                scene_meta = {'scene': scene, 'palette': pal}

        print(flush=True); print(f'  [image_gen] attempt {attempt + 1}: {scene_meta}')
        try:
            raw = _call_image(prompt_built)
        except RuntimeError as e:
            print(f'  [image_gen] {e}', flush=True)
            if all(m in _dead for m in pick(IMAGE_MODEL_PREFS)):
                break
            continue
        print(f'  [image_gen] raw image {raw.size}')
        im = _fit_9x16(raw)
        if movie:
            v_ok, v = _movie_vision_qa(im)
            score = int(v.get('style_match', 5) or 5) + (5 if v_ok else 0)
            px_note = 'skipped (movie mode)'
        else:
            px_ok, px_note = _pixel_qa(im)
            v_ok, v = _vision_qa(im)
            score = int(v.get('style_match', 5) or 5) + (3 if px_ok else 0) + (5 if v_ok else 0)
        print(f'  [image_gen] QA pixel={px_note} vision={v_ok} {v}')
        meta = {'model': _model_cache.get('used'), **scene_meta, 'qa': v, 'pixel': px_note}
        if best is None or score > best[0]:
            best = (score, im, meta)
        if v_ok and (movie or px_ok):
            break

    if best is None:
        zq = _model_cache.get('zero_quota')
        if zq:
            raise RuntimeError(f'image generation impossible: models {zq} have quota limit 0 for this API key '
                               '(Gemini Free Tier has no image-generation quota). Enable billing on the Google AI '
                               'Studio project that owns GEMINI_API_KEY.')
        raise RuntimeError('image generation failed on all attempts')
    im = best[1]
    if grain:
        im = _add_grain(im, seed=abs(hash(str(seed_hint))) % 2**32)
    im.save(out_path)
    out_path.with_suffix('.json').write_text(json.dumps(best[2], indent=2), encoding='utf-8')
    return str(out_path)


# ---------------------------------------------------------------- multi-scene (movie mode)
def _scene_cut_times(segment, n):
    """Split the segment's duration into n sections, snapping boundaries to lyric-line starts."""
    lines = sorted(segment.get('lines', []), key=lambda l: float(l['start']))
    duration = float(segment.get('duration', 30.0))
    if not lines or n <= 1:
        return []
    targets = [duration * i / n for i in range(1, n)]
    cuts = []
    for target in targets:
        best = min((float(l['start']) for l in lines), key=lambda s: abs(s - target))
        cuts.append(round(best, 3))
    return cuts


def write_movie_scenes(song, movie, n=3, seed_hint=None):
    """Ask Gemini to plan n scene descriptions for the movie's characters."""
    rng = random.Random(seed_hint)
    locs = rng.sample(movie['locations'], min(n, len(movie['locations'])))

    story = (song.get('story') or '').strip()
    story_line = f'\nSONG STORY: {story}\nThe scenes must reflect this narrative — setting, body language and atmosphere should visually tell this story.' if story else ''
    prompt = (
        f'You art-direct {n} sequential illustration scenes for an Instagram lyric reel of '
        f'"{song.get("title")}" by {song.get("artist")} from the film {movie["name"]}.{story_line}\n\n'
        f'HIM: {movie["he"]}\n'
        f'HER: {movie["she"]}\n\n'
        f'Arc the {n} scenes across the song — opening/establishing → intimate/emotional → closing/iconic. '
        f'Each scene MUST use a different location from this list:\n'
        + '\n'.join(f'- {l}' for l in locs) +
        '\n\nRules:\n'
        '- Faces ALWAYS HIDDEN: hair forward or faces turned away / in profile\n'
        '- Clothes exactly as described per character\n'
        '- Emotions through body language only, never faces\n'
        '- Each scene must have a DIFFERENT pose and body language\n\n'
        'Return JSON only:\n'
        '{"scenes": [\n'
        '  {"pose": "<specific body positions and contact — 2 sentences max>", '
        '"location": "<exact location text from the list above>", '
        '"framing": "mid-shot | full-figure | close-crop"}\n'
        ']}'
    )
    payload = {'contents': [{'parts': [{'text': prompt}]}],
               'generationConfig': {'temperature': 1.0, 'responseMimeType': 'application/json'}}
    try:
        data = gemini.parse_json(gemini.text_of(_gen(gemini.ranked_models(), payload)[0]))
        scenes = data['scenes'][:n]
        if len(scenes) < n:
            raise ValueError(f'only {len(scenes)} scenes returned')
        return scenes
    except Exception as e:
        print(f'  [image_gen] movie scene writer failed ({e}); using fallback')
        fallback_poses = [
            ('standing together facing the view, her leaning back into his chest, his arms loosely '
             'around her waist, both heads tilted slightly toward each other', 'mid-shot'),
            ('tight embrace — her face hidden against his chest, his chin resting on her head, '
             'his arms wrapped firmly around her', 'mid-shot'),
            ('walking side by side holding hands, seen from behind, shoulders barely touching', 'full-figure'),
        ]
        return [
            {'pose': fallback_poses[min(i, 2)][0], 'location': locs[min(i, len(locs) - 1)],
             'framing': fallback_poses[min(i, 2)][1]}
            for i in range(n)
        ]


def _movie_vision_qa(im):
    """Vision QA for movie-style scenes (location background, not solid bg)."""
    q = ('Judge this illustration: flat painterly couple art with an illustrated location background '
         'in the top 35%, couple in lower 65%, faces hidden, matte paper grain.\n'
         'Return JSON: {"has_text": bool, "faces_hidden": bool, '
         '"style_match": int 1-10, "notes": "short"}')
    payload = {'contents': [{'parts': [{'text': q},
                                       {'inlineData': {'mimeType': 'image/png',
                                                       'data': _b64(im.resize((360, 640)))}}]}],
               'generationConfig': {'temperature': 0, 'responseMimeType': 'application/json'}}
    try:
        r = gemini.parse_json(gemini.text_of(_gen(gemini.ranked_models(), payload)[0]))
    except Exception as e:
        print(f'  [image_gen] movie vision QA unavailable ({e}); accepting')
        return True, {'error': str(e)}
    ok = (not r.get('has_text')) and r.get('faces_hidden') and int(r.get('style_match', 0)) >= 6
    return bool(ok), r


def generate_scenes(song: dict, segment: dict, out_dir, n: int = 3, movie: dict = None):
    """Generate n scene images for a movie reel.

    Returns (image_paths: list[str], cut_times: list[float]).
    cut_times are crossfade midpoints in seconds; len == n-1.
    movie: pass the full dict directly (required for auto-suggested films not in the hardcoded list).
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # Use passed-in dict first; fall back to key lookup for hardcoded films
    if not movie:
        import movies as movies_mod
        movie = movies_mod.find(song.get('movie_key', ''))
    if not movie:
        # No movie context — fall back to single generic image
        path = out_dir / 'image.png'
        generate_image(song, path)
        return [str(path)], []

    cut_times = _scene_cut_times(segment, n)
    scene_descs = write_movie_scenes(song, movie, n)

    paths = []
    for i, sd in enumerate(scene_descs):
        out_path = out_dir / f'image_{i}.png'
        if out_path.exists() and out_path.stat().st_size > 10_000:
            print(f'  [image_gen] reuse image_{i}.png', flush=True)
            paths.append(str(out_path))
            continue

        pose = sd.get('pose', '')
        location = sd.get('location', movie['locations'][0])
        framing = sd.get('framing', 'mid-shot')
        full_scene = f'{movie["he"]} and {movie["she"]}. Pose: {pose}'

        # Extract hair hints from character descriptions for explicit style enforcement
        he_desc = movie.get('he', '')
        she_desc = movie.get('she', '')
        he_hair = next((s.strip() for s in he_desc.split(';') if 'hair' in s.lower()), 'slightly overgrown and tousled')
        she_hair = next((s.strip() for s in she_desc.split(';') if 'hair' in s.lower()), 'long dark hair, loose or ponytail')
        prompt = MOVIE_STYLE_PROMPT.format(
            scene=full_scene,
            location=location,
            color_grade=movie['color_grade'],
            framing=framing,
            he_hair=he_hair,
            she_hair=she_hair,
        )
        print(f'\n  [image_gen] scene {i + 1}/{n}: {location[:70]}', flush=True)
        print(f'  [image_gen] pose: {pose[:90]}', flush=True)

        best = None
        for attempt in range(3):
            try:
                raw = _call_image(prompt)
            except RuntimeError as e:
                print(f'  [image_gen] scene {i} attempt {attempt}: {e}', flush=True)
                if attempt == 2:
                    raise
                continue
            im = _fit_9x16(raw)
            v_ok, v = _movie_vision_qa(im)
            score = int(v.get('style_match', 5) or 5) + (5 if v_ok else 0)
            print(f'  [image_gen] scene {i} QA vision={v_ok} {v}', flush=True)
            if best is None or score > best[0]:
                best = (score, im, {'model': _model_cache.get('used'), 'scene': full_scene,
                                    'location': location, 'qa': v})
            if v_ok:
                break

        if best is None:
            raise RuntimeError(f'scene {i} generation failed on all attempts')
        im = _add_grain(best[1], seed=i * 1000 + abs(hash(str(song.get('title', '')))) % 2 ** 20)
        im.save(out_path)
        out_path.with_suffix('.json').write_text(
            json.dumps(best[2], indent=2), encoding='utf-8')
        paths.append(str(out_path))

    return paths, cut_times


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--title', required=True)
    ap.add_argument('--artist', default='')
    ap.add_argument('--mood', default='romantic')
    ap.add_argument('--out', required=True)
    ap.add_argument('--seed', default=None)
    ap.add_argument('--retries', type=int, default=2)
    a = ap.parse_args()
    print(generate_image({'title': a.title, 'artist': a.artist, 'mood': a.mood}, a.out, a.seed, a.retries))
