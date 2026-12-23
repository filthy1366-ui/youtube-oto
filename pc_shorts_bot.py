#!/usr/bin/env python3
"""Türkçe PC ipuçları Shorts botu (otonom).

Kullanım:
  python pc_shorts_bot.py            # zamanı gelen videoyu üretip yükler
  python pc_shorts_bot.py --test     # sadece video üretir (yükleme yok)
  python pc_shorts_bot.py --token    # kendi PC'nde refresh token alır
"""
import asyncio, difflib, json, math, os, random, re, subprocess, sys, tempfile, time, traceback, wave
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import requests
from PIL import Image, ImageDraw, ImageFont

TR = timezone(timedelta(hours=3))
W, H, FPS, SR = 1080, 1920, 30, 48000
GECMIS, RAPOR, KALP, DURUM = map(Path, ("pc_gecmis.txt", "rapor_pc.txt", "heartbeat_pc.txt", "durum_pc.json"))
SCOPES = ["https://www.googleapis.com/auth/youtube.upload",
          "https://www.googleapis.com/auth/youtube.force-ssl"]
# gemini-2.0-* ve 1.5-* kapatıldığı için listede yok.
MODELLER = ["gemini-3.8-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite",
            "gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-flash-latest"]

# --------------------------------------------------------------------------
# ELLE HAZIRLANMIŞ GÜVENLİ KÜTÜPHANE: kategori|başlık|adımlar(;)|gerçek etkisi
# ">" ile başlayan adım terminal komutudur.
KUTUPHANE = r"""
ram|RAM yiyen programı bul|Ctrl + Shift + Esc;İşlemler sekmesi;Bellek sütununa tıkla|En çok RAM kullanan uygulamayı gösterir
ram|En çok RAM kullanan 5 işlem|>Get-Process | Sort-Object WS -Descending | Select-Object -First 5|Sadece listeler, bir şey kapatmaz
ram|Arka plan sekmelerini uyut|Chrome > Ayarlar;Performans;Bellek Tasarrufu: Açık|Kullanılmayan sekmelerin RAM kullanımını azaltır
ram|Edge uyuyan sekmeler|Edge > Ayarlar;Sistem ve performans;Uyuyan sekmeleri aç|Boştaki sekmeler daha az RAM harcar
ram|RAM hızını öğren|>Get-CimInstance Win32_PhysicalMemory | Select Capacity, Speed|RAM kapasitesi ve hızını gösterir
ram|Bellek sağlık testi|Win + R;mdsched yaz, Enter;İşlerini kaydet, yeniden başlat|Arızalı RAM'i tespit etmeye yarar
ram|Kaynak İzleyicisi|Win + R;resmon yaz, Enter;Bellek sekmesi|Ayrıntılı bellek kullanımını gösterir
fps|Oyun Modu|Win + I;Oyun > Oyun Modu;Açık konuma getir|Oyunda arka plan etkinliğini azaltır, artış sisteme göre değişir
fps|Oyuna yüksek performans ekran kartı|Ayarlar > Sistem > Ekran;Grafik;Oyunu seç: Yüksek performans|Laptopta oyunun güçlü ekran kartını kullanmasını sağlar
fps|Arka plan kaydını kapat|Win + I;Oyun > Yakalamalar;Arka planda kaydet: Kapalı|Kayıt yükünü kaldırır
fps|Güç modunu yükselt|Win + I;Sistem > Güç;En iyi performans|Özellikle laptopta performans artabilir, pil daha hızlı biter
fps|Monitör Hz ayarı|Ayarlar > Sistem > Ekran;Gelişmiş ekran;En yüksek yenileme hızını seç|FPS'i değil, ekrandaki akıcılığı artırır
fps|Xbox Game Bar FPS sayacı|Win + G;Performans penceresi;FPS grafiğini aç|FPS'i ölçmeni sağlar
fps|Pencereli oyun iyileştirmesi|Ayarlar > Sistem > Ekran;Grafik;Pencereli oyun iyileştirmeleri: Açık|Windows 11'de pencereli oyunlarda gecikmeyi azaltabilir
fps|DirectX bilgini gör|Win + R;dxdiag yaz, Enter;Görüntü sekmesi|Ekran kartı ve sürücü bilgisini gösterir
hizmet|Gereksiz arka plan uygulaması|Win + I;Uygulamalar > Yüklü uygulamalar;Gelişmiş seçenekler: Arka plan Asla|Desteklenen uygulamaların arka planda çalışmasını engeller
hizmet|Teslim İyileştirme paylaşımı|Ayarlar > Windows Update;Gelişmiş seçenekler;Teslim İyileştirme: Kapalı|Güncellemelerin başka PC'lere yüklenmesini durdurur
hizmet|Widget panosunu gizle|Win + I;Kişiselleştirme > Görev çubuğu;Pencere öğeleri: Kapalı|Dikkat dağıtıcıyı ve bir miktar arka plan yükünü azaltır
hizmet|Gereksiz bildirimleri kapat|Win + I;Sistem > Bildirimler;Gereksiz uygulamaları kapat|Oyun ve iş sırasında bölünmeyi önler
hizmet|Kullanılmayan programları kaldır|Win + R;appwiz.cpl yaz, Enter;Tanımadığını önce araştır|Disk alanı açar ve arka plan yükü azalabilir
cmd|Bozuk sistem dosyalarını onar|>sfc /scannow|Windows sistem dosyalarını tarar ve onarır (yönetici)
cmd|Windows görüntüsünü onar|>DISM /Online /Cleanup-Image /RestoreHealth|Windows bileşen deposunu onarır (yönetici)
cmd|Tüm programları güncelle|>winget upgrade --all|winget'in tanıdığı programları günceller
cmd|Pil sağlığı raporu|>powercfg /batteryreport|Laptop pil kapasitesi raporu oluşturur
cmd|Enerji sorun raporu|>powercfg /energy|60 saniye izleyip güç sorunlarını raporlar (yönetici)
cmd|Sistem bilgisi tek komutta|>systeminfo|Windows, işlemci ve RAM bilgisini listeler
cmd|Sürücü listesi|>driverquery|Yüklü sürücüleri listeler
cmd|Zamanlı kapatma|>shutdown /s /t 3600;>shutdown /a|İlk komut 1 saat sonra kapatır, ikincisi iptal eder
cmd|Disk hatası taraması|>chkdsk C: /scan|Windows açıkken diski tarar (yönetici)
cmd|Dosya özetini doğrula|>certutil -hashfile dosya.iso SHA256|İndirilen dosyanın bozulmadığını doğrulamaya yarar
ping|Ping'ini doğru ölç|>ping 8.8.8.8 -n 20|Gecikmeyi ve paket kaybını ölçer, düşürmez
ping|Gecikme nerede başlıyor|>tracert 8.8.8.8|Yol üzerindeki gecikmeyi gösterir
ping|DNS önbelleğini temizle|>ipconfig /flushdns|Açılmayan siteleri düzeltebilir, oyun pingini düşürmez
ping|Kablolu bağlantıya geç|Ethernet kablosunu tak;Wi-Fi'ı kapat;Ping'i tekrar ölç|Çoğu evde gecikme dalgalanmasını azaltır
ping|Wi-Fi sinyal kalitesi|>netsh wlan show interfaces|Sinyal gücü, kanal ve bağlantı hızını gösterir
ping|Güncelleme indirmesini duraklat|Win + I;Windows Update;Güncellemeleri 1 hafta duraklat|Oyun sırasında indirme kaynaklı ping artışını önler
ping|İnterneti kim kullanıyor|Ctrl + Shift + Esc;Performans > Kaynak İzleyicisi;Ağ sekmesi|Bant genişliği kullanan programı gösterir
ping|5 GHz Wi-Fi kullan|Wi-Fi listesini aç;5 GHz ağını seç;Modeme yakın dur|Yakın mesafede daha hızlı ve az parazitli olabilir
ping|Sunucuya erişimi test et|>Test-NetConnection google.com|Bağlantının çalışıp çalışmadığını gösterir
disk|Geçici dosyaları temizle|Win + R;%temp% yaz, Enter;Hepsini seç ve sil (açık olanı atla)|Geçici dosyaların kapladığı alanı açar
disk|Depolama Algısı|Win + I;Sistem > Depolama;Depolama Algısı: Açık|Geçici dosyaları otomatik temizler
disk|Temizleme önerileri|Win + I;Sistem > Depolama;Temizleme önerileri|Büyük ve kullanılmayan dosyaları gösterir; silmeden kontrol et
disk|Disk Temizleme aracı|Win + R;cleanmgr yaz, Enter;Sistem dosyalarını temizle|Eski güncelleme artıklarını temizler
disk|SSD TRIM çalıştır|>Optimize-Volume -DriveLetter C -ReTrim -Verbose|SSD'ye boş blokları bildirir (yönetici, C bir SSD ise)
disk|TRIM açık mı|>fsutil behavior query DisableDeleteNotify|0 sonucu TRIM'in açık olduğunu gösterir
disk|Disk sağlığını gör|>Get-PhysicalDisk|Disklerin sağlık durumunu gösterir
disk|Boş alanı listele|>Get-Volume|Sürücülerin boş alanını gösterir
disk|Sürücüleri iyileştir|Win + R;dfrgui yaz, Enter;Sürücüyü seç: İyileştir|SSD'de TRIM, HDD'de birleştirme yapar
gpu|NVIDIA güç yönetimi|NVIDIA Denetim Masası;3D Ayarlarını Yönet > Program;Güç: Maksimum performans|Seçilen oyunda saat hızı dalgalanmasını azaltabilir
gpu|NVIDIA düşük gecikme|NVIDIA Denetim Masası;3D Ayarlarını Yönet;Düşük Gecikme Modu: Açık|Bazı oyunlarda giriş gecikmesini azaltır
gpu|G-SYNC etkinleştir|NVIDIA Denetim Masası;G-SYNC Ayarla;Destekli monitörde etkinleştir|Ekran yırtılmasını azaltır
gpu|AMD Anti-Lag|AMD Software;Oyun sekmesi > Grafik;Radeon Anti-Lag: Açık|Desteklenen oyunlarda giriş gecikmesini azaltır
gpu|AMD metrik katmanı|AMD Software;Performans > Metrikler;Katmanı aç|FPS ve sıcaklığı gösterir
gpu|Ekran kartı sürücüsünü güncelle|Kartını dxdiag ile öğren;NVIDIA ya da AMD resmi uygulaması;Güncellemeyi denetle|Yeni oyunlarda hata ve performans düzeltmeleri getirebilir
gpu|Ekran sürücüsünü yenile|Win + Ctrl + Shift + B|Donan görüntüde grafik sürücüsünü yeniden başlatır
baslangic|Başlangıç programlarını azalt|Ctrl + Shift + Esc;Başlangıç uygulamaları;Gereksizi: Devre dışı bırak|Windows açılışını hızlandırabilir; antivirüse dokunma
baslangic|Ayarlardan başlangıç listesi|Win + I;Uygulamalar > Başlangıç;Gereksizleri kapat|Etkisi yüksek programları gösterir
baslangic|Başlangıç klasörü|Win + R;shell:startup yaz, Enter;Gereksiz kısayolu kaldır|Açılışta çalışan kısayolları yönetir
baslangic|Açılışta neler çalışıyor|>Get-CimInstance Win32_StartupCommand | Select Name, Command|Başlangıç komutlarını sadece listeler
baslangic|Gerçekten yeniden başlat|Başlat menüsü;Güç;Yeniden başlat|Hızlı başlatma açıkken kapat-aç yerine çekirdeği tazeler
kisayol|Pano geçmişi|Win + V;Aç düğmesine bas|Kopyaladığın eski öğeleri gösterir
kisayol|Ekran alıntısı|Win + Shift + S;Alanı seç;Ctrl + V ile yapıştır|Ekranın istediğin kısmını kopyalar
kisayol|Kapatılan sekmeyi geri aç|Ctrl + Shift + T|Tarayıcıda son kapatılan sekmeyi açar
kisayol|Pencereleri yana yasla|Win + Sol Ok;Diğer pencereyi seç|İki pencereyi yan yana koyar
kisayol|Sanal masaüstü|Win + Ctrl + D;Win + Ctrl + Sağ/Sol Ok|İş ve oyun için ayrı masaüstü açar
kisayol|Emoji paneli|Win + Nokta|Her yerde emoji ve sembol ekler
kisayol|Sesle yazma|Metin kutusuna tıkla;Win + H|Desteklenen dillerde konuşarak yazdırır
kisayol|Masaüstünü anında göster|Win + D;Tekrar Win + D|Tüm pencereleri gizler ve geri getirir
kisayol|PC'yi hemen kilitle|Win + L|Bilgisayar başından kalkarken korur
kisayol|Gizli güç menüsü|Win + X|Yönetim araçlarına hızlı erişim verir
kisayol|Ekran videosu çek|Win + Shift + R;Alanı seç;Başlat|Windows 11 Ekran Alıntısı ile video kaydeder
kisayol|Dosya yolunu kopyala|Dosyayı seç;Ctrl + Shift + C|Windows 11'de dosyanın tam yolunu kopyalar
gizli|Dosya uzantılarını göster|Dosya Gezgini;Görünüm > Göster;Dosya adı uzantıları|Sahte .exe dosyalarını fark etmeni sağlar
gizli|Görev çubuğunda Görevi Sonlandır|Win + I;Sistem > Geliştiriciler için;Görevi sonlandır: Açık|Windows 11'de sağ tıkla donan uygulamayı kapatır
gizli|Odaklanma oturumu|Saat uygulamasını aç;Odaklanma oturumları;Süre seç, başlat|Bildirimleri susturup çalışmaya yardımcı olur
gizli|Gece ışığı|Win + I;Sistem > Ekran;Gece ışığı: Açık|Akşam ekranı sıcak renge çevirir
gizli|Güvenilirlik İzleyicisi|Win + R;perfmon /rel yaz, Enter;Kırmızı işaretlere tıkla|Çökmelerin hangi gün, hangi programdan olduğunu gösterir
bakim|Windows sürümünü öğren|Win + R;winver yaz, Enter|Sürüm ve yapı numarasını gösterir
bakim|Virüs taraması|Windows Güvenliği;Virüs ve tehdit koruması;Hızlı tarama|Yerleşik Defender ile tarama yapar
bakim|Geri yükleme noktası|Ara: Geri yükleme noktası oluştur;C sürücüsü koruması: Açık;Oluştur|Sorun çıkarsa sistem ayarlarını geri almanı sağlar
bakim|Toz temizliği|PC'yi kapat, fişi çek;Fanı sabit tut;Basınçlı havayla temizle|Isınmaya bağlı yavaşlamayı azaltabilir
bakim|Windows güncellemesi|Win + I;Windows Update;Güncellemeleri denetle|Güvenlik ve hata düzeltmelerini yükler
bakim|Dosya Geçmişi yedeği|Harici disk tak;Ara: Dosya Geçmişi;Aç|Kişisel dosyalarını düzenli yedekler
"""

