#!/usr/bin/env python3
"""Haftalık yatay uzun PC rehberi. pc_shorts_bot.py ile aynı klasörde durmalı.

  python pc_uzun_bot.py          # Çarşamba/Pazar videosunu üretip yükler
  python pc_uzun_bot.py --test   # sadece video + kapak üretir
"""
import bisect, random, subprocess, sys, tempfile, time, traceback, wave
from datetime import datetime
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

import pc_shorts_bot as b

W, H, FPS = 1920, 1080, 24
EN_AZ, EN_COK, MIN_SN, HEDEF_SN, MAX_SN = 8, 10, 480, 600, 720
KAPAKLAR = ["YAVAŞ PC'YE ÇÖZÜM", "FPS VE HIZ", "KASMAYI AZALT", "GİZLİ WINDOWS AYARLARI", "PC BAKIM REHBERİ"]


def konulari_sec():
    """Kütüphane öncelikli (kategoriler dönüşümlü), sonra yapay zekâ havuzu."""
    eski = [k[2] for k in b.gecmis() if len(k) > 2]
    gruplar = {}
    for k in b.kutuphane():
        if k["ad"] not in eski:
            gruplar.setdefault(k["kat"], []).append(k)
    for g in gruplar.values():
        random.shuffle(g)
    secilen = []
    while len(secilen) < EN_COK and any(gruplar.values()):
        secilen += [g.pop() for g in list(gruplar.values()) if g]
    secilen = secilen[:EN_COK]
    while len(secilen) < EN_COK:
        k = b.yeni_konu(eski + [x["ad"] for x in secilen])
        if not k:
            break
        secilen.append(k)
    if len(secilen) < EN_AZ:
        raise RuntimeError(f"Yalnızca {len(secilen)} yeni konu var; tekrar yayınlamamak için atlandı")
    return secilen


def bolum_metni(k):
    n = len(k["adimlar"])
    for _ in range(2):
        d = b.gemini(f"""Samimi, enerjik günlük Türkçe konuşan bir teknoloji YouTuber'ısın. Uzun rehber videonun
bir bölümünü yaz. Konu: {k['ad']}. Ekrandaki adımlar (ekleme/değiştirme yok): {k['adimlar']}
Gerçek etkisi (aşma): {k['etki']}
Toplam 150-180 kelime. Başka komut veya ayar önerme. Sayı/sıra numarası söyleme.
JSON: {{"giris":"sorun ve kime yarar","adimlar":["tam {n} adet açıklayıcı anlatım"],
"detay":"neden işe yarar, ne zaman işe yaramaz, nasıl kontrol edilir veya geri alınır"}}""")
        try:
            metin = [d["giris"], *d["adimlar"], d["detay"]]
            assert len(d["adimlar"]) == n and all(isinstance(m, str) and m.strip() for m in metin)
            assert 90 <= len(" ".join(metin).split()) <= 260
            izinli = " ".join(k["adimlar"]).lower()
            assert all(m.group().lower() in izinli for m in b.YASAK.finditer(" ".join(metin)))
            return metin
        except Exception:
            continue
    return [f"Sıradaki ipucumuz: {k['ad']}. Bunu çoğu kişi bilmiyor, o yüzden ekrandan takip et.",
            *["Ekrandaki komutu yaz ve Enter'a bas." if a.startswith(">") else f"Şimdi şunu yap: {a}."
              for a in k["adimlar"]],
            f"Bunun sana faydası şu: {k['etki']}. Sonucu kendi bilgisayarında kontrol etmeyi unutma."]


