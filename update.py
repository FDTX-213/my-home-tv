import concurrent.futures
import os
import re
import requests
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

STATIC_FILE = "static.m3u"
BASE_PLAYLIST_FILE = "base.m3u"
TRASH_PLAYLIST_FILE = "trash.m3u"
ALLOWED_DYNAMIC_GROUPS = list()

# 1. قراءة ملف القنوات المحظورة (trash.m3u) لاستبعادها نهائياً
excluded_ids = set()
excluded_urls = set()

if os.path.exists(TRASH_PLAYLIST_FILE):
    print(f"0.1 Reading trash/excluded channels from {TRASH_PLAYLIST_FILE}...")
    with open(TRASH_PLAYLIST_FILE, "r", encoding="utf-8") as tf:
        t_lines = [line.strip() for line in tf if line.strip()]
        i = 0
        while i < len(t_lines):
            if t_lines[i].startswith("#EXTINF:"):
                id_m = re.search(r'tvg-id="([^"]*)"', t_lines[i])
                if id_m and id_m.group(1):
                    excluded_ids.add(id_m.group(1))
                j = i + 1
                while j < len(t_lines) and t_lines[j].startswith("#"):
                    j += 1
                if j < len(t_lines) and t_lines[j].startswith("http"):
                    excluded_urls.add(t_lines[j])
                i = j + 1
            else:
                i += 1
    print(f"    Excluded {len(excluded_ids)} channel IDs and {len(excluded_urls)} URLs.")

# 2. قراءة ملفك الأساسي (base.m3u) لحفظ مجموعاتك وترتيبك المفضل
base_channels_order = list()
base_channel_group = dict()

if os.path.exists(BASE_PLAYLIST_FILE):
    print(f"0.2 Reading base playlist from {BASE_PLAYLIST_FILE}...")
    with open(BASE_PLAYLIST_FILE, "r", encoding="utf-8") as bf:
        b_lines = [line.strip() for line in bf if line.strip()]
        i = 0
        while i < len(b_lines):
            if b_lines[i].startswith("#EXTINF:"):
                info = b_lines[i]
                grp_m = re.search(r'group-title="([^"]*)"', info)
                id_m = re.search(r'tvg-id="([^"]*)"', info)
                logo_m = re.search(r'tvg-logo="([^"]*)"', info)
                name_part = info.split(",")[-1].strip() if "," in info else ""

                c_grp = grp_m.group(1) if grp_m else "OTHER"
                c_id = id_m.group(1) if id_m else ""
                c_logo = logo_m.group(1) if logo_m else ""

                j = i + 1
                while j < len(b_lines) and b_lines[j].startswith("#"):
                    j += 1
                s_url = b_lines[j] if j < len(b_lines) else ""

                if c_id and c_id not in excluded_ids and s_url not in excluded_urls:
                    if c_id not in base_channel_group:
                        base_channel_group[c_id] = c_grp
                        base_channels_order.append({
                            "id": c_id,
                            "group": c_grp,
                            "name": name_part,
                            "logo": c_logo
                        })
                i = j + 1
            else:
                i += 1
    print(f"    Loaded {len(base_channels_order)} custom-sorted channels from base.m3u.")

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
region_countries = {reg["code"]: set(reg.get("countries", list())) for reg in regions}

europe_codes = region_countries.get("EUROPE", set())
asia_codes = region_countries.get("ASIA", set())
north_america_codes = region_countries.get("NORTHAMERICA", set())
latin_america_codes = (
    region_countries.get("SOUTHAMERICA", set())
    | region_countries.get("CENTRALAMERICA", set())
    | region_countries.get("CARIBBEAN", set())
)

logo_map = {l["channel"]: l["url"] for l in logos if l.get("channel") and l.get("url")}

feed_langs = dict()
for fd in feeds:
    ch_id, fd_id, langs = fd.get("channel"), fd.get("id"), fd.get("languages", list())
    if ch_id:
        feed_langs[(ch_id, fd_id)] = langs
        if fd.get("is_main"):
            feed_langs[(ch_id, None)] = langs
channel_map = {
    ch["id"]: ch for ch in channels
    if not ch.get("is_nsfw", False) and ch["id"] not in excluded_ids
}

vod_extensions = (
    ".mp4", ".mkv", ".avi", ".mov", ".wmv", ".flv", ".webm", ".mp3", ".aac", ".m4v"
)
vod_name_keywords = ("vod", "replay", "catchup", "archive", "on demand")

valid_streams = list()
seen_urls = set()

