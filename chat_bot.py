import os
import json
import time
import random
import asyncio
import subprocess
import numpy as np
from scipy.io.wavfile import write as wav_write
from PIL import Image, ImageDraw, ImageFont
import edge_tts
from google import genai
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

# --- AYARLAR VE API ANAHTARLARI ---
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
CLIENT_ID = os.environ.get("YOUTUBE_CLIENT_ID")
CLIENT_SECRET = os.environ.get("YOUTUBE_CLIENT_SECRET")
REFRESH_TOKEN = os.environ.get("YOUTUBE_REFRESH_TOKEN_3")

WIDTH, HEIGHT = 1080, 1920
BG_COLOR = (10, 10, 13)
HEADER_COLOR = (22, 22, 27)
LEFT_BUBBLE_COLOR = (38, 38, 44)
RIGHT_BUBBLE_COLOR = (10, 132, 255)
TEXT_COLOR = (255, 255, 255)
SUBTEXT_COLOR = (155, 155, 165)

KONULAR = [
    "Creepy text message from someone claiming to be inside the house right now",
    "Late night text from an unknown number who knows a dark buried secret",
    "Roommate texting strange rules at 3 AM before suddenly vanishing",
    "Text conversation uncovering a partner's terrifying double life",
    "Uber driver texting the passenger something chilling 5 minutes after drop-off",
    "Babysitter texting the parents about a second voice in the baby monitor",
    "Best friend accidentally sending a confession text meant for someone else",
    "Receiving a live location text from a phone buried 5 years ago",
    "Night shift security guard texting his boss about the basement cameras",
    "Buying a used iPhone and getting a text from the previous owner's contact"
]

def get_font(size, bold=False):
    paths = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"
    ]
    for p in paths:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()

def generate_sound_effects(pop_file="pop.wav", drone_file="drone.wav"):
    sr = 44100
    # 1. Gerçekçi iMessage Pop/Bildirim Sesi
    dur_pop = 0.09
    t_pop = np.linspace(0, dur_pop, int(sr * dur_pop), False)
    freq = np.linspace(580, 1020, len(t_pop))
    wave_pop = np.sin(2 * np.pi * freq * t_pop) * np.exp(-t_pop * 35)
    wav_write(pop_file, sr, np.int16(wave_pop * 15000))

    # 2. Karanlık Gerilim Arka Plan Ambiyansı (Sub-bass drone - 90 saniye)
    dur_drone = 90.0
    t_d = np.linspace(0, dur_drone, int(sr * dur_drone), False)
    drone = (
        0.5 * np.sin(2 * np.pi * 55.0 * t_d) +
        0.3 * np.sin(2 * np.pi * 82.4 * t_d) +
        0.2 * np.sin(2 * np.pi * 110.0 * t_d) * (0.6 + 0.4 * np.sin(2 * np.pi * 0.15 * t_d))
    )
    wav_write(drone_file, sr, np.int16(drone * 4500))