KOMUTLAR = {a.strip()[1:] for s in KUTUPHANE.strip().splitlines()
            for a in s.split("|", 2)[2].rsplit("|", 1)[0].split(";") if a.startswith(">")}
YASAK = re.compile(r"(regedit|kayıt defteri|registry|reg (add|delete)|bcdedit|diskpart|format [a-z]:|(diski|sürücüyü|bölümü) (biçimlendir|formatla)|system32|"
                   r"bios|uefi|overclock|hız aşırt|voltaj|defender.{0,20}kapat|güvenlik duvar.{0,20}kapat|"
                   r"antivir.{0,20}kapat|güncelleme.{0,20}devre dışı|sayfa dosyası|pagefile|services\.msc|"
                   r"remove-item|del /|rmdir|takeown|icacls|crack|aktivasyon|kms|indir ve çalıştır|https?://)", re.I)


def log(msg):
    satir = f"[{datetime.now(TR):%Y-%m-%d %H:%M:%S}] {msg}"
    print(satir, flush=True)
    with RAPOR.open("a", encoding="utf-8") as f:
        f.write(satir + "\n")


def tekrar(fn, ad, deneme=4, bekle=10):
    for i in range(deneme):
        try:
            return fn()
        except Exception as e:
            log(f"{ad} hata ({i + 1}/{deneme}): {str(e)[:300]}")
            if i == deneme - 1:
                raise
            time.sleep(bekle * 2 ** i + random.random() * 3)


