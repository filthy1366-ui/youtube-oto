import os
import re
import json
import math
import time
import wave
import array
import random
import asyncio
import subprocess
import requests

GEMINI_KEY = os.environ.get("GEMINI_API_KEY", "")
PIXABAY_KEY = os.environ.get("PIXABAY_API_KEY", "")
KANAL = os.environ.get("HEDEF_KANAL", "1")
# Gizem nişi yalnızca bu kanalda yayınlanır (aynı içeriğin birden fazla kanala gitmesi YPP riski)
GIZEM_KANALI = os.environ.get("GIZEM_KANALI", "1")
MANUEL_TEST = os.environ.get("GITHUB_EVENT_NAME", "") == "workflow_dispatch"
SENTETIK_BEYAN = os.environ.get("SENTETIK_BEYAN", "true").lower() == "true"

MODELLER = ["gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-3.5-flash",
            "gemini-flash-latest", "gemini-2.5-flash-lite"]
# Doğal anlatım sesleri; biri çalışmazsa sıradaki denenir
SESLER = ["en-US-AndrewMultilingualNeural", "en-US-BrianMultilingualNeural", "en-US-ChristopherNeural"]
GECMIS_DOSYASI = "gecmis.txt"
KANCA_TARZLARI = [
    "open on the strangest physical clue",
    "open on the exact moment someone or something was last seen",
    "open on the detail investigators could not explain",
    "open on what searchers found when they arrived",
]
HTTP_BASLIK = {"User-Agent": "MysteryShortsBot/2.0 (YouTube Shorts generator)"}
W, H, FPS = 1080, 1920, 30

# İngilizce Wikipedia madde adları: gerçek, belgelenmiş gizemler ve kayıplar
VAKALAR = [
    "Mary Celeste", "Roanoke Colony", "Flannan Isles Lighthouse", "Amelia Earhart",
    "D. B. Cooper", "Dyatlov Pass incident", "Voynich manuscript", "Percy Fawcett",
    "Louis Le Prince", "Benjamin Bathurst (diplomat)", "MV Joyita", "USS Cyclops (AC-4)",
    "Flight 19", "Ambrose Bierce", "Theodosia Burr Alston", "Princes in the Tower",
    "Man in the Iron Mask", "Sodder children disappearance", "Joseph Force Crater",
    "SS Waratah", "BSAA Star Tiger disappearance", "Disappearance of Frederick Valentich",
    "Glen and Bessie Hyde", "Ludwig Leichhardt", "Jean-François de Galaup, comte de Lapérouse",
    "HMS Atalanta (1844)", "Carroll A. Deering", "Arthur Cravan", "Everett Ruess",
    "Michael Rockefeller", "Jim Thompson (designer)", "Barbara Newhall Follett",
    "Dorothy Arnold", "Joshua Slocum", "Lost Army of Cambyses", "Beale ciphers",
    "Rongorongo", "Phaistos Disc", "Owain Glyndŵr", "Kaspar Hauser",
]

YASAK_GIRIS = ("in this video", "in today", "hello", "hi ", "hey", "welcome", "what's up",
               "today we", "today,", "have you ever", "did you know", "let me tell")

# Pixabay dolgu görselleri (atıf gerektirmez)
ATMOSFER_SORGULARI = [
    "old map", "antique compass", "foggy sea", "lighthouse storm", "old letter candle",
    "dark forest fog", "vintage books", "shipwreck", "old castle night", "ancient ruins",
    "misty mountains", "old lantern",
]
MODERN_ETIKETLER = {
    "phone", "smartphone", "laptop", "computer", "car", "office", "business", "selfie",
    "fashion", "model", "city", "skyscraper", "drone", "technology", "wedding", "baby",
    "food", "neon", "cartoon", "3d", "render",
}


def url_temizle(metin):
    return re.sub(r"(https?://|www\.)\S+", "", metin).strip()


def istek(url, deneme=3, **kw):
    kw.setdefault("timeout", 30)
    kw.setdefault("headers", HTTP_BASLIK)
    for i in range(deneme):
        try:
            r = requests.get(url, **kw)
            r.raise_for_status()
            return r
        except requests.RequestException as e:
            if i == deneme - 1:
                # Hata metnindeki API anahtarını loga yazma
                raise RuntimeError(re.sub(r"key=[^&\s]+", "key=***", str(e))) from None
            time.sleep(4 * (i + 1))


