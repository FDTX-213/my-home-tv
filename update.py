import re
import requests

# 1. إعداد المصادر (iptv-org + Free-TV المفتوح عالمياً لكل دول العالم)
domain = "iptv-org." + "github.io"
IPTV_ORG_BASE = "https://" + domain + "/api"
FREE_TV_M3U = "https://" + "raw.githubusercontent.com/Free-TV/IPTV/master/playlist.m3u8"

channels = requests.get(f"{IPTV_ORG_BASE}/channels.json").json()
feeds = requests.get(f"{IPTV_ORG_BASE}/feeds.json").json()
streams = requests.get(f"{IPTV_ORG_BASE}/streams.json").json()
logos = requests.get(f"{IPTV_ORG_BASE}/logos.json").json()
countries = requests.get(f"{IPTV_ORG_BASE}/countries.json").json()

# خرائط الدول والأعلام
country_map = {c['code']: f"{c['flag']} {c['name'].upper()}" for c in countries}
name_to_code = {c['name'].lower(): c['code'] for c in countries}
name_to_code.update({
    'uk': 'GB', 'united kingdom': 'GB', 'great britain': 'GB',
    'uae': 'AE', 'russia': 'RU', 'south korea': 'KR', 'north korea': 'KP',
    'usa': 'US', 'united states': 'US', 'america': 'US',
    'bosnia': 'BA', 'czech republic': 'CZ', 'czechia': 'CZ'
})

logo_map = {}
for l in logos:
    ch_id = l.get('channel')
    if ch_id and ch_id not in logo_map:
        logo_map[ch_id] = l['url']

feed_langs = {}
for fd in feeds:
    ch_id = fd.get('channel')
    fd_id = fd.get('id')
    langs = fd.get('languages', [])
    if ch_id:
        feed_langs[(ch_id, fd_id)] = langs
        if fd.get('is_main'):
            feed_langs[(ch_id, None)] = langs

# استبعاد قنوات البالغين وقنوات الولايات المتحدة (US) فقط مع الحفاظ على هنغاريا وباقي الدول
channel_map = {
    ch['id']: ch for ch in channels
    if not ch.get('is_nsfw', False) and ch.get('country') != 'US'
}

arab_countries = {
    'DZ', 'BH', 'KM', 'DJ', 'EG', 'IQ', 'JO', 'KW', 'LB', 'LY',
    'MR', 'MA', 'OM', 'PS', 'QA', 'SA', 'SO', 'SD', 'SY', 'TN', 'AE', 'YE'
}

# ترتيب الدول المطلوب في قوائم الأطفال والأخبار العربية
priority_countries = [
    'SA', 'AE', 'QA', 'EG', 'KW', 'BH', 'OM', 'JO', 'LB', 'SY', 'IQ', 'PS',
    'MA', 'DZ', 'TN', 'LY', 'SD', 'YE', 'MR', 'SO', 'DJ', 'KM', # العربية أولاً
    'FR', # الفرنسية ثانياً
    'GB', # البريطانية ثالثاً
    'RU'  # الروسية رابعاً
]

def get_country_rank(code):
    return priority_countries.index(code) if code in priority_countries else 999

# الكلمات المفتاحية للتصنيفات
nature_keywords = ('discovery', 'animal', 'bbc earth', 'nat geo', 'national geographic', 'nature', 'wildlife')
arabic_news_keywords = ('arabic', 'arabi', 'jazeera', 'arabiya', 'hadath', 'asharq', 'alaraby', 'sky news arabia', 'almayadeen', 'alghad')
christian_keywords = (
    'sat-7', 'sat7', 'aghapy', 'ctv', 'me sat', 'mesat', 'alfady', 'al karma', 'alkarma',
    'alhorreya', 'miracle', 'logos', 'nour sat', 'noursat', 'nour el', 'nour al', 'tele lumiere',
    'charity tv', 'suboro', 'suryoyo', 'maronite', 'coptic', 'الكرمة', 'أغابي', 'سات 7',
    'الحرية', 'المعجزة', 'نورسات', 'نور القداس', 'نور الشرق', 'تيلي لوميار', 'لوجوس', 'الفادي', 'مارونية', 'قبطية', 'مسيحية'
)
islamic_keywords = (
    'quran', 'sunna', 'sunnah', 'makkah', 'mecca', 'madinah', 'iqraa', 'resala', 'alresalah',
    'majd', 'almajd', 'nada', 'rahma', 'nas', 'manar', 'almanar', 'kawthar', 'alkawthar',
    'anwar', 'alanwar', 'karbala', 'ahlulbayt', 'fadak', 'imam', 'hussein', 'hodhod', 'taha',
    'assadissa', 'السادسة', 'قرآن', 'القرآن', 'السنة', 'مكة', 'المدينة', 'اقرأ', 'الرسالة',
    'المجد', 'الندى', 'الرحمة', 'الناس', 'المنار', 'الكوثر', 'الأنوار', 'كربلاء', 'أهل البيت',
    'فدك', 'الإمام', 'الحسين', 'هدهد', 'طه', 'إسلامية'
)
non_arabic_exclude = ('bangla', 'urdu', 'english', 'french', 'persian', 'farsi', 'turkish', 'indonesian', 'malay')

arabia_news_list = []
kids_list = []
nature_list = []
christianity_list = []
islamic_list = []
countries_list = []
seen_urls = set()