def generate_script():
    client = genai.Client(api_key=GEMINI_API_KEY)
    konu = random.choice(KONULAR)
    prompt = f"""
    Write a viral, gripping, suspenseful US English iPhone text message story about: "{konu}".
    Return ONLY valid JSON with no markdown formatting:
    {{
      "title": "Catchy YouTube Shorts title with 1-2 hooks (max 58 chars, no hashtags)",
      "hook_banner": "SHORT 4-6 WORD UPPERCASE HOOK (e.g. WAIT FOR THE LAST TEXT)",
      "first_comment": "Engaging question for viewers to debate in comments (max 15 words)",
      "description": "Short suspenseful description + #shorts #textstory #scary #storytime #imessage",
      "contact_name": "Realistic US first name or 'Unknown Number'",
      "left_gender": "female",
      "right_gender": "male",
      "messages": [
        {{"sender": "left", "text": "Short realistic text message (max 12 words)"}},
        {{"sender": "right", "text": "Short realistic reply (max 12 words)"}}
      ]
    }}
    Rules:
    - Total 9 to 11 messages.
    - Keep each message punchy, natural, like real iPhone texts.
    - Build tension gradually and end with a shocking, chilling plot twist on the final message.
    - "left" is the other person (gray bubble), "right" is the main character (blue bubble).
    - left_gender and right_gender must be "male" or "female" (different from each other).
    """
    models = ["gemini-2.5-flash", "gemini-2.5-flash-lite"]
    for model_name in models:
        for attempt in range(3):
            try:
                res = client.models.generate_content(model=model_name, contents=prompt)
                raw = res.text.strip()
                if raw.startswith("```"):
                    raw = raw.split("\n", 1)[1].rsplit("```", 1)[0].strip()
                return json.loads(raw)
            except Exception as e:
                print(f"Gemini deneme hatası ({model_name}): {e}")
                time.sleep(5)
    raise RuntimeError("Gemini senaryo üretemedi.")

async def synthesize_tts(text, voice, out_path):
    communicate = edge_tts.Communicate(text, voice, rate="+7%")
    await communicate.save(out_path)

def get_audio_duration(path):
    cmd = ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", path]
    out = subprocess.check_output(cmd).decode().strip()
    return float(out)

def wrap_text(text, font, max_width, draw):
    words = text.split()
    lines = []
    curr = []
    for w in words:
        test = " ".join(curr + [w])
        bbox = draw.textbbox((0, 0), test, font=font)
        if bbox[2] - bbox[0] <= max_width:
            curr.append(w)
        else:
            if curr:
                lines.append(" ".join(curr))
            curr = [w]
    if curr:
        lines.append(" ".join(curr))
    return lines