def wiki(params):
    params = {**params, "format": "json", "formatversion": 2}
    return istek("https://en.wikipedia.org/w/api.php", params=params).json()


# ---------------- KONU VE SENARYO ----------------

def youtube_istemcisi(kanal_no):
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    creds = Credentials(
        None,
        refresh_token=os.environ[f"YT{kanal_no}_REFRESH_TOKEN"],
        token_uri="https://oauth2.googleapis.com/token",
        client_id=os.environ["YT_CLIENT_ID"],
        client_secret=os.environ["YT_CLIENT_SECRET"],
    )
    return build("youtube", "v3", credentials=creds)


def yayinlanan_metinler(youtube):
    """Kanaldaki son 200 videonun başlık+açıklamasını döndürür (tekrar önleme)."""
    try:
        kanal = youtube.channels().list(part="contentDetails", mine=True).execute()
        liste_id = kanal["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
        metinler, sayfa = [], None
        for _ in range(20):
            r = youtube.playlistItems().list(
                part="snippet", playlistId=liste_id, maxResults=50, pageToken=sayfa).execute()
            metinler += [f'{v["snippet"]["title"]} {v["snippet"]["description"]}' for v in r.get("items", [])]
            sayfa = r.get("nextPageToken")
            if not sayfa:
                break
        return " ".join(metinler).lower()
    except Exception as e:
        print(f"UYARI: Eski videolar okunamadı, tekrar kontrolü yapılamıyor: {e}")
        return ""


def vaka_adi(madde):
    ad = re.sub(r"\s*\(.*?\)", "", madde)
    return ad.replace("Disappearance of ", "").replace(" disappearance", "").strip()


def basari_ozeti(youtube):
    """En çok ve en az izlenen başlıkları döndürür; yeterli veri yoksa boş."""
    try:
        kanal = youtube.channels().list(part="contentDetails", mine=True).execute()
        liste_id = kanal["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
        r = youtube.playlistItems().list(part="contentDetails", playlistId=liste_id, maxResults=50).execute()
        idler = ",".join(v["contentDetails"]["videoId"] for v in r.get("items", []))
        videolar = youtube.videos().list(part="snippet,statistics", id=idler).execute().get("items", [])
        # Yalnızca bu botun gizem videoları ve en az 3 günlük olanlar karşılaştırılır
        sinir = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 3 * 86400))
        puanli = sorted(
            ((int(v["statistics"].get("viewCount", 0)), v["snippet"]["title"]) for v in videolar
             if "Case file:" in v["snippet"]["description"] and v["snippet"]["publishedAt"] < sinir),
            reverse=True)
        if len(puanli) < 10:
            return ""
        iyi = "; ".join(t for _, t in puanli[:5])
        zayif = "; ".join(t for _, t in puanli[-5:])
        return (f"\nAudience data from this channel. Most viewed titles: {iyi}. Least viewed: {zayif}. "
                "Lean toward the style of the most viewed for title and hook, without clickbait or new facts.")
    except Exception as e:
        print(f"Performans verisi okunamadı: {e}")
        return ""


def gecmis_oku():
    try:
        with open(GECMIS_DOSYASI, encoding="utf-8") as f:
            return "".join(f"case file: {x.strip()}\n" for x in f if x.strip()).lower()
    except FileNotFoundError:
        return ""


def kullanildi_mi(madde, gecmis):
    return re.search(rf"case file: {re.escape(vaka_adi(madde).lower())}(?!\w)", gecmis) is not None


def yeni_vakalar_bul(gecmis):
    """Sabit liste bitince Gemini'den yeni Wikipedia maddeleri ister."""
    from google import genai
    client = genai.Client(api_key=GEMINI_KEY)
    kullanilan = sorted(set(re.findall(r"case file: ([^\n#]+)", gecmis)))
    veri = gemini_json(client, f"""List 40 exact English Wikipedia article titles about REAL, still unsolved
historical mysteries or disappearances from before 1980. Include lesser-known ones from all continents and eras.
No recent crimes, no child abuse, no graphic murders, no hoaxes or fiction, no list articles.
Do not include: {', '.join(kullanilan)}
Return JSON: {{"titles": ["..."]}}""")
    adaylar = [t for t in veri.get("titles", []) if isinstance(t, str) and not kullanildi_mi(t, gecmis)]
    random.shuffle(adaylar)
    return adaylar


