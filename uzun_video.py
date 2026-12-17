import os
import re
import time
import random
import asyncio
import subprocess
import requests
import edge_tts
from PIL import Image, ImageDraw, ImageFont, ImageEnhance
from google import genai
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

GEMINI_KEY = os.environ["GEMINI_API_KEY"]
PIXABAY_KEY = os.environ["PIXABAY_API_KEY"]
CLIENT_ID = os.environ["YT_CLIENT_ID"]
CLIENT_SECRET = os.environ["YT_CLIENT_SECRET"]
KANAL = os.environ.get("HEDEF_KANAL", "1")
MANUEL_TEST = os.environ.get("GITHUB_EVENT_NAME", "") == "workflow_dispatch"
GECMIS_DOSYA = f"uzun_gecmis_{KANAL}.txt"

client = genai.Client(api_key=GEMINI_KEY)

def gecmis_oku():
    if os.path.exists(GECMIS_DOSYA):
        with open(GECMIS_DOSYA, "r", encoding="utf-8") as f:
            return [s.strip() for s in f.readlines() if s.strip()]
    return []

def gecmis_yaz(baslik):
    gecmis = gecmis_oku()
    gecmis.append(baslik)
    with open(GECMIS_DOSYA, "w", encoding="utf-8") as f:
        f.write("\n".join(gecmis[-100:]) + "\n")

