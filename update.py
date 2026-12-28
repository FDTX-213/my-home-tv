import concurrent.futures
import re
import requests
import urllib3

# إخفاء تحذيرات شهادات الأمان لتنظيف السجلات
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# 1. إعداد المصدر الأساسي الوحيد (iptv-org)
domain = "iptv-org." + "github.io"
IPTV_ORG_BASE = "https://" + domain + "/api"

print("1. جاري تحميل البيانات من خوادم iptv-org...")
channels = requests.get(f"{IPTV_ORG_BASE}/channels.json").json()
feeds = requests.get(f"{IPTV_ORG_BASE}/feeds.json").json()
streams = requests.get(f"{IPTV_ORG_BASE}/streams.json").json()
logos = requests.get(f"{IPTV_ORG_BASE}/logos.json").json()
countries = requests.get(f"{IPTV_ORG_BASE}/countries.json").json()

# خرائط الدول والأعلام
country_map = {c["code"]: f"{c['flag']} {c['name'].upper()}" for c in countries}

logo_map = {}
for l in logos:
  ch_id = l.get("channel")
  if ch_id and ch_id not in logo_map:
    logo_map[ch_id] = l["url"]

feed_langs = {}
for fd in feeds:
  ch_id = fd.get("channel")
  fd_id = fd.get("id")
  langs = fd.get("languages", [])
  if ch_id:
    feed_langs[(ch_id, fd_id)] = langs
    if fd.get("is_main"):
      feed_langs[(ch_id, None)] = langs

# استبعاد قنوات البالغين وقنوات الولايات المتحدة (US)
channel_map = {
    ch["id"]: ch
    for ch in channels
    if not ch.get("is_nsfw", False) and ch.get("country") != "US"
}

# امتدادات ملفات الفيديو المسجلة (VOD) لاستبعادها قبل الفحص
vod_extensions = (
    ".mp4",
    ".mkv",
    ".avi",
    ".mov",
    ".wmv",
    ".flv",
    ".webm",
    ".mp3",
    ".aac",
)

valid_streams = []
seen_urls = set()
for s in streams:
  ch_id = s.get("channel")
  stream_url = s.get("url")
  if ch_id in channel_map and stream_url and stream_url not in seen_urls:
    clean_url_path = stream_url.split("?")[0].lower()
    # استبعاد روابط الفيديوهات المسجلة
    if clean_url_path.endswith(vod_extensions):
      continue
    seen_urls.add(stream_url)
    valid_streams.append(s)

print(
    f"2. جاري فحص {len(valid_streams)} رابط (بث مباشر فقط) وحذف المتوقف"
    " والفيديوهات..."
)


# دالة فحص البث المباشر الفعلي
def check_stream(s):
  url = s.get("url")
  if not url or not url.startswith(("http://", "https://")):
    return None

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
        timeout=6,
        stream=True,
        allow_redirects=True,
        verify=False,
    ) as r:
      if r.status_code == 200:
        content_type = r.headers.get("Content-Type", "").lower()

        # استبعاد صفحات الويب أو ملفات الفيديو المباشرة (MP4/WebM)
        if any(
            bad in content_type
            for bad in ("text/html", "video/mp4", "video/webm", "video/x-")
        ):
          return None

        # قراءة أول جزء من الرابط للتأكد من أنه بث مباشر وليس فيديو منتهي (VOD)
        chunk = next(r.iter_content(chunk_size=4096), b"")
        if not chunk:
          return None

        text_sample = chunk.decode("utf-8", errors="ignore")
        if "#EXTM3U" in text_sample:
          # في قوائم m3u8، وجود #EXT-X-ENDLIST يعني أنه فيديو مسجل وليس بثاً مباشراً
          if "#EXT-X-ENDLIST" in text_sample:
            return None
        return s
  except Exception:
    pass
  return None


working_streams = []
with concurrent.futures.ThreadPoolExecutor(max_workers=50) as executor:
  for idx, res in enumerate(executor.map(check_stream, valid_streams), 1):
    if res:
      working_streams.append(res)
    if idx % 1000 == 0 or idx == len(valid_streams):
      print(
          f"   تم فحص {idx} / {len(valid_streams)} | البث المباشر الشغال:"
          f" {len(working_streams)}"
      )

arab_countries = {
    "DZ",
    "BH",
    "KM",
    "DJ",
    "EG",
    "IQ",
    "JO",
    "KW",
    "LB",
    "LY",
    "MR",
    "MA",
    "OM",
    "PS",
    "QA",
    "SA",
    "SO",
    "SD",
    "SY",
    "TN",
    "AE",
    "YE",
}

priority_countries = [
    "SA",
    "AE",
    "QA",
    "EG",
    "KW",
    "BH",
    "OM",
    "JO",
    "LB",
    "SY",
    "IQ",
    "PS",
    "MA",
    "DZ",
    "TN",
    "LY",
    "SD",
    "YE",
    "MR",
    "SO",
    "DJ",
    "KM",
    "FR",
    "GB",
    "RU",
]


def get_country_rank(code):
  return priority_countries.index(code) if code in priority_countries else 999


nature_keywords = (
    "discovery",
    "animal",
    "bbc earth",
    "nat geo",
    "national geographic",
    "nature",
    "wildlife",
)
arabic_news_keywords = (
    "arabic",
    "arabi",
    "jazeera",
    "arabiya",
    "hadath",
    "asharq",
    "alaraby",
    "sky news arabia",
    "almayadeen",
    "alghad",
)

