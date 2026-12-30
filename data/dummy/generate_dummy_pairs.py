"""
DengueFusion - dummy data generator (synthetic, for pipeline testing only).

Creates:
  reports.csv            - synthetic breeding-site reports
  pairs_to_label.csv     - candidate pairs (<= 500 m and <= 14 days), label column empty
  answer_key.csv         - true label for every pair (1 = same site, 0 = different)

Run (Windows):  python generate_dummy_pairs.py
Optional args:  python generate_dummy_pairs.py --pairs 1100 --seed 42 --out .
Only the Python standard library is used.
"""
import argparse, csv, math, os, random
from datetime import datetime, timedelta

MAX_DIST_M = 500
MAX_DAYS = 14

AREAS = {  # name: (lat, lon, Sinhala, Tamil)
    "Dehiwala":    (6.8511, 79.8653, "දෙහිවල", "தெஹிவளை"),
    "Maharagama":  (6.8480, 79.9265, "මහරගම", "மகரகம"),
    "Kotte":       (6.8905, 79.9020, "කෝට්ටේ", "கோட்டே"),
    "Nugegoda":    (6.8720, 79.8890, "නුගේගොඩ", "நுகேகொடை"),
    "Borella":     (6.9147, 79.8778, "බොරැල්ල", "பொரளை"),
    "Wellawatte":  (6.8740, 79.8610, "වැල්ලවත්ත", "வெள்ளவத்தை"),
    "Kelaniya":    (6.9553, 79.9220, "කැලණිය", "களனி"),
    "Moratuwa":    (6.7730, 79.8816, "මොරටුව", "மொறட்டுவை"),
    "Kaduwela":    (6.9333, 79.9833, "කඩුවෙල", "கடுவெலை"),
    "Battaramulla":(6.9000, 79.9180, "බත්තරමුල්ල", "பத்தரமுல்லை"),
}

LANDMARKS = [  # (en, si, ta)
    ("near the temple", "පන්සල ළඟ", "கோவிலுக்கு அருகில்"),
    ("behind the school", "පාසල පිටුපස", "பாடசாலைக்கு பின்னால்"),
    ("next to the bus stand", "බස් නැවතුම්පොළ අසල", "பேருந்து நிலையத்திற்கு அருகில்"),
    ("close to the market", "පොළ අසල", "சந்தைக்கு அருகில்"),
    ("beside the playground", "ක්‍රීඩාංගණය අසල", "விளையாட்டு மைதானத்திற்கு அருகில்"),
    ("near the hospital", "රෝහල අසල", "வைத்தியசாலைக்கு அருகில்"),
    ("at the junction", "හන්දියේ", "சந்தியில்"),
    ("near the railway station", "දුම්රිය ස්ථානය අසල", "புகையிரத நிலையத்திற்கு அருகில்"),
    ("behind the church", "කතෝලික පල්ලිය පිටුපස", "தேவாலயத்திற்கு பின்னால்"),
    ("near the mosque", "මුස්ලිම් පල්ලිය අසල", "பள்ளிவாசலுக்கு அருகில்"),
]

