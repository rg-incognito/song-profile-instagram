"""Movie database for multi-scene reels.

Each entry drives:
  - character appearance (he/she costume + look for image prompts)
  - location options (3-5 iconic spots from the film)
  - colour palette / grading style
  - locked song list (Gemini picks from these when --movie is used without --song)

Usage:
  movie = find('yjhd')
  movie = find('rockstar')
  movie = find('bunny')   # alias
"""

MOVIES = [
    dict(
        key='yjhd',
        name='Yeh Jawaani Hai Deewani',
        aliases=['yjhd', 'bunny', 'naina', 'deewani', 'jwbd'],
        he=(
            'a carefree young man in his early 20s wearing an unbuttoned warm flannel shirt over '
            'a plain white tee, light khaki cargo pants, one shoulder strap of a backpack hanging '
            'loose — relaxed, adventurous, effortlessly at ease; '
            'his hair is slightly overgrown on top, casually tousled and unstyled, not combed, '
            'with a natural irregular fall — never neat or structured'
        ),
        she=(
            'a studious young woman in her early 20s wearing round wire-rimmed spectacles, a soft '
            'cotton kurti in pale cream or butter yellow with simple embroidery at the hem; '
            'her hair in a low ponytail with a few loose wisps at the temples'
        ),
        locations=[
            'snow-dusted mountain ridge in Manali with tall pine trees silhouetted against a '
            'warm golden-hour sky, the valley visible far below',
            'rooftop under warm string fairy lights at blue-hour dusk, blurred city lights '
            'stretching far below',
            'pine forest trail dappled with afternoon sunlight filtering softly through branches',
            'quiet corner of a decorated wedding lawn with marigold garland strings and '
            'soft lantern glow at night',
            'quiet airport corridor at golden afternoon, tall windows behind them',
        ],
        palette='midnight navy',
        color_grade='warm amber-gold tones, slight warm vignette, Kodak Gold film grain feel',
        mood='nostalgia, wanderlust, bittersweet young love, the ache of growing up',
        songs=[
            'Kabira', 'Ilahi', 'Badtameez Dil', 'Dilliwaali Girlfriend',
            'Subha Hone Na De', 'Aahun Aahun', 'Ghagra',
        ],
    ),
    dict(
        key='rockstar',
        name='Rockstar',
        aliases=['rockstar', 'jordan', 'heer', 'janardhan'],
        he=(
            'a raw, intense young musician in his early 20s wearing a loose open white kurta or '
            'simple dark band tee, jeans — bohemian, passionate, restless energy in every posture; '
            'his hair is long, wavy, completely unkempt, falling past his ears with irregular '
            'strands going in different directions — wild, never brushed'
        ),
        she=(
            'an aristocratic young woman in her early 20s wearing an embroidered silk kurta in '
            'deep plum or ivory with a printed dupatta draped over one shoulder, delicate jadau '
            'earrings; her hair pinned in a loose bun with long strands falling forward'
        ),
        locations=[
            'narrow cobblestone alley in Old Delhi at dusk, warm golden lamp-post light',
            'rooftop of an old haveli with terracotta pots and a mauve-purple evening sky',
            'concert backstage corridor with a single warm overhead spotlight in deep shadow',
            'grassy meadow in the Himalayas at sunset with low orange clouds',
            'crumbling brick archway overgrown with vines, golden late-afternoon light',
        ],
        palette='plum',
        color_grade='deep shadows, rich jewel tones, slight desaturation, raw film grain',
        mood='obsessive love, longing, pain, music as catharsis',
        songs=[
            'Nadaan Parindey', 'Tum Ho', 'Phir Se Ud Chala', 'Jo Bhi Main',
            'Kun Faya Kun', 'Sadda Haq', 'Hawaa Hawaa',
        ],
    ),
    dict(
        key='tamasha',
        name='Tamasha',
        aliases=['tamasha', 'ved', 'tara'],
        he=(
            'a young man in his mid-20s wearing a striped cotton shirt in earthy tones, chino '
            'pants — charming, theatrical, with a restless spark visible even in stillness; '
            'his hair is medium length, slightly dishevelled and pushed to one side, not fully '
            'styled, like it was set carelessly in a hurry'
        ),
        she=(
            'a free-spirited young woman in her mid-20s wearing a flowy printed cotton kurti '
            'over churidar, a vivid dupatta tossed loosely over one shoulder — vivid, impulsive, '
            'entirely alive; her hair is open, wavy, and unrestrained, falling loosely around her shoulders'
        ),
        locations=[
            'stepped stone terrace at golden hour with warm Mediterranean-style light and '
            'distant sea glimmer on the horizon',
            'crowded street bazaar at night hung with coloured fairy lights and wooden stalls',
            'snow-dusted park bench under bare winter trees, cold blue sky',
            'dimly lit theatre stage with warm footlight glow and hanging ropes',
            'rain-soaked street at dusk, reflections of orange lights on the wet pavement',
        ],
        palette='burnt orange',
        color_grade='warm terracotta tones, slightly overexposed highlights, vintage Fuji film feel',
        mood='identity, spontaneity, the person you become only in some moments',
        songs=[
            'Matargashti', 'Agar Tum Saath Ho', 'Heer Toh Badi Sad Hai',
            'Wat Wat Wat', 'Safarnama', 'Chali Kahaani',
        ],
    ),
    dict(
        key='adhm',
        name='Ae Dil Hai Mushkil',
        aliases=['adhm', 'ayan', 'alizeh', 'ae dil', 'aedil'],
        he=(
            'a sensitive young man in his late 20s wearing a slim-fit cotton shirt in dusty blue '
            'or white, well-cut trousers, slightly undone collar — quietly intense, achingly '
            'earnest, prone to watching her with barely-concealed feeling'
        ),
        she=(
            'a confident young woman in her late 20s wearing a silk anarkali in sage green or '
            'dusty rose with delicate embroidery at the cuffs, gold stud earrings, hair '
            'blow-dried and open — magnetic, warm, effortlessly free'
        ),
        locations=[
            'rain-soaked London street at blue hour, red phone box blurred in the background',
            'dimly lit jazz bar with warm amber wall sconces and low ceilings',
            'bridge over a river at night with golden reflections on the water below',
            'hotel rooftop terrace with city lights and a full moon above',
            'sunlit college corridor with tall arched windows and dust motes in the light',
        ],
        palette='deep teal',
        color_grade='cool blue-teal shadows, warm glowing skin tones, desaturated background, cinematic feel',
        mood='unrequited love, the kind of longing that never quite goes away',
        songs=[
            'Ae Dil Hai Mushkil', 'Bulleya', 'Channa Mereya', 'The Breakup Song',
            'Cutie Pie',
        ],
    ),
    dict(
        key='jab-we-met',
        name='Jab We Met',
        aliases=['jwm', 'geet', 'aditya', 'jab we met', 'jabwemet'],
        he=(
            'a quiet, well-dressed young man in his late 20s wearing a plain white shirt and '
            'dark trousers, slightly formal — subdued, healing, gradually coming alive again'
        ),
        she=(
            'a bubbly young woman in her mid-20s wearing a bright phulkari kurta in mustard '
            'and rust with a matching dupatta flying loose in the breeze, hair half-up with '
            'a clip, a wide open smile in her whole posture — unstoppably alive'
        ),
        locations=[
            'railway platform at night under yellow platform lights with wisps of engine steam',
            'snow-covered Shimla street with colonial-era buildings and warm shop-front lights',
            'rooftop of a Punjabi family home at dawn, mustard fields visible in the distance',
            'moving train window seat with golden countryside blurring past outside',
            'small roadside dhaba at dusk with string lights and marigold garland strings',
        ],
        palette='dark ochre',
        color_grade='warm golden-mustard tones, slightly elevated saturation, Punjabi-summer afternoon light',
        mood='accidental love, the joy of being found by someone you were not looking for',
        songs=[
            'Tum Se Hi', 'Yeh Ishq Hai', 'Nagada Nagada', 'Aao Milo Chalen',
            'Mauja Hi Mauja',
        ],
    ),
]