def vaka_adaylari(gecmis):
    kalan = [v for v in VAKALAR if not kullanildi_mi(v, gecmis)]
    random.shuffle(kalan)
    yield from kalan
    for _ in range(3):
        yield from yeni_vakalar_bul(gecmis)


def gecmise_yaz(madde, video_id):
    """Kullanılan vakayı kaydeder ve repoya commit eder (60 gün hareketsizlik önlemi). Koda dokunmaz."""
    with open(GECMIS_DOSYASI, "a", encoding="utf-8") as f:
        f.write(vaka_adi(madde) + "\n")
    # Takip raporu: telefondan açıp son yüklemeler görülebilir
    with open("rapor.txt", "a", encoding="utf-8") as f:
        f.write(f"{time.strftime('%Y-%m-%d %H:%M', time.gmtime())} UTC | {vaka_adi(madde)} | "
                f"https://youtu.be/{video_id}\n")
    if os.environ.get("GITHUB_ACTIONS") != "true":
        return
    git = ["git", "-c", "user.name=shorts-bot", "-c", "user.email=shorts-bot@users.noreply.github.com"]
    try:
        subprocess.run(git + ["add", GECMIS_DOSYASI, "rapor.txt"], check=True)
        subprocess.run(git + ["commit", "-m", f"history: {vaka_adi(madde)}"], check=True)
        for _ in range(3):
            subprocess.run(git + ["pull", "--rebase", "--autostash"])
            if subprocess.run(git + ["push"]).returncode == 0:
                return
            time.sleep(10)
        raise RuntimeError("git push başarısız")
    except Exception as e:
        print(f"::warning::gecmis.txt kaydedilemedi (workflow'da 'contents: write' var mı?): {e}")


def kaynak_getir(madde):
    r = wiki({"action": "query", "prop": "extracts", "explaintext": 1, "redirects": 1, "titles": madde})
    metin = r["query"]["pages"][0].get("extract", "")
    if len(metin) < 800:
        raise RuntimeError(f"'{madde}' için yeterli kaynak bulunamadı.")
    return metin[:14000]


def gemini_json(client, prompt):
    for deneme in range(6):
        model = MODELLER[deneme % len(MODELLER)]
        try:
            r = client.models.generate_content(
                model=model, contents=prompt,
                config={"response_mime_type": "application/json"})
            return json.loads(r.text)
        except Exception as e:
            print(f"Gemini denemesi {deneme + 1} ({model}) başarısız: {e}")
            time.sleep(8)
    raise RuntimeError("Gemini modellerinden yanıt alınamadı.")


def senaryo_gecerli_mi(v):
    try:
        metin = v["script"].strip()
        ilk = re.split(r"(?<=[.!?])\s+", metin)[0]
        return (75 <= len(metin.split()) <= 110
                and len(ilk.split()) <= 12
                and not ilk.lower().startswith(YASAK_GIRIS)
                and all(isinstance(v[k], str) and v[k].strip() for k in ("title", "summary", "banner", "comment")))
    except (KeyError, TypeError, AttributeError):
        return False


