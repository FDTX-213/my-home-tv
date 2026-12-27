import requests

domain = "iptv-org.github.io"
base = "https://" + domain + "/api"

channels = requests.get(f"{base}/channels.json").json()
streams = requests.get(f"{base}/streams.json").json()
logos = requests.get(f"{base}/logos.json").json()
countries = requests.get(f"{base}/countries.json").json()

country_map = {c['code']: f"{c['flag']} {c['name'].upper()}" for c in countries}

logo_map = {}
for l in logos:
    ch_id = l.get('channel')
    if ch_id and ch_id not in logo_map:
        logo_map[ch_id] = l['url']

# استبعاد قنوات البالغين وإبقاء القنوات المفتوحة فقط
channel_map = {
    ch['id']: ch for ch in channels 
    if ch.get('closed') is None and not ch.get('is_nsfw', False)
}

sport_list = []
kids_list = []
nature_list = []
countries_list = []

nature_keywords = ('discovery', 'animal', 'bbc earth', 'nat geo', 'national geographic', 'nature', 'wildlife')

for s in streams:
    ch_id = s.get('channel')
    stream_url = s.get('url')
    
    if ch_id in channel_map and stream_url:
        ch = channel_map[ch_id]
        c_code = ch.get('country', '')
        country_group = country_map.get(c_code, "🌐 OTHER")
        logo = logo_map.get(ch_id, "")
        name = s.get('title') or ch.get('name')
        flag = country_group.split(" ")[0] if " " in country_group else ""
        
        categories = ch.get('categories', [])
        name_lower = name.lower()
        
        if 'sports' in categories:
            sport_list.append(f'#EXTINF:-1 group-title="sport" tvg-logo="{logo}" tvg-id="{ch_id}",{name} {flag}\n{stream_url}\n')
        elif 'kids' in categories:
            kids_list.append(f'#EXTINF:-1 group-title="kids" tvg-logo="{logo}" tvg-id="{ch_id}",{name} {flag}\n{stream_url}\n')
        elif 'documentary' in categories or any(k in name_lower for k in nature_keywords):
            nature_list.append(f'#EXTINF:-1 group-title="nature" tvg-logo="{logo}" tvg-id="{ch_id}",{name} {flag}\n{stream_url}\n')
        else:
            countries_list.append(f'#EXTINF:-1 group-title="{country_group}" tvg-logo="{logo}" tvg-id="{ch_id}",{name} {flag}\n{stream_url}\n')

# كتابة الملف بالترتيب: الرياضة، الأطفال، الطبيعة والوثائقيات، ثم باقي الدول
output_file = "playlist.m3u"
with open(output_file, "w", encoding="utf-8") as f:
    f.write('#EXTM3U x-generator="https://m3u4u.com"\n')
    f.writelines(sport_list)
    f.writelines(kids_list)
    f.writelines(nature_list)
    f.writelines(countries_list)