def ass_zaman(saniye):
    saat = int(saniye // 3600)
    dakika = int((saniye % 3600) // 60)
    sn = int(saniye % 60)
    cs = int((saniye % 1) * 100)
    return f"{saat}:{dakika:02d}:{sn:02d}.{cs:02d}"

def ass_temizle(metin):
    temiz = re.sub(r"[^\w\s'\-?!:]", "", metin)
    return temiz.replace("{", "").replace("}", "").replace("\\", "").strip()

def uzun_senaryo_uret(kanal_no):
    onceki_konular = gecmis_oku()
    yasakli_liste = ", ".join(onceki_konular[-15:]) if onceki_konular else "None"

    if kanal_no == "1":
        konu_havuzu = [
            "7 Dark Psychology Manipulation Tactics Used On You Every Single Day",
            "5 Unsolved Historical Mysteries That Still Terrify Modern Scientists",
            "6 Stoic Mental Laws That Make You Emotionally Untouchable",
            "5 Terrifying Deep Ocean Discoveries Humanity Was Never Meant To Find",
            "7 Psychological Body Language Secrets That Expose Every Liar Instantly",
            "6 Silent Habits Of High-IQ People That Intimidate Everyone Around Them",
            "5 Banned Psychological Experiments That Revealed The Dark Side Of Humans",
            "7 Ancient Civilizations With Technology Historians Still Cannot Explain"
        ]
        niche = "dark psychology, human behavior, and eerie unsolved mysteries"
    else:
        konu_havuzu = [
            "7 Banned Supercar Engineering Secrets Automakers Hid From The Public",
            "6 Impossible Life Dilemmas That Reveal Your True Personality",
            "5 Secret Futuristic Technologies Already Tested Behind Closed Doors",
            "7 Mind-Bending Science Paradoxes That Break Common Sense",
            "6 Extreme Survival Scenarios Where 99% Make The Fatal Mistake",
            "7 Hidden Features Inside Luxury Cars Only Billionaires Know About",
            "5 Insane Space Discoveries That Proved Everything We Knew Was Wrong",
            "6 Psychological Paradoxes That Force People To Make The Worst Choice"
        ]
        niche = "extreme engineering, mind-blowing science, and impossible dilemmas"

    uygun_konular = [k for k in konu_havuzu if k not in onceki_konular]
    secilen_konu = random.choice(uygun_konular if uygun_konular else konu_havuzu)

    prompt = f"""Write a gripping, high-retention 4.5 to 5.5 minute YouTube documentary script in English about: "{secilen_konu}" (Niche: {niche}).
    Do NOT repeat any of these previously covered titles: {yasakli_liste}.

    Strict Structure & Retention Rules:
    - Total length: 700 to 820 spoken English words.
    - Start with a cinematic 45-second Hook/Intro that creates an OPEN LOOP (tease that the fourth chapter reveals the most shocking truth so viewers stay until the end).
    - Divide the body into exactly 5 distinct chapters. Before each chapter's spoken text, put a marker line formatted strictly as:
      [BOLUM: Short Chapter Title | two word pixabay search query]
      Example: [BOLUM: The Illusion of Control | dark chess]
    - End with a strong Outro including an End-Screen Callout telling viewers to click the video on their screen right now to uncover the next secret.
    - Write ONLY natural, dramatic spoken English sentences between the markers. NO emojis, NO markdown bolding (**), NO stage directions.

    At the very end of your response, add these 4 metadata lines:
    BASLIK: (High-CTR 6-9 word US English YouTube title, NO hashtags)
    THUMBNAIL: (3 UPPERCASE POWER WORDS for the video thumbnail, e.g., THEY HID THIS or 99% FALL FOR THIS)
    ETIKETLER: (12 comma-separated English SEO tags, NO shorts or fyp tags)
    YORUM: (A provocative pinned comment question in English to spark debate)"""

    modeller = ["gemini-3.5-flash", "gemini-3.5-flash-lite", "gemini-2.5-flash-lite"]
    response = None
    for deneme in range(6):
        secilen_model = modeller[deneme % len(modeller)]
        try:
            response = client.models.generate_content(
                model=secilen_model,
                contents=prompt,
            )
            break
        except Exception as e:
            print(f"Deneme {deneme+1} ({secilen_model}) yoğun, bekleniyor: {e}")
            time.sleep(10)

    if response is None:
        raise RuntimeError("Gemini modelleri geçici olarak yoğun.")

    ham_metin = response.text.strip()
    baslik = secilen_konu
    thumb_metni = "THEY HID THIS" if kanal_no == "1" else "IMPOSSIBLE TRUTH"
    etiketler = ["documentary", "facts", "psychology", "explained", "mindblowing", "secrets"]
    yorum = "Which chapter shocked you the most? Drop your thoughts below!"

    govde_satirlari = []
    for satir in ham_metin.splitlines():
        if satir.startswith("BASLIK:"):
            baslik = satir.replace("BASLIK:", "").strip()[:95]
        elif satir.startswith("THUMBNAIL:"):
            thumb_metni = re.sub(r"[^A-Z0-9\s?!%]", "", satir.replace("THUMBNAIL:", "").strip().upper())[:24]
        elif satir.startswith("ETIKETLER:"):
            ham_et = satir.replace("ETIKETLER:", "").strip()
            etiketler = [e.strip() for e in ham_et.split(",") if e.strip() and "short" not in e.lower() and "fyp" not in e.lower()][:12]
        elif satir.startswith("YORUM:"):
            yorum = satir.replace("YORUM:", "").strip()
        else:
            govde_satirlari.append(satir)

    govde = "\n".join(govde_satirlari).strip()
    parcalar = re.split(r"\[BOLUM:\s*(.*?)\]", govde)

    bolumler = []
    giris_metni = parcalar[0].strip()
    if giris_metni:
        varsayilan_sorgu = "dark mystery" if kanal_no == "1" else "futuristic technology"
        bolumler.append(("The Hidden Truth", varsayilan_sorgu, giris_metni))

    for i in range(1, len(parcalar), 2):
        baslik_ve_sorgu = parcalar[i]
        icerik_metni = parcalar[i+1].strip() if i + 1 < len(parcalar) else ""
        if not icerik_metni:
            continue
        if "|" in baslik_ve_sorgu:
            b_ad, b_sorgu = [x.strip() for x in baslik_ve_sorgu.split("|", 1)]
        else:
            b_ad = baslik_ve_sorgu.strip()
            b_sorgu = "cinematic dark"
        bolumler.append((b_ad, b_sorgu, icerik_metni))

    return baslik, thumb_metni, bolumler, etiketler, yorum

def video_saglam_mi(dosya_yolu):
    try:
        out = subprocess.check_output([
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", dosya_yolu
        ]).decode().strip()
        return float(out) >= 4.0
    except Exception:
        return False

def yatay_klip_indir(sorgu, cikti_adi, hedef_sure, bolum_idx):
    url = f"https://pixabay.com/api/videos/?key={PIXABAY_KEY}&q={requests.utils.quote(sorgu)}&orientation=horizontal&per_page=18"
    r = requests.get(url).json()
    videolar = r.get("hits", [])
    if not videolar:
        r = requests.get(f"https://pixabay.com/api/videos/?key={PIXABAY_KEY}&q=cinematic+dark&orientation=horizontal&per_page=18").json()
        videolar = r.get("hits", [])

    random.shuffle(videolar)
    indirilenler = []

    hareketler = [
        "scale=2120:1192:force_original_aspect_ratio=increase,crop=1920:1080:x='(iw-1920)/2 + t*12':y='(ih-1080)/2 + sin(t*0.5)*15'",
        "scale=2120:1192:force_original_aspect_ratio=increase,crop=1920:1080:x='(iw-1920)/2 - t*12':y='(ih-1080)/2 + cos(t*0.5)*15'",
        "scale=2160:1215:force_original_aspect_ratio=increase,crop=1920:1080:x='(iw-1920)/2 + sin(t*0.4)*35':y='(ih-1080)/2 - t*10'"
    ]

    for idx, vid in enumerate(videolar[:8]):
        video_bilgi = vid["videos"].get("large") or vid["videos"]["medium"]
        ham = f"ham_{cikti_adi}_{idx}.mp4"
        with open(ham, "wb") as f:
            f.write(requests.get(video_bilgi["url"]).content)
        if video_saglam_mi(ham):
            hazir = f"hazir_{cikti_adi}_{idx}.mp4"
            secilen_hareket = hareketler[(bolum_idx + idx) % len(hareketler)]
            vf = (
                f"{secilen_hareket},"
                f"eq=brightness=-0.06:contrast=1.10:saturation=1.14,"
                f"vignette=PI/5"
            )
            subprocess.run([
                "ffmpeg", "-y", "-i", ham, "-t", "7",
                "-vf", vf,
                "-an", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "22", hazir
            ], check=True)
            indirilenler.append(hazir)
        if len(indirilenler) >= 3:
            break

    if not indirilenler:
        raise RuntimeError(f"Yatay klip indirilemedi: {sorgu}")

    liste_adi = f"liste_{cikti_adi}.txt"
    with open(liste_adi, "w") as f:
        for _ in range(15):
            for k in indirilenler:
                f.write(f"file '{k}'\n")

    subprocess.run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", liste_adi,
        "-t", str(hedef_sure), "-c", "copy", cikti_adi
    ], check=True)