def ses_hazirla(konular, klasor):
    """Her sahne: (bölüm no, adım no, ses, kelimeler). Bölüm -1 giriş, -2 kapanış."""
    sahneler, sayac, toplam, kullanilan = [], 0, 0.0, []

    def ekle(bolum, adim, metin):
        nonlocal sayac, toplam
        ses, kel = b.seslendir(metin, klasor, sayac)
        sahneler.append((bolum, adim, sayac, ses, kel))
        sayac += 1
        toplam += len(ses) / b.SR + 0.25

    ekle(-1, -1, "Bilgisayarın kasıyorsa hemen format atma. Bu videoda güvenli ayarları adım adım gösteriyorum. "
                 "Her biri her bilgisayarda aynı sonucu vermez, o yüzden sana uyanları dene. Videoyu sonuna kadar izle, belki en çok ihtiyacın olan ayar sondadır. Hadi başlayalım.")
    for i, k in enumerate(konular):
        for j, metin in enumerate(bolum_metni(k)):
            ekle(i, j - 1, metin)
        kullanilan.append(k)
        if len(kullanilan) >= EN_AZ and toplam >= HEDEF_SN:
            break
    ekle(-2, -1, "Hepsi bu kadar. En çok hangisi işine yaradı, yorumlara yaz. Kısa ipuçları için kanaldaki "
                 "Kısa PC İpuçları listesine de bak. Videoyu kaydet, lazım olunca dönersin.")

    hiz = min(toplam / 700, 1.2) if toplam > MAX_SN else max(toplam / 490, 0.9) if toplam < MIN_SN else 1.0
    sesler, meta, t = [], [], 0.0
    for bolum, adim, no, ses, kel in sahneler:
        if hiz != 1.0:
            b.ffmpeg("-i", klasor / f"s{no}.wav", "-af", f"atempo={hiz:.3f}", klasor / f"a{no}.wav")
            ses = b.wav_oku(klasor / f"a{no}.wav")
        ses = np.pad(ses, (0, int(0.25 * b.SR)))
        sure = len(ses) / b.SR
        meta.append({"bolum": bolum, "adim": adim, "bas": t, "son": t + sure,
                     "kel": [(k, x / hiz + t, y / hiz + t) for k, x, y in kel]})
        sesler.append(ses)
        t += sure
    if not MIN_SN - 2 <= t <= MAX_SN + 10:
        raise RuntimeError(f"Süre hedef dışında: {t:.0f} sn (Gemini çalışmıyor olabilir)")
    return np.concatenate(sesler), meta, kullanilan


def terminal(d, adimlar, aktif, ilerleme, renk, yonetici):
    d.rounded_rectangle([160, 200, 1760, 870], 30, fill=(10, 12, 16), outline=renk, width=4)
    for i, c in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        d.ellipse([200 + i * 50, 230, 228 + i * 50, 258], fill=c)
    d.text((960, 228), "PowerShell (Yönetici)" if yonetici else "PowerShell", font=b.font(30, True),
           fill=(170, 180, 190), anchor="ma")
    y, alan = 320, 500 // max(1, sum(a.startswith(">") for a in adimlar))
    for i, a in enumerate(adimlar[: aktif + 1]):
        if not a.startswith(">"):
            d.text((220, y), a, font=b.font(40, True), fill=(170, 180, 190))
            y += 80
            continue
        tam = "> " + a[1:].strip()
        f, satirlar, ara = b.sigdir(tam, 1480, alan - 30, 60, True)
        kalan = len(tam) if i < aktif else int(len(tam) * ilerleme)
        for j, s in enumerate(satirlar):
            imlec = "█" if i == aktif and 0 <= kalan <= len(s) else ""
            d.text((220, y + j * ara), s[: max(0, kalan)] + imlec, font=f, fill=(125, 255, 140))
            kalan -= len(s) + 1
        y += len(satirlar) * ara + 50


