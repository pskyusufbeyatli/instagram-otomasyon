import base64, json, os, re, shutil, subprocess, sys, time, urllib.error, urllib.request, datetime as dt, html
from pathlib import Path
from playwright.sync_api import sync_playwright

REPO = os.environ["GITHUB_REPOSITORY"]
MODE = os.environ["ADIM"]
SES = "tr-TR-Aydin:MAI-Voice-2.1-Flash"

def http(url, headers, body=None, method=None, raw=False):
    if body is not None and not isinstance(body, bytes):
        body = json.dumps(body).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=body, headers=headers, method=method), timeout=900) as r:
            return r.read() if raw else json.load(r)
    except urllib.error.HTTPError as e:
        raise SystemExit(f"HATA {e.code}: {e.read().decode()}")

def github(path, body=None, method=None):
    return http(f"https://api.github.com/repos/{REPO}/{path}",
                {"Authorization": "Bearer " + os.environ["GH_TOKEN"], "Accept": "application/vnd.github+json"}, body, method)

def claude(content):
    r = http("https://api.anthropic.com/v1/messages",
             {"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01", "content-type": "application/json"},
             {"model": "claude-sonnet-5-6", "max_tokens": 20000, "messages": [{"role": "user", "content": content}]})
    text = "".join(b["text"] for b in r["content"] if b["type"] == "text")
    if r["stop_reason"] == "max_tokens":
        raise SystemExit("HATA: cizim cevabi yarim kaldi, tekrar calistirin")
    return json.loads(text[text.index("{"):text.rindex("}") + 1])

def approved(word):
    out = []
    for i in github("issues?state=open&per_page=100"):
        if i["user"]["login"] == "github-actions[bot]" and i["title"].startswith("Metin: "):
            comments = github(f"issues/{i['number']}/comments?per_page=100")
            if any(c["author_association"] == "OWNER" and c["body"].strip().lower().startswith(word) for c in comments):
                out.append(i)
    return sorted(out, key=lambda i: i["number"])

def section(body, start, end):
    return body.split(f"## {start}")[-1].split(f"## {end}")[0].strip()

def chunks(text):
    text = " ".join(text.replace("_", "").split())
    parts = []
    for s in re.split(r'(?<=[.?!…])\s+|(?<=[.?!…]["”*])\s+', text):
        while len(s) > 120 and ", " in s[40:]:
            k = s.index(", ", 40) + 1
            parts.append(s[:k]); s = s[k:].strip()
        if parts and len(parts[-1]) + len(s) < 85:
            parts[-1] += " " + s
        else:
            parts.append(s)
    # vurgu yildizlari iki parcaya bolunmesin
    for n in range(len(parts)):
        if parts[n].count("*") % 2:
            parts[n] = parts[n].replace("*", "")
    return [p for p in parts if p]

STYLE = """Tek çizgi (line art) çizim yapıyorsun. Tuval: x 30..510, y 200..720. Her sahnede üç SVG path 'd' metni var:
"cizgi": ana çizgi, mümkün olduğunca sürekli, büyük ve sade nesne/figür (kalınlık 6);
"detay": yüz ifadesi, saç, küçük ayrıntılar (kalınlık 4);
"kirmizi": anlamı vurgulayan kırmızı öğe (her sahnede mutlaka olsun).
Kurallar: nesne ilk bakışta tanınsın, sahne tuvali doldursun, parçalar üst üste binmesin, yazı yazma. Yalnızca M L H V C Q A Z komutları.
İki örnek (bu kaliteyi ve insan figürü biçimini koru):
"""