async def bolum_sesi_uret(metin, kanal_no, cikti_ses, bolum_idx):
    ses_modeli = "en-US-ChristopherNeural" if kanal_no == "1" else "en-US-GuyNeural"
    hiz = "+3%" if kanal_no == "2" else "+1%"
    pitch = "-2Hz" if (kanal_no == "1" and bolum_idx == 0) else "+0Hz"
    communicate = edge_tts.Communicate(metin, ses_modeli, rate=hiz, pitch=pitch)
    kelime_zamanlari = []

    ham_ses = f"ham_{cikti_ses}"
    with open(ham_ses, "wb") as f:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                bas = chunk["offset"] / 10_000_000
                sur = chunk["duration"] / 10_000_000
                kelime_zamanlari.append((bas, bas + sur, chunk["text"]))

    subprocess.run([
        "ffmpeg", "-y", "-i", ham_ses,
        "-af", "highpass=f=80,equalizer=f=130:width_type=h:width=100:g=3.5,equalizer=f=4500:width_type=h:width=1000:g=2.5,acompressor=threshold=-18dB:ratio=3:attack=5:release=50,loudnorm=I=-14:TP=-1.5",
        cikti_ses
    ], check=True)

    sure_cmd = ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", cikti_ses]
    sure = float(subprocess.check_output(sure_cmd).decode().strip())
    return sure, kelime_zamanlari

