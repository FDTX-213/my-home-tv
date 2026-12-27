import re
import requests
from concurrent.futures import ThreadPoolExecutor

# 1. إعداد المصادر
IPTV_ORG_BASE = "https://iptv-org.github.io/api"
FREE_TV_M3U = "https://raw.githubusercontent.com/Free-TV/IPTV/master/playlist.m3u8"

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
    'usa': 'US', 'united states': 'US', 'america': 'US'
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

# استبعاد قنوات البالغين وقنوات الولايات المتحدة (US)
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
christian_keywords = ('sat-7', 'sat7', 'aghapy', 'ctv', 'me sat', 'mesat', 'alfady', 'al karma', 'alkarma', 'alhorreya', 'miracle', 'logos', 'nour sat', 'noursat', 'tele lumiere', 'charity tv', 'suboro', 'suryoyo', 'maronite', 'coptic', 'الكرمة', 'أغابي', 'سات 7', 'الحرية', 'المعجزة', 'نورسات', 'تيلي لوميار', 'لوجوس', 'الفادي', 'مارونية', 'قبطية', 'مسيحية')
islamic_keywords = ('quran', 'sunna', 'sunnah', 'makkah', 'mecca', 'madinah', 'iqraa', 'resala', 'alresalah', 'majd', 'almajd', 'nada', 'rahma', 'nas', 'manar', 'almanar', 'kawthar', 'alkawthar', 'anwar', 'alanwar', 'karbala', 'ahlulbayt', 'fadak', 'imam', 'hussein', 'hodhod', 'taha', 'قرآن', 'القرآن', 'السنة', 'مكة', 'المدينة', 'اقرأ', 'الرسالة', 'المجد', 'الندى', 'الرحمة', 'الناس', 'المنار', 'الكوثر', 'الأنوار', 'كربلاء', 'أهل البيت', 'فدك', 'الإمام', 'الحسين', 'هدهد', 'طه', 'إسلامية')

raw_entries = []
seen_urls = set()

# 2. معالجة قنوات iptv-org
for s in streams:
    ch_id = s.get('channel')
    stream_url = s.get('url')
    if ch_id not in channel_map or not stream_url or stream_url in seen_urls:
        continue
    seen_urls.add(stream_url)

    ch = channel_map[ch_id]
    c_code = ch.get('country', '')
    categories = ch.get('categories', [])
    langs = feed_langs.get((ch_id, s.get('feed')), feed_langs.get((ch_id, None), []))
    name = s.get('title') or ch.get('name')
    logo = logo_map.get(ch_id, "")

    vlc_opts = ""
    if s.get('user_agent'):
        vlc_opts += f'#EXTVLCOPT:http-user-agent={s["user_agent"]}\n'
    if s.get('referrer'):
        vlc_opts += f'#EXTVLCOPT:http-referrer={s["referrer"]}\n'

    raw_entries.append({
        'ch_id': ch_id, 'name': name, 'url': stream_url, 'logo': logo,
        'c_code': c_code, 'categories': categories, 'langs': langs, 'vlc_opts': vlc_opts
    })

# 3. معالجة قنوات Free-TV/IPTV
try:
    ftv_lines = requests.get(FREE_TV_M3U, timeout=15).text.splitlines()
    for i in range(len(ftv_lines)):
        if ftv_lines[i].startswith("#EXTINF"):
            info = ftv_lines[i]
            url = ftv_lines[i+1].strip() if i + 1 < len(ftv_lines) else ""
            if not url or not url.startswith("http") or url in seen_urls:
                continue

            grp_match = re.search(r'group-title="([^"]+)"', info)
            logo_match = re.search(r'tvg-logo="([^"]+)"', info)
            id_match = re.search(r'tvg-id="([^"]+)"', info)
            name = info.split(",")[-1].strip()

            raw_grp = grp_match.group(1) if grp_match else ""
            clean_grp = re.sub(r'[^\w\s]', '', raw_grp).strip().lower()
            c_code = name_to_code.get(clean_grp, "")

            # استبعاد قنوات الولايات المتحدة
            if c_code == 'US' or 'united states' in clean_grp or 'usa' in clean_grp:
                continue

            seen_urls.add(url)
            raw_entries.append({
                'ch_id': id_match.group(1) if id_match else "",
                'name': name,
                'url': url,
                'logo': logo_match.group(1) if logo_match else "",
                'c_code': c_code,
                'categories': [],
                'langs': [],
                'vlc_opts': ""
            })
