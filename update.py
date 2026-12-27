import requests

# الروابط الكاملة لقاعدة بيانات iptv-org
base = "https://github.io"
channels = requests.get(f"{base}/channels.json").json()
streams = requests.get(f"{base}/streams.json").json()
logos = requests.get(f"{base}/logos.json").json()
countries = requests.get(f"{base}/countries.json").json()

# تجهيز خريطة الدول بالأعلام
country_map = {c['code']: f"{c['flag']} {c['name'].upper()}" for c in countries}

# تجهيز خريطة الشعارات
logo_map = {}
for l in logos:
    ch_id = l.get('channel')
    if ch_id and ch_id not in logo_map:
        logo_map[ch_id] = l['url']

# تصفية القنوات المفتوحة فقط
channel_map = {ch['id']: ch for ch in channels if ch.get('closed') is None}

# إنشاء وحفظ ملف M3U
output_file = "playlist.m3u"
with open(output_file, "w", encoding="utf-8") as f:
    f.write('#EXTM3U x-generator="https://m3u4u.com"\n')
    for s in streams:
        ch_id = s.get('channel')
        stream_url = s.get('url')
        if ch_id in channel_map and stream_url:
            ch = channel_map[ch_id]
            group_title = country_map.get(ch.get('country', ''), "🌐 OTHER")
            logo = logo_map.get(ch_id, "")
            name = s.get('title') or ch.get('name')
            flag = group_title.split(" ")[0] if " " in group_title else ""
            f.write(f'#EXTINF:-1 group-title="{group_title}" tvg-logo="{logo}" tvg-id="{ch_id}",{name} {flag}\n')
            f.write(f'{stream_url}\n')