def zaman_damgasi_format(saniye):
    dakika = int(saniye // 60)
    sn = int(saniye % 60)
    return f"{dakika:02d}:{sn:02d}"

def ozel_thumbnail_olustur(video_dosyasi, thumb_metni, kanal_no):
    subprocess.run([
        "ffmpeg", "-y", "-ss", "00:00:04", "-i", video_dosyasi,
        "-vframes", "1", "-q:v", "2", "ham_thumb.jpg"
    ], check=True)

    img = Image.open("ham_thumb.jpg").convert("RGB").resize((1280, 720))
    img = ImageEnhance.Contrast(img).enhance(1.35)
    img = ImageEnhance.Color(img).enhance(1.25)
    img = ImageEnhance.Brightness(img).enhance(0.68)

    overlay = Image.new("RGBA", (1280, 720), (0, 0, 0, 0))
    draw_ov = ImageDraw.Draw(overlay)
    for y in range(720):
        alpha = int(170 * (y / 720))
        draw_ov.line([(0, y), (1280, y)], fill=(0, 0, 0, alpha))

    cerceve_renk = (255, 200, 0, 255) if kanal_no == "1" else (255, 45, 45, 255)
    draw_ov.rectangle([18, 18, 1262, 702], outline=cerceve_renk, width=12)
    img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")

    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 104)
    except Exception:
        font = ImageFont.load_default()

    kelimeler = thumb_metni.split()
    satirlar = [" ".join(kelimeler[:2]), " ".join(kelimeler[2:])] if len(kelimeler) > 2 else [thumb_metni]
    satirlar = [s for s in satirlar if s.strip()]

    y_bas = 240 if len(satirlar) == 2 else 300
    for idx, satir in enumerate(satirlar):
        bbox = draw.textbbox((0, 0), satir, font=font)
        w = bbox[2] - bbox[0]
        x = (1280 - w) // 2
        y = y_bas + idx * 125
        draw.text((x + 6, y + 6), satir, font=font, fill=(0, 0, 0))
        renk = (255, 220, 0) if (idx == 1 and kanal_no == "1") else ((255, 70, 70) if idx == 1 else (255, 255, 255))
        draw.text((x, y), satir, font=font, fill=renk)

    img.save("thumbnail.jpg", quality=95)

async def uzun_video_olustur(kanal_no, bolumler):
    toplam_gecen_sure = 0.0
    zaman_damgalari = []
    video_parcalari = []
    ses_parcalari = []
    bolum_gecis_anlari = []

    vurgulu_renk = "&H0000FFFF" if kanal_no == "1" else "&H00FFFF00"
    kart_renk = "&H0000D7FF" if kanal_no == "1" else "&H003333FF"

    ass_baslik = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: BelgeselAlt,DejaVu Sans,54,&H00FFFFFF,&H00FFFFFF,&H00000000,&HAA000000,-1,0,0,0,100,100,1,0,1,4,2,2,120,120,65,1
