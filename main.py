import os
import re
import time
import random
import asyncio
import subprocess
import requests
import edge_tts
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

client = genai.Client(api_key=GEMINI_KEY)

def metin_ve_meta_uret(kanal_no):
    if kanal_no == "1":
        konular = [
            "dark psychology manipulation trick people use without realizing",
            "creepy unsolved historical mystery with disturbing evidence",
            "human brain psychological glitch that controls your decisions",
            "stoic mindset secret that makes you mentally untouchable",
            "terrifying deep ocean or space discovery scientists fear",
            "body language secret that exposes when someone is lying",
            "silent habit of high-IQ people that intimidates others",
            "forgotten ancient civilization technology historians cannot explain"
        ]
        secilen_konu = random.choice(konular)
        prompt = f"""Write a viral, high-retention US YouTube Short script in English about: {secilen_konu}.
        Rules:
        - Length: 35-45 seconds (80-95 words).
        - First sentence MUST be a brutal, scroll-stopping hook (max 8 words).
        - Use short, punchy sentences. Build intense curiosity.
        - Last sentence MUST be a sharp question forcing viewers to comment.
        - Write ONLY plain spoken English words, NO emojis, NO brackets, NO stage directions.
        At the very end, add exactly these 5 lines:
        BASLIK: (Viral 4-6 word US English title + 3 hashtags like #shorts #psychology #facts)
        BANNER: (3-4 UPPERCASE words for top screen hook banner, e.g., DARK PSYCHOLOGY TRICK)
        SAHNELER: (3 distinct 2-word English Pixabay search queries separated by | matching beginning, middle, end, e.g., dark rain | chess pieces | foggy forest)
        ETIKETLER: (8 comma-separated English SEO keywords)
        YORUM: (A provocative pinned comment question in English to trigger debate)"""
    else:
        konular = [
            "insane Would You Rather life dilemma with impossible trade-offs",
            "mind-blowing supercar engineering secret banned from racing",
            "unbelievable tech or gaming Easter egg nobody found for years",
            "extreme survival scenario asking which choice saves your life",
            "crazy billionaire luxury secret that sounds completely fake",
            "science fact that breaks common sense in 30 seconds",
            "futuristic invention already existing in secret labs",
            "psychological paradox that makes people choose the worse option"
        ]
        secilen_konu = random.choice(konular)
        prompt = f"""Write a fast-paced, viral US YouTube Short script in English about: {secilen_konu}.
        Rules:
        - Length: 30-40 seconds (70-85 words).
        - First sentence MUST hook American viewers immediately.
        - Energetic, fast-paced, conversational US English.
        - End with a polarizing A-or-B question to explode the comments.
        - Write ONLY plain spoken English words, NO emojis, NO brackets, NO stage directions.
        At the very end, add exactly these 5 lines:
        BASLIK: (Viral 4-6 word US English title + 3 hashtags like #shorts #viral #facts)
        BANNER: (3-4 UPPERCASE words for top screen hook banner, e.g., IMPOSSIBLE CHOICE)
        SAHNELER: (3 distinct 2-word English Pixabay search queries separated by | matching beginning, middle, end, e.g., sports car | neon tunnel | luxury watch)
        ETIKETLER: (8 comma-separated English SEO keywords)
        YORUM: (A polarizing A-or-B pinned comment question in English to spark replies)"""

    modeller = ["gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-2.5-flash-lite"]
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
            time.sleep(8)

    if response is None:
        raise RuntimeError("Tüm Gemini modelleri geçici olarak yoğun.")

    metin = response.text.strip()
    konusma = metin.split("BASLIK:")[0].strip()
    baslik = "You Won't Believe This #shorts #facts"
    banner = "WAIT FOR THE END"
    sahneler = ["dark night", "foggy forest", "rain window"] if kanal_no == "1" else ["sports car", "neon city", "ocean waves"]
    etiketler = ["shorts", "viral", "facts", "mindblowing", "didyouknow"]
    yorum = "Be honest, which one are you picking?"

    for satir in metin.splitlines():
        if satir.startswith("BASLIK:"):
            baslik = satir.replace("BASLIK:", "").strip()[:95]
        elif satir.startswith("BANNER:"):
            banner = satir.replace("BANNER:", "").strip().upper()[:28]
        elif satir.startswith("SAHNELER:"):
            parcalar = [s.strip() for s in satir.replace("SAHNELER:", "").split("|") if s.strip()]
            if len(parcalar) >= 3:
                sahneler = parcalar[:3]
        elif satir.startswith("ETIKETLER:"):
            ham = satir.replace("ETIKETLER:", "").strip()
            etiketler = [e.strip() for e in ham.split(",") if e.strip()][:10]
        elif satir.startswith("YORUM:"):
            yorum = satir.replace("YORUM:", "").strip()

    return konusma, baslik, banner, sahneler, etiketler, yorum