EXAMPLES = [{"cumle": "Anahtarı masaya koyduğuna eminsin.", "cizgi": "M70 760 L70 590 L40 590 L40 565 L145 565 L145 510 C95 510 55 470 55 420 C55 370 95 330 145 330 C195 330 230 365 236 400 L470 400 L495 420 L470 440 L455 440 L455 505 L425 505 L425 470 L402 470 L402 505 L372 505 L372 440 L236 440 C230 475 195 510 145 510 L145 462 C122 462 103 443 103 420 C103 397 122 378 145 378 C168 378 187 397 187 420 C187 443 168 462 145 462 L145 565 L500 565 L500 590 L470 590 L470 760 L445 760 L445 590", "detay": "M60 615 H450 M230 615 V660 H320 V615 M262 637 H288 M250 412 H450", "kirmizi": "M300 372 V345 M340 378 L360 355 M262 378 L245 355"}, {"cumle": "Karşındaki kişi itiraz ediyor.", "cizgi": "M20 720 C30 610 55 560 120 540 L125 500 C85 480 70 430 80 385 C95 310 205 310 220 385 C230 430 215 480 175 500 L180 540 C230 555 250 620 255 720 L285 720 C290 620 310 560 360 540 L365 500 C325 480 310 430 320 385 C335 310 445 310 460 385 C470 430 455 480 415 500 L420 540 C485 560 510 610 520 720", "detay": "M119 410 a6 6 0 1 0 12 0 a6 6 0 1 0 -12 0 M172 410 a6 6 0 1 0 12 0 a6 6 0 1 0 -12 0 M130 462 q20 -14 42 0 M82 385 C120 392 165 375 180 338 M359 418 a6 6 0 1 0 12 0 a6 6 0 1 0 -12 0 M412 418 a6 6 0 1 0 12 0 a6 6 0 1 0 -12 0 M348 392 l34 12 M435 392 l-34 12 M372 462 q20 -10 40 0 q-20 26 -40 0 M322 382 C345 345 420 340 458 378 M300 250 C300 180 500 180 500 245 C500 295 440 305 405 300 L385 325 L380 298 C325 295 300 282 300 250 M345 232 H455 M345 260 H420", "kirmizi": "M245 330 L265 355 L250 365 L272 395"}]

def draw(topic, parts):
    example = json.dumps(EXAMPLES, ensure_ascii=False)
    ask = (STYLE + example + f"\n\nKonu: {topic}\nAşağıdaki her cümle için bir sahne çiz. Ayrıca söz kartına en uygun cümlenin "
           f"sıra numarasını ('soz', 0'dan) ver. Yalnızca JSON döndür: "
           '{"sahneler":[{"cizgi":"","detay":"","kirmizi":""}],"soz":0}\n' + "\n".join(f"{n}. {p}" for n, p in enumerate(parts)))
    data = claude(ask)
    if len(data["sahneler"]) != len(parts):
        raise SystemExit("HATA: sahne sayisi tutmadi, tekrar calistirin")
    return data