def render_chat_frame(contact_name, hook_banner, visible_messages, out_img, typing_side=None, progress_ratio=0.0):
    img = Image.new("RGB", (WIDTH, HEIGHT), BG_COLOR)
    draw = ImageDraw.Draw(img)

    font_hook = get_font(34, bold=True)
    font_header = get_font(40, bold=True)
    font_sub = get_font(26, bold=False)
    font_msg = get_font(42, bold=False)

    # 1. En Üstte Dikkat Çekici Kanca (Hook) Şeridi
    draw.rectangle([0, 0, WIDTH, 95], fill=(195, 25, 35))
    hbbox = draw.textbbox((0, 0), hook_banner.upper(), font=font_hook)
    draw.text((WIDTH//2 - (hbbox[2]-hbbox[0])//2, 28), hook_banner.upper(), fill=TEXT_COLOR, font=font_hook)

    # 2. iMessage Kişi Başlık Barı
    top_offset = 95
    draw.rectangle([0, top_offset, WIDTH, top_offset + 215], fill=HEADER_COLOR)
    draw.ellipse([WIDTH//2 - 42, top_offset + 25, WIDTH//2 + 42, top_offset + 109], fill=(75, 75, 85))
    initial = contact_name[0].upper() if contact_name else "?"
    ibbox = draw.textbbox((0, 0), initial, font=font_header)
    draw.text((WIDTH//2 - (ibbox[2]-ibbox[0])//2, top_offset + 42), initial, fill=TEXT_COLOR, font=font_header)

    nbbox = draw.textbbox((0, 0), contact_name, font=font_sub)
    draw.text((WIDTH//2 - (nbbox[2]-nbbox[0])//2, top_offset + 122), contact_name, fill=TEXT_COLOR, font=font_sub)
    draw.text((WIDTH//2 - 52, top_offset + 158), "iMessage", fill=SUBTEXT_COLOR, font=get_font(22))

    # 3. Mesaj Baloncukları (Son 5 mesaj + varsa yazıyor balonu)
    shown = visible_messages[-5:]
    y_cursor = top_offset + 260
    max_bubble_w = 750
    pad_x, pad_y = 34, 24

    for m in shown:
        lines = wrap_text(m["text"], font_msg, max_bubble_w - 2 * pad_x, draw)
        line_h = 54
        text_w = max([draw.textbbox((0, 0), l, font=font_msg)[2] for l in lines])
        bw = text_w + 2 * pad_x
        bh = len(lines) * line_h + 2 * pad_y

        if m["sender"] == "left":
            x0 = 60
            color = LEFT_BUBBLE_COLOR
        else:
            x0 = WIDTH - 60 - bw
            color = RIGHT_BUBBLE_COLOR

        draw.rounded_rectangle([x0, y_cursor, x0 + bw, y_cursor + bh], radius=36, fill=color)
        ty = y_cursor + pad_y
        for l in lines:
            draw.text((x0 + pad_x, ty), l, fill=TEXT_COLOR, font=font_msg)
            ty += line_h
        y_cursor += bh + 30

    # 4. "Yazıyor..." (• • •) Balonu
    if typing_side:
        bw, bh = 160, 82
        x0 = 60 if typing_side == "left" else WIDTH - 60 - bw
        color = LEFT_BUBBLE_COLOR if typing_side == "left" else RIGHT_BUBBLE_COLOR
        draw.rounded_rectangle([x0, y_cursor, x0 + bw, y_cursor + bh], radius=36, fill=color)
        draw.text((x0 + 36, y_cursor + 16), "• • •", fill=TEXT_COLOR, font=font_header)

    # 5. Alt İlerleme Çubuğu (Progress Bar)
    bar_h = 14
    draw.rectangle([0, HEIGHT - bar_h, WIDTH, HEIGHT], fill=(40, 40, 45))
    draw.rectangle([0, HEIGHT - bar_h, int(WIDTH * progress_ratio), HEIGHT], fill=(10, 132, 255))

    img.save(out_img)

def build_video(story):
    os.makedirs("build_chat", exist_ok=True)
    pop_wav = "build_chat/pop.wav"
    drone_wav = "build_chat/drone.wav"
    generate_sound_effects(pop_wav, drone_wav)

    left_voice = "en-US-JennyNeural" if story.get("left_gender") == "female" else "en-US-ChristopherNeural"
    right_voice = "en-US-ChristopherNeural" if story.get("right_gender") == "male" else "en-US-AriaNeural"

    messages = story["messages"]
    hook_banner = story.get("hook_banner", "WAIT FOR THE LAST TEXT")
    segment_files = []
    total_msgs = len(messages)

    for idx, msg in enumerate(messages):
        prog = (idx + 1) / total_msgs

        # Önce 0.55 saniyelik "Yazıyor..." (• • •) karesi üret (ilk mesaj hariç)
        if idx > 0:
            typing_png = f"build_chat/typing_{idx}.png"
            render_chat_frame(story["contact_name"], hook_banner, messages[:idx], typing_png, typing_side=msg["sender"], progress_ratio=prog - (0.5 / total_msgs))
            typing_mp4 = f"build_chat/seg_type_{idx}.mp4"
            subprocess.run([
                "ffmpeg", "-y", "-loop", "1", "-t", "0.55", "-i", typing_png,
                "-f", "lavfi", "-t", "0.55", "-i", "anullsrc=r=44100:cl=stereo",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", "30",
                "-c:a", "aac", "-b:a", "192k", typing_mp4
            ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            segment_files.append(typing_mp4)

        # Mesajın kendisi + Pop sesi + Seslendirme
        voice = left_voice if msg["sender"] == "left" else right_voice
        tts_mp3 = f"build_chat/tts_{idx}.mp3"
        asyncio.run(synthesize_tts(msg["text"], voice, tts_mp3))
        dur = get_audio_duration(tts_mp3) + (0.9 if idx == total_msgs - 1 else 0.35)

        frame_png = f"build_chat/frame_{idx}.png"
        render_chat_frame(story["contact_name"], hook_banner, messages[:idx+1], frame_png, typing_side=None, progress_ratio=prog)

        seg_mp4 = f"build_chat/seg_{idx}.mp4"
        cmd = [
            "ffmpeg", "-y",
            "-loop", "1", "-t", f"{dur:.2f}", "-i", frame_png,
            "-i", pop_wav,
            "-i", tts_mp3,
            "-filter_complex", "[1:a]volume=0.85[p];[2:a]adelay=90|90,volume=1.2[v];[p][v]amix=inputs=2:duration=longest[a]",
            "-map", "0:v", "-map", "[a]",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", "30",
            "-c:a", "aac", "-b:a", "192k", "-ar", "44100",
            seg_mp4
        ]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        segment_files.append(seg_mp4)

    with open("build_chat/concat.txt", "w") as f:
        for s in segment_files:
            f.write(f"file '{os.path.basename(s)}'\n")

    raw_video = "build_chat/raw_chat.mp4"
    subprocess.run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0",
        "-i", "build_chat/concat.txt", "-c", "copy", raw_video
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # Arka Plan Gerilim Müziği + Pro Ses Mastering (acompressor + loudnorm)
    final_video = "final_chat_short.mp4"
    subprocess.run([
        "ffmpeg", "-y",
        "-i", raw_video,
        "-i", drone_wav,
        "-filter_complex", "[1:a]volume=0.14[bg];[0:a][bg]amix=inputs=2:duration=first[mix];[mix]acompressor=threshold=-18dB:ratio=3:attack=5:release=50,loudnorm=I=-14:TP=-1.5:LRA=11[outa]",
        "-map", "0:v", "-map", "[outa]",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
        final_video
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    total_dur = get_audio_duration(final_video)
    if total_dur < 10:
        raise RuntimeError(f"Video çok kısa oluştu: {total_dur} sn")
    print(f"Pro Video üretildi ({total_dur:.1f} sn): {final_video}")
    return final_video

def upload_to_youtube(video_path, title, description, first_comment):
    creds = Credentials(
        token=None,
        refresh_token=REFRESH_TOKEN,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=CLIENT_ID,
        client_secret=CLIENT_SECRET
    )
    youtube = build("youtube", "v3", credentials=creds)
    body = {
        "snippet": {
            "title": title[:95],
            "description": description,
            "tags": ["shorts", "textstory", "scary", "storytime", "imessage"],
            "categoryId": "24"
        },
        "status": {
            "privacyStatus": "public",
            "selfDeclaredMadeForKids": False
        }
    }
    media = MediaFileUpload(video_path, chunksize=-1, resumable=True, mimetype="video/mp4")
    req = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
    res = req.execute()
    vid_id = res.get("id")
    print("YouTube'a yüklendi! Video ID:", vid_id)

    # Otomatik İlk Yorum (Yetki yoksa hataya düşmeden pas geçer)
    if vid_id and first_comment:
        try:
            youtube.commentThreads().insert(
                part="snippet",
                body={
                    "snippet": {
                        "videoId": vid_id,
                        "topLevelComment": {
                            "snippet": {"textOriginal": first_comment}
                        }
                    }
                }
            ).execute()
            print("İlk yorum otomatik atıldı:", first_comment)
        except Exception as e:
            print("Yorum izni olmadığı için ilk yorum atlandı (sorun değil):", e)

if __name__ == "__main__":
    if os.environ.get("GITHUB_EVENT_NAME") == "schedule":
        wait_sec = random.randint(45, 480)
        print(f"Spam koruması: {wait_sec} sn bekleniyor...")
        time.sleep(wait_sec)

    story = generate_script()
    print("Üretilen Hikaye Başlığı:", story["title"])
    video_file = build_video(story)
    upload_to_youtube(video_file, story["title"], story["description"], story.get("first_comment"))
