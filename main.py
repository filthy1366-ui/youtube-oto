import os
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

client = genai.Client(api_key=GEMINI_KEY)

def metin_ve_anahtar_kelime_uret(kanal_no):
    if kanal_no == "1":
        prompt = """Write a gripping, mysterious dark psychology fact or mind-blowing historical secret for a YouTube Short in English (35-45 seconds, around 75-90 words).
        Start with a strong hook that stops viewers from scrolling. Write ONLY the plain spoken script, no emojis, no stage directions.
        At the very bottom, add two lines:
        BASLIK: (A catchy 5-word English title with 3 viral hashtags)
        ARAMA: (A 2-word English search query for Pixabay dark/atmospheric background video, e.g., dark rain, night city, foggy forest)"""
    else:
        prompt = """Write a fast-paced, engaging 'Would You Rather' dilemma or a mind-blowing car/tech/gaming fact for a YouTube Short in English (30-40 seconds, around 65-80 words) that forces viewers to comment.
        Write ONLY the plain spoken script, no emojis, no stage directions.
        At the very bottom, add two lines:
        BASLIK: (A catchy 5-word English title with 3 viral hashtags)
        ARAMA: (A 2-word English search query for Pixabay dynamic background video, e.g., sports car, neon abstract, ocean waves)"""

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
    baslik = "Did You Know This? #shorts #facts"
    arama = "night city" if kanal_no == "1" else "sports car"

    for satir in metin.splitlines():
        if satir.startswith("BASLIK:"):
            baslik = satir.replace("BASLIK:", "").strip()[:95]
        elif satir.startswith("ARAMA:"):
            arama = satir.replace("ARAMA:", "").strip()

    return konusma, baslik, arama

def pixabay_video_indir(arama_kelimesi):
    url = f"https://pixabay.com/api/videos/?key={PIXABAY_KEY}&q={requests.utils.quote(arama_kelimesi)}&per_page=15"
    r = requests.get(url).json()
    videolar = r.get("hits", [])

    if not videolar:
        r = requests.get(f"https://pixabay.com/api/videos/?key={PIXABAY_KEY}&q=abstract+dark&per_page=15").json()
        videolar = r.get("hits", [])

    secilen = random.choice(videolar)
    video_linki = secilen["videos"]["medium"]["url"]

    video_icerik = requests.get(video_linki).content
    with open("arka_plan.mp4", "wb") as f:
        f.write(video_icerik)

async def ses_olustur(metin, kanal_no):
    ses_modeli = "en-US-ChristopherNeural" if kanal_no == "1" else "en-US-GuyNeural"
    communicate = edge_tts.Communicate(metin, ses_modeli, rate="+5%")
    await communicate.save("ses.mp3")

def video_birlestir():
    sure_cmd = ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", "ses.mp3"]
    sure = float(subprocess.check_output(sure_cmd).decode().strip()) + 0.5

    cmd = [
        "ffmpeg", "-y",
        "-stream_loop", "-1", "-i", "arka_plan.mp4",
        "-i", "ses.mp3",
        "-t", str(sure),
        "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,eq=brightness=-0.05",
        "-c:v", "libx264", "-preset", "fast", "-crf", "23",
        "-c:a", "aac", "-b:a", "192k",
        "-map", "0:v:0", "-map", "1:a:0",
        "cikti.mp4"
    ]
    subprocess.run(cmd, check=True)

def youtube_yukle(kanal_no, baslik, aciklama):
    refresh_token = os.environ[f"YT{kanal_no}_REFRESH_TOKEN"]
    creds = Credentials(
        None,
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=CLIENT_ID,
        client_secret=CLIENT_SECRET
    )
    youtube = build("youtube", "v3", credentials=creds)

    body = {
        "snippet": {
            "title": baslik,
            "description": f"{aciklama}\n\n#shorts #facts #viral #mindblowing",
            "categoryId": "22"
        },
        "status": {
            "privacyStatus": "public",
            "selfDeclaredMadeForKids": False
        }
    }
    media = MediaFileUpload("cikti.mp4", chunksize=-1, resumable=True)
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
    response = request.execute()
    print(f"Video uploaded for Channel {kanal_no}! Video ID: {response['id']}")

if __name__ == "__main__":
    konusma, baslik, arama = metin_ve_anahtar_kelime_uret(KANAL)
    pixabay_video_indir(arama)
    asyncio.run(ses_olustur(konusma, KANAL))
    video_birlestir()
    youtube_yukle(KANAL, baslik, konusma)

# KOD_BITTI
