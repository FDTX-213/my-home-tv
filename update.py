import concurrent.futures
import os
import re
import requests
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

STATIC_FILE = "static.m3u"
ALLOWED_DYNAMIC_GROUPS = []

domain = "iptv-org." + "github.io"
IPTV_ORG_BASE = "https://" + domain + "/api"

print("1. Loading data from iptv-org...")
channels = requests.get(f"{IPTV_ORG_BASE}/channels.json").json()
feeds = requests.get(f"{IPTV_ORG_BASE}/feeds.json").json()
streams = requests.get(f"{IPTV_ORG_BASE}/streams.json").json()
logos = requests.get(f"{IPTV_ORG_BASE}/logos.json").json()
countries = requests.get(f"{IPTV_ORG_BASE}/countries.json").json()
regions = requests.get(f"{IPTV_ORG_BASE}/regions.json").json()

country_map = {c["code"]: f"{c['flag']} {c['name'].upper()}" for c in countries}
region_countries = {reg["code"]: set(reg.get("countries", [])) for reg in regions}

europe_codes = region_countries.get("EUROPE", set())
asia_codes = region_countries.get("ASIA", set())
africa_codes = region_countries.get("AFRICA", set())
north_america_codes = region_countries.get("NORTHAMERICA", set())
latin_america_codes = (
    region_countries.get("SOUTHAMERICA", set())
    | region_countries.get("CENTRALAMERICA", set())
    | region_countries.get("CARIBBEAN", set())
)

logo_map = {l["channel"]: l["url"] for l in logos if l.get("channel") and l.get("url")}

feed_langs = {}
for fd in feeds:
    ch_id, fd_id, langs = fd.get("channel"), fd.get("id"), fd.get("languages", [])
    if ch_id:
        feed_langs[(ch_id, fd_id)] = langs
        if fd.get("is_main"):
            feed_langs[(ch_id, None)] = langs

channel_map = {ch["id"]: ch for ch in channels if not ch.get("is_nsfw", False)}

vod_extensions = (
    ".mp4", ".mkv", ".avi", ".mov", ".wmv", ".flv", ".webm", ".mp3", ".aac", ".m4v"
)
vod_name_keywords = ("vod", "replay", "catchup", "archive", "on demand")

valid_streams = []
seen_urls = set()

for s in streams:
    ch_id, stream_url = s.get("channel"), s.get("url")
    if ch_id in channel_map and stream_url and stream_url not in seen_urls:
        if stream_url.split("?")[0].lower().endswith(vod_extensions):
            continue
        ch = channel_map[ch_id]
        raw_title = (s.get("title") or ch.get("name") or "").lower()
        if ch.get("country") == "US" and any(k in raw_title for k in vod_name_keywords):
            continue
        seen_urls.add(stream_url)
        valid_streams.append(s)

print(f"2. Checking {len(valid_streams)} streams...")