# Breeding-site types, 2-3 wordings per language
SITE_TYPES = {
    "tyres": {
        "en": ["Old tyres piled up and filled with rain water, mosquito larvae seen",
               "Pile of discarded tyres collecting water",
               "Tyre shop dumping old tyres, water stagnant inside them"],
        "si": ["පැරණි ටයර් ගොඩක වැසි වතුර පිරිලා මදුරු කීටයන් ඉන්නවා",
               "විසිකරපු ටයර්වල වතුර රැඳිලා තියෙනවා",
               "ටයර් කඩේ පිටිපස්සේ පරණ ටයර්වල වතුර පිරිලා"],
        "ta": ["பழைய டயர்களில் மழைநீர் தேங்கி கொசு புழுக்கள் உள்ளன",
               "வீசப்பட்ட டயர் குவியலில் தண்ணீர் தேங்கியுள்ளது"],
    },
    "drain": {
        "en": ["Blocked drain with stagnant water",
               "Drain clogged with garbage, water not flowing",
               "Roadside drain overflowing and stagnant for days"],
        "si": ["කාණුව හිරවෙලා වතුර එකතු වෙලා තියෙනවා",
               "කාණුවේ කුණු පිරිලා වතුර ගලන්නේ නැහැ",
               "පාර අයිනේ කාණුවේ දවස් ගාණක් වතුර රැඳිලා"],
        "ta": ["வடிகால் அடைபட்டு தண்ணீர் தேங்கியுள்ளது",
               "குப்பையால் வடிகால் அடைபட்டு நீர் ஓடவில்லை"],
    },
    "tank": {
        "en": ["Uncovered water tank on roof, larvae inside",
               "Open water storage tank breeding mosquitoes"],
        "si": ["වහලේ වතුර ටැංකිය වහලා නැහැ, ඇතුළේ කීටයන් ඉන්නවා",
               "වසා නැති වතුර ටැංකියක මදුරුවන් බෝවෙනවා"],
        "ta": ["கூரை மேல் நீர்த்தொட்டி மூடப்படவில்லை, உள்ளே புழுக்கள் உள்ளன",
               "திறந்த நீர்த்தொட்டியில் கொசுக்கள் பெருகுகின்றன"],
    },
    "coconut": {
        "en": ["Coconut shells collecting rain water",
               "Heap of coconut husks and shells with water inside"],
        "si": ["පොල් කටු ගොඩක වැසි වතුර පිරිලා",
               "පොල් ලෙලි සහ කටුවල වතුර රැඳිලා තියෙනවා"],
        "ta": ["தேங்காய் ஓடுகளில் மழைநீர் தேங்கியுள்ளது",
               "தேங்காய் மட்டை குவியலில் தண்ணீர் உள்ளது"],
    },
    "pots": {
        "en": ["Flower pots with standing water, many mosquitoes",
               "Plant pot trays full of water"],
        "si": ["මල් පෝච්චිවල වතුර රැඳිලා මදුරුවන් ගොඩක් ඉන්නවා",
               "මල් පෝච්චි යට පීරිසිවල වතුර පිරිලා"],
        "ta": ["பூந்தொட்டிகளில் தண்ணீர் தேங்கி கொசுக்கள் பெருகுகின்றன",
               "பூந்தொட்டி தட்டுகளில் தண்ணீர் நிரம்பியுள்ளது"],
    },
    "construction": {
        "en": ["Construction site with water-filled pits",
               "Abandoned building site, stagnant water in foundation holes"],
        "si": ["ඉදිකිරීම් භූමියේ වළවල්වල වතුර පිරිලා",
               "අතහැර දාපු ගොඩනැගිලි බිමේ අත්තිවාරම් වළවල්වල වතුර"],
        "ta": ["கட்டுமான இடத்தில் குழிகளில் தண்ணீர் நிரம்பியுள்ளது",
               "கைவிடப்பட்ட கட்டிட இடத்தில் அடித்தள குழிகளில் தேங்கிய நீர்"],
    },
    "well": {
        "en": ["Unused well with green stagnant water",
               "Abandoned well, uncovered, larvae visible"],
        "si": ["පාවිච්චි නොකරන ළිඳක වතුර කොළ පාටට හැරිලා",
               "වහලා නැති පරණ ළිඳේ කීටයන් පේනවා"],
        "ta": ["பயன்படுத்தப்படாத கிணற்றில் தண்ணீர் பச்சை நிறமாக உள்ளது",
               "மூடப்படாத பழைய கிணற்றில் புழுக்கள் தெரிகின்றன"],
    },
    "containers": {
        "en": ["Empty containers and yoghurt cups thrown away, filled with water",
               "Plastic bottles and cans dumped on empty land holding water"],
        "si": ["හිස් බඳුන් හා යෝගට් කෝප්ප විසිකරලා වතුර පිරිලා",
               "හිස් ඉඩමක ප්ලාස්ටික් බෝතල් හා ටින් දාලා වතුර රැඳිලා"],
        "ta": ["வெற்று பாத்திரங்கள் மற்றும் தயிர் கோப்பைகளில் தண்ணீர் தேங்கியுள்ளது",
               "வெற்று நிலத்தில் பிளாஸ்டிக் போத்தல்கள் கொட்டப்பட்டு நீர் தேங்கியுள்ளது"],
    },
    "gutter": {
        "en": ["Roof gutter blocked with leaves, water stagnant",
               "Clogged gutter holding rain water"],
        "si": ["වහලේ පීලි කොළ වලින් හිරවෙලා වතුර රැඳිලා",
               "පීලි හිරවෙලා වැසි වතුර එකතු වෙලා"],
        "ta": ["கூரை வடிகுழாய் இலைகளால் அடைபட்டு தண்ணீர் தேங்கியுள்ளது",
               "அடைபட்ட கூரை குழாயில் மழைநீர் தேங்கியுள்ளது"],
    },
    "canal": {
        "en": ["Garbage piled along canal bank, water stagnant",
               "Canal edge covered with waste and still water"],
        "si": ["ඇළ ඉවුරේ කුණු ගොඩගැසී වතුර එකතු වෙලා",
               "ඇළ අයිනේ කසළ පිරිලා වතුර ගලන්නේ නැහැ"],
        "ta": ["கால்வாய் கரையில் குப்பை குவிந்து தண்ணீர் தேங்கியுள்ளது",
               "கால்வாய் ஓரத்தில் கழிவுகள் நிறைந்து நீர் தேங்கியுள்ளது"],
    },
}