def add_channel_to_groups(ch_id, name, stream_url, c_code, categories, langs, user_agent="", referrer="", custom_logo=""):
    if not stream_url or stream_url in seen_urls:
        return
    seen_urls.add(stream_url)

    # تنظيف الاسم من وسم [Geo-blocked] ليظهر بشكل مرتب
    clean_name = re.sub(r'\[Geo-blocked\]', '', name, flags=re.IGNORECASE).strip()
    logo = custom_logo or logo_map.get(ch_id, "")
    country_group = country_map.get(c_code, "🌐 OTHER")
    flag = country_group.split(" ")[0] if " " in country_group else "🌐"

    name_lower = clean_name.lower()
    has_arabic_script = any('\u0600' <= char <= '\u06FF' for char in clean_name)
    has_non_arabic_tag = any(w in name_lower for w in non_arabic_exclude)
    is_arabic = (
        ('ara' in langs or c_code in arab_countries or has_arabic_script or any(k in name_lower for k in arabic_news_keywords))
        and not has_non_arabic_tag
    )

    is_religious = 'religious' in categories
    is_christian = any(k in name_lower for k in christian_keywords)
    is_islamic = any(k in name_lower for k in islamic_keywords)

    televizo_attrs = ""
    vlc_opts = ""
    if user_agent:
        ua = user_agent.replace('"', '')
        televizo_attrs += f' http-user-agent="{ua}"'
        vlc_opts += f'#EXTVLCOPT:http-user-agent={ua}\n'
    if referrer:
        ref = referrer.replace('"', '')
        televizo_attrs += f' http-referrer="{ref}"'
        vlc_opts += f'#EXTVLCOPT:http-referrer={ref}\n'

    def format_line(group_name):
        return f'#EXTINF:-1 group-title="{group_name}" tvg-logo="{logo}" tvg-id="{ch_id}"{televizo_attrs},{clean_name} {flag}\n{vlc_opts}{stream_url}\n'

    if is_christian and is_arabic:
        christianity_list.append(format_line("🇻🇦 Christianity"))
    elif (is_islamic or (is_religious and not is_christian)) and is_arabic:
        islamic_list.append(format_line("🇸🇦 Islamic"))
    elif 'news' in categories and is_arabic:
        arabia_news_list.append((get_country_rank(c_code), c_code, format_line("🇸🇦 arabia news")))
    elif 'kids' in categories:
        kids_list.append((get_country_rank(c_code), c_code, format_line("🐱 kids")))
    elif 'documentary' in categories or any(k in name_lower for k in nature_keywords):
        nature_list.append(format_line("🌍 nature"))
    else:
        countries_list.append((country_group, format_line(country_group)))

# أولاً: إدراج القنوات المفتوحة عالمياً من مشروع Free-TV/IPTV لجميع دول العالم
try:
    ftv_lines = requests.get(FREE_TV_M3U, timeout=15).text.splitlines()
    for i in range(len(ftv_lines)):
        if ftv_lines[i].startswith("#EXTINF"):
            info = ftv_lines[i]
            url = ftv_lines[i+1].strip() if i + 1 < len(ftv_lines) else ""
            if not url or not url.startswith("http"):
                continue

            grp_match = re.search(r'group-title="([^"]+)"', info)
            logo_match = re.search(r'tvg-logo="([^"]+)"', info)
            id_match = re.search(r'tvg-id="([^"]+)"', info)
            raw_name = info.split(",")[-1].strip()

            raw_grp = grp_match.group(1) if grp_match else ""
            clean_grp = re.sub(r'[^\w\s]', '', raw_grp).strip().lower()
            c_code = name_to_code.get(clean_grp, "")

            if c_code == 'US' or 'united states' in clean_grp or 'usa' in clean_grp:
                continue

            display_name = f"{raw_name} [Global]"
            custom_logo = logo_match.group(1) if logo_match else ""
            ch_id = id_match.group(1) if id_match else ""

            add_channel_to_groups(ch_id, display_name, url, c_code, [], [], custom_logo=custom_logo)
except Exception as e:
    print(f"تحذير: تعذر جلب قائمة Free-TV: {e}")

# ثانياً: إدراج جميع قنوات iptv-org (بما فيها هنغاريا كاملة كما هي)
for s in streams:
    ch_id = s.get('channel')
    if ch_id not in channel_map:
        continue
    ch = channel_map[ch_id]
    langs = feed_langs.get((ch_id, s.get('feed')), feed_langs.get((ch_id, None), []))
    name = s.get('title') or ch.get('name')
    add_channel_to_groups(
        ch_id, name, s.get('url'), ch.get('country', ''),
        ch.get('categories', []), langs, s.get('user_agent', ''), s.get('referrer', '')
    )

# ترتيب القوائم
arabia_news_list.sort(key=lambda x: (x[0], x[1]))
kids_list.sort(key=lambda x: (x[0], x[1]))
countries_list.sort(key=lambda x: x[0])

# حفظ الملف النهائي
output_file = "playlist.m3u"
with open(output_file, "w", encoding="utf-8") as f:
    f.write('#EXTM3U x-generator="https://m3u4u.com"\n')
    f.writelines([x[2] for x in arabia_news_list])
    f.writelines([x[2] for x in kids_list])
    f.writelines(nature_list)
    f.writelines(christianity_list)
    f.writelines(islamic_list)
    f.writelines([x[1] for x in countries_list])

print(f"تم إنشاء الملف بنجاح بإجمالي {len(seen_urls)} قناة.")