def durum_oku():
    try:
        return json.loads(DURUM.read_text(encoding="utf-8"))
    except Exception:
        return {"videolar": [], "yorum_bekleyen": []}


def durum_yaz(d):
    d["videolar"] = d["videolar"][-500:]
    DURUM.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


def gecmis():
    if not GECMIS.exists():
        return []
    return [s.split("\t") for s in GECMIS.read_text(encoding="utf-8").splitlines() if "\t" in s]


# ---------------------------- GEMINI ---------------------------------------
def kesfet(anahtar):
    try:
        r = requests.get("https://generativelanguage.googleapis.com/v1beta/models?pageSize=200",
                         headers={"x-goog-api-key": anahtar}, timeout=30).json()
        ad = [m["name"].split("/")[-1] for m in r.get("models", [])]
        return sorted((a for a in ad if re.fullmatch(r"gemini-[\d.]+-flash(-lite)?", a)), reverse=True)
    except Exception:
        return []


def gemini(istem):
    anahtar = os.getenv("GEMINI_API_KEY")
    if not anahtar:
        return None
    for model in dict.fromkeys(MODELLER + kesfet(anahtar)):
        for i in range(3):
            try:
                r = requests.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                    headers={"x-goog-api-key": anahtar}, timeout=120,
                    json={"contents": [{"parts": [{"text": istem}]}],
                          "generationConfig": {"responseMimeType": "application/json"}})
                if r.status_code in (429, 500, 502, 503, 504):
                    time.sleep(5 * 2 ** i + random.random() * 3)
                    continue
                if r.status_code != 200:
                    log(f"Gemini {model}: HTTP {r.status_code}")
                    break
                parcalar = r.json()["candidates"][0]["content"]["parts"]
                metin = "".join(p.get("text", "") for p in parcalar if not p.get("thought"))
                return json.loads(re.search(r"\{.*\}", metin, re.S).group())
            except Exception as e:
                log(f"Gemini {model}: {str(e)[:150]}")
                time.sleep(3 * (i + 1))
    return None


# ---------------------------- KONU SEÇİMİ ----------------------------------
def kutuphane():
    for s in KUTUPHANE.strip().splitlines():
        kat, ad, kalan = s.split("|", 2)
        adimlar, etki = kalan.rsplit("|", 1)
        yield {"kat": kat, "ad": ad, "adimlar": adimlar.split(";"), "etki": etki}


def benzer(a, b):
    return difflib.SequenceMatcher(None, a.lower(), b.lower()).ratio() > 0.72


HAVUZ = Path("havuz_pc.json")
HIZ_ALANLARI = ["Windows hızlandırma", "oyun FPS ayarları", "RAM kullanımı", "ping ve internet",
                "SSD ve disk bakımı", "NVIDIA ve AMD ayarları", "başlangıç hızlandırma"]
