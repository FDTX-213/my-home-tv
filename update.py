import requests

domain = "iptv-org." + "github.io"
base = "https://" + domain + "/api"

channels = requests.get(f"{base}/channels.json").json()
feeds = requests.get(f"{base}/feeds.json").json()
streams = requests.get(f"{base}/streams.json").json()
logos = requests.get(f"{base}/logos.json").json()
countries = requests.get(f"{base}/countries.json").json()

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

# جلب جميع القنوات (القديمة والجديدة) مع استبعاد قنوات البالغين فقط
channel_map = {
    ch['id']: ch for ch in channels 
    if not ch.get('is_nsfw', False)
}

arabia_news_list = []
sport_list = []
kids_list = []
nature_list = []
countries_list = []

arab_countries = {
    'DZ', 'BH', 'KM', 'DJ', 'EG', 'IQ', 'JO', 'KW', 'LB', 'LY',
    'MR', 'MA', 'OM', 'PS', 'QA', 'SA', 'SO', 'SD', 'SY', 'TN', 'AE', 'YE'
}
nature_keywords = ('discovery', 'animal', 'bbc earth', 'nat geo', 'national geographic', 'nature', 'wildlife')
arabic_news_keywords = ('arabic', 'arabi', 'jazeera', 'arabiya', 'hadath', 'asharq', 'alaraby', 'sky news arabia')

for s in streams:
    ch_id = s.get('channel')
    stream_url = s.get('url')
    
    if ch_id not in channel_map or not stream_url:
        continue
        
    ch = channel_map[ch_id]
    c_code = ch.get('country', '')
    country_group = country_map.get(c_code, "🌐 OTHER")
    logo = logo_map.get(ch_id, "")
    name = s.get('title') or ch.get('name')
    flag = country_group.split(" ")[0] if " " in country_group else ""
    
    categories = ch.get('categories', [])
    langs = feed_langs.get((ch_id, s.get('feed')), feed_langs.get((ch_id, None), []))
    name_lower = name.lower()
    has_arabic_script = any('\u0600' <= char <= '\u06FF' for char in name)
    
    is_arabic = (
        'ara' in langs
        or c_code in arab_countries
        or has_arabic_script
        or any(k in name_lower for k in arabic_news_keywords)
    )
    
    # إضافة بيانات User-Agent و Referrer إن وجدت لضمان عمل القنوات المقيدة في المشغلات
    vlc_opts = ""
    if s.get('user_agent'):
        vlc_opts += f'#EXTVLCOPT:http-user-agent={s["user_agent"]}\n'
    if s.get('referrer'):
        vlc_opts += f'#EXTVLCOPT:http-referrer={s["referrer"]}\n'

    if 'news' in categories and is_arabic:
        arabia_news_list.append(f'#EXTINF:-1 group-title="arabia news" tvg-logo="{logo}" tvg-id="{ch_id}",{name} {flag}\n{vlc_opts}{stream_url}\n')
    elif 'sports' in categories:
        sport_list.append(f'#EXTINF:-1 group-title="sport" tvg-logo="{logo}" tvg-id="{ch_id}",{name} {flag}\n{vlc_opts}{stream_url}\n')
    elif 'kids' in categories:
        kids_list.append(f'#EXTINF:-1 group-title="kids" tvg-logo="{logo}" tvg-id="{ch_id}",{name} {flag}\n{vlc_opts}{stream_url}\n')
    elif 'documentary' in categories or any(k in name_lower for k in nature_keywords):
        nature_list.append(f'#EXTINF:-1 group-title="nature" tvg-logo="{logo}" tvg-id="{ch_id}",{name} {flag}\n{vlc_opts}{stream_url}\n')
    else:
        countries_list.append(f'#EXTINF:-1 group-title="{country_group}" tvg-logo="{logo}" tvg-id="{ch_id}",{name} {flag}\n{vlc_opts}{stream_url}\n')

output_file = "playlist.m3u"
with open(output_file, "w", encoding="utf-8") as f:
    f.write('#EXTM3U x-generator="https://m3u4u.com"\n')
    f.writelines(arabia_news_list)
    f.writelines(sport_list)
    f.writelines(kids_list)
    f.writelines(nature_list)
    f.writelines(countries_list)