EXTRAS = {
    "en": ["Please take action.", "Many mosquitoes in the evening.", "Kids play nearby.",
           "It has been like this for two weeks.", "Neighbours have fever."],
    "si": ["ඉක්මනට පියවර ගන්න.", "හවසට මදුරුවෝ ගොඩක්.", "ළමයි ළඟ සෙල්ලම් කරනවා.",
           "සති දෙකක් තිස්සේ මෙහෙමයි.", "අසල්වැසියන්ට උණ."],
    "ta": ["தயவுசெய்து நடவடிக்கை எடுக்கவும்.", "மாலையில் நிறைய கொசுக்கள்.",
           "குழந்தைகள் அருகில் விளையாடுகிறார்கள்.", "இரண்டு வாரங்களாக இப்படியே உள்ளது.",
           "அயலவர்களுக்கு காய்ச்சல்."],
}

LANG_WEIGHTS = [("si", 0.5), ("en", 0.3), ("ta", 0.2)]


def pick_lang(rng):
    r, acc = rng.random(), 0.0
    for lang, w in LANG_WEIGHTS:
        acc += w
        if r < acc:
            return lang
    return "si"


def offset(lat, lon, dist_m, bearing_deg):
    b = math.radians(bearing_deg)
    dlat = dist_m * math.cos(b) / 111320.0
    dlon = dist_m * math.sin(b) / (111320.0 * math.cos(math.radians(lat)))
    return lat + dlat, lon + dlon


def haversine(lat1, lon1, lat2, lon2):
    R = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(math.sqrt(a))


def typo(rng, text):
    """Light English noise: drop a letter or lowercase everything."""
    if rng.random() < 0.3 and len(text) > 10:
        i = rng.randrange(1, len(text) - 1)
        text = text[:i] + text[i + 1:]
    if rng.random() < 0.3:
        text = text.lower()
    return text


def describe(rng, site, lang):
    text = rng.choice(SITE_TYPES[site["type"]][lang])
    lm = LANDMARKS[site["landmark"]]
    area_en, (_, _, area_si, area_ta) = site["area"], AREAS[site["area"]]
    loc = {"en": f"{lm[0]}, {area_en}", "si": f"{area_si} {lm[1]}",
           "ta": f"{area_ta} {lm[2]}"}[lang]
    r = rng.random()
    if r < 0.45:
        text = f"{loc} - {text}" if lang != "en" else f"{text} {loc}"
    elif r < 0.7:
        text = f"{text} ({ {'en': area_en, 'si': area_si, 'ta': area_ta}[lang] })"
    if rng.random() < 0.35:
        text += ". " + rng.choice(EXTRAS[lang])
    if lang == "en":
        text = typo(rng, text)
    return text


def build(seed, n_sites_per_area):
    rng = random.Random(seed)
    start = datetime(2025, 5, 1)
    sites, reports = [], []
    sid = 0
    for area, (clat, clon, _, _) in AREAS.items():
        n = 0
        while n < n_sites_per_area:
            lat, lon = offset(clat, clon, rng.uniform(0, 1200), rng.uniform(0, 360))
            t0 = start + timedelta(minutes=rng.randint(0, 120 * 24 * 60))
            stype = rng.choice(list(SITE_TYPES))
            group = [(lat, lon, stype, t0)]
            # hard negative: a different site of the SAME type close by and close in time
            if rng.random() < 0.35:
                nlat, nlon = offset(lat, lon, rng.uniform(80, 450), rng.uniform(0, 360))
                group.append((nlat, nlon, stype, t0 + timedelta(hours=rng.uniform(-96, 96))))
            for (slat, slon, st, t) in group:
                sid += 1
                n += 1
                sites.append({"site_id": f"S{sid:04d}", "area": area, "lat": slat, "lon": slon,
                              "type": st, "landmark": rng.randrange(len(LANDMARKS)), "t0": t})
    rid = 0
    for s in sites:
        k = rng.choices([1, 2, 3, 4], weights=[0.35, 0.35, 0.2, 0.1])[0]
        for j in range(k):
            rid += 1
            lat, lon = offset(s["lat"], s["lon"], rng.uniform(5, 50), rng.uniform(0, 360))
            t = s["t0"] + timedelta(hours=0 if j == 0 else rng.uniform(1, 10 * 24))
            lang = pick_lang(rng)
            reports.append({"report_id": f"R{rid:05d}", "site_id": s["site_id"],
                            "type": s["type"], "description": describe(rng, s, lang),
                            "latitude": round(lat, 6), "longitude": round(lon, 6),
                            "reported_at": t.replace(second=0, microsecond=0), "language": lang})
    reports.sort(key=lambda r: r["reported_at"])
    return rng, reports