PC_ALANLARI = ["Windows kısayolları", "Dosya Gezgini", "Chrome ve Edge tarayıcı", "bilgisayar güvenliği",
               "yedekleme", "donanım bakımı", "sorun giderme", "Word ve Excel kısayolları",
               "ses ve mikrofon ayarları", "klavye, fare ve monitör", "laptop pil ömrü", "Windows araçları",
               "erişilebilirlik ayarları", "yazıcı, Bluetooth ve USB sorunları"]


def imza(adimlar):
    return re.sub(r"\W+", "", " ".join(adimlar).lower())


def havuz_uret(alan, eski, imzalar):
    """Tek istekte 15 aday üretir, filtreler, ikinci istekle topluca denetletir."""
    d = gemini(f"""Windows 10/11 kullananlar için '{alan}' alanında 15 FARKLI, gerçek ve zararsız ipucu üret.
Konu bilgisayar dışına çıkmasın. Klavye kısayolu veya menü adımı ver. Komut yalnızca şu listeden aynen
alınabilir ve başına > konur: {sorted(KOMUTLAR)}
Regedit, BIOS, hizmet/güvenlik kapatma, sistem dosyası silme, üçüncü parti indirme YASAK. Abartma.
Bunları TEKRAR ETME: {eski}
JSON: {{"ipuclari":[{{"ad":"kısa başlık","adimlar":["en fazla 3 adım, her biri en çok 40 karakter"],"etki":""}}]}}""")
    adaylar = []
    for k in (d or {}).get("ipuclari", []):
        try:
            adimlar = [str(a).strip() for a in k["adimlar"]][:3]
            ad, etki = str(k["ad"]).strip()[:60], str(k["etki"]).strip()
            if (not adimlar or any(len(a) > 70 for a in adimlar) or YASAK.search(" ".join([ad, etki, *adimlar]))
                    or any(a.startswith(">") and a[1:].strip() not in KOMUTLAR for a in adimlar)
                    or imza(adimlar) in imzalar or any(benzer(ad, e) for e in eski + [x["ad"] for x in adaylar])):
                continue
            adaylar.append({"kat": alan, "ad": ad, "adimlar": adimlar, "etki": etki})
        except Exception:
            continue
    if not adaylar:
        return []
    liste = json.dumps(dict(enumerate(adaylar)), ensure_ascii=False)
    onay = gemini(f"""Şüpheci bir Windows uzmanısın. Yalnızca menü yolu/kısayolu gerçekten var olan, iddiası doğru,
veri kaybı ve sistem bozma riski olmayan ipuçlarının numaralarını ver. Emin değilsen alma.
{liste}
JSON: {{"onayli":[0,1]}}""")
    secilen = {int(i) for i in (onay or {}).get("onayli", []) if str(i).isdigit()}
    return [k for i, k in enumerate(adaylar) if i in secilen]


def yeni_konu(eski):
    """Kütüphane bitince: önce hızlandırma alanları, çıkmazsa diğer bilgisayar alanları."""
    try:
        veri = json.loads(HAVUZ.read_text(encoding="utf-8"))
    except Exception:
        veri = {"havuz": [], "imzalar": []}
    havuz = [k for k in veri["havuz"] if not any(benzer(k["ad"], e) for e in eski)]
    if not havuz:
        imzalar = set(veri["imzalar"]) | {imza(k["adimlar"]) for k in kutuphane()}
        for alan in random.sample(HIZ_ALANLARI, 3) + random.sample(PC_ALANLARI, 5):
            havuz = havuz_uret(alan, eski, imzalar)
            if havuz:
                veri["imzalar"] += [imza(k["adimlar"]) for k in havuz]
                break
    veri["havuz"] = havuz
    HAVUZ.write_text(json.dumps(veri, ensure_ascii=False, indent=1), encoding="utf-8")
    return havuz[0] if havuz else None


def konu_sec(puan):
    kayitlar = gecmis()
    eski = [k[2] for k in kayitlar if len(k) > 2]
    tum = list(kutuphane())
    kalan = [k for k in tum if k["ad"] not in eski]
    kategoriler = list(dict.fromkeys(k["kat"] for k in tum))
    son = [k[1].replace("uzun:", "") for k in kayitlar][-5:]
    adaylar = [k for k in kategoriler if k not in son] or kategoriler
    if kalan:
        adaylar = [k for k in adaylar if any(x["kat"] == k for x in kalan)] or list({x["kat"] for x in kalan})
    # En çok izlenen kategorilere hafif öncelik (en fazla 2 kat)
    kat = random.choices(adaylar, [puan.get(k, 1.0) for k in adaylar])[0]
    if kalan:
        return random.choice([k for k in kalan if k["kat"] == kat])
    konu = yeni_konu(eski)
    if not konu:
        raise RuntimeError("Güvenli ve yeni konu bulunamadı; tekrar yayınlamamak için atlandı")
    return konu


def senaryo(konu):
    n = len(konu["adimlar"])
    d = gemini(f"""Sen enerjik bir Türk teknoloji YouTuber'ısın. Samimi günlük Türkçe, hızlı, spiker dili yok.
Konu: {konu['ad']}. Ekranda gösterilen adımlar (değiştirme, yenisini ekleme): {konu['adimlar']}
Gerçek etkisi (bunu AŞMA, 'uçurur, kesin FPS' gibi yalan vaat yok): {konu['etki']}
Toplam 90-110 kelime. 'kanca' ilk 2 saniyede durduran, merak uyandıran tek kısa cümle (en çok 9 kelime).
'kapanis' cümlesi kaydetmeye ve yoruma çağırsın, sonu kancaya bağlansın.
JSON: {{"kanca":"","ekran_kanca":"en çok 5 kelime","baslik":"arama odaklı, en çok 60 karakter",
"giris":"sorunu anlatan 1-2 cümle","adimlar":["tam {n} adet, her adım için 1-2 cümle"],
"fayda":"ne işe yaradığı ve dürüst bir uyarı/ipucu","kapanis":""}}""")
    try:
        assert len(d["adimlar"]) == n
        metin = [d[k] for k in ("kanca", "giris", "fayda", "kapanis")] + d["adimlar"]
        assert all(isinstance(m, str) and m.strip() for m in metin)
        assert 55 <= len(" ".join(metin).split()) <= 150
        # Seslendirmede listede olmayan tehlikeli bir şey söylenmesin
        izinli = " ".join(konu["adimlar"])
        for m in YASAK.finditer(" ".join(metin)):
            assert m.group().lower() in izinli.lower()
        d["ekran_kanca"], d["baslik"] = str(d["ekran_kanca"])[:40], str(d["baslik"])[:70]
        return d
    except Exception:
        log("Gemini senaryosu kullanılamadı, hazır şablon devrede")
        kal = ["Sonra sıradaki adım: {}.", "Şimdi de şunu yap: {}."]
        return {"kanca": f"Bunu bilmiyorsan dur: {konu['ad']}!", "ekran_kanca": "BUNU BİLİYOR MUYDUN?",
                "baslik": konu["ad"],
                "giris": "Bilgisayarında sorun yaşıyorsan hemen format atma. Önce şu basit şeyi bir dene.",
                "adimlar": [("Ekranda gördüğün komutu yaz." if a.startswith(">") else
                             ("İlk olarak: {}.".format(a) if i == 0 else kal[i % 2].format(a)))
                            for i, a in enumerate(konu["adimlar"])],
                "fayda": f"Peki ne işe yarıyor? {konu['etki']}. Ekrandaki adımları sırasıyla uygula.",
                "kapanis": "Lazım olunca bulmak için videoyu kaydet, sonucu da yorumlara yaz. Çünkü bunu bilmiyorsan..."}