christian_keywords = (
    "koogi",
    "كوجي",
    "sat-7",
    "sat7",
    "aghapy",
    "ctv",
    "me sat",
    "mesat",
    "alfady",
    "al karma",
    "alkarma",
    "alhorreya",
    "al horreya",
    "miracle",
    "logos",
    "nour sat",
    "noursat",
    "nour el",
    "nour al",
    "tele lumiere",
    "charity tv",
    "suboro",
    "suryoyo",
    "maronite",
    "coptic",
    "christ",
    "jesus",
    "gospel",
    "church",
    "orthodoxy",
    "orthodox",
    "catholic",
    "evangel",
    "good shepherd",
    "الكرمة",
    "أغابي",
    "سات 7",
    "الحرية",
    "المعجزة",
    "نورسات",
    "نور القداس",
    "نور الشرق",
    "تيلي لوميار",
    "لوجوس",
    "الفادي",
    "مارونية",
    "قبطية",
    "مسيحية",
    "المسيح",
    "الإنجيل",
    "الكنيسة",
    "الراعي الصالح",
)

islamic_keywords = (
    "quran",
    "sunna",
    "sunnah",
    "makkah",
    "mecca",
    "madinah",
    "iqraa",
    "resala",
    "alresalah",
    "majd",
    "almajd",
    "nada",
    "rahma",
    "nas",
    "manar",
    "almanar",
    "kawthar",
    "alkawthar",
    "anwar",
    "alanwar",
    "karbala",
    "ahlulbayt",
    "fadak",
    "imam",
    "hussein",
    "hodhod",
    "taha",
    "assadissa",
    "السادسة",
    "قرآن",
    "القرآن",
    "السنة",
    "مكة",
    "المدينة",
    "اقرأ",
    "الرسالة",
    "المجد",
    "الندى",
    "الرحمة",
    "الناس",
    "المنار",
    "الكوثر",
    "الأنوار",
    "كربلاء",
    "أهل البيت",
    "فدك",
    "الإمام",
    "الحسين",
    "هدهد",
    "طه",
    "إسلامية",
)

non_arabic_exclude = (
    "bangla",
    "urdu",
    "english",
    "french",
    "persian",
    "farsi",
    "turkish",
    "indonesian",
    "malay",
)

arabia_news_list = []
kids_list = []
nature_list = []
christianity_list = []
islamic_list = []
hungary_list = []
czech_list = []
countries_list = []

# 3. تصنيف القنوات الشغالة فقط
for s in working_streams:
  ch_id = s.get("channel")
  stream_url = s.get("url")
  ch = channel_map[ch_id]
  c_code = ch.get("country", "")
  categories = ch.get("categories", [])
  langs = feed_langs.get((ch_id, s.get("feed")), feed_langs.get((ch_id, None), []))
  raw_name = s.get("title") or ch.get("name")

  clean_name = re.sub(
      r"\[Geo-blocked\]", "", raw_name, flags=re.IGNORECASE
  ).strip()
  logo = logo_map.get(ch_id, "")
  country_group = country_map.get(c_code, "🌐 OTHER")
  flag = country_group.split(" ")[0] if " " in country_group else "🌐"

  name_lower = clean_name.lower()
  has_arabic_script = any("\u0600" <= char <= "\u06FF" for char in clean_name)
  has_non_arabic_tag = any(w in name_lower for w in non_arabic_exclude)
  is_arabic = (
      "ara" in langs
      or c_code in arab_countries
      or has_arabic_script
      or any(k in name_lower for k in arabic_news_keywords)
  ) and not has_non_arabic_tag

  is_religious = "religious" in categories
  is_christian = any(k in name_lower for k in christian_keywords)
  is_islamic = any(k in name_lower for k in islamic_keywords)

  televizo_attrs = ""
  vlc_opts = ""
  if s.get("user_agent"):
    ua = s["user_agent"].replace('"', "")
    televizo_attrs += f' http-user-agent="{ua}"'
    vlc_opts += f"#EXTVLCOPT:http-user-agent={ua}\n"
  if s.get("referrer"):
    ref = s["referrer"].replace('"', "")
    televizo_attrs += f' http-referrer="{ref}"'
    vlc_opts += f"#EXTVLCOPT:http-referrer={ref}\n"

  def format_line(group_name):
    return (
        f'#EXTINF:-1 group-title="{group_name}" tvg-logo="{logo}"'
        f' tvg-id="{ch_id}"{televizo_attrs},{clean_name}'
        f" {flag}\n{vlc_opts}{stream_url}\n"
    )

  if is_christian and is_arabic:
    christianity_list.append(format_line("🇻🇦 Christianity"))
  elif (is_islamic or (is_religious and not is_christian)) and is_arabic:
    islamic_list.append(format_line("🇸🇦 Islamic"))
  elif "news" in categories and is_arabic:
    arabia_news_list.append(
        (get_country_rank(c_code), c_code, format_line("🇸🇦 arabia news"))
    )
  elif "kids" in categories:
    kids_list.append(
        (get_country_rank(c_code), c_code, format_line("🐱 kids"))
    )
  elif "documentary" in categories or any(
      k in name_lower for k in nature_keywords
  ):
    nature_list.append(format_line("🌍 nature"))
  elif c_code == "HU":
    hungary_list.append(format_line(country_group))
  elif c_code == "CZ":
    czech_list.append(format_line(country_group))
  else:
    countries_list.append((country_group, format_line(country_group)))

arabia_news_list.sort(key=lambda x: (x[0], x[1]))
kids_list.sort(key=lambda x: (x[0], x[1]))
countries_list.sort(key=lambda x: x[0])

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

print(
    f"\n3. تم إنشاء الملف بنجاح بإجمالي {len(working_streams)} قناة بث مباشر"
    " شغالة فقط."
)
