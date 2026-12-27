import re
import requests

# 1. إعداد المصدر الأساسي الوحيد (iptv-org)
domain = "iptv-org." + "github.io"
IPTV_ORG_BASE = "https://" + domain + "/api"

channels = requests.get(f"{IPTV_ORG_BASE}/channels.json").json()
feeds = requests.get(f"{IPTV_ORG_BASE}/feeds.json").json()
streams = requests.get(f"{IPTV_ORG_BASE}/streams.json").json()
logos = requests.get(f"{IPTV_ORG_BASE}/logos.json").json()
countries = requests.get(f"{IPTV_ORG_BASE}/countries.json").json()

# خرائط الدول والأعلام
country_map = {c['code']: f"{c['flag']} {c['name'].upper()}" for c in countries}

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

# استبعاد قنوات البالغين وقنوات الولايات المتحدة (US) فقط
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

# كلمات مفتاحية شاملة للقنوات المسيحية (بما فيها كوجي وغيرها) لنقلها إلى قائمة Christianity
christian_keywords = (
    'koogi', 'كوجي', 'sat-7', 'sat7', 'aghapy', 'ctv', 'me sat', 'mesat', 'alfady',
    'al karma', 'alkarma', 'alhorreya', 'al horreya', 'miracle', 'logos', 'nour sat',
    'noursat', 'nour el', 'nour al', 'tele lumiere', 'charity tv', 'suboro', 'suryoyo',
    'maronite', 'coptic', 'christ', 'jesus', 'gospel', 'church', 'orthodoxy', 'orthodox',
    'catholic', 'evangel', 'good shepherd', 'الكرمة', 'أغابي', 'سات 7', 'الحرية',
    'المعجزة', 'نورسات', 'نور القداس', 'نور الشرق', 'تيلي لوميار', 'لوجوس', 'الفادي',
    'مارونية', 'قبطية', 'مسيحية', 'المسيح', 'الإنجيل', 'الكنيسة', 'الراعي الصالح'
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
hungary_list = []
czech_list = []
countries_list = []
seen_urls = set()

# إدراج جميع قنوات المصدر الأساسي iptv-org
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
    raw_name = s.get('title') or ch.get('name')

    # تنظيف الاسم من وسم [Geo-blocked] ليظهر بشكل مرتب
    clean_name = re.sub(r'\[Geo-blocked\]', '', raw_name, flags=re.IGNORECASE).strip()
    logo = logo_map.get(ch_id, "")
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
    if s.get('user_agent'):
        ua = s['user_agent'].replace('"', '')
        televizo_attrs += f' http-user-agent="{ua}"'
        vlc_opts += f'#EXTVLCOPT:http-user-agent={ua}\n'
    if s.get('referrer'):
        ref = s['referrer'].replace('"', '')
        televizo_attrs += f' http-referrer="{ref}"'
        vlc_opts += f'#EXTVLCOPT:http-referrer={ref}\n'

    def format_line(group_name):
        return f'#EXTINF:-1 group-title="{group_name}" tvg-logo="{logo}" tvg-id="{ch_id}"{televizo_attrs},{clean_name} {flag}\n{vlc_opts}{stream_url}\n'

    # التوزيع حسب الأولوية (فحص المسيحية أولاً لمنع دخولها في قائمة Islamic)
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
    elif c_code == 'HU':
        hungary_list.append(format_line(country_group))
    elif c_code == 'CZ':
        czech_list.append(format_line(country_group))
    else:
        countries_list.append((country_group, format_line(country_group)))

# ترتيب القوائم
arabia_news_list.sort(key=lambda x: (x[0], x[1]))
kids_list.sort(key=lambda x: (x[0], x[1]))
countries_list.sort(key=lambda x: x[0])

# حفظ الملف النهائي بالترتيب المطلوب (هنغاريا والتشيك بعد Islamic مباشرة)
output_file = "playlist.m3u"
with open(output_file, "w", encoding="utf-8") as f:
    f.write('#EXTM3U x-generator="https://m3u4u.com"\n')
    f.writelines([x[2] for x in arabia_news_list])
    f.writelines([x[2] for x in kids_list])
    f.writelines(nature_list)
    f.writelines(christianity_list)
    f.writelines(islamic_list)
    f.writelines(hungary_list)
    f.writelines(czech_list)
    f.writelines([x[1] for x in countries_list])

print(f"تم إنشاء الملف بنجاح بإجمالي {len(seen_urls)} قناة.")