Style: BolumKart,DejaVu Sans,68,{kart_renk},&H00FFFFFF,&H00000000,&HCC000000,-1,0,0,0,100,100,3,0,3,18,0,5,100,100,0,1
Style: AboneOl,DejaVu Sans,34,&H00FFFFFF,&H00FFFFFF,&H00000000,&HCC000000,-1,0,0,0,100,100,2,0,3,12,0,1,50,50,140,1
Style: BitisKart,DejaVu Sans,44,&H00FFFFFF,&H00FFFFFF,&H00000000,&HCC000000,-1,0,0,0,100,100,2,0,3,14,0,8,80,80,120,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ass_olaylar = []

    for idx, (b_ad, b_sorgu, b_metin) in enumerate(bolumler):
        zaman_damgalari.append(f"{zaman_damgasi_format(toplam_gecen_sure)} - {b_ad}")
        if idx > 0:
            bolum_gecis_anlari.append(toplam_gecen_sure)
            kart_metni = ass_temizle(f"CHAPTER {idx}: {b_ad.upper()}")
            ass_olaylar.append(
                f"Dialogue: 2,{ass_zaman(toplam_gecen_sure)},{ass_zaman(toplam_gecen_sure + 3.2)},BolumKart,,0,0,0,,{{\\fad(300,300)}}{kart_metni}"
            )

        ses_dosya = f"bolum_ses_{idx}.mp3"
        vid_dosya = f"bolum_vid_{idx}.mp4"

        sure, kelimeler = await bolum_sesi_uret(b_metin, kanal_no, ses_dosya, idx)
        sure += 0.8

        if kelimeler:
            bloklar = [kelimeler[i:i+5] for i in range(0, len(kelimeler), 5)]
            for b_i, blok in enumerate(bloklar):
                for k_i, aktif_k in enumerate(blok):
                    bas = toplam_gecen_sure + aktif_k[0]
                    if k_i + 1 < len(blok):
                        bit = toplam_gecen_sure + blok[k_i + 1][0]
                    elif b_i + 1 < len(bloklar):
                        bit = toplam_gecen_sure + bloklar[b_i + 1][0][0]
                    else:
                        bit = toplam_gecen_sure + aktif_k[1] + 0.2

                    if bit <= bas:
                        bit = bas + 0.12

                    parcalar = []
                    for ic_i, k_obj in enumerate(blok):
                        k_temiz = ass_temizle(k_obj[2])
                        if not k_temiz:
                            continue
                        if ic_i == k_i:
                            parcalar.append(f"{{\\c{vurgulu_renk}&\\fscx108\\fscy108}}{k_temiz}{{\\r}}")
                        else:
                            parcalar.append(k_temiz)
                    satir = " ".join(parcalar)
                    if satir:
                        ass_olaylar.append(f"Dialogue: 1,{ass_zaman(bas)},{ass_zaman(bit)},BelgeselAlt,,0,0,0,,{satir}")

        yatay_klip_indir(b_sorgu, vid_dosya, sure, idx)
        video_parcalari.append(vid_dosya)
        ses_parcalari.append(ses_dosya)
        toplam_gecen_sure += sure

    abone_zamani = min(95.0, toplam_gecen_sure * 0.4)
    ass_olaylar.append(
        f"Dialogue: 3,{ass_zaman(abone_zamani)},{ass_zaman(abone_zamani + 5.5)},AboneOl,,0,0,0,,{{\\fad(400,400)}}LIKE & SUBSCRIBE FOR WEEKLY DEEP DIVES"
    )

    bitis_zamani = max(toplam_gecen_sure - 11.0, 10.0)
    ass_olaylar.append(
        f"Dialogue: 3,{ass_zaman(bitis_zamani)},{ass_zaman(toplam_gecen_sure - 0.5)},BitisKart,,0,0,0,,{{\\fad(400,400)}}WATCH THIS NEXT  |  DON'T MISS THE TRUTH"
    )

    with open("belgesel_altyazi.ass", "w", encoding="utf-8") as f:
        f.write(ass_baslik + "\n".join(ass_olaylar) + "\n")

    with open("tum_videolar.txt", "w") as f:
        for v in video_parcalari:
            f.write(f"file '{v}'\n")

    with open("tum_sesler.txt", "w") as f:
        for s in ses_parcalari:
            f.write(f"file '{s}'\n")

    subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "tum_videolar.txt", "-c", "copy", "ham_uzun.mp4"], check=True)
    subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "tum_sesler.txt", "-c", "copy", "ham_uzun_ses.mp3"], check=True)

    bar_renk = "yellow" if kanal_no == "1" else "red"
    fade_out_bas = max(toplam_gecen_sure - 1.2, 1.0)

    vf_filtre = (
        f"[0:v]noise=alls=4:allf=t+u,"
        f"fade=t=in:st=0:d=1.0,fade=t=out:st={fade_out_bas}:d=1.2,"
        f"ass=belgesel_altyazi.ass[vsub];"
        f"color=c={bar_renk}@0.85:s=1920x6:d={toplam_gecen_sure}[bar];"
        f"[vsub][bar]overlay=x='-W+(W*t/{toplam_gecen_sure})':y=0[vout]"
    )

    af_filtre = (
        "[2:a]lowpass=f=140,volume=0.26[amb];"
        "[3:a]volume=0.28,afade=t=out:st=0.1:d=0.6,aloop=loop=-1:size=1984500[drop];"
        "[1:a][amb][drop]amix=inputs=3:duration=first:dropout_transition=2[aout]"
    )

    subprocess.run([
        "ffmpeg", "-y",
        "-i", "ham_uzun.mp4",
        "-i", "ham_uzun_ses.mp3",
        "-f", "lavfi", "-i", "anoisesrc=color=brown:amplitude=0.012",
        "-f", "lavfi", "-i", "sine=frequency=48:duration=0.7",
        "-t", str(toplam_gecen_sure),
        "-filter_complex", f"{vf_filtre};{af_filtre}",
        "-c:v", "libx264", "-preset", "fast", "-crf", "21",
        "-c:a", "aac", "-b:a", "192k",
        "-map", "[vout]", "-map", "[aout]",
        "uzun_cikti.mp4"
    ], check=True)

    return "\n".join(zaman_damgalari)