for s in streams:
    ch_id, stream_url = s.get("channel"), s.get("url")
    if (
        ch_id in channel_map
        and stream_url
        and stream_url not in seen_urls
        and stream_url not in excluded_urls
    ):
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

checked_results = list()
with concurrent.futures.ThreadPoolExecutor(max_workers=50) as executor:
    for idx, res in enumerate(executor.map(check_stream, valid_streams), 1):
        if res:
            checked_results.append(res)
        if idx % 1000 == 0 or idx == len(valid_streams):
            print(f"   Checked {idx} / {len(valid_streams)} | Working: {len(checked_results)}")

us_best_streams = dict()
non_us_streams = list()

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
        non_us_streams.append((s, speed))

working_streams_with_speed = non_us_streams + list(us_best_streams.values())
working_streams_with_speed.sort(key=lambda x: x[1])

working_by_id = dict()
for s, speed in working_streams_with_speed:
    working_by_id.setdefault(s.get("channel"), list()).append(s)

base_output_lines = list()
handled_base_ids = set()
sport_keywords_base = ("sport", "sports", "bein", "ssc", "alkass", "arriadia", "espn", "fox sports", "dazn", "eurosport", "sky sports", "canal+ sport", "رياضة", "الرياضية", "الكأس", "أبوظبي الرياضية", "دبي الرياضية")

for item in base_channels_order:
    ch_id = item["id"]
    if ch_id in handled_base_ids or ch_id in excluded_ids:
        continue
    handled_base_ids.add(ch_id)

    streams_list = working_by_id.get(ch_id, list())
    if not streams_list:
        continue

    ch = channel_map.get(ch_id, dict())
    categories = ch.get("categories", list())
    ch_name_lower = (ch.get("name") or item["name"]).lower()
    is_base_sport = "sports" in categories or any(k in ch_name_lower for k in sport_keywords_base)
    custom_group = "⚽ Sport" if is_base_sport else item["group"]

    c_code = ch.get("country", "")
    country_group = country_map.get(c_code, "")
    flag = country_group.split(" ")[0] if " " in country_group else ""
    logo = item["logo"] or logo_map.get(ch_id, "")

    for idx_s, s in enumerate(streams_list, 1):
        stream_url = s.get("url")
        raw_name = s.get("title") or ch.get("name") or item["name"]
        clean_name = re.sub(r"\x5bGeo-blocked\x5d", "", raw_name, flags=re.IGNORECASE).strip()
        if flag and flag not in clean_name:
            clean_name = f"{clean_name} {flag}"
        if idx_s > 1:
            clean_name = f"{clean_name} ({idx_s})"

        televizo_attrs, vlc_opts = "", ""
        if s.get("user_agent"):
            ua = s["user_agent"].replace('"', "")
            televizo_attrs += f' http-user-agent="{ua}"'
            vlc_opts += f"#EXTVLCOPT:http-user-agent={ua}\n"
        if s.get("referrer"):
            ref = s["referrer"].replace('"', "")
            televizo_attrs += f' http-referrer="{ref}"'
            vlc_opts += f"#EXTVLCOPT:http-referrer={ref}\n"

        base_output_lines.append(
            f'#EXTINF:-1 group-title="{custom_group}" tvg-logo="{logo}" tvg-id="{ch_id}"{televizo_attrs},{clean_name}\n{vlc_opts}{stream_url}\n'
        )
arab_countries = {
    "DZ", "BH", "KM", "DJ", "EG", "IQ", "JO", "KW", "LB", "LY",
    "MR", "MA", "OM", "PS", "QA", "SA", "SO", "SD", "SY", "TN", "AE", "YE"
}
priority_countries = [
    "SA", "AE", "QA", "EG", "KW", "BH", "OM", "JO", "LB", "SY", "IQ", "PS",
    "MA", "DZ", "TN", "LY", "SD", "YE", "MR", "SO", "DJ", "KM",
    "FR", "DE", "PL", "IT", "ES", "GB"
]
europe_priority = [
    "FR", "DE", "PL", "IT", "ES", "GB", "NL", "BE", "CH", "AT",
    "SE", "NO", "DK", "FI", "PT", "GR", "RO", "BG", "UA", "RU"
]

def get_country_rank(code):
    return priority_countries.index(code) if code in priority_countries else 999

def get_europe_rank(code):
    return europe_priority.index(code) if code in europe_priority else 999