def check_stream(s):
    url = s.get("url")
    if not url or not url.startswith(("http://", "https://")):
        return None
    is_us = channel_map[s.get("channel")].get("country") == "US"
    headers = {
        "User-Agent": (
            s.get("user_agent")
            or "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        )
    }
    if s.get("referrer"):
        headers["Referer"] = s["referrer"]
    try:
        with requests.get(
            url,
            headers=headers,
            timeout=(3.5 if is_us else 6.0),
            stream=True,
            allow_redirects=True,
            verify=False,
        ) as r:
            if r.status_code == 200:
                ct = r.headers.get("Content-Type", "").lower()
                if any(b in ct for b in ("text/html", "video/mp4", "video/webm", "video/x-")):
                    return None
                chunk = next(r.iter_content(chunk_size=4096), b"")
                if not chunk:
                    return None
                sample = chunk.decode("utf-8", errors="ignore")
                if "#EXTM3U" in sample:
                    if "#EXT-X-ENDLIST" in sample:
                        return None
                    if is_us and not any(t in sample for t in ("#EXTINF:", "#EXT-X-STREAM-INF:")):
                        return None
                return (s, r.elapsed.total_seconds())
    except Exception:
        pass
    return None

checked_results = []
with concurrent.futures.ThreadPoolExecutor(max_workers=50) as executor:
    for idx, res in enumerate(executor.map(check_stream, valid_streams), 1):
        if res:
            checked_results.append(res)
        if idx % 1000 == 0 or idx == len(valid_streams):
            print(f"   Checked {idx} / {len(valid_streams)} | Working: {len(checked_results)}")

us_best_streams = {}
non_us_streams = []

for s, speed in checked_results:
    ch_id = s.get("channel")
    ch = channel_map[ch_id]
    if ch.get("country") == "US":
        raw_name = s.get("title") or ch.get("name") or ""
        no_brackets = re.sub(r"\x5b.*?\x5d|\x28.*?\x29|hd|fhd|sd|4k|uhd", "", raw_name, flags=re.IGNORECASE)
        clean_key = re.sub(r"\W+", "", no_brackets).lower()
        dedup_key = (ch_id, clean_key)
        if dedup_key not in us_best_streams or speed < us_best_streams[dedup_key][1]:
            us_best_streams[dedup_key] = (s, speed)
    else:
        non_us_streams.append(s)

working_streams = non_us_streams + [item[0] for item in us_best_streams.values()]
arab_countries = {
    "DZ", "BH", "KM", "DJ", "EG", "IQ", "JO", "KW", "LB", "LY",
    "MR", "MA", "OM", "PS", "QA", "SA", "SO", "SD", "SY", "TN", "AE", "YE"
}
priority_countries = [
    "SA", "AE", "QA", "EG", "KW", "BH", "OM", "JO", "LB", "SY", "IQ", "PS",
    "MA", "DZ", "TN", "LY", "SD", "YE", "MR", "SO", "DJ", "KM"
]

# قائمة أولوية الدول الأوروبية بالترتيب المطلوب بعد هنغاريا والتشيك
europe_priority = [
    "FR", "DE", "PL", "IT", "ES", "GB", "NL", "BE", "CH", "AT",
    "SE", "NO", "DK", "FI", "PT", "GR", "RO", "BG", "UA", "RU"
]

def get_country_rank(code):
    return priority_countries.index(code) if code in priority_countries else 999

def get_europe_rank(code):
    return europe_priority.index(code) if code in europe_priority else 999

nature_keywords = ("discovery", "animal", "bbc earth", "nat geo", "national geographic", "nature", "wildlife")
arabic_news_keywords = ("arabic", "arabi", "jazeera", "arabiya", "hadath", "asharq", "alaraby", "sky news arabia", "almayadeen", "alghad")
christian_keywords = (
    "koogi", "كوجي", "sat-7", "sat7", "aghapy", "ctv", "me sat", "mesat", "alfady",
    "al karma", "alkarma", "alhorreya", "al horreya", "miracle", "logos", "nour sat",
    "noursat", "nour el", "nour al", "tele lumiere", "charity tv", "suboro", "suryoyo",
    "maronite", "coptic", "christ", "jesus", "gospel", "church", "orthodoxy", "orthodox",
    "catholic", "evangel", "good shepherd", "الكرمة", "أغابي", "سات 7", "الحرية",
    "المعجزة", "نورسات", "نور القداس", "نور الشرق", "تيلي لوميار", "لوجوس", "الفادي",
    "مارونية", "قبطية", "مسيحية", "المسيح", "الإنجيل", "الكنيسة", "الراعي الصالح"
)
islamic_keywords = (
    "quran", "sunna", "sunnah", "makkah", "mecca", "madinah", "iqraa", "resala", "alresalah",
    "majd", "almajd", "nada", "rahma", "nas", "manar", "almanar", "kawthar", "alkawthar",
    "anwar", "alanwar", "karbala", "ahlulbayt", "fadak", "imam", "hussein", "hodhod", "taha",
    "assadissa", "السادسة", "قرآن", "القرآن", "السنة", "مكة", "المدينة", "اقرأ", "الرسالة",
    "المجد", "الندى", "الرحمة", "الناس", "المنار", "الكوثر", "الأنوار", "كربلاء", "أهل البيت",
    "فدك", "الإمام", "الحسين", "هدهد", "طه", "إسلامية"
)
non_arabic_exclude = ("bangla", "urdu", "english", "french", "persian", "farsi", "turkish", "indonesian", "malay")

arabia_news_list, kids_list, nature_list, christianity_list, islamic_list = [], [], [], [], []
hungary_list, czech_list, europe_list, mena_arab_list, asia_list, north_america_list, latin_america_list, africa_list, other_regions_list = [], [], [], [], [], [], [], [], []

for s in working_streams:
    ch_id, stream_url = s.get("channel"), s.get("url")
    ch = channel_map[ch_id]
    c_code, categories = ch.get("country", ""), ch.get("categories", [])
    langs = feed_langs.get((ch_id, s.get("feed")), feed_langs.get((ch_id, None), []))
    raw_name = s.get("title") or ch.get("name")
    clean_name = re.sub(r"\x5bGeo-blocked\x5d", "", raw_name, flags=re.IGNORECASE).strip()
    logo = logo_map.get(ch_id, "")
    country_group = country_map.get(c_code, "🌐 OTHER")
    flag = country_group.split(" ")[0] if " " in country_group else "🌐"

    name_lower = clean_name.lower()
    has_arabic_script = any("\u0600" <= char <= "\u06FF" for char in clean_name)
    has_non_arabic_tag = any(w in name_lower for w in non_arabic_exclude)
    is_arabic = ("ara" in langs or c_code in arab_countries or has_arabic_script or any(k in name_lower for k in arabic_news_keywords)) and not has_non_arabic_tag

    is_religious = "religious" in categories
    is_christian = any(k in name_lower for k in christian_keywords)
    is_islamic = any(k in name_lower for k in islamic_keywords)
    is_kids = "kids" in categories
    is_nature = "documentary" in categories or any(k in name_lower for k in nature_keywords)

    if c_code == "US" and not (is_kids or is_nature or is_arabic):
        continue

    televizo_attrs, vlc_opts = "", ""
    if s.get("user_agent"):
        ua = s["user_agent"].replace('"', "")
        televizo_attrs += f' http-user-agent="{ua}"'
        vlc_opts += f"#EXTVLCOPT:http-user-agent={ua}\n"
    if s.get("referrer"):
        ref = s["referrer"].replace('"', "")
        televizo_attrs += f' http-referrer="{ref}"'
        vlc_opts += f"#EXTVLCOPT:http-referrer={ref}\n"

    def format_line(group_name):
        return f'#EXTINF:-1 group-title="{group_name}" tvg-logo="{logo}" tvg-id="{ch_id}"{televizo_attrs},{clean_name} {flag}\n{vlc_opts}{stream_url}\n'

    if is_christian and is_arabic:
        christianity_list.append(format_line("🇻🇦 Christianity"))
    elif (is_islamic or (is_religious and not is_christian)) and is_arabic:
        islamic_list.append(format_line("🇸🇦 Islamic"))
    elif "news" in categories and is_arabic:
        arabia_news_list.append((get_country_rank(c_code), c_code, format_line("🇸🇦 arabia news")))
    elif is_kids:
        kids_list.append((get_country_rank(c_code), c_code, format_line("🐱 kids")))
    elif is_nature:
        nature_list.append(format_line("🌍 nature"))
    elif c_code == "HU":
        hungary_list.append(format_line(country_group))
    elif c_code == "CZ":
        czech_list.append(format_line(country_group))
    elif c_code in europe_codes:
        # إضافة بادئة رقمية خفيفة أو ترتيب صارم لضمان ظهور فرنسا، ألمانيا، بولندا، إيطاليا قبل الدول العربية
        eu_rank = get_europe_rank(c_code)
        europe_list.append((eu_rank, country_group, format_line(country_group)))
    elif c_code in arab_countries or (c_code == "US" and is_arabic):
        arab_group_name = "🌍 ARABIC (USA)" if c_code == "US" else country_group
        mena_arab_list.append((get_country_rank(c_code), arab_group_name, format_line(arab_group_name)))
    elif c_code in asia_codes:
        asia_list.append((country_group, format_line(country_group)))
    elif c_code in north_america_codes and c_code not in latin_america_codes and c_code != "US":
        north_america_list.append((country_group, format_line(country_group)))
    elif c_code in latin_america_codes:
        latin_america_list.append((country_group, format_line(country_group)))
    elif c_code in africa_codes:
        africa_list.append((country_group, format_line(country_group)))
    else:
        other_regions_list.append((country_group, format_line(country_group)))

arabia_news_list.sort(key=lambda x: (x[0], x[1]))
kids_list.sort(key=lambda x: (x[0], x[1]))
europe_list.sort(key=lambda x: (x[0], x[1]))
mena_arab_list.sort(key=lambda x: (x[0], x[1]))
asia_list.sort(key=lambda x: x[0])
north_america_list.sort(key=lambda x: x[0])
latin_america_list.sort(key=lambda x: x[0])
africa_list.sort(key=lambda x: x[0])
other_regions_list.sort(key=lambda x: x[0])

static_lines = []
if os.path.exists(STATIC_FILE):
    with open(STATIC_FILE, "r", encoding="utf-8") as sf:
        for line in sf:
            if not line.startswith("#EXTM3U"):
                static_lines.append(line)
    if static_lines and not static_lines[-1].endswith("\n"):
        static_lines[-1] += "\n"

# تجميع المجموعات بالترتيب الدقيق: هنغاريا -> التشيك -> أوروبا (فرنسا، ألمانيا، بولندا، إيطاليا...) -> الدول العربية
dynamic_lines = (
    [x[2] for x in arabia_news_list]
    + [x[2] for x in kids_list]
    + nature_list
    + christianity_list
    + islamic_list
    + hungary_list
    + czech_list
    + [x[2] for x in europe_list]
    + [x[2] for x in mena_arab_list]
    + [x[1] for x in asia_list]
    + [x[1] for x in north_america_list]
    + [x[1] for x in latin_america_list]
    + [x[1] for x in africa_list]
    + [x[1] for x in other_regions_list]
)

if ALLOWED_DYNAMIC_GROUPS:
    dynamic_lines = [line for line in dynamic_lines if any(f'group-title="{grp}"' in line for grp in ALLOWED_DYNAMIC_GROUPS)]

with open("playlist.m3u", "w", encoding="utf-8") as f:
    f.write('#EXTM3U x-generator="https://m3u4u.com"\n')
    f.writelines(static_lines)
    f.writelines(dynamic_lines)

print(f"3. Done! Saved {len(dynamic_lines)} channels.")