def kartlar(d, adimlar, aktif, ilerleme, renk):
    n, yuk = len(adimlar), 180
    ust = 535 - (n * (yuk + 30)) // 2
    for i, a in enumerate(adimlar[: aktif + 1]):
        kay = int((1 - min(1, ilerleme * 5)) ** 3 * 1800) if i == aktif else 0
        y = ust + i * (yuk + 30)
        d.rounded_rectangle([260 + kay, y, 1660 + kay, y + yuk], 34, fill=(22, 26, 44),
                            outline=renk if i == aktif else (70, 80, 110), width=6 if i == aktif else 3)
        d.ellipse([300 + kay, y + 48, 384 + kay, y + 132], fill=renk)
        d.text((342 + kay, y + 90), str(i + 1), font=b.font(48), fill=(0, 0, 0), anchor="mm")
        f, satirlar, ara = b.sigdir(a.lstrip(">").strip(), 1180, 140, 60, a.startswith(">"))
        for j, s in enumerate(satirlar):
            d.text((430 + kay, y + 90 + (j - (len(satirlar) - 1) / 2) * ara), s, font=f,
                   fill=(240, 245, 255), anchor="lm")


def altyazi(d, gruplar, baslar, t):
    """Alt bölge (y 920-1040): tek satır, konuşulan kelime sarı."""
    i = bisect.bisect_right(baslar, t) - 1
    if i < 0 or t > gruplar[i][-1][2] + 0.25:
        return
    g = gruplar[i]
    metin = " ".join(k[0] for k in g)
    boy = 58
    while boy > 30 and b.font(boy).getlength(metin) > 1700:
        boy -= 4
    f = b.font(boy)
    aktif = max((j for j, k in enumerate(g) if k[1] <= t), default=0)
    x = (W - f.getlength(metin)) / 2
    for j, k in enumerate(g):
        d.text((x, 980), k[0], font=f, anchor="lm", stroke_width=6, stroke_fill=(0, 0, 0),
               fill=(255, 230, 0) if j == aktif else (255, 255, 255))
        x += f.getlength(k[0] + " ")