def review(parts, data, sheet):
    image = base64.b64encode(Path(sheet).read_bytes()).decode()
    fix = claude([
        {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": image}},
        {"type": "text", "text": STYLE + "\nYukarıdaki karelerde sahneler 0'dan başlayarak soldan sağa, 4 sütun. Cümleler: "
         + json.dumps(parts, ensure_ascii=False) + "\nMevcut çizimler: " + json.dumps(data["sahneler"])
         + '\nTanınmayan, taşan, üst üste binen veya anlamsız sahneleri yeniden çiz. Yalnızca JSON döndür: '
           '{"duzelt":{"sahne_no":{"cizgi":"","detay":"","kirmizi":""}}} (hepsi iyiyse {"duzelt":{}}).'}])
    for n, scene in fix.get("duzelt", {}).items():
        if n.isdigit() and int(n) < len(parts):
            data["sahneler"][int(n)] = scene

LOGO = "".join(f'<path d="{d}"/>' for d in ["M232 157 L258 200", "M284 157 L233 242 C254 242 276 240 295 239",
       "M306 209 C300 196 287 198 283 214 C278 232 277 252 268 268 C258 284 243 284 234 266"])
FONT = '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Fraunces:wght@500&family=Source+Sans+3:wght@500&display=swap">'

PAGE = """<!doctype html><meta charset="utf-8">FONT<body style="margin:0;background:#f3ede2">
<svg width="1080" height="1920" viewBox="0 0 540 960" style="font-family:'Source Sans 3',sans-serif;display:block">
<g transform="translate(0 -85)" fill="none" stroke-linecap="round" stroke-linejoin="round">
<path id="detay" stroke="#262a2b" stroke-width="4"/><path id="cizgi" stroke="#262a2b" stroke-width="6"/><path id="kirmizi" stroke="#dc2f26" stroke-width="6"/></g>
<g id="logo" opacity="0" fill="none" stroke="#262a2b" stroke-width="7" stroke-linecap="round" stroke-linejoin="round" transform="translate(-540 -250) scale(3)">LOGO</g>
<text id="sub" x="270" y="710" text-anchor="middle" font-size="28"></text></svg>
<script>
const S=DATA,N=1800,$=id=>document.getElementById(id);
const sample=d=>{const p=document.createElementNS('http://www.w3.org/2000/svg','path');p.setAttribute('d',d);const L=p.getTotalLength();return Array.from({length:N},(_,i)=>{const q=p.getPointAtLength(L*i/(N-1));return[q.x,q.y]})};
const flat=sample('M20 560 L520 560'),shapes=[flat,...S.map(s=>sample(s.cizgi))];
const el=(t,a)=>{const e=document.createElementNS('http://www.w3.org/2000/svg','tspan');for(const k in a)e.setAttribute(k,a[k]);e.textContent=t;return e};
window.seek=t=>{let i=0,a=0;while(i<S.length&&t>=a+S[i].sure){a+=S[i].sure;i++}
 if(i==S.length){$('cizgi').setAttribute('d','M20 800L520 800');$('detay').setAttribute('d','');$('kirmizi').setAttribute('d','');$('sub').textContent='';$('logo').setAttribute('opacity',Math.min(1,(t-a)/.6));return}
 const tr=Math.min(1,S[i].sure*.4),x=Math.min(1,(t-a)/tr),k=x<.5?4*x*x*x:1-Math.pow(-2*x+2,3)/2;
 $('cizgi').setAttribute('d','M'+shapes[i].map((p,j)=>(p[0]+(shapes[i+1][j][0]-p[0])*k).toFixed(1)+' '+(p[1]+(shapes[i+1][j][1]-p[1])*k+Math.sin(t*2+j/75)*1.2).toFixed(1)).join('L'));
 const o=Math.max(0,Math.min(1,(t-a-tr)/.3));for(const n of ['detay','kirmizi']){$(n).setAttribute('d',S[i][n]||'');$(n).style.opacity=o}
 const rows=[[]];let len=0;S[i].altyazi.split('*').flatMap((s,c)=>s.split(' ').filter(Boolean).map(w=>({w,c:c%2}))).forEach(o=>{if(len+o.w.length>33){rows.push([]);len=0}rows.at(-1).push(o);len+=o.w.length+1});
 $('sub').replaceChildren(...rows.map((r,n)=>{const l=el('',{x:270,dy:n?38:0});l.append(...r.map((o,j)=>el((j?' ':'')+o.w,{fill:o.c?'#b3202a':'#262a2b'})));return l}))};
</script>"""

def voice(text, path):
    ssml = f"<speak version='1.0' xml:lang='tr-TR'><voice name='{SES}'>{html.escape(text)}</voice></speak>"
    region = os.environ["AZURE_REGION"].replace(" ", "").lower()
    audio = http(f"https://{region}.tts.speech.microsoft.com/cognitiveservices/v1",
                 {"Ocp-Apim-Subscription-Key": os.environ["AZURE_KEY"].strip(), "Content-Type": "application/ssml+xml",
                  "X-Microsoft-OutputFormat": "riff-48khz-16bit-mono-pcm", "User-Agent": "otomasyon"}, ssml.encode(), raw=True)
    Path("ham.wav").write_bytes(audio)
    trim = "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.08,areverse"
    ffmpeg("-i", "ham.wav", "-af", f"{trim},{trim},apad=pad_dur=0.12", str(path))
    time.sleep(3.5)   # ucretsiz katman hiz siniri
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)]))

def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-y", "-v", "error", *args], check=True)

def page_html(scenes):
    return PAGE.replace("FONT", FONT).replace("LOGO", LOGO).replace("DATA", json.dumps(scenes).replace("</", "<\\/"))

def art(scene, top, width=820):
    return (f'<svg style="position:absolute;left:{(1080-width)//2}px;top:{top}px" width="{width}" height="{width*640//540}" viewBox="0 140 540 640" '
            f'fill="none" stroke-linecap="round" stroke-linejoin="round"><path stroke="#262a2b" stroke-width="6" d="{html.escape(scene["cizgi"])}"/>'
            f'<path stroke="#262a2b" stroke-width="4" d="{html.escape(scene.get("detay",""))}"/><path stroke="#dc2f26" stroke-width="6" d="{html.escape(scene.get("kirmizi",""))}"/></svg>')