nature_keywords = ("discovery", "animal", "bbc earth", "nat geo", "national geographic", "nature", "wildlife")
sport_keywords = ("sport", "sports", "bein", "ssc", "alkass", "arriadia", "espn", "fox sports", "dazn", "eurosport", "sky sports", "canal+ sport", "رياضة", "الرياضية", "الكأس", "أبوظبي الرياضية", "دبي الرياضية")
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

new_sports = list()
new_kids = list()
new_nature = list()
new_christianity = list()
new_islamic = list()
new_hungary = list()
new_czech = list()
new_europe = list()
new_unified_arabic = list()
new_asia = list()
new_north_america = list()

for s, _ in working_streams_with_speed:
    ch_id, stream_url = s.get("channel"), s.get("url")
    if ch_id in handled_base_ids:
        continue

    ch = channel_map[ch_id]
    c_code, categories = ch.get("country", ""), ch.get("categories", list())
    langs = feed_langs.get((ch_id, s.get("feed")), feed_langs.get((ch_id, None), list()))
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
    is_sport = "sports" in categories or any(k in name_lower for k in sport_keywords)
    is_nature = "documentary" in categories or any(k in name_lower for k in nature_keywords)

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

    # 1. جلب جميع قنوات الرياضة أولاً حتى لو كانت من أمريكا أو المجموعات المحظورة
    if is_sport:
        new_sports.append((get_country_rank(c_code), c_code, format_line("⚽ Sport")))
        continue

    # 2. تطبيق فلترة أمريكا لبقية القنوات غير الرياضية
    if c_code == "US" and not (is_kids or is_nature or is_arabic):
        continue

    # 3. تصنيف بقية القنوات (مع وضع جميع القنوات العربية في مجموعة "🇸🇦 ARABIC" مباشرة)
    if is_christian and is_arabic:
        new_christianity.append(format_line("🇻🇦 Christianity"))
    elif (is_islamic or (is_religious and not is_christian)) and is_arabic:
        new_islamic.append(format_line("🇸🇦 Islamic"))
    elif is_kids:
        new_kids.append((get_country_rank(c_code), c_code, format_line("🐱 kids")))
    elif is_nature:
        new_nature.append(format_line("🌍 nature"))
    elif c_code in arab_countries or (c_code == "US" and is_arabic):
        new_unified_arabic.append((get_country_rank(c_code), c_code, format_line("🇸🇦 ARABIC")))
    elif c_code == "HU":
        new_hungary.append(format_line(country_group))
    elif c_code == "CZ":
        new_czech.append(format_line(country_group))
    elif c_code in europe_codes:
        new_europe.append((get_europe_rank(c_code), country_group, format_line(country_group)))
    elif c_code in asia_codes:
        new_asia.append((country_group, format_line(country_group)))
    elif c_code in north_america_codes and c_code not in latin_america_codes and c_code != "US":
        new_north_america.append((country_group, format_line(country_group)))
    else:
        continue

new_sports.sort(key=lambda x: (x[0], x[1]))
new_kids.sort(key=lambda x: (x[0], x[1]))
new_unified_arabic.sort(key=lambda x: (x[0], x[1]))
new_europe.sort(key=lambda x: (x[0], x[1]))
new_asia.sort(key=lambda x: x[0])
new_north_america.sort(key=lambda x: x[0])

static_lines = list()
if os.path.exists(STATIC_FILE):
    with open(STATIC_FILE, "r", encoding="utf-8") as sf:
        for line in sf:
            if not line.startswith("#EXTM3U"):
                static_lines.append(line)
    if static_lines and not static_lines[-1].endswith("\n"):
        static_lines[-1] += "\n"

dynamic_lines = (
    base_output_lines
    + [x[2] for x in new_sports]
    + [x[2] for x in new_kids]
    + new_nature
    + new_christianity
    + new_islamic
    + [x[2] for x in new_unified_arabic]
    + new_hungary
    + new_czech
    + [x[2] for x in new_europe]
    + [x[1] for x in new_asia]
    + [x[1] for x in new_north_america]
)

if ALLOWED_DYNAMIC_GROUPS:
    dynamic_lines = [line for line in dynamic_lines if any(f'group-title="{grp}"' in line for grp in ALLOWED_DYNAMIC_GROUPS)]

with open("playlist.m3u", "w", encoding="utf-8") as f:
    f.write('#EXTM3U x-generator="https://m3u4u.com"\n')
    f.writelines(static_lines)
    f.writelines(dynamic_lines)

print(f"3. Done! Saved {len(dynamic_lines)} channels.")