def youtube_uzun_yukle(kanal_no, baslik, chapters_metni, etiketler, yorum_metni):
    refresh_token = os.environ[f"YT{kanal_no}_REFRESH_TOKEN"]
    creds = Credentials(
        None,
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=CLIENT_ID,
        client_secret=CLIENT_SECRET
    )
    youtube = build("youtube", "v3", credentials=creds)

    aciklama = (
        f"{baslik}\n\n"
        f"In this deep-dive documentary, we break down the hidden truths, psychological patterns, and untold facts most people never notice.\n\n"
        f"Chapters:\n{chapters_metni}\n\n"
        f"Subscribe and turn on notifications for weekly deep-dive documentaries!"
    )

    body = {
        "snippet": {
            "title": baslik,
            "description": aciklama,
            "tags": etiketler,
            "categoryId": "27" if kanal_no == "1" else "28"
        },
        "status": {
            "privacyStatus": "public",
            "selfDeclaredMadeForKids": False
        }
    }
    media = MediaFileUpload("uzun_cikti.mp4", chunksize=-1, resumable=True)
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
    response = request.execute()
    video_id = response["id"]
    print(f"Pro Uzun Video yüklendi! Kanal: {kanal_no} | Video ID: {video_id}")

    try:
        youtube.thumbnails().set(
            videoId=video_id,
            media_body=MediaFileUpload("thumbnail.jpg")
        ).execute()
        print("Özel yüksek kontrastlı kapak fotoğrafı (Thumbnail) yüklendi.")
    except Exception as e:
        print(f"Thumbnail adımı atlandı (kanal doğrulaması gerekebilir): {e}")

    try:
        time.sleep(5)
        youtube.commentThreads().insert(
            part="snippet",
            body={
                "snippet": {
                    "videoId": video_id,
                    "topLevelComment": {
                        "snippet": {"textOriginal": yorum_metni}
                    }
                }
            }
        ).execute()
    except Exception as e:
        print(f"Yorum adımı atlandı: {e}")

if __name__ == "__main__":
    if not MANUEL_TEST:
        bekleme = random.randint(60, 480)
        time.sleep(bekleme)

    baslik, thumb_metni, bolumler, etiketler, yorum = uzun_senaryo_uret(KANAL)
    chapters_metni = asyncio.run(uzun_video_olustur(KANAL, bolumler))
    ozel_thumbnail_olustur("uzun_cikti.mp4", thumb_metni, KANAL)
    youtube_uzun_yukle(KANAL, baslik, chapters_metni, etiketler, yorum)
    gecmis_yaz(baslik)

# UZUN_PRO_BITTI
