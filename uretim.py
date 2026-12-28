import datetime as dt, json, os, re, urllib.error, urllib.request

REPO = os.environ["GITHUB_REPOSITORY"]
MODE = os.environ["ADIM"]
BOT = "github-actions[bot]"

def http(url, headers, body=None, method=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=600) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise SystemExit("HATA: " + e.read().decode())

def github(path, body=None, method=None):
    return http(f"https://api.github.com/repos/{REPO}/{path}",
                {"Authorization": "Bearer " + os.environ["GH_TOKEN"], "Accept": "application/vnd.github+json"},
                body, method)

def claude(prompt, search=False):
    messages = [{"role": "user", "content": prompt}]
    text = ""
    for _ in range(5):
        body = {"model": "claude-sonnet-5-6", "max_tokens": 8000, "messages": messages}
        if search:
            body["tools"] = [{"type": "web_search_20250305", "name": "web_search", "max_uses": 4}]
        r = http("https://api.anthropic.com/v1/messages",
                 {"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01",
                  "content-type": "application/json"}, body)
        text += "".join(b["text"] for b in r["content"] if b["type"] == "text")
        if r["stop_reason"] != "pause_turn":
            break
        messages.append({"role": "assistant", "content": r["content"]})
    found = re.findall(r"<cikti>(.*?)</cikti>", text, re.S)
    if not found:
        raise SystemExit("HATA: Claude beklenen bicimde cevap vermedi")
    return found[-1].strip()

def issues():
    return [i for i in github("issues?state=all&per_page=100") if i["user"]["login"] == BOT]

KIM = ("Klinik psikolog Yusuf Beyatlı'nın Instagram hesabı için çalışıyorsun. Kitle geniş; konular paylaşılmaya "
       "değer olsun ve danışan adaylarına da dokunsun. Tanı koydurucu ifade, sonuç vaadi ve vaka örneği kullanma. 'Bir uzmanla konuş', 'destek al' gibi "
       "uzmana yönlendiren cümleler yazma.")

if MODE == "konu":
    old = [i["title"].replace("Metin: ", "") for i in issues() if i["title"].startswith("Metin: ")]
    old.append("Gaslighting nedir?")
    answer = claude(f"{KIM}\n20 video konusu öner. Şunları tekrarlama: {old}\n"
                    "Cevabı <cikti></cikti> içinde ver; her satır '- [ ] Konu' biçiminde olsun, başka bir şey yazma.")
    github("issues", {"title": f"Konu listesi {dt.date.today()}",
                      "body": "İstediğiniz konuların kutusunu işaretleyin (en fazla 10).\n\n" + answer})
    print("Konu listesi Issues sekmesine eklendi")

elif MODE == "temizle":
    pattern = re.compile(r"uzman(a|la|dan)\b|psikolo(ğa|gla|ga|gdan)|terapist|destek al", re.I)
    for i in issues():
        if not (i["title"].startswith("Metin: ") and i["state"] == "open"):
            continue
        body = i["body"].replace("\r\n", "\n")
        head, mark, tail = body.partition("## Kaynaklar")
        lines = []
        for line in head.split("\n"):
            parts = re.split(r"(?<=[.?!…])\s+", line)
            kept = [x for x in parts if not pattern.search(x)]
            if kept or not line:
                lines.append(" ".join(kept))
        head = re.sub(r"\n{3,}", "\n\n", "\n".join(lines))
        script = head.split("## Açıklama")[0].split("## Metin")[-1]
        count = sum(c.isalpha() for c in script)
        head = re.sub(r"Harf sayısı: \d+", f"Harf sayısı: {count}", head)
        github(f"issues/{i['number']}", {"body": head + mark + tail}, "PATCH")
        print(count, "harf -", i["title"])

else:
    if MODE == "kaynak":
        todo = {i["title"][len("Metin: "):]: i["number"] for i in issues()
                if i["title"].startswith("Metin: ") and i["state"] == "open"}
    lists = [i for i in issues() if i["title"].startswith("Konu listesi") and i["state"] == "open"]
    if MODE == "metin" and not lists:
        raise SystemExit("HATA: Acik konu listesi yok. Once 'konu' adimini calistirin.")
    topics = list(todo) if MODE == "kaynak" else re.findall(r"- \[[xX]\] (.+)", lists[0]["body"])[:10]
    if not topics:
        raise SystemExit("HATA: Listede isaretli konu yok")
    have = {i["title"] for i in issues()}
    for topic in (t.strip() for t in topics):
        if MODE == "metin" and f"Metin: {topic}" in have:
            continue
        prompt = (f"{KIM}\nKonu: {topic}\nÖnce web araması yap ve güvenilir kaynak bul. Sonra Türkçe, 'sen' diliyle, "
                  "günlük bir örnekle başlayan bir video metni yaz. Metin 600-750 HARF olsun. Altyazıda renklenecek "
                  "birkaç anahtar kelimeyi *yıldız* içine al. Kaynak olarak YALNIZCA akademik (hakemli dergi, PubMed, "
                  "üniversite) ve kurumsal (WHO, APA, NHS, resmi meslek kuruluşu) kaynak kullan; blog, haber, özel klinik, "
                  "hastane tanıtım yazısı ve kişisel site YASAK. Yalnızca aramada gerçekten gördüğün sayfaları "
                  "bağlantısıyla yaz ve metindeki her iddia bu kaynaklara dayansın. Cevabı şu biçimde ver:\n<cikti>\n## Metin\n...\n\n## Açıklama\n"
                  "(Instagram açıklaması, sonunda 'Bu paylaşım bilgilendirme amaçlıdır; tanı veya terapi yerine "
                  "geçmez.' ve etiketler)\n\n## Kaynaklar\n...\n</cikti>")
        for _ in range(3):
            answer = claude(prompt, search=True)
            script = answer.split("## Açıklama")[0].replace("## Metin", "")
            count = sum(c.isalpha() for c in script)
            if 600 <= count <= 750:
                break
            prompt += f"\nÖnceki deneme {count} harfti; 600-750 aralığında yaz."
        path = f"issues/{todo[topic]}" if MODE == "kaynak" else "issues"
        github(path, method="PATCH" if MODE == "kaynak" else None, body={"title": f"Metin: {topic}",
                          "body": f"Harf sayısı: {count}\n\n{answer}\n\n---\nKaynakları açıp kontrol edin. Düzeltmek için "
                                  "kalem simgesini kullanın. Onaylıyorsanız alta yalnızca **onay** yazın."})
        print("Metin hazir:", topic)
    if MODE == "metin":
        github(f"issues/{lists[0]['number']}", {"state": "closed"}, "PATCH")