def metin_ve_meta_uret(madde, kaynak, ipucu=""):
    from google import genai
    client = genai.Client(api_key=GEMINI_KEY)
    prompt = f"""You write scripts for a documentary YouTube Shorts channel about TRUE unsolved historical mysteries and disappearances.
Subject: {madde}
Use ONLY facts found in the SOURCE below. Never invent quotes, numbers, dates, evidence or theories.
Script rules:
- For "title", privately brainstorm 5 options and return only the most curiosity-driving accurate one.
- Hook style for this video: {random.choice(KANCA_TARZLARI)}.
- Sound like a calm, gripping human storyteller: contractions, varied sentence length, natural pauses with commas and periods.
- The last line should connect back to the opening so the video loops well.
- 80 to 100 spoken English words, plain text only (no emojis, brackets or stage directions).
- The FIRST sentence is the single most shocking verified fact of the case, max 12 words. No greeting, no "In this video", no "Did you know".
- Short sentences. Open a question early and pay it off late. Include what is known, the strangest clue, and why it remains unresolved.
- Clearly label theories as theories. No gore.
- End with one specific question about this case.
Return JSON with string keys:
"script", "title" (4-8 words, curious but accurate, no hashtags), "summary" (2 sentences, no links),
"banner" (2-4 words), "comment" (a question inviting viewers to share their theory),
"keywords" (array of 15 search phrases specific to this case).
{ipucu}
SOURCE:
{kaynak}"""

    for _ in range(3):
        veri = gemini_json(client, prompt)
        if not senaryo_gecerli_mi(veri):
            print("Senaryo kurallara uymadı, yeniden üretiliyor.")
            continue
        kontrol = gemini_json(client, f"""Fact-check the TEXT against the SOURCE. Return JSON {{"ok": true|false, "problems": "..."}}.
ok is false if any claim is unsupported or contradicts the source, if the mystery has been conclusively solved,
if it is fiction or a hoax, or if the events happened after 1979.
TEXT: {veri['title']} | {veri['summary']} | {veri['script']}
SOURCE:
{kaynak}""")
        if kontrol.get("ok") is True:
            return veri
        print(f"Doğruluk kontrolü reddetti: {kontrol.get('problems')}")
    raise RuntimeError("Doğrulanmış senaryo üretilemedi; video yayınlanmadı.")


# ---------------- SES VE ALTYAZI ----------------

def sure_olc(dosya):
    return float(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", dosya]).decode().strip())


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *args], check=True)


async def seslendir(metin, ses):
    import edge_tts
    # edge-tts 7.x varsayılanı SentenceBoundary: kelime senkronu için açıkça istenmeli
    communicate = edge_tts.Communicate(metin, ses, rate="+3%", pitch="-2Hz", boundary="WordBoundary")
    kelimeler = []
    with open("ham_ses.mp3", "wb") as f:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                bas = chunk["offset"] / 10_000_000
                kelimeler.append((bas, bas + chunk["duration"] / 10_000_000, chunk["text"]))
    if not kelimeler:
        raise RuntimeError("TTS kelime zamanı döndürmedi.")
    ffmpeg("-i", "ham_ses.mp3", "-af",
           "highpass=f=85,acompressor=threshold=-18dB:ratio=3:attack=5:release=50,"
           "loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000", "ses.wav")
    return kelimeler


def seslendir_dene(metin):
    for ses in SESLER:
        for _ in range(2):
            try:
                return asyncio.run(seslendir(metin, ses))
            except Exception as e:
                print(f"TTS başarısız ({ses}): {e}")
                time.sleep(5)
    raise RuntimeError("Hiçbir TTS sesi çalışmadı.")