def video_saglam_mi(dosya_yolu):
    try:
        out = subprocess.check_output([
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", dosya_yolu
        ]).decode().strip()
        return float(out) >= 3.0
    except Exception:
        return False

def akilli_coklu_sahne_indir(sahneler):
    klip_dosyalari = []
    for i, sorgu in enumerate(sahneler):
        sayfa = random.randint(1, 2)
        url = f"https://pixabay.com/api/videos/?key={PIXABAY_KEY}&q={requests.utils.quote(sorgu)}&per_page=15&page={sayfa}"
        r = requests.get(url).json()
        videolar = r.get("hits", [])

        if not videolar:
            r = requests.get(f"https://pixabay.com/api/videos/?key={PIXABAY_KEY}&q=abstract+dark&per_page=15").json()
            videolar = r.get("hits", [])

        random.shuffle(videolar)
        ham_ad = f"ham_{i}.mp4"
        hazir_ad = f"klip_{i}.mp4"
        basarili = False

        for vid in videolar[:5]:
            video_bilgi = vid["videos"].get("large") or vid["videos"]["medium"]
            icerik = requests.get(video_bilgi["url"]).content
            with open(ham_ad, "wb") as f:
                f.write(icerik)
            if video_saglam_mi(ham_ad):
                basarili = True
                break

        if not basarili:
            raise RuntimeError(f"Sahne {i} için sağlam video indirilemedi.")

        subprocess.run([
            "ffmpeg", "-y", "-i", ham_ad, "-t", "11",
            "-vf", "scale=1160:2062:force_original_aspect_ratio=increase,crop=1080:1920",
            "-an", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "22", hazir_ad
        ], check=True)
        klip_dosyalari.append(hazir_ad)

    with open("liste.txt", "w") as f:
        for _ in range(3):
            for k in klip_dosyalari:
                f.write(f"file '{k}'\n")

    subprocess.run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "liste.txt",
        "-c", "copy", "arka_plan.mp4"
    ], check=True)

