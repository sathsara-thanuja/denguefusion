// Citizen screens in Sinhala, Tamil and English. PHI screens are in English.
import { createContext, useContext } from "react";

export const LANGS = { si: "සිංහල", ta: "தமிழ்", en: "English" };

export const T = {
  en: {
    appName: "DengueFusion", tagline: "Report possible mosquito breeding sites near you",
    report: "Report a site", track: "Track my report", myReports: "My reports", login: "Log in", logout: "Log out",
    register: "Create account", phiArea: "PHI", description: "What did you see?",
    descriptionHint: "e.g. coconut shells with rain water behind the school",
    location: "Location", useGps: "Use my location", gpsWorking: "Getting your location…",
    gpsFailed: "Could not get your location. Tap the map to place the pin.",
    pinHint: "Tap the map or drag the pin to the exact place.", accuracy: "GPS accuracy",
    pinManual: "Pin placed by hand (accuracy unknown)", category: "What kind of place?", siteType: "Site type",
    area: "Area", choose: "— choose —", submit: "Send report", sending: "Sending…",
    thanks: "Thank you! Your report was received.", yourCode: "Your tracking code",
    keepCode: "Keep this code to check progress.", linked: "Others have reported this place too, so it is already on the PHI's list.",
    checkStatus: "Check status", enterCode: "Tracking code", find: "Find", reportedOn: "Reported on",
    sameSite: "reports about this place", needLocation: "Please choose the location on the map.",
    needDescription: "Please describe what you saw.", username: "Username", password: "Password", fullName: "Name (optional)",
    noAccount: "No account? You can report without one.",
    steps: { "Submitted": "Submitted", "Being checked": "Being checked", "Site inspected": "Site inspected", "Cleared": "Cleared" },
  },
  si: {
    appName: "DengueFusion", tagline: "ඔබ අවට මදුරුවන් බෝවන ස්ථාන වාර්තා කරන්න",
    report: "ස්ථානයක් වාර්තා කරන්න", track: "මගේ වාර්තාව බලන්න", myReports: "මගේ වාර්තා", login: "ඇතුල් වන්න", logout: "පිටවන්න",
    register: "ගිණුමක් සාදන්න", phiArea: "PHI", description: "ඔබ දුටුවේ කුමක්ද?",
    descriptionHint: "උදා: පාසල පිටුපස පොල් කටුවල වැසි වතුර රැඳිලා",
    location: "ස්ථානය", useGps: "මගේ ස්ථානය ගන්න", gpsWorking: "ඔබේ ස්ථානය සොයමින්…",
    gpsFailed: "ස්ථානය ලබාගත නොහැකි විය. සිතියම මත තට්ටු කර ලකුණ තබන්න.",
    pinHint: "නිවැරදි තැනට සිතියම මත තට්ටු කරන්න හෝ ලකුණ ඇදගෙන යන්න.", accuracy: "GPS නිරවද්‍යතාව",
    pinManual: "ලකුණ අතින් තැබූ (නිරවද්‍යතාව නොදනී)", category: "මොන වගේ තැනක්ද?", siteType: "ස්ථාන වර්ගය",
    area: "ප්‍රදේශය", choose: "— තෝරන්න —", submit: "වාර්තාව යවන්න", sending: "යවමින්…",
    thanks: "ස්තූතියි! ඔබේ වාර්තාව ලැබුණා.", yourCode: "ඔබේ ලුහුබැඳීමේ අංකය",
    keepCode: "ප්‍රගතිය බැලීමට මෙම අංකය තබාගන්න.", linked: "මෙම ස්ථානය ගැන තවත් අය වාර්තා කර ඇති නිසා එය දැනටමත් PHI ලැයිස්තුවේ ඇත.",
    checkStatus: "තත්ත්වය බලන්න", enterCode: "ලුහුබැඳීමේ අංකය", find: "සොයන්න", reportedOn: "වාර්තා කළ දිනය",
    sameSite: "මෙම ස්ථානය ගැන වාර්තා", needLocation: "කරුණාකර සිතියමේ ස්ථානය තෝරන්න.",
    needDescription: "කරුණාකර ඔබ දුටු දේ විස්තර කරන්න.", username: "පරිශීලක නාමය", password: "මුරපදය", fullName: "නම (අවශ්‍ය නැත)",
    noAccount: "ගිණුමක් නැද්ද? ගිණුමක් නැතිවත් වාර්තා කළ හැක.",
    steps: { "Submitted": "ලැබුණා", "Being checked": "පරීක්ෂා කරමින්", "Site inspected": "ස්ථානය පරීක්ෂා කළා", "Cleared": "පිරිසිදු කළා" },
  },
  ta: {
    appName: "DengueFusion", tagline: "உங்கள் அருகில் உள்ள நுளம்பு பெருகும் இடங்களைப் புகாரளிக்கவும்",
    report: "இடத்தைப் புகாரளிக்க", track: "என் புகாரைப் பார்க்க", myReports: "என் புகார்கள்", login: "உள்நுழைய", logout: "வெளியேற",
    register: "கணக்கு உருவாக்க", phiArea: "PHI", description: "நீங்கள் என்ன பார்த்தீர்கள்?",
    descriptionHint: "உ.ம்: பாடசாலைக்கு பின்னால் தேங்காய் சிரட்டைகளில் மழை நீர்",
    location: "இடம்", useGps: "என் இருப்பிடத்தைப் பயன்படுத்து", gpsWorking: "உங்கள் இருப்பிடம் தேடப்படுகிறது…",
    gpsFailed: "இருப்பிடம் கிடைக்கவில்லை. வரைபடத்தில் தட்டி குறியை வைக்கவும்.",
    pinHint: "சரியான இடத்தில் வரைபடத்தைத் தட்டவும் அல்லது குறியை இழுக்கவும்.", accuracy: "GPS துல்லியம்",
    pinManual: "குறி கையால் வைக்கப்பட்டது (துல்லியம் தெரியாது)", category: "எந்த வகையான இடம்?", siteType: "இட வகை",
    area: "பகுதி", choose: "— தேர்வு செய்க —", submit: "புகாரை அனுப்பு", sending: "அனுப்பப்படுகிறது…",
    thanks: "நன்றி! உங்கள் புகார் பெறப்பட்டது.", yourCode: "உங்கள் கண்காணிப்பு குறியீடு",
    keepCode: "முன்னேற்றத்தைப் பார்க்க இந்தக் குறியீட்டை வைத்திருங்கள்.", linked: "இந்த இடத்தைப் பற்றி மற்றவர்களும் புகாரளித்துள்ளனர், எனவே இது ஏற்கனவே PHI பட்டியலில் உள்ளது.",
    checkStatus: "நிலையைப் பார்க்க", enterCode: "கண்காணிப்பு குறியீடு", find: "தேடு", reportedOn: "புகாரளித்த நாள்",
    sameSite: "இந்த இடம் பற்றிய புகார்கள்", needLocation: "வரைபடத்தில் இடத்தைத் தேர்வு செய்யவும்.",
    needDescription: "நீங்கள் பார்த்ததை விவரிக்கவும்.", username: "பயனர் பெயர்", password: "கடவுச்சொல்", fullName: "பெயர் (விருப்பம்)",
    noAccount: "கணக்கு இல்லையா? கணக்கு இல்லாமலும் புகாரளிக்கலாம்.",
    steps: { "Submitted": "பெறப்பட்டது", "Being checked": "சரிபார்க்கப்படுகிறது", "Site inspected": "இடம் ஆய்வு செய்யப்பட்டது", "Cleared": "சுத்தம் செய்யப்பட்டது" },
  },
};

export const LangContext = createContext({ lang: "en", setLang: () => {} });
export function useT() {
  const { lang } = useContext(LangContext);
  return { t: T[lang] || T.en, lang };
}