def ass_zaman(saniye):
    cs = int(round(saniye * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def ass_temizle(metin):
    return re.sub(r"[^\w\s'’\-?!]", "", metin).upper().strip()


def kelimeleri_grupla(metin, kelimeler):
    """En fazla 3 kelime; noktalama ve uzun satırda böl."""
    gruplar, grup, imlec = [], [], 0
    for bas, bit, kelime in kelimeler:
        yer = metin.find(kelime, imlec)
        cumle_sonu = False
        if yer >= 0:
            imlec = yer + len(kelime)
            cumle_sonu = metin[imlec:imlec + 1] in (".", ",", "?", "!", ";", ":")
        if grup and len(" ".join([g[2] for g in grup] + [kelime])) > 18:
            gruplar.append(grup)
            grup = []
        grup.append((bas, bit, kelime))
        if len(grup) == 3 or cumle_sonu:
            gruplar.append(grup)
            grup = []
    if grup:
        gruplar.append(grup)
    return gruplar


def altyazi_olustur(metin, kelimeler, banner, toplam):
    baslik = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Sub,DejaVu Sans,92,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,9,3,5,60,60,0,1
Style: Banner,DejaVu Sans,52,&H0000D7FF,&H0000D7FF,&H00000000,&H80000000,-1,0,0,0,100,100,2,0,1,6,2,8,60,60,240,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 1,0:00:00.00,0:00:02.50,Banner,,0,0,0,,{ass_temizle(banner)[:28]}
"""
    gruplar = kelimeleri_grupla(metin, kelimeler)
    olaylar = []
    for g_idx, grup in enumerate(gruplar):
        sonraki = gruplar[g_idx + 1][0][0] if g_idx + 1 < len(gruplar) else toplam
        for k_idx, (bas, _, _) in enumerate(grup):
            bit = grup[k_idx + 1][0] if k_idx + 1 < len(grup) else min(sonraki, grup[-1][1] + 0.4)
            parcalar = []
            for i, (_, _, kelime) in enumerate(grup):
                s = ass_temizle(kelime)
                parcalar.append(f"{{\\c&H00FFFF&}}{s}{{\\r}}" if i == k_idx else s)
            uzunluk = len(" ".join(g[2] for g in grup))
            boyut = f"\\fs{int(92 * 16 / uzunluk)}" if uzunluk > 16 else ""
            olaylar.append(
                f"Dialogue: 0,{ass_zaman(bas)},{ass_zaman(max(bit, bas + 0.08))},Sub,,0,0,0,,"
                f"{{\\pos({W // 2},1130){boyut}}}" + ("{\\fad(60,0)}" if k_idx == 0 else "") + f"{' '.join(parcalar)}")
    srt = lambda t: ass_zaman(t).replace(".", ",").zfill(11) + "0"
    with open("altyazi.srt", "w", encoding="utf-8") as f:
        for i, g in enumerate(gruplar):
            son = gruplar[i + 1][0][0] if i + 1 < len(gruplar) else toplam
            f.write(f"{i + 1}\n{srt(g[0][0])} --> {srt(min(son, g[-1][1] + 0.4))}\n{' '.join(k[2] for k in g)}\n\n")
    with open("altyazi.ass", "w", encoding="utf-8") as f:
        f.write(baslik + "\n".join(olaylar) + "\n")


# ---------------- GÖRSELLER ----------------

def wiki_gorselleri(madde):
    """Maddedeki yalnızca Public Domain / CC0 görseller (atıf linki gerektirmez)."""
    r = wiki({"action": "query", "generator": "images", "gimlimit": 50, "redirects": 1, "titles": madde,
              "prop": "imageinfo", "iiprop": "url|mime|size|extmetadata", "iiurlwidth": 1600})
    urller = []
    for sayfa in r.get("query", {}).get("pages", []):
        ad = sayfa.get("title", "").lower()
        if re.search(r"logo|icon|flag|map of the world|locator|signature|body|bodies|corpse|dead|autopsy|grave|remains", ad):
            continue
        for bilgi in sayfa.get("imageinfo", []):
            meta = bilgi.get("extmetadata", {})
            lisans = meta.get("LicenseShortName", {}).get("value", "").lower()
            if (bilgi.get("mime") in ("image/jpeg", "image/png")
                    and min(bilgi.get("width", 0), bilgi.get("height", 0)) >= 500
                    and lisans.startswith(("public domain", "cc0", "pd"))):
                urller.append(bilgi.get("thumburl") or bilgi["url"])
    return urller


def pixabay_gorselleri(adet):
    urller = []
    for sorgu in random.sample(ATMOSFER_SORGULARI, len(ATMOSFER_SORGULARI)):
        hits = istek("https://pixabay.com/api/", params={
            "key": PIXABAY_KEY, "q": sorgu, "image_type": "photo",
            "safesearch": "true", "per_page": 30, "min_width": 1000}).json().get("hits", [])
        uygun = [h["largeImageURL"] for h in hits
                 if not MODERN_ETIKETLER & set(re.findall(r"\w+", h.get("tags", "").lower()))
                 and h["largeImageURL"] not in urller]
        urller += random.sample(uygun, min(2, len(uygun)))
        if len(urller) >= adet:
            break
    return urller


def gorselleri_indir(madde, adet):
    try:
        arsiv = wiki_gorselleri(madde)
    except Exception as e:
        print(f"Arşiv görselleri alınamadı: {e}")
        arsiv = []
    random.shuffle(arsiv)
    adaylar = arsiv[:adet]
    adaylar += pixabay_gorselleri(max(adet - len(adaylar), 6))
    dosyalar = []
    for url in adaylar:
        ad = f"gorsel_{len(dosyalar)}.img"
        try:
            with open(ad, "wb") as f:
                f.write(istek(url).content)
            # Bozuk dosyayı şimdi yakala
            ffmpeg("-i", ad, "-frames:v", "1", "-f", "null", "-")
            dosyalar.append(ad)
        except Exception as e:
            print(f"Görsel atlandı: {e}")
        if len(dosyalar) >= adet:
            break
    if len(dosyalar) < 6:
        raise RuntimeError("Yeterli görsel bulunamadı.")
    return dosyalar


def sahne_plani(toplam):
    """İlk 10 sn: 2'şer saniye. Sonrası: en fazla 3 saniye."""
    bas_kisim = min(toplam, 10.0)
    n = math.ceil(bas_kisim / 2.0 - 1e-9)
    sureler = [bas_kisim / n] * n
    kalan = toplam - bas_kisim
    if 0.01 < kalan < 1.0:
        sureler[-1] += kalan  # çok kısa "flaş" sahne oluşmasın
    elif kalan >= 1.0:
        m = math.ceil(kalan / 2.9)
        sureler += [kalan / m] * m
    return sureler


def klipleri_olustur(gorseller, sureler):
    klipler, onceki_kare, t = [], 0, 0.0
    for i, sure in enumerate(sureler):
        t += sure
        kare = max(1, round(t * FPS) - onceki_kare)
        onceki_kare += kare
        adim = 0.12 / kare
        zoom = f"1+{adim:.6f}*on" if i % 2 == 0 else f"1.12-{adim:.6f}*on"
        vf = (f"scale=1620:2880:force_original_aspect_ratio=increase,crop=1620:2880,"
              f"zoompan=z='{zoom}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={kare}:s={W}x{H}:fps={FPS},"
              f"eq=contrast=1.1:brightness=-0.04:saturation=0.75,"
              f"colorbalance=rs=-0.04:bs=0.05,vignette=PI/4.5,setsar=1,format=yuv420p")
        ad = f"klip_{i}.mp4"
        # Aynı görsel tekrar gerekirse zoom yönü değiştiği için farklı kadraj oluşur
        ffmpeg("-i", gorseller[i % len(gorseller)], "-vf", vf, "-frames:v", str(kare),
               "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", ad)
        klipler.append(ad)
    with open("liste.txt", "w") as f:
        f.writelines(f"file '{k}'\n" for k in klipler)
    ffmpeg("-f", "concat", "-safe", "0", "-i", "liste.txt", "-c", "copy", "arka_plan.mp4")


# ---------------- SES TASARIMI VE MONTAJ ----------------

def ambiyans_ve_efekt_uret(toplam, gecisler, sr=48000):
    """Telifsiz, kod ile üretilen drone ambiyansı (-28 dBFS RMS) + whoosh/bas vuruşu."""
    n = int(toplam * sr)
    drone = array.array("d", bytes(8 * n))
    ton = random.choice([0.89, 1.0, 1.06, 1.12])  # her videoda farklı ambiyans tonu
    frekanslar = tuple(f * ton for f in (55.0, 65.41, 82.41, 110.3))
    for i in range(n):
        t = i / sr
        nefes = 0.7 + 0.3 * math.sin(2 * math.pi * 0.08 * t)
        drone[i] = nefes * sum(math.sin(2 * math.pi * f * t) for f in frekanslar)
    rms = math.sqrt(sum(x * x for x in drone) / n)
    olcek = 10 ** (-28 / 20) / rms
    ses = array.array("d", (x * olcek for x in drone))

    for idx, an in enumerate(gecisler):
        bas = int((an - 0.18) * sr)
        onceki = 0.0
        for j in range(int(0.36 * sr)):  # whoosh: yumuşatılmış gürültü
            k = bas + j
            if 0 <= k < n:
                zarf = math.sin(math.pi * j / (0.36 * sr)) ** 2
                onceki += 0.12 * (random.uniform(-1, 1) - onceki)
                ses[k] += 0.22 * zarf * onceki
        if idx % 3 == 0:  # her üç geçişte bir düşük bas vuruşu
            for j in range(int(0.45 * sr)):
                k = int(an * sr) + j
                if 0 <= k < n:
                    t = j / sr
                    ses[k] += 0.16 * math.exp(-7 * t) * min(1, t * 200) * math.sin(2 * math.pi * 52 * t)

    pcm = array.array("h", (int(max(-1, min(1, x)) * 32767) for x in ses))
    with wave.open("ambiyans.wav", "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(sr)
        f.writeframes(pcm.tobytes())


def video_birlestir(toplam):
    filtre = (
        f"[0:v]ass=altyazi.ass[alt];"
        f"color=c=0xD4A017:s={W}x10:d={toplam:.3f}:r={FPS}[bar];"
        f"[alt][bar]overlay=x='-W+W*t/{toplam:.3f}':y=H-10:shortest=1[v];"
        f"[1:a]apad[ses];"
        f"[ses][2:a]amix=inputs=2:duration=shortest:normalize=0,"
        f"loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[a]"
    )
    ffmpeg("-i", "arka_plan.mp4", "-i", "ses.wav", "-i", "ambiyans.wav",
           "-filter_complex", filtre, "-map", "[v]", "-map", "[a]",
           "-t", f"{toplam:.3f}", "-c:v", "libx264", "-preset", "fast", "-crf", "20",
           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
           "-movflags", "+faststart", "cikti.mp4")


# ---------------- METADATA VE YÜKLEME ----------------

def metadata_hazirla(madde, veri):
    ad = vaka_adi(madde)
    temiz = lambda x: re.sub(r"#\w+|[<>]", "", url_temizle(str(x))).strip()
    baslik = f"{temiz(veri['title'])[:85]} #shorts"
    vaka_etiketi = "#" + re.sub(r"\W", "", ad.title())
    hashtagler = " ".join([vaka_etiketi, "#UnsolvedMysteries", "#Mystery", "#History", "#Disappearance",
                           "#UnsolvedCase", "#HistoryFacts", "#Documentary", "#TrueStory", "#Shorts"])
    # "Case file:" satırı tekrar kontrolünde kullanılır, silmeyin
    aciklama = f"{temiz(veri['summary'])}\n\nCase file: {ad}\n\n{hashtagler}"
    # YouTube etiket sınırı toplam 500 karakter: alakalı etiketlerle sonuna kadar doldur
    ek = veri.get("keywords") if isinstance(veri.get("keywords"), list) else []
    havuz = [ad, f"{ad} mystery", *ek, "unsolved mysteries", "historical mysteries", "mysterious disappearances",
             "true mystery", "history documentary", "unexplained events", "cold case history", "history shorts"]
    etiketler, uzunluk = [], 0
    for e in havuz:
        e = temiz(e).replace(",", " ")[:60]
        maliyet = len(e) + 3
        if e and e.lower() not in [x.lower() for x in etiketler] and uzunluk + maliyet <= 480:
            etiketler.append(e)
            uzunluk += maliyet
    return baslik, aciklama, etiketler


def youtube_yukle(youtube, baslik, aciklama, etiketler, yorum):
    from googleapiclient.http import MediaFileUpload
    body = {
        "snippet": {"title": baslik, "description": aciklama, "tags": etiketler,
                    "categoryId": "27", "defaultLanguage": "en", "defaultAudioLanguage": "en"},
        "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False,
                   "containsSyntheticMedia": SENTETIK_BEYAN},
    }
    media = MediaFileUpload("cikti.mp4", mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True)
    req = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
    response = None
    while response is None:
        _, response = req.next_chunk(num_retries=5)
    print(f"YouTube'a yüklendi. Video ID: {response['id']}")
    try:
        time.sleep(5)
        youtube.commentThreads().insert(part="snippet", body={"snippet": {
            "videoId": response["id"],
            "topLevelComment": {"snippet": {"textOriginal": url_temizle(yorum)}}}}).execute()
    except Exception as e:
        print(f"Yorum adımı atlandı: {e}")
    return response["id"]


def altyazi_ve_liste_ekle(youtube, video_id):
    """İsteğe bağlı: başarısız olursa yayın etkilenmez."""
    from googleapiclient.http import MediaFileUpload
    try:
        youtube.captions().insert(
            part="snippet",
            body={"snippet": {"videoId": video_id, "language": "en", "name": "English"}},
            media_body=MediaFileUpload("altyazi.srt", mimetype="application/octet-stream")).execute()
    except Exception as e:
        print(f"Altyazı dosyası eklenemedi: {e}")
    try:
        ad = "Unsolved Mysteries & Disappearances"
        listeler = youtube.playlists().list(part="snippet", mine=True, maxResults=50).execute()
        liste_id = next((x["id"] for x in listeler.get("items", []) if x["snippet"]["title"] == ad), None)
        if not liste_id:
            liste_id = youtube.playlists().insert(part="snippet,status", body={
                "snippet": {"title": ad, "description": "True unsolved cases from history."},
                "status": {"privacyStatus": "public"}}).execute()["id"]
        youtube.playlistItems().insert(part="snippet", body={"snippet": {
            "playlistId": liste_id, "resourceId": {"kind": "youtube#video", "videoId": video_id}}}).execute()
    except Exception as e:
        print(f"Oynatma listesine eklenemedi: {e}")


def dailymotion_yukle(baslik, aciklama, etiketler):
    kimlik = [os.environ.get(k) for k in ("DM_API_KEY", "DM_API_SECRET", "DM_USERNAME", "DM_PASSWORD")]
    if not all(kimlik):
        print("Dailymotion Secrets eksik, bu adım atlandı.")
        return
    try:
        token = requests.post("https://api.dailymotion.com/oauth/token", data={
            "grant_type": "password", "client_id": kimlik[0], "client_secret": kimlik[1],
            "username": kimlik[2], "password": kimlik[3], "scope": "manage_videos"},
            timeout=30).json().get("access_token")
        if not token:
            print("Dailymotion token alınamadı.")
            return
        headers = {"Authorization": f"Bearer {token}"}
        upload_url = requests.get("https://api.dailymotion.com/file/upload",
                                  headers=headers, timeout=30).json()["upload_url"]
        with open("cikti.mp4", "rb") as f:
            file_url = requests.post(upload_url, files={"file": f}, timeout=600).json()["url"]
        res = requests.post("https://api.dailymotion.com/me/videos", headers=headers, data={
            "url": file_url, "title": re.sub(r"#\w+", "", baslik).strip()[:250],
            "description": aciklama, "tags": ",".join(etiketler[:10]), "channel": "school",
            "published": "true", "is_created_for_kids": "false"}, timeout=60).json()
        print(f"Dailymotion sonucu: {res.get('id') or res}")
    except Exception as e:
        print(f"Dailymotion hatası (YouTube etkilenmedi): {e}")


def main():
    if KANAL != GIZEM_KANALI:
        print(f"Kanal {KANAL} gizem kanalı değil (GIZEM_KANALI={GIZEM_KANALI}); yayın yapılmadı.")
        return
    if not MANUEL_TEST:
        bekleme = random.randint(45, 600)
        print(f"Zamanlama gecikmesi: {bekleme} sn")
        time.sleep(bekleme)

    youtube = youtube_istemcisi(KANAL)
    gecmis = yayinlanan_metinler(youtube) + "\n" + gecmis_oku()

    ipucu = basari_ozeti(youtube)

    # Bir vaka sorun çıkarırsa (kaynak, doğruluk, görsel, ses) sıradakine geç
    hata_sayisi = 0
    for madde in vaka_adaylari(gecmis):
        try:
            print(f"Seçilen vaka: {madde}")
            veri = video_uret(madde, ipucu)
            break
        except Exception as e:
            print(f"'{madde}' atlandı: {e}")
            hata_sayisi += 1
            if hata_sayisi >= 6:
                raise RuntimeError("6 vaka üst üste başarısız oldu; API anahtarlarını/kotaları kontrol edin.")
            time.sleep(20)
    else:
        raise RuntimeError("Yeni vaka bulunamadı.")

    baslik, aciklama, etiketler = metadata_hazirla(madde, veri)
    video_id = youtube_yukle(youtube, baslik, aciklama, etiketler, veri["comment"])
    gecmise_yaz(madde, video_id)
    altyazi_ve_liste_ekle(youtube, video_id)
    dailymotion_yukle(baslik, aciklama, etiketler)


def video_uret(madde, ipucu=""):
    veri = metin_ve_meta_uret(madde, kaynak_getir(madde), ipucu)
    konusma = url_temizle(veri["script"])
    kelimeler = seslendir_dene(konusma)
    toplam = sure_olc("ses.wav") + 0.3
    sureler = sahne_plani(toplam)
    klipleri_olustur(gorselleri_indir(madde, len(sureler)), sureler)
    altyazi_olustur(konusma, kelimeler, veri["banner"], toplam)
    ambiyans_ve_efekt_uret(toplam, [sum(sureler[:i]) for i in range(1, len(sureler))])
    video_birlestir(toplam)
    return veri


if __name__ == "__main__":
    main()

# KOD_BITTI