# ---------------------------- SES ------------------------------------------
def ffmpeg(*a):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *map(str, a)], check=True, timeout=900)


def wav_oku(p):
    with wave.open(str(p), "rb") as w:
        return np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768


async def edge(metin, yol):
    import edge_tts
    c = edge_tts.Communicate(metin, "tr-TR-AhmetNeural", rate="+7%", pitch="-2Hz", boundary="WordBoundary")
    kelimeler = []
    with open(yol, "wb") as f:
        async for p in c.stream():
            if p["type"] == "audio":
                f.write(p["data"])
            elif p["type"] == "WordBoundary":
                kelimeler.append((p["text"], p["offset"] / 1e7, (p["offset"] + p["duration"]) / 1e7))
    return kelimeler


def seslendir(metin, klasor, i):
    ham, cikti = klasor / f"h{i}.mp3", klasor / f"s{i}.wav"
    kelimeler = []
    try:
        kelimeler = tekrar(lambda: asyncio.run(asyncio.wait_for(edge(metin, ham), 90)), "edge-tts", 3, 5)
        if not ham.stat().st_size:
            raise RuntimeError("boş ses")
    except Exception:
        # Yedek: internetsiz çalışan Piper Türkçe sesi
        ham = klasor / f"h{i}.wav"
        model = Path("voices/tr_TR-dfki-medium.onnx")
        subprocess.run([sys.executable, "-m", "piper", "-m", str(model), "-f", str(ham), "--", metin],
                       check=True, timeout=180)
        log("Piper yedek sesi kullanıldı")
    ffmpeg("-i", ham, "-af", "highpass=f=80,equalizer=f=160:t=q:w=1:g=2.5,equalizer=f=3200:t=q:w=1.2:g=2,"
           "acompressor=threshold=-18dB:ratio=3:attack=8:release=120", "-ar", SR, "-ac", 1, cikti)
    ses = wav_oku(cikti)
    sure = len(ses) / SR
    if not kelimeler:  # kelime zamanı yoksa harf sayısına göre dağıt
        ks = metin.split()
        top, t = sum(len(k) + 2 for k in ks), 0.0
        for k in ks:
            d = sure * (len(k) + 2) / top
            kelimeler.append((k, t, t + d))
            t += d
    return ses, kelimeler


def ses_hazirla(sc, klasor):
    metinler = [sc["kanca"], sc["giris"], *sc["adimlar"], sc["fayda"], sc["kapanis"]]
    parcalar = [seslendir(m, klasor, i) for i, m in enumerate(metinler)]
    toplam = sum(len(s) / SR for s, _ in parcalar)
    hiz = min(toplam / 48, 1.2) if toplam > 48 else max(toplam / 36, 0.9) if toplam < 36 else 1.0
    sahneler, kelimeler, sesler, t = [], [], [], 0.15
    sesler.append(np.zeros(int(t * SR), np.float32))
    for i, (ses, ks) in enumerate(parcalar):
        if hiz != 1.0:
            ffmpeg("-i", klasor / f"s{i}.wav", "-af", f"atempo={hiz:.3f}", klasor / f"a{i}.wav")
            ses = wav_oku(klasor / f"a{i}.wav")
        kelimeler.append([(k, a / hiz + t, b / hiz + t) for k, a, b in ks])
        sure = len(ses) / SR + 0.12
        sahneler.append((t, t + sure))
        sesler += [ses, np.zeros(int(0.12 * SR), np.float32)]
        t += sure
    konusma = np.concatenate(sesler)
    if len(konusma) < 35 * SR:
        konusma = np.pad(konusma, (0, 35 * SR - len(konusma)))
    return konusma[:59 * SR], sahneler, kelimeler


