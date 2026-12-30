"""
Controlled lists for the structured fields that module (d) compares (category, siteType, area).
Stored values are the English keys; the screens show the label in the citizen's language.
Edit these lists as needed (keep the keys stable once real data exists).
"""
CATEGORIES = {
    "container":    {"en": "Water-holding container", "si": "වතුර රැඳෙන භාජන", "ta": "நீர் தேங்கும் கொள்கலன்"},
    "tyres":        {"en": "Old tyres", "si": "පරණ ටයර්", "ta": "பழைய டயர்கள்"},
    "garbage":      {"en": "Garbage / waste dump", "si": "කුණු ගොඩ", "ta": "குப்பை குவியல்"},
    "drain":        {"en": "Blocked drain / gutter", "si": "හිරවූ කාණු / පීලි", "ta": "அடைபட்ட வடிகால்"},
    "construction": {"en": "Construction site", "si": "ඉදිකිරීම් භූමිය", "ta": "கட்டுமான இடம்"},
    "tank_well":    {"en": "Water tank / well", "si": "වතුර ටැංකිය / ළිඳ", "ta": "நீர்த் தொட்டி / கிணறு"},
    "other":        {"en": "Other", "si": "වෙනත්", "ta": "மற்றவை"},
}
SITE_TYPES = {
    "home":       {"en": "Home / garden", "si": "නිවස / වත්ත", "ta": "வீடு / தோட்டம்"},
    "school":     {"en": "School", "si": "පාසල", "ta": "பாடசாலை"},
    "religious":  {"en": "Temple / church / mosque", "si": "පන්සල / පල්ලිය", "ta": "கோவில் / தேவாலயம் / பள்ளிவாசல்"},
    "public":     {"en": "Public land / road side", "si": "පොදු ඉඩම / පාර අයින", "ta": "பொது நிலம் / வீதியோரம்"},
    "empty_land": {"en": "Empty land", "si": "හිස් ඉඩම", "ta": "வெற்று நிலம்"},
    "business":   {"en": "Shop / business", "si": "කඩය / ව්‍යාපාරය", "ta": "கடை / வணிகம்"},
    "canal":      {"en": "Canal / waterway", "si": "ඇළ", "ta": "கால்வாய்"},
}
# Areas of the dummy data (Colombo / Gampaha). Extend for real deployment (e.g. GN or MOH divisions).
AREAS = {
    "Battaramulla": {"en": "Battaramulla", "si": "බත්තරමුල්ල", "ta": "பத்தரமுல்லை"},
    "Borella":      {"en": "Borella", "si": "බොරැල්ල", "ta": "பொரளை"},
    "Dehiwala":     {"en": "Dehiwala", "si": "දෙහිවල", "ta": "தெஹிவளை"},
    "Kaduwela":     {"en": "Kaduwela", "si": "කඩුවෙල", "ta": "கடுவெலை"},
    "Kelaniya":     {"en": "Kelaniya", "si": "කැලණිය", "ta": "களனி"},
    "Kotte":        {"en": "Kotte", "si": "කෝට්ටේ", "ta": "கோட்டே"},
    "Maharagama":   {"en": "Maharagama", "si": "මහරගම", "ta": "மகரகம"},
    "Moratuwa":     {"en": "Moratuwa", "si": "මොරටුව", "ta": "மொறட்டுவை"},
    "Nugegoda":     {"en": "Nugegoda", "si": "නුගේගොඩ", "ta": "நுகேகொடை"},
    "Wellawatte":   {"en": "Wellawatte", "si": "වැල්ලවත්ත", "ta": "வெள்ளவத்தை"},
}