def candidate_pairs(reports):
    out = []
    for i in range(len(reports)):
        a = reports[i]
        for j in range(i + 1, len(reports)):
            b = reports[j]
            days = (b["reported_at"] - a["reported_at"]).total_seconds() / 86400
            if days > MAX_DAYS:
                break  # sorted by time
            d = haversine(a["latitude"], a["longitude"], b["latitude"], b["longitude"])
            if d <= MAX_DIST_M:
                out.append((a, b, d, days))
    return out


def pair_type(a, b):
    if a["site_id"] == b["site_id"]:
        return "dup_same_lang" if a["language"] == b["language"] else "dup_cross_lang"
    return "neg_same_type" if a["type"] == b["type"] else "neg_diff_type"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pairs", type=int, default=1100)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--sites-per-area", type=int, default=60)
    ap.add_argument("--out", default=os.path.dirname(os.path.abspath(__file__)))
    args = ap.parse_args()

    rng, reports = build(args.seed, args.sites_per_area)
    cands = candidate_pairs(reports)
    pos = [c for c in cands if c[0]["site_id"] == c[1]["site_id"]]
    neg = [c for c in cands if c[0]["site_id"] != c[1]["site_id"]]
    if len(cands) < args.pairs:
        print(f"Only {len(cands)} candidate pairs; raise --sites-per-area.")
    # keep ~40% positives where possible, hard negatives preferred over easy ones
    n_pos = min(len(pos), int(args.pairs * 0.4))
    chosen = rng.sample(pos, n_pos)
    hard = [c for c in neg if c[0]["type"] == c[1]["type"]]
    easy = [c for c in neg if c[0]["type"] != c[1]["type"]]
    n_hard = min(len(hard), (args.pairs - n_pos) // 3)
    chosen += rng.sample(hard, n_hard)
    chosen += rng.sample(easy, min(len(easy), args.pairs - len(chosen)))
    rng.shuffle(chosen)

    os.makedirs(args.out, exist_ok=True)
    enc = "utf-8-sig"  # BOM so Excel on Windows shows Sinhala/Tamil correctly
    fmt = "%Y-%m-%d %H:%M:%S"

    with open(os.path.join(args.out, "reports.csv"), "w", newline="", encoding=enc) as f:
        w = csv.writer(f)
        w.writerow(["report_id", "description", "latitude", "longitude", "reported_at", "language"])
        for r in sorted(reports, key=lambda r: r["report_id"]):
            w.writerow([r["report_id"], r["description"], r["latitude"], r["longitude"],
                        r["reported_at"].strftime(fmt), r["language"]])

    cols = ["pair_id"]
    for s in ("a", "b"):
        cols += [f"report_id_{s}", f"description_{s}", f"lat_{s}", f"lon_{s}",
                 f"reported_at_{s}", f"language_{s}"]
    cols += ["distance_m", "days_apart", "label"]
    with open(os.path.join(args.out, "pairs_to_label.csv"), "w", newline="", encoding=enc) as f, \
         open(os.path.join(args.out, "answer_key.csv"), "w", newline="", encoding=enc) as g:
        w, k = csv.writer(f), csv.writer(g)
        w.writerow(cols)
        k.writerow(["pair_id", "true_label", "pair_type", "site_id_a", "site_id_b"])
        for i, (a, b, d, days) in enumerate(chosen, 1):
            pid = f"P{i:05d}"
            row = [pid]
            for r in (a, b):
                row += [r["report_id"], r["description"], r["latitude"], r["longitude"],
                        r["reported_at"].strftime(fmt), r["language"]]
            row += [round(d, 1), round(days, 2), ""]
            w.writerow(row)
            k.writerow([pid, 1 if a["site_id"] == b["site_id"] else 0, pair_type(a, b),
                        a["site_id"], b["site_id"]])

    print(f"reports: {len(reports)}  candidate pairs: {len(cands)} "
          f"(pos {len(pos)}, hard neg {len(hard)}, easy neg {len(easy)})  written: {len(chosen)}")


if __name__ == "__main__":
    main()
