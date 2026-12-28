import datetime as dt, glob, json, os, time, urllib.error, urllib.parse, urllib.request

TOKEN = os.environ["INSTAGRAM_TOKEN"].strip()
ID = os.environ["INSTAGRAM_ID"].strip()
REPO = os.environ["GITHUB_REPOSITORY"]
MODE = os.environ.get("MOD") or "yayinla"
API = "https://graph.facebook.com/v26.0"

def call(url, data=None, headers=None):
    if isinstance(data, dict):
        data = urllib.parse.urlencode(data).encode()
    h = {"Authorization": "Bearer " + TOKEN, **(headers or {})}
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h), timeout=300) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise SystemExit("HATA: " + e.read().decode())

def wait_ready(cid):
    for _ in range(60):
        s = call(f"{API}/{cid}?fields=status_code,status")
        if s["status_code"] == "FINISHED":
            return
        if s["status_code"] in ("ERROR", "EXPIRED"):
            raise SystemExit(f"HATA: {s}")
        time.sleep(10)
    raise SystemExit("HATA: Instagram dosyayi zamaninda hazirlayamadi")

def url(path):
    return f"https://raw.githubusercontent.com/{REPO}/main/{path}"

def create(**fields):
    return call(f"{API}/{ID}/media", fields)["id"]

def prepare(topic, kind):
    base = f"icerik/{topic}"
    caption = open(f"{base}/aciklama.txt", encoding="utf-8").read()
    if kind == "video":
        cid = create(media_type="REELS", upload_type="resumable", caption=caption, cover_url=url(f"{base}/kapak.jpg"))
        video = open(f"{base}/video.mp4", "rb").read()
        call(f"https://rupload.facebook.com/ig-api-upload/v26.0/{cid}", video,
             {"Authorization": "OAuth " + TOKEN, "offset": "0", "file_size": str(len(video))})
    elif kind == "kaydirmali":
        children = []
        for p in sorted(glob.glob(f"{base}/kaydirmali-*.jpg")):
            children.append(create(image_url=url(p), is_carousel_item="true"))
            wait_ready(children[-1])
        cid = create(media_type="CAROUSEL", children=",".join(children), caption=caption)
    else:
        cid = create(image_url=url(f"{base}/soz-karti.jpg"), caption=caption)
    wait_ready(cid)
    return cid

if MODE == "deneme":
    for kind in ("video", "kaydirmali", "soz"):
        prepare("gaslighting", kind)
        print(kind, "-> HAZIR (paylasilmadi)")
    raise SystemExit

now = dt.datetime.now(dt.timezone.utc)
today = (now + dt.timedelta(hours=3)).date().isoformat()
done_file = "gonderildi.txt"
done = open(done_file).read().split() if os.path.exists(done_file) else []
jobs = [j for j in json.load(open("plan.json")) if j["tarih"] == today]
if not jobs:
    print("Bugun icin planlanmis paylasim yok:", today)
for j in jobs:
    key = f'{j["tarih"]}/{j["konu"]}/{j["tur"]}'
    if key in done:
        print("Zaten paylasildi:", key)
        continue
    cid = prepare(j["konu"], j["tur"])
    target = now.replace(hour=18, minute=0, second=0, microsecond=0)  # 21:00 Turkiye
    time.sleep(max(0, (target - dt.datetime.now(dt.timezone.utc)).total_seconds()))
    call(f"{API}/{ID}/media_publish", {"creation_id": cid})
    with open(done_file, "a") as f:
        f.write(key + "\n")
    print("Paylasildi:", key)
