import concurrent.futures
import os
import re
import requests
import urllib3

# إخفاء تحذيرات شهادات الأمان لتنظيف السجلات
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# --- إعدادات الدمج مع القائمة الثابتة ---
STATIC_FILE = "static.m3u"
ALLOWED_DYNAMIC_GROUPS = []  # اتركها فارغة [] لجلب الكل، أو ضع أسماء المجموعات المطلوبة

# 1. إعداد المصدر الأساسي الوحيد (iptv-org)
domain = "iptv-org." + "github.io"
IPTV_ORG_BASE = "https://" + domain + "/api"

print("1. جاري تحميل البيانات من خوادم iptv-org...")
channels = requests.get(f"{IPTV_ORG_BASE}/channels.json").json()
feeds = requests.get(f"{IPTV_ORG_BASE}/feeds.json").json()
streams = requests.get(f"{IPTV_ORG_BASE}/streams.json").json()
logos = requests.get(f"{IPTV_ORG_BASE}/logos.json").json()
countries = requests.get(f"{IPTV_ORG_BASE}/countries.json").json()
regions = requests.get(f"{IPTV_ORG_BASE}/regions.json").json()

country_map = {c["code"]: f"{c['flag']} {c['name'].upper()}" for c in countries}

region_countries = {
    reg["code"]: set(reg.get("countries", [])) for reg in regions
}
europe_codes = region_countries.get("EUROPE", set())
asia_codes = region_countries.get("ASIA", set())
africa_codes = region_countries.get("AFRICA", set())
north_america_codes = region_countries.get("NORTHAMERICA", set())
latin_america_codes = (
    region_countries.get("SOUTHAMERICA", set())
    | region_countries.get("CENTRALAMERICA", set())
    | region_countries.get("CARIBBEAN", set())
)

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

# استبعاد قنوات البالغين فقط (تمت استعادة الولايات المتحدة US)
channel_map = {
    ch["id"]: ch for ch in channels if not ch.get("is_nsfw", False)
}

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
    ".m4v",
)
vod_name_keywords = ("vod", "replay", "catchup", "archive", "on demand")

valid_streams = []
seen_urls = set()

for s in streams:
  ch_id = s.get("channel")
  stream_url = s.get("url")
  if ch_id in channel_map and stream_url and stream_url not in seen_urls:
    clean_url_path = stream_url.split("?")[0].lower()
    if clean_url_path.endswith(vod_extensions):
      continue

    ch = channel_map[ch_id]
    raw_title = (s.get("title") or ch.get("name") or "").lower()
    # استبعاد الفيديوهات المسجلة من الاسم لقنوات US
    if ch.get("country") == "US" and any(
        k in raw_title for k in vod_name_keywords
    ):
      continue

    seen_urls.add(stream_url)
    valid_streams.append(s)

print(
    f"2. جاري فحص {len(valid_streams)} رابط وقياس سرعة الاستجابة (مع تصفية US"
    " بدقة)..."
)


# دالة فحص البث المباشر وقياس سرعة الاستجابة
def check_stream(s):
  url = s.get("url")
  if not url or not url.startswith(("http://", "https://")):
    return None

  ch_id = s.get("channel")
  is_us = channel_map[ch_id].get("country") == "US"
  # مهلة أسرع لقنوات أمريكا (3.5 ثانية) لضمان الإبقاء على السريعة فقط
  req_timeout = 3.5 if is_us else 6.0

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
        timeout=req_timeout,
        stream=True,
        allow_redirects=True,
        verify=False,
    ) as r:
      if r.status_code == 200:
        content_type = r.headers.get("Content-Type", "").lower()
        if any(
            bad in content_type
            for bad in ("text/html", "video/mp4", "video/webm", "video/x-")
        ):
          return None

        chunk = next(r.iter_content(chunk_size=4096), b"")
        if not chunk:
          return None

        text_sample = chunk.decode("utf-8", errors="ignore")
        if "#EXTM3U" in text_sample:
          # استبعاد أي قائمة بث منتهية (فيديو مسجل VOD)
          if "#EXT-X-ENDLIST" in text_sample:
            return None
          # تشديد إضافي على US: التأكد من وجود أجزاء بث حقيقية (.ts / .m3u8 / .aac / .mp4)
          if is_us and not any(
              tag in text_sample
              for tag in ("#EXTINF:", "#EXT-X-STREAM-INF:")
          ):
            return None

        response_time = r.elapsed.total_seconds()
        return (s, response_time)
  except Exception:
    pass
  return None


checked_results = []
with concurrent.futures.ThreadPoolExecutor(max_workers=50) as executor:
  for idx, res in enumerate(executor.map(check_stream, valid_streams), 1):
    if res:
      checked_results.append(res)
    if idx % 1000 == 0 or idx == len(valid_streams):
      print(
          f"   تم فحص {idx} / {len(valid_streams)} | الشغال:"
          f" {len(checked_results)}"
      )

# تصفية قنوات US: حذف المكرر والإبقاء على النسخة الأسرع استجابة فقط لكل قناة
us_best_streams = {}
non_us_streams = []

for s, speed in checked_results:
  ch_id = s.get("channel")
  ch = channel_map[ch_id]
  if ch.get("country") == "US":
    raw_name = s.get("title") or ch.get("name") or ""
    clean_key = re.sub(
        r"\[.*?\]|\(.*?\)|hd|fhd|sd|4k|uhd", "", raw_name, flags=re.IGNORECASE
    )
    clean_key = re.sub(r"\W+", "", clean_key).lower()
    dedup_key = (ch_id, clean_key)

    if dedup_key not in us_best_streams or speed < us_best_streams[dedup_key][1]:
      us_best_streams[dedup_key] = (s, speed)
  else:
    non_us_streams.append(s)

working_streams = non_us_streams + [
    item[0] for item in us_best_streams.values()
]
print(
    f"   - تم الاحتفاظ بـ {len(us_best_streams)} قناة أمريكية (US) فريدة"
    " وسريعة بعد حذف المكرر."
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
europe_list = []
mena_arab_list = []
asia_list = []
north_america_list = []
latin_america_list = []
africa_list = []
other_regions_list = []

# 3. تصنيف وتوزيع القنوات الشغالة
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