def kare_ciz(bg, t, m, konular, gruplar, baslar, sure):
    i = m["bolum"]
    renk = b.RENKLER[i % len(b.RENKLER)]
    im = bg.ciz(t, renk)
    d = ImageDraw.Draw(im)
    k = konular[i] if i >= 0 else None
    etiket = f"Adım {i + 1}/{len(konular)}" if k else ("Giriş" if i == -1 else "Özet")
    d.rounded_rectangle([60, 50, 400, 150], 24, fill=renk)
    d.text((230, 100), etiket, font=b.font(48), fill=(0, 0, 0), anchor="mm")
    baslik = k["ad"] if k else "PC Hızlandırma Rehberi"
    f, satirlar, _ = b.sigdir(baslik, 1400, 100, 58)
    d.text((440, 100), satirlar[0], font=f, fill=(255, 255, 255), anchor="lm")
    d.rectangle([0, 0, W * t / sure, 12], fill=renk)
    if not k:
        liste = [x["ad"] for x in konular]
        for j, ad in enumerate(liste):
            d.text((160 + 830 * (j // 5), 240 + 125 * (j % 5)), f"{j + 1}. {ad}"[:34],
                   font=b.font(36), fill=(230, 235, 250))
    elif m["adim"] < 0:
        f, satirlar, ara = b.sigdir(b.buyuk(k["ad"]), 1600, 500, 120)
        for j, s in enumerate(satirlar):
            d.text((960, 520 + (j - (len(satirlar) - 1) / 2) * ara), s, font=f, fill=renk, anchor="mm",
                   stroke_width=6, stroke_fill=(0, 0, 0))
    else:
        aktif = min(m["adim"], len(k["adimlar"]) - 1)
        ilerleme = 1
        if m["adim"] == aktif:
            ilerleme = min(1, (t - m["bas"]) / min(3.0, m["son"] - m["bas"]))
        if any(a.startswith(">") for a in k["adimlar"]):
            terminal(d, k["adimlar"], aktif, ilerleme, renk, "yönetici" in k["etki"])
        else:
            kartlar(d, k["adimlar"], aktif, ilerleme, renk)
    altyazi(d, gruplar, baslar, t)
    return im


def video_uret(konusma, meta, konular, klasor):
    tikler, gecisler = [], []
    for m in meta:
        if m["adim"] == -1:
            gecisler.append((m["bas"], m["son"]))
        elif m["bolum"] >= 0 and m["adim"] < len(konular[m["bolum"]]["adimlar"]):
            a = konular[m["bolum"]]["adimlar"][m["adim"]]
            hiz = min(3.0, m["son"] - m["bas"])
            tikler += ([m["bas"] + hiz * j / len(a) for j in range(0, len(a), 2)] if a.startswith(">")
                       else [m["bas"] + 0.1])
    b.miks(konusma, gecisler, tikler, klasor / "ses.wav")
    gruplar = b.altyazi_gruplari([m["kel"] for m in meta])
    baslar, sahne_bas = [g[0][1] for g in gruplar], [m["bas"] for m in meta]
    bg, sure, cikti = b.Arkaplan(W, H), meta[-1]["son"], klasor / "uzun.mp4"
    with (klasor / "ffmpeg.log").open("wb") as hl:
        p = subprocess.Popen(
            ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
             "-r", str(FPS), "-i", "-", "-i", str(klasor / "ses.wav"), "-c:v", "libx264", "-preset",
             "veryfast", "-crf", "21", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest",
             "-movflags", "+faststart", str(cikti)], stdin=subprocess.PIPE, stderr=hl)
        for n in range(int(sure * FPS)):
            t = n / FPS
            m = meta[bisect.bisect_right(sahne_bas, t) - 1]
            try:
                p.stdin.write(kare_ciz(bg, t, m, konular, gruplar, baslar, sure).tobytes())
            except BrokenPipeError:
                break
        p.stdin.close()
        if p.wait(timeout=1800):
            raise RuntimeError("ffmpeg: " + (klasor / "ffmpeg.log").read_text(errors="ignore")[-500:])
    return cikti


def kapak_uret(yazi, adet, yol):
    renk = random.choice(b.RENKLER)
    im = b.Arkaplan(1280, 720).ciz(3.0, renk)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([20, 20, 1260, 700], 40, outline=renk, width=14)
    f, satirlar, ara = b.sigdir(yazi, 1150, 460, 170)
    for j, s in enumerate(satirlar):
        d.text((640, 300 + (j - (len(satirlar) - 1) / 2) * ara), s, font=f, anchor="mm",
               fill=renk if j % 2 else (255, 255, 255), stroke_width=10, stroke_fill=(0, 0, 0))
    d.rounded_rectangle([340, 560, 940, 670], 30, fill=renk)
    d.text((640, 615), f"{adet} GÜVENLİ AYAR", font=b.font(54), fill=(0, 0, 0), anchor="mm")
    im.save(yol, "JPEG", quality=90)


def kapaklari_yukle(yt, d):
    from googleapiclient.http import MediaFileUpload
    for x in list(d.setdefault("kapak_bekleyen", [])):
        try:
            with tempfile.TemporaryDirectory() as tmp:
                yol = Path(tmp) / "kapak.jpg"
                kapak_uret(x["yazi"], x["adet"], yol)
                yt.thumbnails().set(videoId=x["id"], media_body=MediaFileUpload(str(yol))).execute()
            d["kapak_bekleyen"].remove(x)
        except Exception as e:
            x["deneme"] = x.get("deneme", 0) + 1
            b.log(f"Kapak yüklenemedi (kanal telefon doğrulaması gerekli olabilir): {str(e)[:200]}")
            if x["deneme"] >= 6:
                d["kapak_bekleyen"].remove(x)
    b.durum_yaz(d)


def zaman(sn):
    return f"{int(sn) // 60:02d}:{int(sn) % 60:02d}"


def govde(konular, meta, yazi):
    bolumler = ["00:00 Giriş"]
    for i, k in enumerate(konular):
        bas = next(m["bas"] for m in meta if m["bolum"] == i)
        bolumler.append(f"{zaman(bas)} {i + 1}. {k['ad']}")
    bolumler.append(f"{zaman(next(m['bas'] for m in meta if m['bolum'] == -2))} Özet")
    baslik = f"{len(konular)} Güvenli PC Ayarı: {konular[0]['ad']} ve Dahası | Windows 10/11"
    aciklama = ("Bilgisayar hızlandırma ve bakım rehberi. Sonuçlar sisteme göre değişir.\n\n"
                + "\n".join(bolumler) + "\n\n#bilgisayar #windows #fps #pchipuçları")
    temiz = lambda s: s.replace("<", "").replace(">", "")
    return {"snippet": {"title": temiz(baslik)[:100], "description": temiz(aciklama)[:4900],
                        "tags": ["bilgisayar hızlandırma", "fps artırma", "windows ayarları", "ping düşürme",
                                 "ssd bakımı", "pc rehberi"],
                        "categoryId": "28", "defaultLanguage": "tr", "defaultAudioLanguage": "tr"},
            "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False}}


def calistir(test):
    simdi = datetime.now(b.TR)
    b.KALP.write_text(f"{simdi.isoformat()}\n", encoding="utf-8")
    d, yt = b.durum_oku(), None
    if not test:
        yt = b.youtube()
        kapaklari_yukle(yt, d)
        b.listeye_ekle(yt, d)
        bugun = any(k[0].startswith(f"{simdi:%Y-%m-%d}") and k[1].startswith("uzun:") for k in b.gecmis())
        uygun = simdi.weekday() in (2, 6) and simdi.hour >= 17  # Çarşamba, Pazar
        if b.os.getenv("ZORLA") != "true" and (bugun or not uygun):
            b.log("Uzun video: bugün yapılacak iş yok")
            return
    adaylar = konulari_sec()
    with tempfile.TemporaryDirectory() as tmp:
        klasor = Path(tmp)
        konusma, meta, konular = b.tekrar(lambda: ses_hazirla(adaylar, klasor), "Uzun ses", 2, 30)
        video = b.tekrar(lambda: video_uret(konusma, meta, konular, klasor), "Uzun video", 2, 30)
        yazi = random.choice(KAPAKLAR)
        if test:
            Path("test_uzun.mp4").write_bytes(video.read_bytes())
            kapak_uret(yazi, len(konular), "test_kapak.jpg")
            return
        vid = b.gonder(yt, video, govde(konular, meta, yazi))
    with b.GECMIS.open("a", encoding="utf-8") as f:
        for k in konular:
            f.write(f"{datetime.now(b.TR):%Y-%m-%d %H:%M}\tuzun:{k['kat']}\t{k['ad']}\t{vid}\n")
    d.setdefault("uzunlar", []).append(vid)
    d.setdefault("kapak_bekleyen", []).append({"id": vid, "yazi": yazi, "adet": len(konular)})
    d.setdefault("liste_bekleyen", []).append({"id": vid, "liste": b.LISTE_UZUN})
    d["yorum_bekleyen"].append({"id": vid})
    b.durum_yaz(d)
    b.log(f"UZUN VİDEO YÜKLENDİ: https://youtu.be/{vid}")
    time.sleep(120)
    kapaklari_yukle(yt, d)
    b.listeye_ekle(yt, d)
    b.yorumla(yt, d)


if __name__ == "__main__":
    try:
        calistir("--test" in sys.argv)
    except Exception:
        b.log("UZUN BAŞARISIZ:\n" + traceback.format_exc()[-1500:])
        sys.exit(1)
    finally:
        if b.RAPOR.exists():
            b.RAPOR.write_text("\n".join(b.RAPOR.read_text(encoding="utf-8").splitlines()[-1500:]) + "\n",
                               encoding="utf-8")