BY_KEY = {m['key']: m for m in MOVIES}
_ALIAS = {a: m for m in MOVIES for a in m.get('aliases', [])}


def find(key: str):
    if not key:
        return None
    k = (key or '').lower().strip()
    return BY_KEY.get(k) or _ALIAS.get(k)


def suggest_movie(exclude_keys: list[str] | None = None) -> dict:
    """Ask Gemini to pick a movie with great couple chemistry and return a movie dict.

    exclude_keys: recently used movie keys to avoid repeating.
    """
    import sys, pathlib
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
    import gemini

    exclude_note = ''
    if exclude_keys:
        exclude_note = f'\nAvoid these recently used films: {", ".join(exclude_keys)}.'

    prompt = (
        'You curate movies for an Instagram Hindi lyric reel account. '
        'Pick ONE film — Bollywood OR Hindi-dubbed Hollywood — where the couple has '
        'exceptional romantic chemistry AND the film has actual Hindi/Urdu songs with sung lyrics '
        '(not just instrumental score, not English songs). '
        'The songs MUST have real sung Hindi or Urdu words that can be displayed as lyric text on screen.'
        + exclude_note +
        '\n\nCRITICAL RULES:\n'
        '1. Songs list: ONLY real songs with sung Hindi/Urdu lyrics. NO instrumentals, NO English songs, '
        'NO score pieces, NO background music. Each song must have actual words people can sing along to.\n'
        '2. Character descriptions (he/she): describe as GENERIC fictional character archetypes — their '
        'approximate age, build, clothing style, hair style, posture, energy. DO NOT base the description '
        'on or reference any specific real actor\'s face, features or likeness. Write as if describing '
        'a character for a fashion illustrator who has never seen the film or the actors.\n'
        '3. Prefer films whose songs are well-known on Indian Instagram Reels (trending or timeless classics).\n'
        '\nReturn ONLY valid JSON (no markdown) with this exact structure:\n'
        '{\n'
        '  "key": "short-slug-no-spaces",\n'
        '  "name": "Full Movie Name (Year)",\n'
        '  "he": "fictional character appearance only: age range, clothing style, hair style, posture, energy",\n'
        '  "she": "same — fictional character appearance only, no actor reference",\n'
        '  "locations": [\n'
        '    "5 distinct iconic locations from the film, each as a painterly scene setting with lighting, '
        'time of day, background details — not just a place name"\n'
        '  ],\n'
        '  "palette": "one dominant accent colour word (e.g. midnight-blue, crimson, amber)",\n'
        '  "color_grade": "film-look: colour temperature, contrast, grain feel (20 words max)",\n'
        '  "mood": "emotional core of the romance in one sentence",\n'
        '  "songs": ["5–8 real songs with sung Hindi/Urdu lyrics from the film — verify each has actual words"]\n'
        '}'
    )
    payload = {
        'contents': [{'parts': [{'text': prompt}]}],
        'generationConfig': {'temperature': 1.0, 'responseMimeType': 'application/json'},
    }
    raw = gemini.text_of(gemini.generate(gemini.ranked_models(), payload, timeout=60))
    movie = gemini.parse_json(raw)
    # ensure required keys exist
    for field in ('key', 'name', 'he', 'she', 'locations', 'palette', 'color_grade', 'mood', 'songs'):
        if field not in movie:
            raise ValueError(f'suggest_movie: Gemini response missing field "{field}"')
    movie.setdefault('aliases', [movie['key']])
    return movie


def help_text():
    lines = []
    for m in MOVIES:
        aliases = ', '.join(m['aliases'][:4])
        lines.append(f"{m['key']} — {m['name']}  ({aliases})")
    lines.append('auto — Gemini picks a movie with great couple chemistry (any film)')
    return '\n'.join(lines)