except Exception as e:
    print(f"تحذير: تعذر جلب قائمة Free-TV: {e}")

# 4. فحص الروابط لتصفية القنوات الميتة والاحتفاظ بالشغالة فقط
def check_stream(entry):
    url = entry['url']
    # روابط يوتيوب وديلي موشن غالباً تعمل عبر المشغلات ولا تقبل فحص HEAD التقليدي
    if 'youtube.com' in url or 'youtu.be' in url or 'dailymotion.com' in url:
        return entry
    try:
        headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}
        res = requests.get(url, headers=headers, timeout=5, stream=True)
        res.close()
        # قبول أكواد النجاح (200-399) أو 403/405 التي تعني أن السيرفر حي لكنه يطلب مشغل IPTV
        if res.status_code < 400 or res.status_code in (403, 405):
            return entry
    except Exception:
        pass
    return None

print(f"جاري فحص {len(raw_entries)} رابط... قد يستغرق هذا بضع دقائق.")
with ThreadPoolExecutor(max_workers=40) as executor:
    working_entries = [e for e in executor.map(check_stream, raw_entries) if e is not None]

print(f"تم الاحتفاظ بـ {len(working_entries)} قناة شغالة.")

# 5. تصنيف القنوات وتوزيعها على القوائم
arabia_news_list = []
kids_list = []
nature_list = []
christianity_list = []
islamic_list = []
countries_list = []

for item in working_entries:
    name = item['name']
    name_lower = name.lower()
    c_code = item['c_code']
    categories = item['categories']
    langs = item['langs']

    country_group = country_map.get(c_code, "🌐 OTHER")
    flag = country_group.split(" ")[0] if " " in country_group else "🌐"

    has_arabic_script = any('\u0600' <= char <= '\u06FF' for char in name)
    is_arabic = (
        'ara' in langs or c_code in arab_countries or has_arabic_script or
        any(k in name_lower for k in arabic_news_keywords)
    )

    is_religious = 'religious' in categories
    is_christian = any(k in name_lower for k in christian_keywords)
    is_islamic = any(k in name_lower for k in islamic_keywords)

    def format_line(group_name):
        return f'#EXTINF:-1 group-title="{group_name}" tvg-logo="{item["logo"]}" tvg-id="{item["ch_id"]}",{name} {flag}\n{item["vlc_opts"]}{item["url"]}\n'

    # التوزيع حسب الأولوية المطلوبة (تمت إزالة الرياضة لتعود لدولها)
    if (is_christian or (is_religious and is_christian)) and is_arabic:
        christianity_list.append(format_line("🇻🇦 Christianity"))
    elif is_islamic or (is_religious and is_arabic and not is_christian):
        islamic_list.append(format_line("🇸🇦 Islamic"))
    elif 'news' in categories and is_arabic:
        arabia_news_list.append((get_country_rank(c_code), c_code, format_line("🇸🇦 arabia news")))
    elif 'kids' in categories:
        kids_list.append((get_country_rank(c_code), c_code, format_line("🐱 kids")))
    elif 'documentary' in categories or any(k in name_lower for k in nature_keywords):
        nature_list.append(format_line("🌍 nature"))
    else:
        countries_list.append((country_group, format_line(country_group)))

# 6. ترتيب قوائم الأطفال والأخبار العربية والدول
arabia_news_list.sort(key=lambda x: (x[0], x[1]))
kids_list.sort(key=lambda x: (x[0], x[1]))
countries_list.sort(key=lambda x: x[0])

# 7. حفظ الملف النهائي
output_file = "playlist.m3u"
with open(output_file, "w", encoding="utf-8") as f:
    f.write('#EXTM3U x-generator="https://m3u4u.com"\n')
    f.writelines([x[2] for x in arabia_news_list])
    f.writelines([x[2] for x in kids_list])
    f.writelines(nature_list)
    f.writelines(christianity_list)
    f.writelines(islamic_list)
    f.writelines([x[1] for x in countries_list])

print("تم إنشاء ملف playlist.m3u بنجاح!")