def miks(konusma, sahneler, tik_zamanlari, yol):
    n = len(konusma)
    t = np.arange(n) / SR
    muzik = np.zeros(n)
    akorlar = [(110, 164.8, 220), (87.3, 130.8, 174.6), (98, 146.8, 196), (82.4, 123.5, 164.8)]
    for i in range(int(n / SR / 4) + 1):
        a, b = i * 4 * SR, min((i + 1) * 4 * SR, n)
        if a >= n:
            break
        x = t[: b - a]
        zarf = np.minimum(1, np.minimum(x / 0.6, (x[-1] - x) / 0.6 + 0.01))
        muzik[a:b] = sum(np.sin(2 * np.pi * f * x) for f in akorlar[i % 4]) * zarf
    muzik += 1.5 * np.sin(2 * np.pi * 55 * t) * np.exp(-((t % 0.5) * 9))  # nabız
    muzik *= 10 ** (-28 / 20) / max(np.abs(muzik).max(), 1e-9)
    mix = konusma + muzik.astype(np.float32)

    def ekle(sinyal, an):
        a = int(an * SR)
        b = min(a + len(sinyal), n)
        if b > a:
            mix[a:b] += sinyal[: b - a].astype(np.float32)

    rng = np.random.default_rng()
    x = np.linspace(0, 1, int(0.45 * SR))
    whoosh = np.convolve(rng.standard_normal(len(x)), np.ones(24) / 24, "same") * np.sin(np.pi * x) ** 3 * 0.6
    for a, _ in sahneler:
        ekle(whoosh, max(0, a - 0.2))
    tik = rng.standard_normal(500) * np.exp(-np.arange(500) / 70) * 0.09
    for z in tik_zamanlari:
        ekle(tik, z)
    ham = yol.with_suffix(".ham.wav")
    with wave.open(str(ham), "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(SR)
        w.writeframes((np.clip(mix, -1, 1) * 32767).astype(np.int16).tobytes())
    ffmpeg("-i", ham, "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-ar", SR, yol)


# ---------------------------- GÖRÜNTÜ --------------------------------------
FONTLAR = {}


def font(boy, mono=False):
    if (boy, mono) not in FONTLAR:
        ad = "DejaVuSansMono-Bold.ttf" if mono else "DejaVuSans-Bold.ttf"
        FONTLAR[boy, mono] = ImageFont.truetype(f"/usr/share/fonts/truetype/dejavu/{ad}", boy)
    return FONTLAR[boy, mono]


def buyuk(s):
    return s.replace("i", "İ").replace("ı", "I").upper()


def sar(metin, f, genislik):
    satirlar, s = [], ""
    for k in metin.split():
        while f.getlength(k) > genislik:  # tek parça çok uzunsa böl
            i = max(1, int(len(k) * genislik / f.getlength(k)) - 1)
            satirlar += [s] if s else []
            satirlar.append(k[:i])
            s, k = "", k[i:]
        if s and f.getlength(f"{s} {k}") > genislik:
            satirlar.append(s)
            s = k
        else:
            s = f"{s} {k}".strip()
    return satirlar + [s]


def sigdir(metin, genislik, yukseklik, boy, mono=False):
    while True:
        f = font(boy, mono)
        s = sar(metin, f, genislik)
        if len(s) * boy * 1.3 <= yukseklik or boy <= 26:
            return f, s, int(boy * 1.3)
        boy -= 4


RENKLER = [(0, 240, 255), (255, 60, 172), (125, 255, 90), (255, 190, 40)]


class Arkaplan:
    def __init__(self, W=W, H=H):
        self.W, self.H = W, H
        y = np.linspace(0, 1, H)[:, None]
        g = np.array([8, 10, 20]) * (1 - y) + np.array([18, 8, 34]) * y
        self.taban = Image.fromarray(np.repeat(g[:, None, :], W, 1).astype(np.uint8))
        self.p = [(random.random() * W, random.random() * H, random.uniform(20, 90), random.uniform(2, 5))
                  for _ in range(60)]

    def ciz(self, t, renk):
        W, H = self.W, self.H
        im = self.taban.copy()
        d = ImageDraw.Draw(im)
        cizgi = tuple(12 + c // 14 for c in renk)
        for x in range(0, W + 90, 90):
            xx = x - (t * 12) % 90
            d.line([(xx, 0), (xx, H)], fill=cizgi, width=2)
        for y in range(0, H + 90, 90):
            yy = y + (t * 30) % 90 - 90
            d.line([(0, yy), (W, yy)], fill=cizgi, width=2)
        for x, y, hiz, r in self.p:
            yy = (y - t * hiz) % H
            d.ellipse([x - r, yy - r, x + r, yy + r], fill=tuple(c // 2 for c in renk))
        return im


def ortala(d, y, metin, f, renk, golge=4):
    d.text((W / 2, y), metin, font=f, fill=renk, anchor="ma", stroke_width=golge, stroke_fill=(0, 0, 0))


def terminal(d, adimlar, aktif, ilerleme, renk, yonetici):
    d.rounded_rectangle([50, 340, 1030, 1260], 30, fill=(10, 12, 16), outline=renk, width=4)
    for i, c in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        d.ellipse([85 + i * 50, 370, 113 + i * 50, 398], fill=c)
    d.text((540, 367), "PowerShell (Yönetici)" if yonetici else "PowerShell", font=font(30, True), fill=(170, 180, 190), anchor="ma")
    y = 450
    komutlar = [a for a in adimlar if a.startswith(">")]
    alan = 700 // len(komutlar)
    for i, a in enumerate(adimlar[: aktif + 1]):
        if not a.startswith(">"):
            continue
        tam = "> " + a[1:].strip()
        f, satirlar, ara = sigdir(tam, 890, alan - 30, 56, True)
        kalan = len(tam) if i < aktif else int(len(tam) * ilerleme)
        for j, s in enumerate(satirlar):
            yaz = s[: max(0, kalan)]
            imlec = "█" if i == aktif and 0 <= kalan <= len(s) else ""
            d.text((90, y + j * ara), yaz + imlec, font=f, fill=(125, 255, 140))
            kalan -= len(s) + 1
        y += len(satirlar) * ara + 50
    d.text((90, 1190), "Komutu aynen yaz, sonra Enter", font=font(34, True), fill=(150, 160, 175))


def kartlar(d, adimlar, aktif, ilerleme, renk):
    n = len(adimlar)
    yuk = min(280, 900 // n - 30)
    ust = 800 - (n * (yuk + 30)) // 2
    for i, a in enumerate(adimlar[: aktif + 1]):
        kay = int((1 - min(1, ilerleme * 5)) ** 3 * 1100) if i == aktif else 0
        y = ust + i * (yuk + 30)
        d.rounded_rectangle([60 + kay, y, 1020 + kay, y + yuk], 34, fill=(22, 26, 44),
                            outline=renk if i == aktif else (70, 80, 110), width=6 if i == aktif else 3)
        d.ellipse([90 + kay, y + yuk / 2 - 42, 174 + kay, y + yuk / 2 + 42], fill=renk)
        d.text((132 + kay, y + yuk / 2), str(i + 1), font=font(48), fill=(0, 0, 0), anchor="mm")
        metin = a[1:].strip() if a.startswith(">") else a
        f, satirlar, ara = sigdir(metin, 760, yuk - 40, 58, a.startswith(">"))
        for j, s in enumerate(satirlar):
            d.text((210 + kay, y + yuk / 2 + (j - (len(satirlar) - 1) / 2) * ara), s, font=f,
                   fill=(240, 245, 255), anchor="lm")


def altyazi_gruplari(kelimeler):
    """Sahne sınırını aşmayan, en fazla 2 satırlık kısa gruplar."""
    gruplar = []
    for sahne in kelimeler:
        g = []
        for k in sahne:
            if g and (len(g) == 4 or sum(len(x[0]) + 1 for x in g) + len(k[0]) > 30):
                gruplar.append(g)
                g = []
            g.append(k)
        if g:
            gruplar.append(g)
    return gruplar


def altyazi(d, gruplar, t):
    g = next((g for g in reversed(gruplar) if g[0][1] <= t <= g[-1][2] + 0.25), None)
    if not g:
        return
    boy = 62
    while boy > 30 and any(font(boy).getlength(k[0]) > 860 for k in g):
        boy -= 4
    f, bosluk = font(boy), font(boy).getlength(" ")
    satirlar, s, gen = [], [], 0
    for i, k in enumerate(g):
        u = f.getlength(k[0])
        if s and gen + bosluk + u > 860:
            satirlar.append((s, gen))
            s, gen = [], 0
        gen += u + (bosluk if s else 0)
        s.append((i, k[0], u))
    satirlar.append((s, gen))
    aktif = max((i for i, k in enumerate(g) if k[1] <= t), default=0)
    y = 1420 - len(satirlar) * 42
    for s, gen in satirlar[:2]:
        x = (W - gen) / 2
        for i, k, u in s:
            d.text((x, y), k, font=f, fill=(255, 230, 0) if i == aktif else (255, 255, 255),
                   stroke_width=7, stroke_fill=(0, 0, 0))
            x += u + bosluk
        y += 84


def daktilo_suresi(sahne):
    a, b = sahne
    return max(0.5, (b - a) * 0.55)


def video_uret(konu, sc, sahneler, kelimeler, sure, ses, cikti):
    bg, gruplar = Arkaplan(), altyazi_gruplari(kelimeler)
    term = any(a.startswith(">") for a in konu["adimlar"])
    hata = cikti.with_suffix(".log")
    with hata.open("wb") as hl:
        p = subprocess.Popen(
            ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
             "-r", str(FPS), "-i", "-", "-i", str(ses), "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
             "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart",
             str(cikti)], stdin=subprocess.PIPE, stderr=hl)
        for kare in range(int(sure * FPS)):
            t = kare / FPS
            # 0: kanca, 1: giriş, 2..: adımlar, son iki: fayda ve kapanış
            no = max((i for i, s in enumerate(sahneler) if s[0] <= t), default=0)
            renk = RENKLER[no % len(RENKLER)]
            im = bg.ciz(t, renk)
            d = ImageDraw.Draw(im)
            # Üst alan (120-280): kanca
            olcek = 1 + 0.12 * max(0, 1 - t / 0.4)
            baslik = "KAYDET & YORUM YAZ" if no == len(sahneler) - 1 else buyuk(sc["ekran_kanca"])
            f, satirlar, ara = sigdir(baslik, 860, 150, 64)
            f = font(int(f.size * min(olcek, 1.06)))
            d.rounded_rectangle([60, 120, 1020, 280], 28, fill=(14, 14, 28), outline=renk, width=4)
            for j, s in enumerate(satirlar[:2]):
                d.text((540, 200 + (j - (len(satirlar[:2]) - 1) / 2) * ara), s, font=f,
                       fill=(255, 255, 255), anchor="mm")
            # Orta alan (320-1280)
            adim = no - 2
            if adim < 0:
                f2, s2, a2 = sigdir(buyuk(konu["ad"]), 900, 600, 100)
                for j, s in enumerate(s2):
                    ortala(d, 800 - len(s2) * a2 / 2 + j * a2, s, f2, renk, 8)
            else:
                aktif = min(adim, len(konu["adimlar"]) - 1)
                a, _ = sahneler[aktif + 2]
                ilerleme = min(1, (t - a) / daktilo_suresi(sahneler[aktif + 2])) if adim == aktif else 1
                if term:
                    terminal(d, konu["adimlar"], aktif, ilerleme, renk, "yönetici" in konu["etki"])
                else:
                    kartlar(d, konu["adimlar"], aktif, ilerleme, renk)
            altyazi(d, gruplar, t)
            d.rectangle([0, 0, W * t / sure, 10], fill=renk)  # ilerleme çubuğu
            try:
                p.stdin.write(im.tobytes())
            except BrokenPipeError:
                break
        p.stdin.close()
        if p.wait(timeout=600):
            raise RuntimeError("ffmpeg: " + hata.read_text(errors="ignore")[-500:])


def uret(konu, klasor):
    sc = senaryo(konu)
    konusma, sahneler, kelimeler = ses_hazirla(sc, klasor)
    sure = len(konusma) / SR
    tikler = []
    for i, a in enumerate(konu["adimlar"]):
        bas = sahneler[i + 2][0]
        if a.startswith(">"):
            d, n = daktilo_suresi(sahneler[i + 2]), len(a)
            tikler += [bas + d * j / n for j in range(0, n, 2)]
        else:
            tikler.append(bas + 0.1)
    miks(konusma, sahneler, tikler, klasor / "ses.wav")
    video_uret(konu, sc, sahneler, kelimeler, sure, klasor / "ses.wav", klasor / "short.mp4")
    log(f"Video hazır: {sure:.1f} sn")
    return sc, klasor / "short.mp4"


# ---------------------------- YOUTUBE --------------------------------------
def youtube():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    c = Credentials(None, refresh_token=os.environ["YT_REFRESH_TOKEN_PC"],
                    client_id=os.environ["YT_CLIENT_ID"], client_secret=os.environ["YT_CLIENT_SECRET"],
                    token_uri="https://oauth2.googleapis.com/token")
    tekrar(lambda: c.refresh(Request()), "OAuth")
    return build("youtube", "v3", credentials=c, cache_discovery=False)


def kategori_puanlari(yt, d):
    try:
        v = [x for x in d["videolar"] if x["t"] < time.time() - 3 * 86400][-50:]
        if len(v) < 20:
            return {}
        r = yt.videos().list(part="statistics", id=",".join(x["id"] for x in v)).execute()
        say = {i["id"]: int(i["statistics"].get("viewCount", 0)) for i in r["items"]}
        kat = {}
        for x in v:
            kat.setdefault(x["kat"], []).append(say.get(x["id"], 0))
        ort = sum(say.values()) / max(len(say), 1) or 1
        return {k: min(2.0, max(0.7, sum(s) / len(s) / ort)) for k, s in kat.items()}
    except Exception as e:
        log(f"İstatistik alınamadı: {e}")
        return {}


def yukle(yt, yol, konu, sc):
    ek = " #shorts #bilgisayar #fps #windows #pchipuçları"
    baslik = re.sub(r"[<>]", "", sc["baslik"])[: 99 - len(ek)].strip() + ek
    adimlar = "\n".join(f"{i}) {a.lstrip('>').replace('>', '›')}" for i, a in enumerate(konu["adimlar"], 1))
    aciklama = (f"{konu['ad']}\n\nADIM ADIM:\n{adimlar.replace('<', '')}\n\nNe işe yarar: {konu['etki']}\n\n"
                "Kaydet, lazım olunca bak.\n"
                + (f"Uzun rehberler kanaldaki '{LISTE_UZUN}' listesinde.\n" if durum_oku().get("uzunlar") else "")
                + ek.strip())
    govde = {"snippet": {"title": baslik, "description": re.sub(r"https?://\S+", "", aciklama),
                         "tags": ["bilgisayar hızlandırma", "fps artırma", "ram temizleme", "windows 11",
                                  "windows 10", "ping düşürme", "pc ipuçları", konu["ad"]],
                         "categoryId": "28", "defaultLanguage": "tr", "defaultAudioLanguage": "tr"},
             "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False}}
    return gonder(yt, yol, govde)


def gonder(yt, yol, govde):
    from googleapiclient.http import MediaFileUpload
    istek = yt.videos().insert(part="snippet,status", body=govde,
                               media_body=MediaFileUpload(str(yol), chunksize=4 * 1024 * 1024, resumable=True))
    cevap, hatalar = None, 0
    while cevap is None:  # aynı oturumdan devam eder, çift yükleme olmaz
        try:
            _, cevap = istek.next_chunk()
        except Exception as e:
            hatalar += 1
            log(f"Yükleme hatası {hatalar}: {str(e)[:300]}")
            if hatalar > 5 or "uploadLimitExceeded" in str(e) or "quotaExceeded" in str(e):
                raise
            time.sleep(10 * hatalar)
    return cevap["id"]


def yorumla(yt, d):
    metinler = ["Sende işe yaradı mı? Kaç GB yer açıldı / FPS arttı, yorumlara yaz! 👇",
                "Denedin mi? Sonucu yaz: işe yaradı mı yaramadı mı? 👇",
                "Sırada hangi sorunu çözelim: FPS mi, ping mi, yavaş açılış mı? 👇"]
    for x in list(d["yorum_bekleyen"]):
        try:
            yt.commentThreads().insert(part="snippet", body={"snippet": {
                "videoId": x["id"], "topLevelComment": {"snippet": {"textOriginal": random.choice(metinler)}}}
            }).execute()
            d["yorum_bekleyen"].remove(x)
            log(f"Yorum atıldı: {x['id']}")
        except Exception as e:
            x["deneme"] = x.get("deneme", 0) + 1
            log(f"Yorum ertelendi: {str(e)[:200]}")
            if x["deneme"] >= 4:
                d["yorum_bekleyen"].remove(x)
    durum_yaz(d)


LISTE_UZUN, LISTE_KISA = "PC Hızlandırma ve FPS Rehberleri", "Kısa PC İpuçları"


def listeye_ekle(yt, d):
    idler = d.setdefault("listeler", {})
    for x in list(d.setdefault("liste_bekleyen", [])):
        try:
            ad = x["liste"]
            if ad not in idler:
                istek = yt.playlists().list(part="snippet", mine=True, maxResults=50)
                while istek and ad not in idler:
                    c = istek.execute()
                    idler.update({p["snippet"]["title"]: p["id"] for p in c["items"] if p["snippet"]["title"] == ad})
                    istek = yt.playlists().list_next(istek, c)
            if ad not in idler:
                idler[ad] = yt.playlists().insert(part="snippet,status", body={
                    "snippet": {"title": ad}, "status": {"privacyStatus": "public"}}).execute()["id"]
            yt.playlistItems().insert(part="snippet", body={"snippet": {
                "playlistId": idler[ad], "resourceId": {"kind": "youtube#video", "videoId": x["id"]}}}).execute()
            d["liste_bekleyen"].remove(x)
        except Exception as e:
            x["deneme"] = x.get("deneme", 0) + 1
            log(f"Listeye ekleme ertelendi: {str(e)[:200]}")
            if x["deneme"] >= 6:
                d["liste_bekleyen"].remove(x)
    durum_yaz(d)


def token_al():
    from google_auth_oauthlib.flow import InstalledAppFlow
    ayar = {"installed": {"client_id": input("Client ID: ").strip(),
                          "client_secret": input("Client secret: ").strip(),
                          "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                          "token_uri": "https://oauth2.googleapis.com/token"}}
    c = InstalledAppFlow.from_client_config(ayar, SCOPES).run_local_server(
        port=0, prompt="consent", access_type="offline")
    print("\nYT_REFRESH_TOKEN_PC =", c.refresh_token)


def calistir(test):
    simdi = datetime.now(TR)
    KALP.write_text(f"{simdi.isoformat()}\n", encoding="utf-8")
    d = durum_oku()
    bugun = sum(1 for k in gecmis()
                if k[0].startswith(f"{simdi:%Y-%m-%d}") and not k[1].startswith("uzun:"))
    beklenen = (simdi.hour >= 14) + (simdi.hour >= 20)
    zorla = os.getenv("ZORLA") == "true"
    yt = None
    if not test:
        yt = youtube()
        yorumla(yt, d)
        listeye_ekle(yt, d)
        if bugun >= beklenen and not zorla:
            log("Bu saat için video zaten yüklendi / henüz zamanı değil")
            return
    konu = konu_sec(kategori_puanlari(yt, d) if yt else {})
    log(f"Konu: [{konu['kat']}] {konu['ad']}")
    with tempfile.TemporaryDirectory() as tmp:
        sc, video = tekrar(lambda: uret(konu, Path(tmp)), "Üretim", 3, 20)
        if test:
            Path("test_short.mp4").write_bytes(video.read_bytes())
            return
        vid = yukle(yt, video, konu, sc)
    with GECMIS.open("a", encoding="utf-8") as f:
        f.write(f"{datetime.now(TR):%Y-%m-%d %H:%M}\t{konu['kat']}\t{konu['ad']}\t{vid}\n")
    d["videolar"].append({"id": vid, "kat": konu["kat"], "t": time.time()})
    d["yorum_bekleyen"].append({"id": vid})
    d.setdefault("liste_bekleyen", []).append({"id": vid, "liste": LISTE_KISA})
    durum_yaz(d)
    listeye_ekle(yt, d)
    log(f"YÜKLENDİ: https://youtube.com/shorts/{vid} (kütüphanede kalan: "
        f"{len([k for k in kutuphane() if k['ad'] not in {g[2] for g in gecmis()}])})")
    time.sleep(90)
    yorumla(yt, d)


if __name__ == "__main__":
    if "--token" in sys.argv:
        token_al()
        sys.exit()
    try:
        calistir("--test" in sys.argv)
    except Exception:
        log("BAŞARISIZ:\n" + traceback.format_exc()[-1500:])
        sys.exit(1)  # GitHub e-posta ile uyarsın; sonraki cron yeniden dener
    finally:
        if RAPOR.exists():
            RAPOR.write_text("\n".join(RAPOR.read_text(encoding="utf-8").splitlines()[-1500:]) + "\n",
                             encoding="utf-8")