def ass_zaman(saniye):
    saat = int(saniye // 3600)
    dakika = int((saniye % 3600) // 60)
    sn = int(saniye % 60)
    cs = int((saniye % 1) * 100)
    return f"{saat}:{dakika:02d}:{sn:02d}.{cs:02d}"

def ass_temizle(metin):
    temiz = re.sub(r"[^\w\s'\-?!]", "", metin)
    return temiz.replace("{", "").replace("}", "").replace("\\", "").upper().strip()

async def ses_ve_karaoke_altyazi_olustur(metin, kanal_no, banner_metni):
    ses_modeli = "en-US-ChristopherNeural" if kanal_no == "1" else "en-US-GuyNeural"
    hiz = "+8%" if kanal_no == "2" else "+5%"
    communicate = edge_tts.Communicate(metin, ses_modeli, rate=hiz)
    kelime_zamanlari = []

    with open("ham_ses.mp3", "wb") as ses_dosyasi:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                ses_dosyasi.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                baslangic = chunk["offset"] / 10_000_000
                sure = chunk["duration"] / 10_000_000
                kelime_zamanlari.append((baslangic, baslangic + sure, chunk["text"]))

    subprocess.run([
        "ffmpeg", "-y", "-i", "ham_ses.mp3",
        "-af", "highpass=f=85,equalizer=f=140:width_type=h:width=100:g=3,equalizer=f=4500:width_type=h:width=1000:g=2,acompressor=threshold=-18dB:ratio=3:attack=5:release=50,loudnorm=I=-14:TP=-1.5",
        "ses.mp3"
    ], check=True)

    vurgulu_renk = "&H0000FFFF" if kanal_no == "1" else "&H0000FF7F"
    ass_baslik = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Karaoke,DejaVu Sans,78,&H00FFFFFF,&H00FFFFFF,&H00000000,&H99000000,-1,0,0,0,100,100,1,0,1,6,3,5,60,60,0,1
Style: Banner,DejaVu Sans,46,&H00FFFFFF,&H00FFFFFF,&H00000000,&HCC000000,-1,0,0,0,100,100,2,0,3,14,0,8,40,40,210,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 1,0:00:00.00,0:00:04.50,Banner,,0,0,0,,{ass_temizle(banner_metni)}
"""

    olaylar = []
    if kelime_zamanlari:
        bloklar = [kelime_zamanlari[i:i+3] for i in range(0, len(kelime_zamanlari), 3)]
        for b_idx, blok in enumerate(bloklar):
            for k_idx, aktif_kelime in enumerate(blok):
                bas = aktif_kelime[0]
                if k_idx + 1 < len(blok):
                    bit = blok[k_idx + 1][0]
                elif b_idx + 1 < len(bloklar):
                    bit = bloklar[b_idx + 1][0][0]
                else:
                    bit = aktif_kelime[1] + 0.25

                if bit <= bas:
                    bit = bas + 0.12

                parcalar = []
                for idx_ic, k_obj in enumerate(blok):
                    kelime_str = ass_temizle(k_obj[2])
                    if not kelime_str:
                        continue
                    if idx_ic == k_idx:
                        parcalar.append(f"{{\\c{vurgulu_renk}&\\fscx112\\fscy112}}{kelime_str}{{\\r}}")
                    else:
                        parcalar.append(kelime_str)

                satir_metni = " ".join(parcalar)
                if satir_metni:
                    olaylar.append(f"Dialogue: 0,{ass_zaman(bas)},{ass_zaman(bit)},Karaoke,,0,0,0,,{satir_metni}")
    else:
        sure_cmd = ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", "ses.mp3"]
        toplam_sure = float(subprocess.check_output(sure_cmd).decode().strip())
        kelimeler = metin.split()
        parcalar = [" ".join(kelimeler[i:i+3]) for i in range(0, len(kelimeler), 3)]
        adim = toplam_sure / max(len(parcalar), 1)
        for idx, parca in enumerate(parcalar):
            olaylar.append(f"Dialogue: 0,{ass_zaman(idx * adim)},{ass_zaman((idx + 1) * adim)},Karaoke,,0,0,0,,{ass_temizle(parca)}")

    with open("altyazi.ass", "w", encoding="utf-8") as f:
        f.write(ass_baslik + "\n".join(olaylar) + "\n")

def video_birlestir(kanal_no):
    sure_cmd = ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", "ses.mp3"]
    sure = float(subprocess.check_output(sure_cmd).decode().strip()) + 0.4
    crf_degeri = str(random.choice([21, 22, 23]))
    bar_renk = "yellow" if kanal_no == "1" else "red"

    vf_filtre = (
        f"[0:v]crop=1080:1920:x='(iw-1080)/2 + sin(t*0.6)*24':y='(ih-1920)/2 + cos(t*0.6)*24',"
        f"eq=brightness=-0.09:contrast=1.10:saturation=1.18,"
        f"ass=altyazi.ass[vsub];"
        f"color=c={bar_renk}:s=1080x14:d={sure}[bar];"
        f"[vsub][bar]overlay=x='-W+(W*t/{sure})':y=H-14[vout]"
    )

    af_filtre = (
        "[2:a]lowpass=f=160,volume=0.32[amb];"
        "[3:a]volume=0.18,afade=t=out:st=0.05:d=0.35,aloop=loop=-1:size=485100[whoosh];"
        "[1:a][amb][whoosh]amix=inputs=3:duration=first:dropout_transition=2[aout]"
    )

    cmd = [
        "ffmpeg", "-y",
        "-stream_loop", "-1", "-i", "arka_plan.mp4",
        "-i", "ses.mp3",
        "-f", "lavfi", "-i", "anoisesrc=color=brown:amplitude=0.015",
        "-f", "lavfi", "-i", "sine=frequency=55:duration=0.4",
        "-t", str(sure),
        "-filter_complex", f"{vf_filtre};{af_filtre}",
        "-c:v", "libx264", "-preset", "fast", "-crf", crf_degeri,
        "-c:a", "aac", "-b:a", "192k",
        "-map", "[vout]", "-map", "[aout]",
        "cikti.mp4"
    ]
    subprocess.run(cmd, check=True)

def youtube_yukle(kanal_no, baslik, aciklama, etiketler, yorum_metni):
    refresh_token = os.environ[f"YT{kanal_no}_REFRESH_TOKEN"]
    creds = Credentials(
        None,
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=CLIENT_ID,
        client_secret=CLIENT_SECRET
    )
    youtube = build("youtube", "v3", credentials=creds)

    aciklama_metni = f"{aciklama}\n\nFollow for daily mind-blowing Shorts!\n\n#shorts #viral #facts #fyp"
    body = {
        "snippet": {
            "title": baslik,
            "description": aciklama_metni,
            "tags": etiketler,
            "categoryId": "22" if kanal_no == "1" else "24"
        },
        "status": {
            "privacyStatus": "public",
            "selfDeclaredMadeForKids": False
        }
    }
    media = MediaFileUpload("cikti.mp4", chunksize=-1, resumable=True)
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
    response = request.execute()
    video_id = response["id"]
    print(f"Pro Video yüklendi! Kanal: {kanal_no} | Video ID: {video_id}")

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
        print("Otomatik etkileşim yorumu atıldı.")
    except Exception as e:
        print(f"Yorum adımı atlandı: {e}")

def dailymotion_yukle(kanal_no, baslik, aciklama, etiketler):
    api_key = os.environ.get("DM_API_KEY")
    api_secret = os.environ.get("DM_API_SECRET")
    username = os.environ.get("DM_USERNAME")
    password = os.environ.get("DM_PASSWORD")

    if not all([api_key, api_secret, username, password]):
        print("Dailymotion Secrets eksik, bu adım atlandı.")
        return

    try:
        # 1. Access Token al
        token_res = requests.post(
            "https://api.dailymotion.com/oauth/token",
            data={
                "grant_type": "password",
                "client_id": api_key,
                "client_secret": api_secret,
                "username": username,
                "password": password,
                "scope": "manage_videos",
            },
            timeout=30,
        ).json()

        access_token = token_res.get("access_token")
        if not access_token:
            print(f"Dailymotion Token Hatası: {token_res}")
            return

        headers = {"Authorization": f"Bearer {access_token}"}

        # 2. Yükleme sunucusu URL'si iste
        upload_res = requests.get(
            "https://api.dailymotion.com/file/upload",
            headers=headers,
            timeout=30,
        ).json()
        upload_url = upload_res.get("upload_url")

        # 3. cikti.mp4 dosyasını yükle
        with open("cikti.mp4", "rb") as f:
            file_res = requests.post(
                upload_url,
                files={"file": f},
                timeout=600,
            ).json()

        file_url = file_res.get("url")
        if not file_url:
            print(f"Dailymotion Dosya Gönderim Hatası: {file_res}")
            return

        # 4. Başlıktaki #hashtag'leri temizleyip Dailymotion'da yayınla
        temiz_baslik = re.sub(r"#\w+", "", baslik).strip() or "Mind-Blowing Fact"
        kategori = "news" if kanal_no == "1" else "fun"

        pub_res = requests.post(
            "https://api.dailymotion.com/me/videos",
            headers=headers,
            data={
                "url": file_url,
                "title": temiz_baslik[:250],
                "description": f"{aciklama}\n\nFollow for daily facts and stories!",
                "tags": ",".join(etiketler[:10]),
                "channel": kategori,
                "published": "true",
                "is_created_for_kids": "false",
            },
            timeout=60,
        ).json()

        dm_id = pub_res.get("id")
        if dm_id:
            print(f"Dailymotion'a başarıyla yüklendi! Video ID: {dm_id}")
        else:
            print(f"Dailymotion Yayınlama Hatası: {pub_res}")

    except Exception as e:
        print(f"Dailymotion yükleme adımı hata verdi (YouTube etkilemedi): {e}")

if __name__ == "__main__":
    if not MANUEL_TEST:
        bekleme = random.randint(45, 600)
        print(f"Spam koruması aktif: {bekleme} saniye bekleniyor...")
        time.sleep(bekleme)

    konusma, baslik, banner, sahneler, etiketler, yorum = metin_ve_meta_uret(KANAL)
    akilli_coklu_sahne_indir(sahneler)
    asyncio.run(ses_ve_karaoke_altyazi_olustur(konusma, KANAL, banner))
    video_birlestir(KANAL)
    youtube_yukle(KANAL, baslik, konusma, etiketler, yorum)
    dailymotion_yukle(KANAL, baslik, konusma, etiketler)

# KOD_BITTI