def words(text, top, size, color="#262a2b"):
    body = re.sub(r"\*(.+?)\*", r'<span style="color:#b3202a">\1</span>', html.escape(text))
    return f'<div style="position:absolute;left:90px;right:90px;top:{top}px;text-align:center;font:500 {size}px/1.3 Fraunces,serif;color:{color}">{body}</div>'

def mark(x, y, h, color="#262a2b"):
    return (f'<svg style="position:absolute;left:{x}px;top:{y}px" width="{h*9//10}" height="{h}" viewBox="205 140 120 160" fill="none" '
            f'stroke="{color}" stroke-width="7" stroke-linecap="round" stroke-linejoin="round">{LOGO}</svg>')

def shot(page, path, w, h, body, bg="#f3ede2"):
    page.set_viewport_size({"width": w, "height": h})
    page.set_content(f'<!doctype html><meta charset="utf-8">{FONT}<body style="margin:0;width:{w}px;height:{h}px;position:relative;overflow:hidden;background:{bg}">{body}')
    page.evaluate("document.fonts.ready")
    page.screenshot(path=str(path), type="jpeg", quality=92)

def produce():
    todo = [i for i in approved("onay") if not Path(f"icerik/konu-{i['number']}/video.mp4").exists()]
    if not todo:
        raise SystemExit("HATA: 'onay' yazilmis ve henuz videosu uretilmemis metin yok")
    issue = todo[0]
    number, topic = issue["number"], issue["title"][len("Metin: "):]
    body = issue["body"].replace("\r\n", "\n")
    parts = chunks(section(body, "Metin", "Açıklama"))
    print("Uretiliyor:", topic, len(parts), "sahne", flush=True)
    out = Path(f"icerik/konu-{number}")
    out.mkdir(parents=True, exist_ok=True)
    work = Path("gecici"); work.mkdir(exist_ok=True)

    saved = out / "sahne.json"
    old = json.loads(saved.read_text(encoding="utf-8")) if saved.exists() else {}
    reuse = old.get("parts") == parts   # metin ayniysa cizimler yeniden kullanilir (ucretsiz)
    data = old["data"] if reuse else draw(topic, parts)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1080, "height": 1920})
        def load():
            scenes = [dict(s, altyazi=t, sure=3) for s, t in zip(data["sahneler"], parts)]
            (work / "sahne.html").write_text(page_html(scenes), encoding="utf-8")
            page.goto((work / "sahne.html").resolve().as_uri()); page.evaluate("document.fonts.ready")
        load()
        for n in range(len(parts)):
            page.evaluate(f"seek({n*3+2.5})"); page.screenshot(path=str(work / f"k{n:02}.png"))
        rows = (len(parts) + 3) // 4
        ffmpeg("-i", str(work / "k%02d.png"), "-vf", f"scale=270:480,tile=4x{rows}", "-frames:v", "1", str(work / "tablo.jpg"))
        if not reuse:
            review(parts, data, work / "tablo.jpg")
        saved.write_text(json.dumps({"parts": parts, "data": data}, ensure_ascii=False), encoding="utf-8")

        scenes, list_file = [], []
        for n, (scene, text) in enumerate(zip(data["sahneler"], parts)):
            wav = work / f"ses{n:02}.wav"
            seconds = voice(text.replace("*", ""), wav)
            scenes.append(dict(scene, altyazi=text, sure=seconds))
            list_file.append(f"file '{wav.name}'")
        (work / "liste.txt").write_text("\n".join(list_file))
        ffmpeg("-f", "concat", "-safe", "0", "-i", str(work / "liste.txt"), "-af", "apad=pad_dur=2.5", str(work / "ses.wav"))
        total = sum(s["sure"] for s in scenes) + 2.5
        (work / "sahne.html").write_text(page_html(scenes), encoding="utf-8")
        page.goto((work / "sahne.html").resolve().as_uri()); page.evaluate("document.fonts.ready")
        enc = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "image2pipe", "-framerate", "30", "-i", "-", "-i", str(work / "ses.wav"),
            "-vf", "scale=in_range=full:out_range=tv,format=yuv420p", "-c:v", "libx264", "-crf", "20", "-g", "60", "-color_range", "tv",
            "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "2", "-shortest", "-movflags", "+faststart", str(out / "video.mp4")], stdin=subprocess.PIPE)
        for f in range(int(total * 30)):
            page.evaluate(f"seek({f/30})"); enc.stdin.write(page.screenshot(type="jpeg", quality=92))
        enc.stdin.close()
        if enc.wait():
            raise SystemExit("HATA: video olusturulamadi")

        S = data["sahneler"]
        shot(page, out / "kapak.jpg", 1080, 1920, words(topic, 330, 82) + art(S[0], 700) + mark(490, 1720, 120))
        picks = sorted({round(k * (len(parts) - 1) / 4) for k in range(5)})
        count = len(picks) + 1
        for n in range(count):
            content = (words(topic, 130, 72) + art(S[0], 420, 620) if n == 0
                       else words(parts[picks[n-1]], 80, 46) + art(S[picks[n-1]], 440, 620))
            shot(page, out / f"kaydirmali-{n+1}.jpg", 1080, 1350, content + mark(930, 1200, 100) + words(f"{n+1}/{count}", 1260, 30))
        quote = parts[max(0, min(len(parts) - 1, int(data.get("soz", 0))))].replace("*", "")
        shot(page, out / "soz-karti.jpg", 1080, 1350, words(quote, 360, 62, "#f3ede2") + mark(478, 960, 140, "#f3ede2")
             + words("Yusuf Beyatlı · Klinik Psikolog", 1160, 32, "#f3ede2"), "#262a2b")
        browser.close()

    sources = []
    for line in section(body, "Kaynaklar", "---").split("\n---")[0].split("\n"):
        if re.match(r"\s*(\d+\.|[-*]) ", line) and "http" in line and not line.startswith(("  ", "\t")):
            line = re.sub(r"\[([^\]]*)\]\([^)]*\)|https?://\S+|\*\*", r"\1", line)
            sources.append(re.sub(r"^\s*(\d+\.|[-*]) ", "", line).strip(" :—-"))
    caption = section(body, "Açıklama", "Kaynaklar")
    if sources:
        caption += "\n\nKaynak:\n" + "\n".join(sources)
    (out / "aciklama.txt").write_text(caption[:2200], encoding="utf-8")

    push(out, f"Uretildi: {topic}")
    link = f"https://github.com/{REPO}/blob/main/{out}"
    pictures = "\n".join(f'<img width="220" src="https://raw.githubusercontent.com/{REPO}/main/{f}">' for f in sorted(out.glob("*.jpg")))
    github(f"issues/{number}/comments", {"body": f"Hazır. **Videoyu izleyin:** {link}/video.mp4\nAçıklama: {link}/aciklama.txt\n\n{pictures}\n\n"
                                                  "Beğendiyseniz alta **yayinla** yazın, sonra takvim adımını çalıştırın."})

def push(path, message):
    for cmd in (["config", "user.name", "otomasyon"], ["config", "user.email", "otomasyon@users.noreply.github.com"],
                ["add", str(path)], ["commit", "-m", message], ["pull", "--rebase"], ["push"]):
        subprocess.run(["git", *cmd], check=True)

def schedule():
    plan = json.loads(Path("plan.json").read_text())
    today = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=3)).date()
    have = {j["konu"] for j in plan}
    day = max([dt.date.fromisoformat(j["tarih"]) for j in plan] + [today])
    added = []
    for issue in approved("yayinla"):
        slug = f"konu-{issue['number']}"
        if slug in have or not Path(f"icerik/{slug}/video.mp4").exists():
            continue
        for kind in ("video", "kaydirmali", "soz"):
            day += dt.timedelta(days=1)
            plan.append({"tarih": day.isoformat(), "konu": slug, "tur": kind})
            added.append(f"{day} {kind}: {issue['title']}")
    if not added:
        raise SystemExit("HATA: takvime eklenecek 'yayinla' yazilmis konu yok")
    Path("plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=2))
    push("plan.json", "Takvim guncellendi")
    print("\n".join(added))

if MODE == "video":
    produce()
else:
    schedule()
