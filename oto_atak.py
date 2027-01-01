"""Oto Atak — tarayıcı oyunu için tuş otomasyonu.

Saldırı: hedef seç (Tab) · 1 saldırı · 2-7 beceriler (her biri kendi bekleme süresiyle).
Ek (arka plan modunda): otomatik iksir, akıllı hedef seçme, ölünce/uyarı çıkınca durup sesli uyarı.
Ayrıca: güçlendirme (buff) tuşları, "X dakika sonra dur" zamanlayıcısı.
F6: rota kaydı başlat / bitir   ·   F7: başlat / durdur   ·   F9: programı kapat
Ayarlar bu dosyanın yanındaki oto_atak_ayar.json dosyasına kaydedilir.
"""
import itertools
import json
import math
import os
import random
import re
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk

from pynput import keyboard

SURUM = "3.3.4"
GUNCELLEME_ADRES = "https://raw.githubusercontent.com/tunahanom45/oto-atak/main/"
# GitHub'ın önbelleksiz adresi (raw adresi yeni dosyaları 5 dakikaya kadar gecikmeli verebiliyor)
GUNCELLEME_API = "https://api.github.com/repos/tunahanom45/oto-atak/contents/"


def _surum_sayi(v: str) -> tuple:
    try:
        return tuple(int(x) for x in v.strip().split("."))
    except ValueError:
        return (0,)


def kendini_guncelle() -> bool:
    """Açılışta yeni sürüm var mı bakar; varsa dosyaları indirir, SHA-256 ile doğrular ve değiştirir.
    True dönerse program yeniden başlatılmalı. İnternet yoksa sessizce devam eder."""
    import hashlib
    import urllib.request
    klasor = os.path.dirname(os.path.abspath(__file__))

    def yaz(t):
        try:
            with open(os.path.join(klasor, "oto_atak_guncelleme.txt"), "a", encoding="utf-8") as f:
                f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + t + "\n")
        except OSError:
            pass
    def son_kayit() -> str:
        """Depodaki en son kaydın numarası: git'in kendi adresinden. Ne gecikmesi ne saatlik sınırı var; bu numarayla
        indirilen dosya hep o sürümün kendisidir (raw adresi "main" ile 5 dakikaya kadar eski dosya verebiliyordu)."""
        try:
            iste = urllib.request.Request("https://github.com/tunahanom45/oto-atak.git/info/refs?service=git-upload-pack",
                                          headers={"User-Agent": "git/2.40"})
            with urllib.request.urlopen(iste, timeout=6) as y:
                m = re.search(rb"([0-9a-f]{40}) refs/heads/main\b", y.read(200000))
            return m.group(1).decode() if m else ""
        except Exception as e:
            yaz("son kayıt okunamadı: %r" % e)
            return ""
    kayit = son_kayit()

    def indir(ad: str, sure: int) -> bytes:
        """Önce son kaydın adresi, sonra önbelleksiz API, olmazsa raw adresi."""
        if kayit:
            try:
                with urllib.request.urlopen(GUNCELLEME_ADRES.replace("/main/", "/%s/" % kayit) + ad, timeout=sure) as y:
                    return y.read()
            except Exception as e:
                yaz("kayıttan indirilemedi (%s): %r" % (ad, e))
        try:
            iste = urllib.request.Request(GUNCELLEME_API + ad + "?ref=main",
                                          headers={"Accept": "application/vnd.github.raw", "User-Agent": "OtoAtak"})
            with urllib.request.urlopen(iste, timeout=sure) as y:
                return y.read()
        except Exception as e:
            yaz("API'den indirilemedi (%s): %r" % (ad, e))
        with urllib.request.urlopen(GUNCELLEME_ADRES + ad + "?t=%d" % time.time(), timeout=sure) as y:
            return y.read()

    try:
        bilgi = json.loads(indir("surum.json", 6).decode("utf-8"))
        if _surum_sayi(bilgi.get("surum", "0")) <= _surum_sayi(SURUM):
            yaz("güncel: %s (sunucu %s)" % (SURUM, bilgi.get("surum")))
            return False
        yeni = {}
        for ad, ozet in bilgi.get("dosyalar", {}).items():
            if "/" in ad or "\\" in ad or ad.startswith("."):
                continue                      # yalnızca bu klasördeki dosyalar
            try:                              # değişmeyen dosyayı indirme (GitHub'ın saatlik sınırı dolmasın)
                with open(os.path.join(klasor, ad), "rb") as f:
                    if hashlib.sha256(f.read()).hexdigest() == ozet:
                        continue
            except OSError:
                pass
            for deneme in range(3):           # yeni yayında sunucu kısa süre eski kopyayı verebiliyor
                veri = indir(ad, 20)
                if hashlib.sha256(veri).hexdigest() == ozet:
                    break
                time.sleep(1.5)
            else:
                yaz("bozuk indirme: %s" % ad)
                return False                  # bozuk indirme: hiçbir şeyi değiştirme
            yeni[ad] = veri
        for ad, veri in yeni.items():
            gecici = os.path.join(klasor, ad + ".yeni")
            with open(gecici, "wb") as f:
                f.write(veri)
            os.replace(gecici, os.path.join(klasor, ad))
        yaz("güncellendi: %s -> %s" % (SURUM, bilgi.get("surum")))
        return bool(yeni)
    except Exception as e:
        yaz("güncelleme yapılamadı: %r" % e)
        return False


# Birden çok oyun için ayrı kopyalar: OtoAtak_Baslat2.bat → --ikinci (2), OtoAtak_Baslat3.bat → --kopya=3 (3).
# OtoAtak_Baslat4.bat → --kopya=4 (4; kısayollar F1 / F2 / Pause).
# Her kopyanın ayrı tarayıcısı (port 9222/9223/9224/9225), ayrı ayar ve rota dosyası, ayrı kısayolları var.
KOPYA = 2 if "--ikinci" in sys.argv else 1
for _a in sys.argv:
    if _a.startswith("--kopya=") and _a[8:].isdigit():
        KOPYA = max(1, min(4, int(_a[8:])))
IKINCI = KOPYA > 1                 # birinci değil (boss takibi yalnızca birincide)
_EK = "" if KOPYA == 1 else "_%d" % KOPYA
_KLASOR = os.path.dirname(os.path.abspath(__file__))
AYAR_DOSYA = os.path.join(_KLASOR, "oto_atak_ayar%s.json" % _EK)
BOSS_DOSYA = os.path.join(_KLASOR, "oto_atak_bosslar.json")
ROTA_DOSYA = os.path.join(_KLASOR, "oto_atak_rota%s.json" % _EK)
# kısayollar: (ad, Windows tuş kodu)
K_ROTA, K_BASLA, K_KAPAT = {1: (("F6", 0x75), ("F7", 0x76), ("F9", 0x78)),
                            2: (("F4", 0x73), ("F8", 0x77), ("F10", 0x79)),
                            3: (("F3", 0x72), ("F11", 0x7A), ("F12", 0x7B)),
                            4: (("F1", 0x70), ("F2", 0x71), ("PAUSE", 0x13))}[KOPYA]
K_TANI = ("F5", 0x74) if KOPYA == 1 else (None, None)
KOPYA_ARG = [] if KOPYA == 1 else (["--ikinci"] if KOPYA == 2 else ["--kopya=%d" % KOPYA])   # mini harita rotası

# Hızlı sat güzel efsunlu eşyayı satmasın. Oyundaki efsunlar: (kod, ad, birim, 4 kademenin değerleri)
EFSUNLAR = [
    ("hp", "Azami Can", "", (300, 600, 1000, 1500)),
    ("crit", "Kritik Şansı", "%", (2, 4, 7, 10)),
    ("atk_speed", "Saldırı Hızı", "%", (2, 4, 8, 10)),
    ("skill_speed", "Büyü Hızı", "%", (3, 7, 10, 15)),
    ("lifesteal", "Can Çalma", "%", (1, 2, 3, 5)),
    ("block", "Saldırı Bloklama", "%", (2, 4, 8, 10)),
    ("pvp_power", "Oyunculara Karşı Güç", "%", (3, 6, 12, 15)),
    ("pvp_resist", "Oyunculara Karşı Savunma", "%", (3, 6, 12, 15)),
    ("fire_dmg", "Ateş Saldırısı", "%", (2, 5, 7, 10)),
    ("ice_dmg", "Buz Saldırısı", "%", (2, 5, 7, 10)),
    ("frost_power", "Donmuş Çam Gücü", "%", (2, 4, 8, 10)),
    ("sword_def", "Kılıç Savunması", "%", (2, 5, 9, 12)),
    ("arrow_def", "Ok Savunması", "%", (2, 5, 9, 12)),
    ("magic_def", "Büyü Savunması", "%", (2, 5, 9, 12)),
    ("dagger_def", "Bıçak Savunması", "%", (2, 5, 9, 12)),
]


def efsun_renk(ayar: dict) -> list:
    """Efsun korumasının geçerli olduğu renkler (beyaz istenmedi: kapalı başlar)."""
    return [r for r in ("white", "blue", "orange", "crimson") if ayar.get("koru_r_" + r, r != "white")]


def efsun_koruma(ayar: dict) -> dict:
    """Satılmayacak efsunlar: {kod: en düşük kademe (0-3)}. Ayar: "0" kapalı, "4" yalnız en yüksek, "3" son iki kademe."""
    if not ayar.get("efsun_koru", True):
        return {}
    return {k: int(ayar.get("koru_" + k, "4")) - 1 for k, _ad, _b, _d in EFSUNLAR if str(ayar.get("koru_" + k, "4")) in ("3", "4")}


VARSAYILAN = {
    "hedef_aktif": True, "hedef_aralik": 4.0, "hedef_tus": "Tab",
    "atak_aktif": True, "atak_aralik": 0.4,
    "beceriler": [
        {"tus": "2", "aktif": True, "bekleme": 8.0},
        {"tus": "3", "aktif": True, "bekleme": 12.0},
        {"tus": "4", "aktif": True, "bekleme": 20.0},
        {"tus": "5", "aktif": False, "bekleme": 30.0},
        {"tus": "6", "aktif": False, "bekleme": 45.0},
        {"tus": "7", "aktif": False, "bekleme": 60.0},
        {"tus": "8", "aktif": True, "bekleme": 21.0},     # Ejder Nefesi (Ejder Ruhu takılıysa; yoksa tuş boşa gider)
    ],
    "guclendirmeler": [            # uzun süreli beceriler: dakikada bir
        {"tus": "", "aktif": False, "aralik_dk": 5.0},     # tuşu sen yaz (8 artık Ejder Nefesi)
        {"tus": "9", "aktif": False, "aralik_dk": 10.0},
    ],
    "iksir_aktif": False, "iksir_tus": "0", "iksir_yuzde": 50.0, "iksir_bekleme": 3.0,
    "akilli_hedef": True,          # hedefin canına bakarak seç (arka plan modu)
    "uyari_aktif": True,           # ölünce / bot kontrolü çıkınca dur + ses
    "hep_ustte": True,             # program penceresi her zaman diğer pencerelerin üstünde
    "mod": "saldiri",              # başlatınca: "saldiri" (oto atak) ya da "balik" (balık tutma)
    "balik_ara": 1.5,              # iki olta atışı arası bekleme (sn)
    "bahce_siralar": [True, True, True, True],   # Şifa Bahçesi: hangi sıralar toplansın
    "kule_yeniden": True,          # kule bitince (köye dönünce) bekleme süresi dolunca yeniden gir
    "son_kontrol": 0.0,            # en son bot kontrolünün kapandığı an (unix); sonraki ~55-65 dk sonra
    "telefon_konu": "",            # ntfy kanal adı (boşsa telefona bildirim yok)
    "telefon_kontrol": True,       # bot kontrolü çıkınca telefona bildir
    "telefon_yakin": True,         # bot kontrolü yaklaşınca (yaklaşık 52. dakikada) bildir
    "telefon_dur": True,           # program kendiliğinden durunca (ölüm, bağlantı) bildir
    "sadece_boss": False,          # kulelerde yalnızca boss'a vur (yan karakterler: ganimet için boss'a vurmak yeter)
    "oyuncuya_saldirma": True,     # hedef bir oyuncuysa bırak; hedefte canavar yoksa saldırı/beceri tuşuna basma
    "zindan_cik": True,            # saldırı modunda da: Azrail / Karademir ölünce kuleden kendiliğinden çık
    "kule_kadim": True,            # kule modu: Kadim Kule'ye gir
    "kule_once_kes": True,         # Kadim Kule bulmaca katlarında bulmacadan önce kattaki canavarları kes
    "azrail_atla": False,          # Kadim Kule: 10. kata gelince Azrail'e vurmadan çık, yeni tura gir (mühür kasarken)
    "kule_kes_dk": 2.0,            # ... en çok bu kadar dakika (kat süresi 5 dk; bulmacaya vakit kalsın)
    "kule_kor": True,              # kule modu: Kor Kulesi'ne gir (ikisi açıksa hangisi hazırsa sırayla)
    "kule_magara": True,
    "kule_buz": False,             # kule modu: Buzul Kulesi'ne gir (Sv.50, Ejder Kulesi Anahtarı harcar)
    "kule_mahzen": False,          # kule modu: Kadim Mahzen'e gir (5. rütbe, 30 dk bekleme, anahtar istemez)
    "kule_ejder": False,           # kule modu: Ejder Kulesi'ne gir (her girişte 1 Ejder Kulesi Anahtarı harcar)
    "kacis": True,
    "kacis_dis": True,             # zindan dışındaki bossların (harita bossları, Dünya Boss'u) işaretlerinden de kaç
    "lider_takip": False,          # (isteğe bağlı) yalnızca boss açıkken: zindan sırasını kendin seçme, grup liderinin peşinden git                 # zindanlarda yerdeki uyarı işaretlerinden (boss saldırıları) kaç           # kule modu: Rün Sahili'ndeyken Yakamoz Mağarası'na gir
    "kor_bulmaca": KOPYA == 1,     # Kor Kulesi bulmacalarını bu hesap çözsün (grupta tek hesapta açık olmalı)
    "olunce_diril": True,          # ölünce yeniden doğ düğmesine bas ve devam et
    "kontrolde_one_getir": True,   # bot kontrolü çıkınca oyun penceresini öne getir
    "dirilis_yer": "burada",       # "burada": öldüğün yerde doğ (geri sayımı bekler) · "sehir": köyde/şehirde doğ
    "dur_dk": 0.0,                 # 0 = zamanlayıcı kapalı
    "hizli_sat": False,            # çantadaki seçili nadirlikteki eşyaları birkaç dakikada bir oyunun "Hızlı sat"ıyla sat
    "hizli_sat_r": ["white", "blue", "orange"],
    "iksir_al": False, "iksir_al_alt": 3.0, "iksir_al_adet": 200.0,   # kırmızı iksir bitince özle al
    "boss_zor": True,               # bu hızla süresinde bitmeyecek boss'u 30 sn - 1 dk içinde bırak, yardım gelince dön
    "boss_bekle": 10.0,             # boss bitince ışınlanmadan önce kaç saniye beklesin
    "at_kullan": True,              # uzak yola çıkınca ata bin, varmaya yakın in
    "run_bas": False,               # düşen rün parçalarını hemen takılı rüne bas (parça başına kesin +1 seviye)
    "savas_mola": False,           # Krallık Savaşı molası: liyakat düşmesin diye savaştan önce oyundan çık, sonra gir
    "mola_cik": "21:25", "mola_gir": "22:35",     # Türkiye saati
    "muhur_ver": False,             # her gün Mühür Parçalarını Elçi Aybike'ye ver, Sancak Sandıklarını aç
    "es_kat": False,          # 2. hesap, 3 ve 4 seviyesine yetişince onlara katılsın
    "es_gez": False,     # 3. ve 4. hesap hep aynı yuvada gezsin: 3 seçer, 4 peşinden gider
    "at_al": False,                 # atı yoksa Seyis Arda'nın görevini yap (100 canavar, 100 mücevher)
    "oto_basla": False,             # kısayolla açılınca karakteri seç, oyuna gir, botu başlat
    "oto_kar": "",                 # bu botun karakteri: oyundan kendisi öğrenir
    "gorev_kule": False,            # görev kule katı ya da parşömen isterse Kadim Kule'ye çıkıp Azrail'i kes (uzun sürüyor)
    "gorev_yap": False,             # köydeki görevleri al, canavarını kes, teslim et
    "boss_git": False, "boss_kara": False,   # doğan harita bossuna ve Dünya Boss'una kendisi git; Kara Bölge açık PvP
    "oz_koru": False, "oz_koru_saat": 1.0,    # iksir yedeği bu kadar saatten az yetecekse az iksir isteyen yere geç
    "cekil": True, "cekil_yuzde": 35.0,   # can bunun altına inince canavarlardan uzaklaş, toparlanınca dön
    "kure_topla": True,            # yere düşen küreleri al
    "yer_olc": True, "yer_olc_dk": 5.0,   # canavar türlerini ölçüp en verimlisinde kal
    "beyaz4_sat": False,           # 4 efsunlu beyazlar da satılsın
    "hizli_sat_dk": 3.0,
    "efsun_koru": True,            # Hızlı sat: güzel efsunlu eşyayı satma (hangi efsun, hangi kademe: koru_...)
    **{"koru_" + _e[0]: "4" for _e in EFSUNLAR},
    "yer_aktif": False,            # seviyeye uygun haritaya ve canavar yuvasına kendisi git (saldırı modu)
    "yer_ust": "coast",            # Sv. 50 ve üstü: "coast" Rün Sahili · "autumn" Hazan Vadisi
    "yer_oyuncu": 1,               # yuvada en çok kaç yabancı oyuncu olsun (fazlaysa başka yuva)
    "yer_fark": 2,                 # canavar en çok kaç seviye üstün olsun
    "esya_kilitle": False,         # güzel efsunlu eşyayı oyunda kilitle
    "cikan_kilitle": False,        # üstünden çıkan eşyayı kilitle
    "esya_kusan": False,           # çantada daha güçlü eşya varsa kendiliğinden kuşan
    "koru_r_white": False, "koru_r_blue": True, "koru_r_orange": True, "koru_r_crimson": True,   # hangi renklerde
    "toplama_aktif": False,        # etraftaki canavarları sırayla çekip üstüne topla
    "toplama_sayi": 4,             # kaç canavar çekilsin
    "toplama_tus": "1",            # çekmek için basılacak tuş (saldırı ya da uzak beceri)
    "toplama_aralik": 20.0,        # kaç saniyede bir toplasın
    "hareket_aktif": False,        # WASD ile başlangıç noktası etrafında gez (çemberden çıkmadan)
    "hareket_sure": 1.2,           # bir yöne en çok kaç saniye yürüsün (= çemberin yarıçapı)
    "hareket_bekle": 2.0,          # iki gezinti arasında kaç saniye dursun
    "hareket_tur": "cember",       # "cember": rastgele çember içinde · "rota": kaydedilen rotayı tekrarla
    "rota": [],                    # [[basılı tuşlar ("w", "wd", "" = dur), süre sn], ...]
    "rota_ileri_geri": True,       # rotayı yürü, sonra aynı yoldan geri dön (kayma olmaz)
    "arka_plan": False, "sekme_ara": "",
    "ibre_aktif": True,            # "İbre yeşildeyken bas" çubuğu çıkınca doğru anda bas (+hasar)
    "ibre_beceri": "4",            # ibreli çubuğu açan beceri
    "ibre_tus": "",                # boş = çubuğu açan beceri (son basılan beceri tuşu)
    "tus_arasi": 0.12,
    "beceri_tekrar": 1,            # beceriye bastıktan sonra kaç kez daha bassın (oyun ilk basışı kaçırırsa)
    "rastgele": 0.15,
    "boss_uyari": True,            # boss doğmadan önce ses + mesaj
    "boss_uyari_dk": 5.0,          # kaç dakika önce uyarsın
    "boss_uyari_sn": 20.0,         # ikinci (son) uyarı: kaç saniye önce (0 = kapalı)
    "zindan_uyari": True,          # Yakamoz Mağarası'na girilebilir olunca uyar
    "ejder_uyari": True,           # Ejder Kulesi'ne girilebilir olunca uyar
}


def ayar_yukle() -> dict:
    a = {}
    for yol in ([AYAR_DOSYA, os.path.join(_KLASOR, "oto_atak_ayar.json")] if IKINCI else [AYAR_DOSYA]):
        try:
            with open(yol, encoding="utf-8") as f:
                a = json.load(f)
            if yol != AYAR_DOSYA:
                a["oto_kar"] = ""
                a["son_kontrol"] = 0.0             # başka karakterin kontrol saati bu karaktere geçmesin
            break
        except (OSError, ValueError):
            pass
    eski = a.pop("gece_eski", None)                # 3.3.0 denemesinden kalan (kaldırıldı)
    if isinstance(eski, dict):
        a.update(eski)
    for k in ("oto_av", "gece_kas", "gece_saat", "gece_don"):
        a.pop(k, None)
    v = json.loads(json.dumps(VARSAYILAN))
    for k, d in v.items():
        a.setdefault(k, d)
    var_olan = {b["tus"] for b in a["beceriler"]}
    for b in v["beceriler"]:
        if b["tus"] not in var_olan:
            if b["tus"] == "8" and any(g.get("tus") == "8" and g.get("aktif") for g in a.get("guclendirmeler", [])):
                b["aktif"] = False                 # 8'i güçlendirme olarak kullanan: çift basmasın
            a["beceriler"].append(b)
    # 8 artık beceri (Ejder Nefesi): kapalı duran eski "8" güçlendirmesini boş bir tuşa taşı
    for g in a.get("guclendirmeler", []):
        if g.get("tus") == "8" and not g.get("aktif"):
            g["tus"] = ""                          # boş: açarken kendi tuşunu yaz
    # 7 artık beceri: kapalı duran eski "7" güçlendirmesini 9'a taşı (çakışmasın)
    for g in a.get("guclendirmeler", []):
        if g.get("tus") == "7" and not g.get("aktif"):
            g["tus"] = "9" if all(x.get("tus") != "9" for x in a["guclendirmeler"]) else "0"
    if not a.get("_kes_35"):                 # bulmaca katı kesme süresi 3,5 dk'ya çıktı (kullanıcı isteği)
        a["_kes_35"] = True
        if float(a.get("kule_kes_dk", 3.5)) == 3.0:
            a["kule_kes_dk"] = 3.5
    if not a.get("_kes_2"):                  # önerilen kesme süresi 2 dk (ilk grup 1-2 dk'da biter; sonrası yeniden doğanı beklemek)
        a["_kes_2"] = True
        if float(a.get("kule_kes_dk", 2.0)) == 3.5:
            a["kule_kes_dk"] = 2.0
    if not a.get("_ibre_kapatildi"):          # ibreli çubuk denemesi bırakıldı: kapalı başlasın
        a["ibre_aktif"] = False
        a["_ibre_kapatildi"] = True
    if float(a.get("tus_arasi", 0)) == 0.35:
        a["tus_arasi"] = 0.12
    return a


def ayar_kaydet(a: dict) -> None:
    try:
        with open(AYAR_DOSYA, "w", encoding="utf-8") as f:
            json.dump(a, f, ensure_ascii=False, indent=2)
    except OSError:
        pass


def bip(kez: int = 3) -> None:
    """Sesli uyarı (Windows'ta hoparlörden, başka yerde terminal zili)."""
    def cal():
        for _ in range(kez):
            try:
                import winsound
                winsound.Beep(1200, 350)
            except Exception:
                print("\a", end="", flush=True)
            time.sleep(0.15)
    threading.Thread(target=cal, daemon=True).start()


def pencere_one_getir(baslik: str) -> bool:
    """Windows: başlığında `baslik` geçen tarayıcı penceresini diğer programların üstüne getirir.
    (Windows başka programın öne geçmesini engeller; öndeki pencerenin girdi kuyruğuna bağlanarak izin alınır.)"""
    if sys.platform != "win32" or not baslik:
        return False
    try:
        import ctypes
        from ctypes import wintypes
        u = ctypes.windll.user32
        k = ctypes.windll.kernel32
        bulunan = []
        anahtar = baslik.strip().lower()[:40]

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def tara(hwnd, _):
            if u.IsWindowVisible(hwnd) or u.IsIconic(hwnd):
                n = u.GetWindowTextLengthW(hwnd)
                if n:
                    tampon = ctypes.create_unicode_buffer(n + 1)
                    u.GetWindowTextW(hwnd, tampon, n + 1)
                    if anahtar in tampon.value.lower():
                        bulunan.append(hwnd)
                        return False
            return True
        u.EnumWindows(tara, 0)
        if not bulunan:
            return False
        hwnd = bulunan[0]
        if u.IsIconic(hwnd):
            u.ShowWindow(hwnd, 9)                      # SW_RESTORE
        on = u.GetForegroundWindow()
        on_is = u.GetWindowThreadProcessId(on, None)
        ben = k.GetCurrentThreadId()
        bagli = on_is and on_is != ben and u.AttachThreadInput(ben, on_is, True)
        try:
            u.BringWindowToTop(hwnd)
            u.SetForegroundWindow(hwnd)
            u.ShowWindow(hwnd, 5)                      # SW_SHOW
        finally:
            if bagli:
                u.AttachThreadInput(ben, on_is, False)
        if u.GetForegroundWindow() != hwnd:
            u.FlashWindow(hwnd, True)                  # izin verilmediyse görev çubuğunda yanıp sönsün
        return u.GetForegroundWindow() == hwnd
    except Exception:
        return False


def sayi_yaz(v) -> str:
    """1234567 → 1.234.567 (oyundaki gibi)."""
    return "{:,}".format(int(v)).replace(",", ".")


def tus_adi(t: str) -> str:
    """Kullanıcının yazdığı tuşu düzgün ada çevirir: tab, f1, space, a, 1 ..."""
    t = str(t).strip()
    if t.lower() in ("", "tab"):
        return "Tab"
    if t.lower() in ("space", "boşluk", "bosluk"):
        return "Space"
    if len(t) >= 2 and t[0] in "fF" and t[1:].isdigit():
        return "F" + t[1:]
    return t[0].lower()


# Oyun ekranından can ve hedef bilgisini okuyan sayfa betiği.
# "2.040 / 2.780" gibi yazıları bulur: sol üstteki = karakterin canı, üst ortadaki = hedefin canı.
HUD_JS = r"""(() => {
  const c = window.__otoatak || (window.__otoatak = {t: 0});
  const re = /^\s*([\d.,]+)\s*\/\s*([\d.,]+)\s*$/;
  const n = s => parseInt(s.replace(/[.,\s]/g, ''), 10);
  const W = innerWidth, H = innerHeight;
  const oku = el => {
    if (!el || !el.isConnected) return undefined;              // yeniden aranmalı
    const r = el.getBoundingClientRect();
    if (!r.width || !r.height) return null;                     // gizli (ör. hedef yok)
    const m = (el.textContent || '').match(re);
    return m ? [n(m[1]), n(m[2])] : undefined;
  };
  let can = oku(c.can), hedef = oku(c.hedef);
  const simdi = performance.now();
  if ((can === undefined || hedef === undefined || hedef === null) && simdi - c.t > 250) {
    c.t = simdi;   // tam tarama en çok çeyrek saniyede bir
    for (const el of document.querySelectorAll('body *')) {
      if (el.childElementCount) continue;
      const t = el.textContent; if (!t || t.length > 30 || !re.test(t)) continue;
      const r = el.getBoundingClientRect(); if (!r.width || !r.height) continue;
      const cx = (r.left + r.right) / 2 / W, cy = (r.top + r.bottom) / 2 / H;
      if (cx < 0.3 && cy < 0.2 && can === undefined) { c.can = el; can = oku(el); }
      else if (cx > 0.3 && cx < 0.7 && cy < 0.2 && !hedef) { c.hedef = el; hedef = oku(el); }
    }
  }
  if (!c.yt || simdi - c.yt > 2000) {   // uyarı penceresi: 2 saniyede bir
    c.yt = simdi;
    // Yalnızca ekranın ortasında görünen kutulara bak (sohbet, kenar menüleri ve gizli yazılar sayılmaz)
    const re2 = /(bot\s*kontrol|doğrulama|captcha|robot musun|insan olduğunu)/i;
    c.uyari = ''; 
    for (const el of document.querySelectorAll('div,section,dialog,form')) {
      const t = el.innerText || '';
      if (t.length > 400 || !re2.test(t)) continue;
      const r = el.getBoundingClientRect();
      if (r.width < 120 || r.height < 40) continue;
      const cx = (r.left + r.right) / 2 / W, cy = (r.top + r.bottom) / 2 / H;
      if (cx < 0.25 || cx > 0.75 || cy < 0.12 || cy > 0.85) continue;
      const st = getComputedStyle(el);
      if (st.visibility === 'hidden' || st.display === 'none' || st.opacity === '0') continue;
      c.uyari = t.replace(/\s+/g, ' ').trim().slice(0, 80); break;
    }
  }
  // beceri çubuğu: her tuşun yuvasında kalan bekleme süresi yazıyorsa o, yoksa 0 (hazır)
  const cd = {};
  for (const k of document.querySelectorAll('span.key')) {
    let yuva = k.parentElement;
    while (yuva && !yuva.querySelector('img')) yuva = yuva.parentElement;
    if (!yuva || yuva.getBoundingClientRect().width > 160) continue;
    let v = 0;
    for (const e of yuva.querySelectorAll('span,div,b,i')) {
      if (e === k || e.childElementCount || e.classList.contains('key') || e.classList.contains('cnt')) continue;
      const t = (e.textContent || '').trim();
      if (/^\d+(\.\d+)?$/.test(t)) { v = parseFloat(t); break; }
    }
    if (yuva.querySelector('img[src*="locked"]')) v = -1;     // kilitli beceri
    cd[(k.textContent || '').trim().toUpperCase()] = v;
  }
  // ibreli hasar çubuğu açık mı ("İbre yeşildeyken bas")
  let ibre = false;
  // oyunda çubuk açıkken beceri yuvası "qte-slot" sınıfını alır
  let qte = '';
  const qs = document.querySelector('.qte-slot');
  if (qs) { const k = qs.querySelector('.key'); qte = k ? (k.textContent || '').trim() : '?'; }
  let ibre_yazi = false;
  if (window.__oaIbreBul) { const b = window.__oaIbreBul(); ibre = !!(b && b.ok); ibre_yazi = !!window.__oaIbreYazi(); }
  // TP çubuğu (alt: "108.689 / 4.223.546") ve seviye
  let xp = null, lv = null;
  const xn = document.querySelector('.xp-n'), xl = document.querySelector('.xp-lv');
  if (xn) { const m = (xn.textContent || '').match(/([\d.,]+)\s*\/\s*([\d.,]+)/); if (m) xp = [n(m[1]), n(m[2])]; }
  if (xl) { const v = parseInt((xl.textContent || '').replace(/\D/g, ''), 10); if (v) lv = v; }
  // üst paneldeki para: Mücevher (.coins .g) ve Yaşam Özü (.coins .e)
  let oz = null, muc = null;
  const ce = document.querySelector('.coins .e'), cg = document.querySelector('.coins .g');
  if (ce) { const v = parseInt((ce.textContent || '').replace(/\D/g, ''), 10); if (!isNaN(v)) oz = v; }
  if (cg) { const v = parseInt((cg.textContent || '').replace(/\D/g, ''), 10); if (!isNaN(v)) muc = v; }
  return JSON.stringify({can: can || null, hedef: hedef || null, uyari: c.uyari || '', cd, ibre, ibre_yazi, qte, xp, lv, oz, muc});
})()"""


# İbreli hasar çubuğu: panel "İbre yeşildeyken bas" yazısının olduğu kutu; içinde yeşil bölge ve ince ibre var.
IBRE_JS = r"""
{   // her çağrıda yeniden tanımlanır: oyun sayfası açıkken program güncellenirse eski kod kalmasın
  // yeşilin bütün tonları: renk tonu 70°–170°, yeterince doygun ve görünür
  const yesilRgb = (r, g, b, a) => { if (a !== undefined && a <= 0.3) return false;
    const mx = Math.max(r, g, b), mn = Math.min(r, g, b);
    if (mx !== g || mx < 55 || mx - mn < 30 || (mx - mn) / mx < 0.28) return false;
    const h = 60 * (2 + (b - r) / (mx - mn)); return h >= 70 && h <= 170; };
  const yesilYazi = str => { if (!str || str === 'none') return false;
    for (const m of String(str).matchAll(/rgba?\(([^)]+)\)/g)) { const v = m[1].split(/[ ,\/]+/).filter(Boolean).map(Number);
      if (yesilRgb(v[0], v[1], v[2], v[3])) return true; } return false; };
  const stilYesil = st => yesilYazi(st.backgroundColor) || yesilYazi(st.backgroundImage) || yesilYazi(st.borderTopColor) ||
    yesilYazi(st.boxShadow) || yesilYazi(st.fill);
  // öğenin (ya da ::before/::after parçasının) yeşil kutusu; yoksa null
  const yesilKutu = el => {
    const r = el.getBoundingClientRect(); if (r.width < 3 || r.height < 3) return null;
    const st = getComputedStyle(el);
    if (st.visibility === 'hidden' || st.display === 'none' || Number(st.opacity) < 0.2) return null;
    if (stilYesil(st)) return {left: r.left, right: r.right, top: r.top, bottom: r.bottom, height: r.height, el};
    for (const ps of ['::before', '::after']) { const p = getComputedStyle(el, ps);
      if (p.content === 'none' || !stilYesil(p)) continue;
      const sol = parseFloat(p.left), gen = parseFloat(p.width);
      const l = isNaN(sol) ? r.left : r.left + sol, w = isNaN(gen) ? r.width : gen;
      return {left: l, right: l + w, top: r.top, bottom: r.bottom, height: r.height, el, ps}; }
    return null; };
  const yesilMi = el => !!yesilKutu(el);
  const metinUyar = t => { t = (t || '').toLocaleLowerCase('tr-TR'); return /ye[sş][iı]l/.test(t) || /ibre/.test(t); };
  window.__oaIbreYaziBul = () => {
    for (const el of document.querySelectorAll('div,span,p,b,strong,small,label')) {
      if (el.childElementCount > 3) continue;
      const t = el.textContent || '';
      if (t.length < 80 && metinUyar(t)) { const r = el.getBoundingClientRect();
        if (!r.width || r.bottom < 0 || r.top > innerHeight || r.right < 0 || r.left > innerWidth) continue;
        const st = getComputedStyle(el); if (st.visibility === 'hidden' || Number(st.opacity) < 0.2) continue;
        return el; }
    }
    return null; };
  // çubuk: önce yazının yanında, yoksa beceri çubuğunun üstündeki şeritte yeşil öğe ara
  window.__oaIbreBul = () => {
    const yazi = window.__oaIbreYaziBul();
    let kutu = null, panel = null;
    const yakin = (r, yr_) => r.right > yr_.left - 350 && r.left < yr_.right + 350 && r.bottom > yr_.top - 130 && r.top < yr_.bottom + 130;
    if (yazi) { const yzr = yazi.getBoundingClientRect(); panel = yazi.parentElement;
      for (let k = 0; k < 4 && panel; k++) {
        for (const e of panel.querySelectorAll('*')) { if (!yakin(e.getBoundingClientRect(), yzr)) continue; kutu = yesilKutu(e); if (kutu) break; }
        if (kutu) break; panel = panel.parentElement; } }
    if (!kutu && window.__oaCubukBolge) { const b = window.__oaCubukBolge();
      for (const e of document.body.querySelectorAll('div,span,i,b,em,svg,rect,path')) {
        const r = e.getBoundingClientRect();
        if (!r.width || r.bottom < b.y - 60 || r.top > b.y + b.height + 30 || r.right < b.x - 100 || r.left > b.x + b.width + 100) continue;
        if (r.width > innerWidth * 0.6) continue;
        kutu = yesilKutu(e); if (kutu) { panel = e.parentElement; break; } } }
    if (!kutu) return null;
    for (let k = 0; k < 3 && panel && panel.parentElement && panel.getBoundingClientRect().width < (kutu.right - kutu.left) * 1.3; k++) panel = panel.parentElement;
    // ibre: çubuk hizasında HAREKET eden öğe (iki bakış arasında yeri ya da stili değişen)
    // kök: yeşili içeren en küçük çubuk kutusu (yeşilden belirgin geniş), bir üstü de (ibre kardeş olabilir)
    let kok = kutu.el.parentElement || document.body; const yg = kutu.right - kutu.left;
    while (kok.parentElement && kok.getBoundingClientRect().width < yg * 1.5) kok = kok.parentElement;
    if (kok.parentElement && kok.parentElement.getBoundingClientRect().width < innerWidth * 0.5) kok = kok.parentElement;
    const orta = (kutu.top + kutu.bottom) / 2;
    const pr = kok.getBoundingClientRect(), izYl = pr.left, izGen = Math.max(1, pr.width);
    const liste = [];
    for (const e of [kok, ...kok.querySelectorAll('*')]) {
      if (liste.length >= 80) break;
      const r = e.getBoundingClientRect();
      if (!r.width && !r.height) continue;
      if (r.bottom < kutu.top - 8 || r.top > kutu.bottom + 8) continue;
      const st = getComputedStyle(e);
      const kayit = {e, x: (r.left + r.right) / 2, w: r.width, l: r.left, sty: e.getAttribute('style') || '', tr: st.transform, ps: null};
      for (const ps of ['::before', '::after']) { const p = getComputedStyle(e, ps);
        if (p.content !== 'none' && !stilYesil(p)) kayit.ps = {ad: ps, left: p.left, tr: p.transform, w: parseFloat(p.width) || 0}; }
      liste.push(kayit);
    }
    const once = window.__oaIbreOnce; window.__oaIbreOnce = {kok, liste, t: performance.now()};
    let ix = null, kaynak = '';
    if (once && once.kok === kok && once.liste.length === liste.length) {
      // 1) yeri değişen dar öğe
      for (let i = 0; i < liste.length && ix === null; i++) { const a = liste[i], o = once.liste[i];
        if (a.e !== o.e || a.e === kutu.el || a.w > izGen * 0.3) continue;
        if (Math.abs(a.w - o.w) > 0.5) continue;          // genişliği değişen: süre şeridi, ibre değil
        if (Math.abs(a.x - o.x) > 0.4) { ix = a.x; kaynak = 'öğe ' + (a.e.tagName + '.' + String(a.e.className || '').split(' ')[0]).slice(0, 24); } }
      // 2) ::before/::after parçası kayıyor
      for (let i = 0; i < liste.length && ix === null; i++) { const a = liste[i], o = once.liste[i];
        if (!a.ps || !o.ps || (a.ps.left === o.ps.left && a.ps.tr === o.ps.tr)) continue;
        let x = a.l + (parseFloat(a.ps.left) || 0);
        const m = /matrix\(([^)]+)\)/.exec(a.ps.tr || ''); if (m) x += parseFloat(m[1].split(',')[4]) || 0;
        if (/%$/.test(a.ps.left)) x = a.l + parseFloat(a.ps.left) / 100 * liste[i].e.getBoundingClientRect().width;
        ix = x + a.ps.w / 2; kaynak = 'parça ' + a.ps.ad; }
      // 3) satır içi stildeki sayı değişiyor (ör. left: 43%, --x: 0.43, transform: translateX(120px))
      for (let i = 0; i < liste.length && ix === null; i++) { const a = liste[i], o = once.liste[i];
        if (a.sty === o.sty || a.e === kutu.el) continue;
        // yalnızca konum bildiren değerler (left, translate, --değişken); genişlik/renk değişimi sayılmaz
        const yeni_ = a.sty.split(';').filter(x => !o.sty.split(';').includes(x)).join(';');
        const sayi = /(?:left|translatex?\(|--[\w-]+)\s*:?\s*(-?[\d.]+)(%|px)?/i.exec(yeni_); if (!sayi) continue;
        const v = parseFloat(sayi[1]), br = sayi[2];
        const er = a.e.getBoundingClientRect();
        if (br === '%') ix = er.left + v / 100 * er.width;
        else if (br === 'px') ix = er.left + v;
        else if (v >= 0 && v <= 1) ix = er.left + v * er.width;
        else if (v > 1 && v <= 100) ix = er.left + v / 100 * er.width;
        if (ix !== null) kaynak = 'stil ' + sayi[0].slice(0, 16); }
    }
    // 5) aynı karede ikinci bakış: az önce bulunan yer
    if (ix === null && window.__oaIbreSon && performance.now() - window.__oaIbreSon.t < 12) { ix = window.__oaIbreSon.x; kaynak = window.__oaIbreSon.k; }
    // 6) eski yol: aynı hizada ince, yeşil olmayan öğe
    if (ix === null) for (const a of liste) {
      if (a.e === kutu.el || a.e.contains(kutu.el)) continue;
      const r = a.e.getBoundingClientRect();
      if (r.width > 0 && r.width <= 16 && r.height >= kutu.height * 0.6 && Math.abs((r.top + r.bottom) / 2 - orta) < Math.max(kutu.height, 10) && !yesilMi(a.e)) { ix = a.x; kaynak = 'ince öğe'; break; }
    }
    if (ix !== null) window.__oaIbreSon = {x: ix, t: performance.now(), k: kaynak};
    if (ix === null) return {ok: false, yesil: true, yl: kutu.left, yr: kutu.right};
    let tus = '';
    if (yazi) for (const e of yazi.querySelectorAll('*')) { const t = (e.textContent || '').trim(); if (t.length === 1 && !e.childElementCount) { tus = t; break; } }
    const ad = e => { if (!e) return '-'; const r = e.getBoundingClientRect(); const c = String(e.className && e.className.baseVal !== undefined ? e.className.baseVal : e.className || '').trim().split(/\s+/)[0];
      return e.tagName.toLowerCase() + (c ? '.' + c.slice(0, 16) : '') + '@' + Math.round(r.left) + ',' + Math.round(r.top) + ' ' + Math.round(r.width) + 'x' + Math.round(r.height); };
    const zincir = []; for (let e = (yazi || kutu.el).parentElement, k = 0; e && k < 3; e = e.parentElement, k++) zincir.push(ad(e));
    const bilgi = 'yazı ' + ad(yazi) + ' · yeşil ' + ad(kutu.el) + (kutu.ps || '') + ' · üstler ' + zincir.join(' < ');
    return {ok: true, x: ix, yl: kutu.left, yr: kutu.right, tus, kaynak, bilgi};
  };
  // mesaj kutusu özeti için: sayfada ne görülüyor (+ ibre yoksa çubuğun yapısı)
  window.__oaSayfaOzet = () => { const y = window.__oaIbreYaziBul(), b = window.__oaIbreBul();
    const o = {yazi: y ? (y.textContent || '').trim().slice(0, 40) : '', yesil: !!(b && (b.ok || b.yesil)), ibre: !!(b && b.ok), yapi: ''};
    if (b && !b.ok && window.__oaIbreOnce) { const L = window.__oaIbreOnce.liste;
      o.yapi = L.slice(0, 12).map(a => { const c = String(a.e.className && a.e.className.baseVal !== undefined ? a.e.className.baseVal : a.e.className || '').split(' ')[0];
        return a.e.tagName.toLowerCase() + (c ? '.' + c.slice(0, 14) : '') + ' ' + Math.round(a.w) + (a.ps ? ' ' + a.ps.ad.slice(2, 4) + '(' + a.ps.left + ',' + Math.round(a.ps.w) + ')' : '') +
          (a.sty ? ' [' + a.sty.replace(/\s+/g, '').slice(0, 28) + ']' : ''); }).join(' | ').slice(0, 400); }
    return o; };
  // çubuk yazısı var mı (yeşil/ibre bulunamasa da)
  window.__oaIbreYazi = () => window.__oaIbreYaziBul();
  // tanı: çubuk panelindeki her öğenin yeri ve görünüşü, ~1 sn boyunca 8 kez
  window.__oaIbreTani = () => new Promise(res => {
    const yazi = window.__oaIbreYazi(); if (!yazi) return res(null);
    let panel = yazi; for (let k = 0; k < 4 && panel.parentElement; k++) panel = panel.parentElement;
    const ornekler = [];
    const al = () => {
      const liste = [];
      for (const e of [panel, ...panel.querySelectorAll('*')].slice(0, 80)) {
        const r = e.getBoundingClientRect(), st = getComputedStyle(e);
        const sb = getComputedStyle(e, '::before'), sa = getComputedStyle(e, '::after');
        liste.push({tag: e.tagName, sinif: String(e.className || '').slice(0, 60), x: Math.round(r.left), y: Math.round(r.top),
          w: Math.round(r.width), h: Math.round(r.height), bg: st.backgroundColor, bgi: st.backgroundImage.slice(0, 120),
          sol: st.left, gen: st.width, tr: st.transform, yazi: e.childElementCount ? '' : (e.textContent || '').trim().slice(0, 30),
          once: sb.content !== 'none' ? {bg: sb.backgroundColor, bgi: sb.backgroundImage.slice(0, 80), sol: sb.left, gen: sb.width, tr: sb.transform} : null,
          sonra: sa.content !== 'none' ? {bg: sa.backgroundColor, bgi: sa.backgroundImage.slice(0, 80), sol: sa.left, gen: sa.width, tr: sa.transform} : null,
          stil: (e.getAttribute('style') || '').slice(0, 160)});
      }
      ornekler.push({t: Math.round(performance.now()), bul: window.__oaIbreBul(), liste});
    };
    let n = 0; const z = setInterval(() => { al(); if (++n >= 8) { clearInterval(z); res({html: panel.outerHTML.slice(0, 6000), ornekler}); } }, 120);
  });
  // Çubuk sayfa öğesi değilse (çizim katmanı): beceri çubuğunun üstündeki şeridin ekran görüntüsünden oku
  window.__oaCubukBolge = () => {
    let ust = 1e9, sol = 1e9, sag = -1e9;
    for (const k of document.querySelectorAll('span.key')) { const r = k.getBoundingClientRect();
      if (r.width && r.top > innerHeight * 0.6) { ust = Math.min(ust, r.top); sol = Math.min(sol, r.left); sag = Math.max(sag, r.right); } }
    if (ust > 1e8) ust = innerHeight * 0.92;
    const orta = sag > sol ? (sol + sag) / 2 : innerWidth / 2, gen = Math.min(700, innerWidth * 0.4);
    return {x: Math.max(0, orta - gen / 2), y: Math.max(0, ust - 190), width: gen, height: 170};
  };
  window.__oaPiksel = (url) => new Promise(res => {
    const im = new Image();
    im.onload = () => {
      const c = document.createElement('canvas'); c.width = im.width; c.height = im.height;
      const x = c.getContext('2d', {willReadFrequently: true}); x.drawImage(im, 0, 0);
      res(window.__oaAnaliz(x.getImageData(0, 0, im.width, im.height).data, im.width, im.height));
    };
    im.onerror = () => res({ok: false});
    im.src = url;
  });
  // Ekran yayını karesinden bölge kırp → PNG data adresi (tanı kayıtları için)
  window.__oaKirp = (url, b, gen) => new Promise(res => {
    const im = new Image();
    im.onload = () => { const f = im.width / gen, c = document.createElement('canvas');
      c.width = Math.max(1, Math.round(b.width * f)); c.height = Math.max(1, Math.round(b.height * f));
      c.getContext('2d').drawImage(im, b.x * f, b.y * f, b.width * f, b.height * f, 0, 0, c.width, c.height);
      res(c.toDataURL('image/png')); };
    im.onerror = () => res('');
    im.src = url;
  });
  // Ekran yayını karesinden bölgeyi kırpıp analiz et (sonuç sayfa pikseli cinsinden)
  window.__oaKareAnaliz = (url, b, gen) => new Promise(res => {
    const im = new Image();
    im.onload = () => {
      const f = im.width / gen;               // kare pikseli / sayfa pikseli
      const W = Math.max(1, Math.round(b.width * f)), H = Math.max(1, Math.round(b.height * f));
      const c = document.createElement('canvas'); c.width = W; c.height = H;
      const x = c.getContext('2d', {willReadFrequently: true});
      x.drawImage(im, b.x * f, b.y * f, b.width * f, b.height * f, 0, 0, W, H);
      const o = window.__oaAnaliz(x.getImageData(0, 0, W, H).data, W, H);
      for (const k of ['x', 'yl', 'yr', 'yu', 'ya']) if (k in o) o[k] = o[k] / f;
      res(o);
    };
    im.onerror = () => res({ok: false});
    im.src = url;
  });
  // Ekran görüntüsü almadan: oyunun çizim katmanlarını (tuval) doğrudan oku. Okunamazsa null.
  window.__oaTuvalOku = (b) => {
    const W = Math.round(b.width), H = Math.round(b.height);
    if (!window.__oaTuvalC) { window.__oaTuvalC = document.createElement('canvas'); }
    const c = window.__oaTuvalC; if (c.width !== W || c.height !== H) { c.width = W; c.height = H; }
    const x = c.getContext('2d', {willReadFrequently: true}); x.clearRect(0, 0, W, H);
    let cizildi = false;
    for (const t of document.querySelectorAll('canvas')) {
      if (t === c) continue;
      const r = t.getBoundingClientRect();
      if (r.width < innerWidth * 0.5 || r.height < innerHeight * 0.5) continue;      // yalnızca ekranı kaplayan katmanlar
      const sx = t.width / r.width, sy = t.height / r.height;
      try { x.drawImage(t, (b.x - r.left) * sx, (b.y - r.top) * sy, b.width * sx, b.height * sy, 0, 0, W, H); cizildi = true; }
      catch (e) { }
    }
    if (!cizildi) return null;
    try { return window.__oaAnaliz(x.getImageData(0, 0, W, H).data, W, H); }
    catch (e) { window.__oaTuvalC = null; return null; }        // kilitli tuval
  };
  window.__oaAnaliz = (d, W, H) => {
    const res = v => v;
    {
      // yeşil bölge: en çok parlak yeşil piksel içeren satır
      let enSatir = -1, enSay = 0;
      // yeşilin bütün tonları (açık, koyu, fosforlu, çimen, zümrüt, yarı saydam): renk tonu 70°–170°, yeterince doygun
      const yesil = i => { const r = d[i], g = d[i + 1], b = d[i + 2], mx = Math.max(r, g, b), mn = Math.min(r, g, b);
        if (mx !== g || mx < 55 || mx - mn < 30 || (mx - mn) / mx < 0.28) return false;
        const h = 60 * (2 + (b - r) / (mx - mn));   // g en büyükken ton açısı
        return h >= 70 && h <= 170; };
      for (let y = 0; y < H; y++) { let n = 0; for (let xx = 0; xx < W; xx++) if (yesil(4 * (y * W + xx))) n++;
        if (n > enSay) { enSay = n; enSatir = y; } }
      if (enSay < 6) return res({ok: false, yesil: enSay});
      let yl = W, yr = -1;
      for (let xx = 0; xx < W; xx++) if (yesil(4 * (enSatir * W + xx))) { yl = Math.min(yl, xx); yr = Math.max(yr, xx); }
      if (yr - yl > W * 0.5) return res({ok: false});
      // yeşilin dikey sınırları
      let yu = enSatir, ya = enSatir;
      const ortaX = (yl + yr) >> 1;
      while (yu > 0 && yesil(4 * ((yu - 1) * W + ortaX))) yu--;
      while (ya < H - 1 && yesil(4 * ((ya + 1) * W + ortaX))) ya++;
      const boy = Math.max(4, ya - yu + 1);
      // ibre: yeşil şerit hizasında, açık renkli (beyazımsı) piksellerin çoğunlukta olduğu dar sütun
      let ibre = -1, enB = 0;
      for (let xx = 0; xx < W; xx++) { let n = 0;
        for (let y = Math.max(0, yu - 4); y <= Math.min(H - 1, ya + 4); y++) { const i = 4 * (y * W + xx);
          const r = d[i], g = d[i + 1], b = d[i + 2];
          if ((r > 190 && g > 185 && b > 160) || (r > 200 && g > 160 && b < 130 && r >= g)) n++; }   // beyaz veya sarı ibre
        if (n > enB) { enB = n; ibre = xx; } }
      if (enB < boy * 0.6) return res({ok: false, yl, yr, yesil: enSay, ibre: enB});
      return res({ok: true, yl, yr, x: ibre, yu, ya});
    }
  };
  // Oyunun 3B çizim alanı (WebGL) her kareden sonra temizlenir; ancak oyun kareyi çizdiği anda okunabilir.
  // requestAnimationFrame'e bağlanıp oyunun çizimi biter bitmez çubuk bölgesini okuruz (saniyede ~60 ölçüm).
  if (!window.__oaGL) {
    window.__oaGL = {aktif: 0, bolge: null, son: null, gecmis: [], sonKare: -1, c: null, dongu: false};
    const orj = window.requestAnimationFrame.bind(window);
    window.__oaGLOrj = orj;
    window.requestAnimationFrame = function (cb) {
      return orj(function (t) {
        cb(t);
        const S = window.__oaGL;
        if (S.aktif > performance.now()) { if (S.sonKare !== t) { S.sonKare = t; S.bu = 0; }
          if (S.bu++ < 4) { try { window.__oaGLOrnek(); } catch (e) { S.son = {ok: false, hata: String(e)}; } } }
      });
    };
  }
  window.__oaGLOrnek = () => {
    const S = window.__oaGL, b = S.bolge; if (!b) return;
    // ekranı kaplayan bütün çizim katmanları (3B sahne + üstteki katman), sırasıyla üst üste
    const W = Math.round(b.width), H = Math.round(b.height);
    if (!S.c || S.c.width !== W || S.c.height !== H) { S.c = document.createElement('canvas'); S.c.width = W; S.c.height = H; }
    const x = S.c.getContext('2d', {willReadFrequently: true});
    x.clearRect(0, 0, W, H);
    let n = 0;
    for (const t of document.querySelectorAll('canvas')) {
      if (t === S.c || t === window.__oaTuvalC) continue;
      const r = t.getBoundingClientRect();
      if (r.width < innerWidth * 0.5 || r.height < innerHeight * 0.5) continue;
      const sx = t.width / r.width, sy = t.height / r.height;
      x.drawImage(t, (b.x - r.left) * sx, (b.y - r.top) * sy, b.width * sx, b.height * sy, 0, 0, W, H); n++;
    }
    if (!n) return;
    const veri = x.getImageData(0, 0, W, H).data;
    const o = window.__oaAnaliz(veri, W, H);
    o.t = performance.now();
    S.son = o;
    // özet (mesaj kutusu için): kare sayısı, en çok yeşil, ortalama renk
    const ist = S.istat || (S.istat = {kare: 0, yesil: 0, ibre: 0, r: 0, g: 0, b: 0});
    ist.kare++; ist.yesil = Math.max(ist.yesil, o.yesil || (o.ok ? 99 : 0)); ist.ibre = Math.max(ist.ibre, o.ibre || 0);
    if (ist.kare % 10 === 1) { let r = 0, g = 0, bb = 0, n = 0;
      for (let i = 0; i < veri.length; i += 4 * 97) { r += veri[i]; g += veri[i + 1]; bb += veri[i + 2]; n++; }
      ist.r = Math.round(r / n); ist.g = Math.round(g / n); ist.b = Math.round(bb / n); }
    if (o.ok) { S.gecmis.push([o.x, o.t]); if (S.gecmis.length > 6) S.gecmis.shift(); }
  };
  // Kendi döngümüz: oyun kare döngüsünü kendi kopyasıyla çalıştırıyorsa da her karenin ardından okur
  // (bizim çağrımız oyununkinden sonra sıraya girdiği için oyunun çizimi bitmiş olur)
  window.__oaGLDongu = () => {
    const S = window.__oaGL; if (S.dongu) return; S.dongu = true;
    const adim = (t) => {
      S.sayac = (S.sayac || 0) + 1;
      if (S.aktif <= performance.now()) { S.dongu = false; return; }
      if (S.sonKare !== t) { S.sonKare = t; try { window.__oaGLOrnek(); } catch (e) { S.son = {ok: false, hata: String(e)}; } }
      window.__oaGLOrj(adim);
    };
    window.__oaGLOrj(adim);
  };
  // çubuk izlemeyi başlat/uzat; son ölçümü döndür
  window.__oaGLIzle = (b, sure) => { const S = window.__oaGL; S.bolge = b;
    if (S.aktif <= performance.now()) S.istat = {kare: 0, yesil: 0, ibre: 0, r: 0, g: 0, b: 0};   // yeni izleme
    S.aktif = performance.now() + sure;
    window.__oaGLDongu(); return JSON.stringify(S.son || null); };
  // ibre yeşilin ortasına girerken (hızına göre önceden) döner
  window.__oaGLBekle = (lead) => new Promise(res => {
    const S = window.__oaGL, t0 = performance.now(); let son = 0, sonGor = 0;
    S.aktif = performance.now() + 5000; window.__oaGLDongu();
    const adim = () => {
      const o = S.son, n = performance.now();
      if (n - t0 > 4000) return res({ok: false, neden: 'süre'});
      if (o && o.t !== son) {
        son = o.t;
        if (!o.ok) { if (sonGor && n - sonGor > 600) return res({ok: false, neden: 'kapandı'}); }
        else {
          sonGor = n;
          const g = S.gecmis; let v = 0, tutarli = false;
          if (g.length >= 3) {
            const [a, b2, c] = g.slice(-3);
            tutarli = (c[0] - b2[0]) * (b2[0] - a[0]) > 0;
            v = (c[0] - a[0]) / Math.max(1, c[1] - a[1]);
          }
          const ileri = o.x + v * ((n - o.t) + lead), pay = (o.yr - o.yl) * 0.2;
          if ((tutarli || g.length < 3) && ileri > o.yl + pay && ileri < o.yr - pay) return res({ok: true, x: o.x, v: v * 1000});
        }
      }
      setTimeout(adim, 2);
    };
    adim();
  });
  // ibre yeşilin ortasına girince (hızına göre biraz önceden) döner
  window.__oaIbreBekle = (gecikme) => new Promise(res => {
    const t0 = performance.now(); let son = null, kayip = 0, kare = 0, ilk = null, enAz = 1e9, enCok = -1e9;
    const adim = () => {
      const s = window.__oaIbreBul(), n = performance.now(); kare++;
      const bilgi = () => ({kare, yapi: ilk && ilk.bilgi, kaynak: ilk && ilk.kaynak, yl: ilk && Math.round(ilk.yl), yr: ilk && Math.round(ilk.yr),
        xmin: Math.round(enAz), xmax: Math.round(enCok)});
      if (!s || !s.ok) { if (++kayip > 20) return res(Object.assign({ok: false, neden: 'ibre kayboldu'}, bilgi())); requestAnimationFrame(adim); return; }
      kayip = 0; if (!ilk) ilk = s; enAz = Math.min(enAz, s.x); enCok = Math.max(enCok, s.x);
      let v = 0; if (son && n > son.t) v = (s.x - son.x) / (n - son.t); son = {x: s.x, t: n};
      const tahmin = s.x + v * gecikme, pay = (s.yr - s.yl) * 0.2;
      if (tahmin > s.yl + pay && tahmin < s.yr - pay && s.x > s.yl && s.x < s.yr) return res(Object.assign({ok: true, tus: s.tus}, bilgi()));
      if (kare > 40 && enCok - enAz < 1) return res(Object.assign({ok: false, neden: 'ibre kıpırdamıyor (yanlış parça)'}, bilgi()));
      if (n - t0 > 4000) return res(Object.assign({ok: false, neden: 'ibre yeşile girmedi'}, bilgi()));
      requestAnimationFrame(adim);
    };
    adim();
  });
}
"""


# Ölünce: "Yeniden doğ / Canlan / Diril" gibi bir düğme ara. Bulamazsa görünen düğmelerin adlarını döndür.
DIRIL_JS = r"""(() => {
  // ölüm penceresi: "Burada doğ (5)" (geri sayım bitene kadar kapalı) ve "Pazar Köyü'nde doğ" gibi düğmeler
  const TERCIH = '__YER__';
  const re = /(yeniden\s*do[ğg]|yeniden\s*ba[şs]la|canlan|diril|respawn|revive|do[ğg](?!\p{L})|yere\s*d[öo]n)/iu;
  const burada = /(burada\s*do[ğg]|yerinde\s*do[ğg]|girdi[ğg]in\s*yere\s*d[öo]n)/i;
  const gorunur = el => { const r = el.getBoundingClientRect(); if (!r.width || !r.height) return null;
    const st = getComputedStyle(el); if (st.visibility === 'hidden' || st.display === 'none' || st.opacity === '0') return null; return r; };
  const adaylar = [];
  for (const el of document.querySelectorAll('button,a,[role=button],div,span')) {
    if (el.childElementCount > 3 || el.querySelector('button,a,[role=button]')) continue;   // düğmeyi içeren pencere değil, düğmenin kendisi
    const t = (el.innerText || '').trim(); if (!t || t.length > 40 || !re.test(t)) continue;
    const r = gorunur(el); if (!r) continue;
    const d = el.closest('button'); const kapali = !!(d && d.disabled) || el.getAttribute('aria-disabled') === 'true';
    adaylar.push({ok: true, x: (r.left + r.right) / 2, y: (r.top + r.bottom) / 2, yazi: t, burada: burada.test(t), kapali});
  }
  if (adaylar.length) {
    const ist = adaylar.filter(a => TERCIH === 'burada' ? a.burada : !a.burada);
    const sec = ist[0];
    if (sec && sec.kapali) return JSON.stringify({ok: false, bekle: true, yazi: sec.yazi});   // geri sayım: bekle
    if (sec) return JSON.stringify(sec);
    const acik = adaylar.find(a => !a.kapali);
    if (acik) return JSON.stringify(acik);
    return JSON.stringify({ok: false, bekle: true, yazi: adaylar[0].yazi});
  }
  const d = [...document.querySelectorAll('button')].filter(b => gorunur(b)).map(b => (b.innerText || '').trim()).filter(Boolean);
  return JSON.stringify({ok: false, dugmeler: [...new Set(d)].slice(0, 10)});
})()"""


# Oyundaki "Bosslar" penceresi (ve sağ üstteki Dünya Boss'u sayacı): her satırın adı, seviyesi, yeri, kalan süresi
BOSS_JS = r"""
(() => {
  const sure = t => { const p = t.split(':').map(Number); return p.reduce((a, b) => a * 60 + b, 0); };
  // yalnızca oyunun Bosslar penceresindeki satırlar (.boss-row: b = ad, small = "Sv. 20 · yer", .br-cd = geri sayım)
  const liste = [];
  for (const el of document.querySelectorAll('.boss-row')) {
    const r = el.getBoundingClientRect(); if (!r.width || !r.height) continue;
    const adEl = el.querySelector('b');
    const svEl = [...el.querySelectorAll('small')].find(x => /Sv\.\s*\d+/.test(x.textContent || ''));
    const ad = (adEl ? adEl.textContent : '').replace(/^[^\p{L}\d]+/u, '').trim();
    if (!ad || !svEl) continue;
    const m = /Sv\.\s*(\d+)\s*[·•\-|]?\s*(.*)/.exec(svEl.textContent.trim());
    const cd = el.querySelector('.br-cd');
    const d = /do[gğ]mas[ıi]na\s*:?\s*((\d+:)?\d+:\d+)/i.exec(cd ? cd.textContent : el.textContent);
    liste.push({ad, sv: m ? +m[1] : 0, yer: m ? m[2].trim() : '', kalan: d ? sure(d[1]) : null});
  }
  // sağ üstteki "Dünya Boss'u 2:48:09"
  if (window.__oaDunyaYok) return JSON.stringify(liste);      // bağlantı verisi varken sayaç gerekmez
  for (const el of document.querySelectorAll('div,span')) {
    if (el.childElementCount > 4 || el.childElementCount === 0) continue;
    const t = (el.textContent || '').replace(/\s+/g, ' ');
    const d = /Dünya Boss'?u\s*((\d+:)?\d+:\d+)/i.exec(t);
    if (d && t.length < 40) { liste.push({ad: "Dünya Boss'u", sv: 0, yer: '', kalan: sure(d[1]), dunya: true}); break; }
  }
  return JSON.stringify(liste);
})()
"""


# Sunucu boss durumunu oyunun bağlantısından {"t":"bosses","list":[{name, level, map, alive, nextAt, cycleMs}]} olarak gönderir
# (Bosslar penceresi kapalıyken de; Boss Takip olmasa da). Bağlantıyı dinleyip son listeyi saklarız; saat farkını ping/pong'dan buluruz.
BOSS_WS_JS = r"""
(() => {
  const S = window.__oaB || (window.__oaB = {list: null, at: 0, skew: 0, ws: null});
  if (!window.__oaBKanca) {
    window.__oaBKanca = true;
    const orj = WebSocket.prototype.send;
    WebSocket.prototype.send = function (d) {
      if (S.ws !== this) S.ws = this;
      const D = window.__oaDinlenen || (window.__oaDinlenen = new WeakSet());
      if (!D.has(this)) {
        D.add(this);
        this.addEventListener('message', ev => {
          let t = ev.data;
          if (typeof t !== 'string') {      // ikili mesaj: yalnızca '{' ile başlıyorsa çöz (her kareyi çözmek oyunu yavaşlatır)
            try { if (!(t instanceof ArrayBuffer) || t.byteLength < 12 || new Uint8Array(t, 0, 1)[0] !== 123) return;
              const bas = new TextDecoder().decode(new Uint8Array(t, 0, 12)); if (!/"t"\s*:\s*"(bosses|pong)/.test(bas)) return;
              t = new TextDecoder().decode(t); } catch (e) { return; } }
          if (t.charCodeAt(0) !== 123) return;
          if (/^\{\s*"t"\s*:\s*"bosses"/.test(t)) { try { const m = JSON.parse(t); if (Array.isArray(m.list)) { S.list = m.list; S.at = Date.now(); } } catch (e) { } }
          else if (/^\{\s*"t"\s*:\s*"pong"/.test(t)) { try { const m = JSON.parse(t); const k = m.s - (m.c + Date.now()) / 2;
            if (m.c && m.s && Math.abs(k) < 6e5) S.skew = k; } catch (e) { } }
        });
      }
      return orj.call(this, d);
    };
  }
  return JSON.stringify({hazir: !!(S.ws && S.ws.readyState === 1), at: S.at, simdi: Date.now(), skew: S.skew, list: S.list});
})()
"""
HARITA_ADI = {"arena": "Savaş Arenası", "autumn": "Hazan Vadisi", "bazaar": "Pazar Köyü", "black": "Kara Bölge",
              "cave": "Yakamoz Mağarası", "coast": "Rün Sahili", "forest": "Kuzey Ormanı", "forge": "Kor Kulesi",
              "frozen": "Donmuş Çam Geçidi", "guildwar": "Lonca Savaş Meydanı", "lake": "Şelale Gölü", "tower": "Kadim Kule",
              "worldboss": "Kadim Sunak", "valley": "Zümrüt Vadisi", "exile": "Sürgün Kampı"}
# Son Savaş (Hain Elçi): oyunun boss listesinde yok; durumu Dördüncü Sancak bilgisinde durur. Oyuncular orada birbirine saldıramaz.
SK_JS = r"""
(() => {
  const kok = document.getElementById('root'), kk = kok && Object.keys(kok).find(x => x.startsWith('__reactContainer$'));
  const y = kk ? [kok[kk]] : []; let n = 0, sk = null, kanal = null;
  while (y.length && n < 60000 && !(sk && kanal !== null)) {
    const f = y.pop(); n++; const p = f.memoizedProps; let h = f.memoizedState;
    if (p && typeof p === 'object' && p.ticket !== undefined && p.channel !== undefined) kanal = p.channel;
    for (let i = 0; !sk && h && typeof h === 'object' && 'next' in h && i < 60; i++, h = h.next) { const v = h.memoizedState;
      if (v && typeof v === 'object' && v.final && v.today && 'total' in v) sk = v; }
    if (f.sibling) y.push(f.sibling); if (f.child) y.push(f.child);
  }
  return JSON.stringify(sk ? {f: sk.final, son: sk.lastFinal || null, kanal} : {});
})()
"""


def sk_boss(d: dict, simdi: float) -> list:
    """Hain Elçi'yi boss listesindeki gibi göster. simdi: sunucu saati (ms)."""
    f = d.get("f") or {}
    if f.get("phase") not in ("soon", "active") or d.get("kanal") in (f.get("done") or []) or simdi >= float(f.get("until") or 0):
        return []
    cik = f["phase"] == "active" and simdi >= float(f["at"])
    return [{"id": "sk_final", "name": "Hain Elçi", "map": "exile", "x": 2592, "y": 2336, "alive": cik, "hp": 100 if cik else 0,
             "nextAt": None if cik else f["at"], "level": 60}]
# Boss yolculuğunda sunucudan gelen ganimet ({"t":"loot"}) ve ölüm ({"t":"dead"}: kesen oyuncu, giden Şan) mesajları; okuyunca silinir.
OLAY_JS = r"""
(() => {
  const S = window.__oaB; if (!S || !S.ws) return '[]';
  const L = window.__oaOlay || (window.__oaOlay = []), D = window.__oaOlayDin || (window.__oaOlayDin = new WeakSet());
  if (!D.has(S.ws)) { D.add(S.ws); S.ws.addEventListener('message', ev => { try {
    let t = ev.data; const K = /^\{\s*"t"\s*:\s*"(loot|dead|chestResult)"/;
    if (typeof t !== 'string') { if (!(t instanceof ArrayBuffer) || t.byteLength < 12 || new Uint8Array(t, 0, 1)[0] !== 123) return;
      if (!K.test(new TextDecoder().decode(new Uint8Array(t, 0, Math.min(32, t.byteLength))))) return; t = new TextDecoder().decode(t); }
    if (!K.test(t)) return;
    const m = JSON.parse(t);
    if (m.t === 'chestResult') { const y = [...(m.multi || [m.main]).filter(Boolean).map(x => (x.qty > 1 ? x.qty + '× ' : '') + x.name), ...(m.extras || []).map(x => x.name)];
      L.push({at: Date.now(), tur: 'sandik', ad: m.title || '', ne: m.rewards || y}); return; }
    L.push({at: Date.now(), tur: m.t, ad: m.name || '', renk: m.rarity || '', esya: /:(white|blue|orange|crimson)$/.test(m.key || ''), sat: m.sold || 0, kesen: m.killer || '', san: m.san || 0}); if (L.length > 200) L.shift();
  } catch (e) { } }); }
  return JSON.stringify(L.splice(0).map(x => Object.assign(x, {once: (Date.now() - x.at) / 1000})));
})()
"""
RENK_ADI = {"white": "Beyaz", "blue": "Mavi", "orange": "Turuncu", "crimson": "Kızıl"}


def ganimet_yazi(l: list) -> str:
    """Aynı eşyaları birleştirip sayar: '3× Kor Mührü, Mavi Kılıç, 2 eşya satıldı'."""
    say, satilan = {}, 0
    for x in l:
        if x.get("sat"):
            satilan += 1
            continue
        ad, n = str(x.get("ad", "")), 1
        m = re.match(r"(\d+)× (.+)", ad)
        if m:
            n, ad = int(m.group(1)), m.group(2)
        elif x.get("esya") and not ad.startswith(tuple(RENK_ADI.values())):
            ad = "%s %s" % (RENK_ADI.get(x.get("renk"), ""), ad)
        if ad:
            say[ad] = say.get(ad, 0) + n
    return ", ".join([("%d× %s" % (n, a)) if n > 1 else a for a, n in say.items()] + (["%d eşya satıldı" % satilan] if satilan else []))


# Zindan boss'ları: sandıkları (köyde ya da mağarada açılır) aynı boss'un ganimetine yazılır
ZINDAN_BOSS = {"tower": "Azrail (Kadim Kule)", "forge": "Karademir (Kor Kulesi)", "cave": "Deryahan (Yakamoz Mağarası)",
               "dragon": "Yalazhan (Ejder Kulesi)", "icetower": "Ayazhan (Buzul Kulesi)", "crypt": "Kumhan (Kadim Mahzen)"}
ZINDAN_SANDIK = re.compile(r"Azrail|^Kor Sandığı|Deryahan|Ejder|Yalazhan|Buz|Ayazhan|Kumhan|Mahzen|^Sis")
BOSS_ISTE_JS = "(() => { const S = window.__oaB; if (S && S.ws && S.ws.readyState === 1) { S.ws.send('{\"t\":\"bosses\"}'); return true; } return false; })()"


# Balık tutma (Şelale Gölü): "Olta At" düğmesi, bekleme, "Vurdu!", tutma oyunu (.fish-game canvas) ve sonuç yazısı.
# Tutma oyununda yeşil alan Boşluk basılıyken yukarı çıkar, bırakınca iner; balık (turuncu) yukarı aşağı kaçar.
# Sayfa her karede çubuğu okur, yeşil alanın ve balığın hızına göre "basılı tut / bırak" kararını verir.
# Üstü kapalı "Olta At" düğmesine doğrudan bas (fare tıklaması üstteki pencereye giderdi)
BALIK_BAS_JS = "(() => { const b = document.querySelector('button.fish-btn'); if (b) { b.click(); return true; } return false; })()"
BALIK_JS = r"""
(() => {
  const gor = el => { if (!el) return null; const r = el.getBoundingClientRect(); return (r.width && r.height) ? r : null; };
  const cv = document.querySelector('.fish-game canvas');
  if (gor(cv)) {
    const S = window.__oaBalik || (window.__oaBalik = {});
    let ok = false;
    try {
      const x = cv.getContext('2d', {willReadFrequently: true});
      const W = cv.width, H = cv.height, k = W / 46;            // tuval 2 kat çözünürlükte çizilir
      const kol = (cx) => x.getImageData(Math.round(cx * k), 0, 1, H).data;
      const a = kol(8.5), b = kol(23);
      let zu = -1, za = -1, fu = -1, fa = -1;
      for (let y = 0; y < H; y++) {
        const i = 4 * y;
        const r = a[i], g = a[i + 1], bb = a[i + 2];
        if (g > bb + 15 && g > r + 45) { if (zu < 0) zu = y; za = y; }         // yeşil alan
        const r2 = b[i], g2 = b[i + 1], b2 = b[i + 2];
        if (r2 > 200 && g2 > 120 && b2 < 140 && r2 > g2 + 40) { if (fu < 0) fu = y; fa = y; }   // turuncu balık
      }
      if (zu >= 0 && fu >= 0) {
        ok = true;
        const zm = (zu + za) / 2 / k, fm = (fu + fa) / 2 / k, t = performance.now();
        if (S.zm !== zm || S.fm !== fm) {                           // yeni kare
          if (S.t && t > S.t) { const dt = (t - S.t) / 1000;
            S.vz = 0.5 * (S.vz || 0) + 0.5 * (zm - S.zm) / dt; S.vf = 0.5 * (S.vf || 0) + 0.5 * (fm - S.fm) / dt; }
          S.zm = zm; S.fm = fm; S.t = t;
        }
        const ufuk = 0.2;                                           // kaç saniye ileriyi tahmin etsin
        S.tut = (S.zm + (S.vz || 0) * ufuk) > (S.fm + (S.vf || 0) * ufuk);   // yeşil balığın altında kalacak: yukarı
      }
    } catch (e) { }
    return JSON.stringify({faz: 'tut', ok, tut: !!(ok && window.__oaBalik.tut)});
  }
  window.__oaBalik = null;
  const sonuc = document.querySelector('.fish-result');
  if (gor(sonuc)) return JSON.stringify({faz: 'sonuc', ok: sonuc.classList.contains('ok'), yazi: (sonuc.textContent || '').trim().slice(0, 60)});
  if (gor(document.querySelector('.fish-hit'))) return JSON.stringify({faz: 'vurdu'});
  if (gor(document.querySelector('.fish-wait'))) return JSON.stringify({faz: 'bekle'});
  const btn = document.querySelector('button.fish-btn'), d = gor(btn);
  if (d) {
    const x = (d.left + d.right) / 2, y = (d.top + d.bottom) / 2;
    // tıklanacak noktada gerçekten "Olta At" mı var? (üstünde etkinlik/arena duyurusu varsa tıklama ona gider)
    const ust = document.elementFromPoint(x, y);
    const acik = !!(ust && (ust === btn || btn.contains(ust)));
    let engel = '';
    if (!acik && ust) { const e = ust.closest('button,a,[role=button],div') || ust; engel = (e.textContent || e.className || '').toString().trim().slice(0, 40); }
    return JSON.stringify({faz: 'hazir', x, y, acik, engel});
  }
  return JSON.stringify({faz: 'yok'});
})()
"""


# Şifa Bahçesi (Pazar Köyü): 4 sıra × 10 bitki. Oyunda bitkiye tıklamak, karakteri oraya yürütüp toplatır
# (oyunun kendi "gatherNearby(i)" işlevi). Program da olgun bitkileri en yakından başlayarak sırayla seçer.
# Olgunluk bilgisi oyunun sunucudan aldığı {"t":"garden","ready":[ms...]} mesajından, toplananlar {"t":"gather","op":"done"} mesajından.
BAHCE_JS = r"""
(() => {
  const S = window.__oaB || (window.__oaB = {list: null, at: 0, skew: 0, ws: null});
  // bağlantıya bahçe dinleyicisi (boss dinleyicisinden ayrı; sayfa yenilenmeden de eklenir)
  const DB = window.__oaBahceDin || (window.__oaBahceDin = new WeakSet());
  if (S.ws && !DB.has(S.ws)) {
    DB.add(S.ws); S.toplanan = S.toplanan || []; S.sonDone = S.sonDone || {};
    S.ws.addEventListener('message', ev => {
      let t = ev.data;
      if (typeof t !== 'string') {
        try { if (!(t instanceof ArrayBuffer) || t.byteLength < 12 || new Uint8Array(t, 0, 1)[0] !== 123) return;
          const bas = new TextDecoder().decode(new Uint8Array(t, 0, 14)); if (!/"t"\s*:\s*"(garden|gather)/.test(bas)) return;
          t = new TextDecoder().decode(t); } catch (e) { return; } }
      if (t.charCodeAt(0) !== 123) return;
      if (/^\{\s*"t"\s*:\s*"garden"/.test(t)) { try { const m = JSON.parse(t);
        if (Array.isArray(m.ready)) { S.hazir = m.ready; S.hazirAt = performance.now(); S.orak = !!m.sickle; } } catch (e) { } }
      else if (/^\{\s*"t"\s*:\s*"gather"/.test(t)) { try { const m = JSON.parse(t);
        if (m.op === 'done') { const z = Date.now(), k = String(m.i);
          if (!(S.sonDone[k] && z - S.sonDone[k] < 5000)) { S.sonDone[k] = z; S.toplanan.push([m.key, m.n || 1]); } }
        else if (m.op === 'fail') S.basarisiz = (S.basarisiz || 0) + 1; } catch (e) { } }
    });
  }
  // oyun nesnesi: arayüz bileşenlerine "game" olarak verilir (React)
  let G = window.__oaOyun;
  if (!G || typeof G.gatherNearby !== 'function' || G.stopped) {      // yeniden bağlanınca oyun yeni nesne kurar: eskisini bırak
    G = null;
    for (const el of document.querySelectorAll('div,button,canvas')) {
      const k = Object.keys(el).find(x => x.startsWith('__reactFiber$')); if (!k) continue;
      for (let f = el[k], n = 0; f && n < 40; f = f.return, n++) {
        const g = f.memoizedProps && f.memoizedProps.game;
        if (g && typeof g.gatherNearby === 'function' && !g.stopped) { G = g; break; }
      }
      if (G) break;
    }
    window.__oaOyun = G;
  }
  if (!G) return JSON.stringify({oyun: false});
  const simdi = performance.now();
  const kalan = S.hazir ? S.hazir.map(v => Math.max(0, (v || 0) - (simdi - S.hazirAt))) : null;
  const yeni = (S.toplanan || []).splice(0);
  return JSON.stringify({oyun: true, harita: G.layout && G.layout.def ? G.layout.def.id : '', px: G.px, py: G.py,
    kalan, orak: S.orak, yuruyor: G.pendingGather >= 0, topluyor: (G.gatherUntil || 0) > simdi, yeni,
    basarisiz: S.basarisiz || 0, bag: !!(S.ws && S.ws.readyState === 1)});
})()
"""
BAHCE_ISTE_JS = "(() => { const S = window.__oaB; if (S && S.ws && S.ws.readyState === 1) { S.ws.send('{\"t\":\"garden\",\"op\":\"state\"}'); return true; } return false; })()"
BAHCE_BITKILER = [(sira, (35 + 2 * k + .5) * 64, (y + .5) * 64) for sira, y in enumerate([44, 47, 50, 53]) for k in range(10)]
BAHCE_OTLAR = {"herb_wind": "Rüzgâr Otu", "herb_blood": "Avcı Yaprağı", "herb_life": "Hayat Çiçeği", "herb_star": "Yıldız Menekşesi"}


# Kadim Kule: sunucu {"t":"tower", f, puzzle, need, have, done, seq, si, riddle:{q,opts}, alt} gönderir.
# Kat görevi bitince oyun 3 sn sonra üst kata kendisi geçirir. Taşa basmak = taşın 56 px yakınına girmek.
KULE_JS = r"""
(() => {
  const S = window.__oaB || (window.__oaB = {list: null, at: 0, skew: 0, ws: null});
  const DK = window.__oaKuleDin || (window.__oaKuleDin = new WeakSet());
  if (S.ws && !DK.has(S.ws)) {
    DK.add(S.ws);
    S.ws.addEventListener('message', ev => {
      let t = ev.data;
      if (typeof t !== 'string') {
        try { if (!(t instanceof ArrayBuffer) || t.byteLength < 12 || new Uint8Array(t, 0, 1)[0] !== 123) return;
          const bas = new TextDecoder().decode(new Uint8Array(t, 0, 16)); if (!/"t"\s*:\s*"tower/.test(bas)) return;
          t = new TextDecoder().decode(t); } catch (e) { return; } }
      if (t.charCodeAt(0) !== 123 || !/^\{\s*"t"\s*:\s*"tower"/.test(t)) return;
      try { S.kule = JSON.parse(t); S.kuleAt = performance.now(); } catch (e) { }
    });
  }
  let G = window.__oaOyun;
  if (!G || typeof G.gatherNearby !== 'function' || G.stopped) {      // yeniden bağlanınca oyun yeni nesne kurar: eskisini bırak
    G = null;
    for (const el of document.querySelectorAll('div,button,canvas')) {
      const k = Object.keys(el).find(x => x.startsWith('__reactFiber$')); if (!k) continue;
      for (let f = el[k], n = 0; f && n < 40; f = f.return, n++) {
        const g = f.memoizedProps && f.memoizedProps.game;
        if (g && typeof g.gatherNearby === 'function' && !g.stopped) { G = g; break; }
      }
      if (G) break;
    }
    window.__oaOyun = G;
  }
  if (!G) return JSON.stringify({oyun: false});
  const kulede = !!(G.layout && G.layout.def && G.layout.def.id === 'tower'), oda = p => Math.floor(p.x / 2560) + 10 * Math.floor(p.y / 2560);
  const ayni = e => !kulede || oda(e) === oda({x: G.px, y: G.py});
  return JSON.stringify({oyun: true, harita: G.layout && G.layout.def ? G.layout.def.id : '', px: G.px, py: G.py,
    kule: S.kule || null, yas: S.kuleAt ? performance.now() - S.kuleAt : 0, bag: !!(S.ws && S.ws.readyState === 1),
    canavar: (() => { let n = 0; if (G.ents) for (const e of G.ents.values()) if (e.kind === 2 && e.hp > 0 && Math.hypot(e.x - G.px, e.y - G.py) < 1300 && ayni(e)) n++; return n; })(),
    oda: kulede && G.ents ? [...G.ents.values()].filter(e => e.kind === 2 && e.hp > 0 && ayni(e)).length : null});
})()
"""
# Kadim Kule'nin katları yan yana odalar (40 x 40 kare): duvarın arkasındaki katın canavarı hedef seçilebiliyor ama
# vurulamıyor. Hedef başka odadaysa bırakır, kendi odasındaki en yakın canlı canavarı seçer.
KULE_ODA_JS = r"""
(() => {
  const G = window.__oaOyun;
  if (!G || !G.ents || !G.layout || !G.layout.def) return 'yok';
  if (G.layout.def.id !== 'tower') return 'baska';
  const oda = p => Math.floor(p.x / 2560) + 10 * Math.floor(p.y / 2560), ben = oda({x: G.px, y: G.py});
  const t = G.targetId ? G.ents.get(G.targetId) : null;
  if (t && t.kind === 2 && t.hp > 0 && oda(t) === ben) return 'tamam';
  let en = null, ed = Infinity;
  for (const e of G.ents.values()) {
    if (e.kind !== 2 || !(e.hp > 0) || oda(e) !== ben) continue;
    const m = Math.hypot(e.x - G.px, e.y - G.py); if (m < ed) { ed = m; en = e; }
  }
  if (en) { try { G.setTarget(en.id); } catch (e) { G.targetId = en.id; } return 'secildi'; }
  if (G.targetId) { try { G.setTarget(0); } catch (e) { G.targetId = 0; } }
  G.autoAttack = false; G.walkToTarget = false;
  return 'bos';
})()
"""
# Oyuncuya saldırmama: hedef bir oyuncuysa hedefi bırak. Oyunda Tab yalnızca canavar seçer; saldırı tuşu ise
# hedef yokken en yakın düşmanı seçer (PvP alanında bu bir oyuncu olabilir), o yüzden hedef canavar değilken basılmaz.
HEDEF_TURU_JS = r"""
(() => {
  let G = window.__oaOyun;
  if (!G || !G.ents || G.stopped) {
    G = null;
    for (const el of document.querySelectorAll('div,button,canvas')) {
      const k = Object.keys(el).find(x => x.startsWith('__reactFiber$')); if (!k) continue;
      for (let f = el[k], n = 0; f && n < 40; f = f.return, n++) {
        const g = f.memoizedProps && f.memoizedProps.game;
        if (g && typeof g.gatherNearby === 'function' && !g.stopped) { G = g; break; }
      }
      if (G) break;
    }
    window.__oaOyun = G;
  }
  if (!G || !G.ents) return 'yok';
  const t = G.targetId ? G.ents.get(G.targetId) : null;
  if (t && t.kind === 1) {
    try { G.setTarget(0); } catch (e) { G.targetId = 0; }
    G.autoAttack = false; G.walkToTarget = false;
    return 'oyuncu';
  }
  return t && t.kind === 2 ? 'canavar' : 'bos';
})()
"""
# Hızlı sat (oyundaki Çanta → "Hızlı sat" düğmesinin aynısı: {"t":"sell","items":[id…]}, 80'erli). Çanta, oyun
# arayüzünün React durumundan okunur (self.bag). Kilitli, artılı, taşlı, evrimli, eşsiz/elit, 4+ efsunlu eşyalar satılmaz
# (4+ efsunlu beyazlar beyaz4 açıksa satılır).
HIZLI_SAT_JS = r"""
((rar, koru, renk, beyaz4, dene) => {
  const S = window.__oaB;
  if (!dene && (!S || !S.ws || S.ws.readyState !== 1)) return JSON.stringify({ok: false, neden: 'baglanti'});
  let self = null;
  const kok = document.getElementById('root') || document.body;
  const kk = Object.keys(kok).find(x => x.startsWith('__reactContainer$'));
  let yigin = kk ? [kok[kk]] : [];
  if (!yigin.length) for (const el of document.querySelectorAll('div')) {
    const k = Object.keys(el).find(x => x.startsWith('__reactFiber$')); if (k) { let f = el[k]; while (f.return) f = f.return; yigin = [f]; break; } }
  let n = 0;
  while (yigin.length && !self && n < 60000) {
    const f = yigin.pop(); n++;
    let h = f.memoizedState;
    for (let i = 0; h && typeof h === 'object' && 'next' in h && i < 60; i++, h = h.next) {
      const v = h.memoizedState;
      if (v && typeof v === 'object' && Array.isArray(v.bag) && 'gems' in v && v.equip) { self = v; break; }
    }
    if (f.sibling) yigin.push(f.sibling);
    if (f.child) yigin.push(f.child);
  }
  if (!self) return JSON.stringify({ok: false, neden: 'canta'});
  // yalnız silah, zırh, kask, çizme satılır: kolye, küpe, bilezik, kemer ve tanınmayan hiçbir şey satılmaz
  const aday = self.bag.filter(it => it && /^([wah]_[a-z]+|boots)$/.test(it.tpl || '') && rar.includes(it.rarity) && !it.locked && !it.elite && !it.ms && !it.ms2 &&
      !((it.plus || 0) > 0) && !((it.evo || 0) > 0) &&
      !(it.stones && Object.values(it.stones).some(x => (x || 0) > 0)) && !((it.ench || []).length >= 4 && !(beyaz4 && it.rarity === 'white')));
  // güzel efsun: istenen kademeye ulaşmış tek bir efsun yeter. Kademesi okunamayan efsun varsa eşya satılmaz.
  const dokunma = window.__oaDokunma || {};
  let giyilen = {};      // bir kez giyilmiş eşya hiç satılmaz
  try { giyilen = (JSON.parse(localStorage.getItem('oaEsya') || '{}') || {}).giyilen || {}; } catch (e) { }
  // beyazda: son kademe Azami Can ya da dört efsunu da son kademe olan satılmaz
  const ustun = it => { const e = it.ench || [], son = x => !(Number.isFinite(x.tier) && x.tier < 3);
    return it.rarity === 'white' && (e.some(x => x.t === 'hp' && son(x)) || e.length >= 4 && e.every(son)); };
  const guzel = it => !!dokunma[it.id] || !!giyilen[it.id] || ustun(it) || renk.includes(it.rarity) && (it.ench || []).some(e => e.t in koru && !(Number.isFinite(e.tier) && e.tier < koru[e.t]));
  const sat = aday.filter(it => !guzel(it)), korunan = aday.length - sat.length;
  if (dene) return JSON.stringify({ok: true, n: sat.length, korunan, canta: self.bag.length, sat, tut: aday.filter(guzel)});
  const ids = sat.map(it => it.id);
  for (let i = 0; i < ids.length; i += 80)
    S.ws.send(JSON.stringify({t: 'sell', items: ids.slice(i, i + 80), req: 'oa' + Date.now().toString(36) + i}));
  return JSON.stringify({ok: true, n: ids.length, korunan, canta: self.bag.length});
})(%s, %s, %s, %s, %s)
"""
# kırmızı iksir bitince oyunun Market'inden (Öz) al. Fiyat her seferinde Market penceresinden okunur.
# Oyunun kendi komutu: {"t":"essx","op":"potion","n":adet,"rate":tanesinin fiyatı}. Mücevher harcamaz.
IKSIR_OKU_JS = r"""
(() => {
  let self = null;
  const kok = document.getElementById('root') || document.body;
  const kk = Object.keys(kok).find(x => x.startsWith('__reactContainer$'));
  let yigin = kk ? [kok[kk]] : [], n = 0;
  while (yigin.length && !self && n < 60000) {
    const f = yigin.pop(); n++;
    let h = f.memoizedState;
    for (let i = 0; h && typeof h === 'object' && 'next' in h && i < 60; i++, h = h.next) {
      const v = h.memoizedState;
      if (v && typeof v === 'object' && Array.isArray(v.bag) && 'gems' in v && v.equip) { self = v; break; }
    }
    if (f.sibling) yigin.push(f.sibling);
    if (f.child) yigin.push(f.child);
  }
  if (!self || !self.materials || !Number.isFinite(self.essence)) return JSON.stringify({ok: false});
  return JSON.stringify({ok: true, iksir: self.materials.red_potion || 0, oz: self.essence});
})()
"""
IKSIR_MARKET_JS = "(() => { const b = document.querySelector('button.ess-btn'); if (!b || b.classList.contains('on') === %s) return false; b.click(); return true; })()"
IKSIR_AL_JS = r"""
((adet) => {
  const S = window.__oaB;
  if (!S || !S.ws || S.ws.readyState !== 1) return JSON.stringify({ok: false, neden: 'baglanti'});
  const k = [...document.querySelectorAll('.essm-card')].find(c => c.querySelector('img[src*="potion_red"]') && /Tanesi\s+[\d.]+\s+Öz/.test(c.textContent));
  if (!k) return JSON.stringify({ok: false, neden: 'fiyat'});
  const fiyat = Number(k.textContent.match(/Tanesi\s+([\d.]+)\s+Öz/)[1].replace(/\./g, ''));
  const n = Math.min(adet[0], Math.floor(adet[1] / fiyat));
  if (!(fiyat > 0) || !(n >= 1)) return JSON.stringify({ok: false, neden: 'oz', fiyat});
  S.ws.send(JSON.stringify({t: 'essx', op: 'potion', n, rate: fiyat, req: 'oai' + Date.now().toString(36)}));
  return JSON.stringify({ok: true, n, fiyat});
})(%s)
"""
# güzel efsunluyu kilitle, daha güçlü eşyayı kuşan. Oyunun kendi komutları: {"t":"lock"} ve {"t":"equip"}.
# Güç, oyunun Güç hesabının aynısı; giyili eşyalarda oyunun gösterdiği sayıyla tutmazsa (oyun güncellenmişse) kuşanmaz.
# Artılı, taşlı, evrimli, elit, seviyeli ve eşsiz eşyalara (giyili ya da çantada) hiç karışmaz.
ESYA_BAKIM_JS = r"""
((a, dene) => {
  const S = window.__oaB, G = window.__oaOyun;
  if (!dene && (!S || !S.ws || S.ws.readyState !== 1)) return JSON.stringify({ok: false, neden: 'baglanti'});
  let self = null;
  const kok = document.getElementById('root') || document.body;
  const kk = Object.keys(kok).find(x => x.startsWith('__reactContainer$'));
  let yigin = kk ? [kok[kk]] : [], n = 0;
  while (yigin.length && !self && n < 60000) {
    const f = yigin.pop(); n++;
    let h = f.memoizedState;
    for (let i = 0; h && typeof h === 'object' && 'next' in h && i < 60; i++, h = h.next) {
      const v = h.memoizedState;
      if (v && typeof v === 'object' && Array.isArray(v.bag) && 'gems' in v && v.equip) { self = v; break; }
    }
    if (f.sibling) yigin.push(f.sibling);
    if (f.child) yigin.push(f.child);
  }
  if (!self) return JSON.stringify({ok: false, neden: 'canta'});
  const yolla = m => { if (!dene) S.ws.send(JSON.stringify(m)); };
  const D = window.__oaEsya || (window.__oaEsya = {dene: {}});
  // Sayfa yenilense de unutulmasın: giyilen = üstünde görülmüş eşyalar, kilit = bir kez kilitlenmişler (sen açarsan yeniden kilitlemez)
  let H = {};
  try { H = JSON.parse(localStorage.getItem('oaEsya') || '{}') || {}; } catch (e) { }
  H.giyilen = H.giyilen || {}; H.kilit = H.kilit || {};
  for (const y in self.equip) if (self.equip[y]) { const id = self.equip[y].id; H.giyilen[id] = 1; }
  const dokunma = window.__oaDokunma = {};
  const sonuc = {ok: true, takilan: [], kilit: [], cikan: []};
  if (a.cikan) for (const it of self.bag) {
    if (!it || !H.giyilen[it.id] || it.locked || H.kilit[it.id]) continue;
    H.kilit[it.id] = 1;
    yolla({t: 'lock', item: it.id, on: true});
    sonuc.cikan.push({tpl: it.tpl, rarity: it.rarity});
  }
  if (a.kusan && G && G.cls && self.combat && Array.isArray(self.combat.powerParts)) {
    const SINIF = {w: ['weapon', 12], a: ['armor', 10], h: ['helmet', 6]};
    const GENEL = {boots: 5, necklace: 5, earring: 4, bracelet: 4};
    const NADIR = {white: [1, 1, 1], blue: [7, 1.5, 1.8], orange: [20, 2.6, 3.1], crimson: [30, 3.9, 5.4]};
    const ETIKET = {weapon: 'Silah', armor: 'Zırh', helmet: 'Kask', boots: 'Ayakkabı', necklace: 'Kolye', earring: 'Küpe', bracelet: 'Bilezik'};
    const PUAN = {crit: 14, atk_speed: 12, skill_speed: 7, lifesteal: 12, block: 12, pvp_power: 9, pvp_resist: 9, forest_power: 6,
      frost_power: 6, fire_dmg: 6, ice_dmg: 6, sword_def: 6, arrow_def: 6, magic_def: 6, dagger_def: 6, hp: 0.15};
    const sablon = t => { const m = /^([wah])_([a-z]+)$/.exec(t || '');
      return m ? {yer: SINIF[m[1]][0], taban: SINIF[m[1]][1], cls: m[2]} : GENEL[t] ? {yer: t, taban: GENEL[t], cls: ''} : null; };
    const sade = it => !(it.plus > 0) && !it.elite && !(it.evo > 0) && !(it.ilv > 0) && !it.ms && !it.ms2 && !!NADIR[it.rarity] &&
      !(it.stones && Object.values(it.stones).some(x => (x || 0) > 0)) && (it.ench || []).every(e => e.t in PUAN);
    const guc = (it, s) => {
      const g = Math.round(s.taban * NADIR[it.rarity][s.yer === 'weapon' ? 2 : 1]);
      let p = s.yer === 'weapon' ? g * 3 : s.yer === 'armor' || s.yer === 'helmet' || s.yer === 'boots' ? g * 2.5 : Math.round(g * 0.4) * 2.5 + g * 0.9;
      for (const e of (it.ench || [])) p += e.v * PUAN[e.t];
      return p;
    };
    // Canavara karşı değer: oyunun kendi hasar hesabı. vuruş gücü × dayanma. Canavarlar yalnız kılıç/büyü hasarı vurur;
    // ok-bıçak savunması ve oyunculara karşı efsunlar bu yüzden sayılmaz.
    // Harita, bulunduğu yer değil seviyesinin av haritası: görev ya da boss için başka haritaya gidince eşya değiştirmesin.
    const BURA = G.layout && G.layout.def ? G.layout.def.id : '';
    const C = self.combat, HAR = self.level >= 50 ? (BURA === 'autumn' ? 'autumn' : 'coast') : self.level >= 20 ? 'frozen' : self.level >= 10 ? 'forest' : 'bazaar';
    const CAN = {bazaar: [22, 2, 0], forest: [60, 4, 0.25], frozen: [150, 15, 0.3], coast: [430, 45, 0.1], autumn: [430, 45, 0.2]};     // canavar: saldırı, zırh, büyücü payı
    const [M, ZIRH, BUYU] = CAN[HAR];
    const DEFK = {guardian: 1.3, priest: 1.45}[G.cls] || 1;
    const pve = (yer, it) => {
      const eski = self.equip[yer], son = (l, t) => l.reduce((x, i) => x + ((i && i.ench) || []).reduce((y, e) => y + (e.t === t ? e.v : 0), 0), 0);
      const oteki = Object.keys(self.equip).filter(y => y !== yer).map(y => self.equip[y]), hep = oteki.concat([it]);
      const fark = t => son([it], t) - son([eski], t), top = t => son(hep, t);
      const temel = i => { const s = i && sablon(i.tpl); if (!s) return [0, 0, 0];
        const g = Math.round(s.taban * NADIR[i.rarity][s.yer === 'weapon' ? 2 : 1]);
        return s.yer === 'weapon' ? [g, 0, 0] : GENEL[i.tpl] && i.tpl !== 'boots' ? [0, Math.round(g * 0.4), g * 6] : [0, g, 0]; };
      const a1 = temel(it), a0 = temel(eski), n = x => Number(x) || 0;
      const atk = Math.max(1, n(C.atk) + a1[0] - a0[0]), def = Math.max(0, n(C.def) + (a1[1] - a0[1]) * DEFK);
      const hp = Math.max(1, n(C.maxHp) + a1[2] - a0[2] + fark('hp')), yuz = x => Math.min(100, Math.max(0, x)) / 100;
      const guc = HAR === 'frozen' ? top('frost_power') : HAR === 'forest' ? top('forest_power') : 0;
      const ates = Math.min(30, top('fire_dmg')) / 100, buz = Math.min(30, top('ice_dmg')) / 100, soguk = HAR === 'frozen';
      const vurus = Math.max(1, atk * 1.3 * (1 + guc / 100) - ZIRH * 0.55) * (1 + yuz(n(C.crit) + fark('crit')) * n(C.critDmg) / 100) *
        (1 + ates * (soguk ? 1.2 : 0.8) + (1 - ates) * buz * (soguk ? 0.25 : 0.5));
      const hiz = 0.5 * (1 + (n(C.atkSpeed) + fark('atk_speed')) / 100) + 0.5 / (1 - Math.min(0.4, (n(C.skillSpeed) + fark('skill_speed')) / 100));
      const ham = Math.max(1, M - def * 0.55), kes = t => 1 - Math.min(60, top(t)) / 100;
      const gelen = Math.max(0.5, ham * ((1 - BUYU) * kes('sword_def') + BUYU * kes('magic_def')) * (1 - Math.min(0.9, yuz(n(C.block) + fark('block')))));
      const calma = Math.min(0.3, vurus * yuz(n(C.lifesteal) + fark('lifesteal')) / (gelen * 5));     // aynı anda birkaç canavar vurur
      return vurus * hiz * hp / gelen * (1 + calma);
    };
    let tutuyor = true;
    for (const yer in ETIKET) {
      const it = self.equip[yer], s = it && sablon(it.tpl);
      if (!it || !s || !sade(it)) continue;
      const p = self.combat.powerParts.find(x => x[0] === ETIKET[yer]);
      if (!p || Math.abs(p[1] - guc(it, s)) > 1.5) { tutuyor = false; sonuc.fark = [yer, p ? p[1] : null, guc(it, s)]; }
    }
    if (!tutuyor) sonuc.neden = 'formul';
    else for (const yer in ETIKET) {
      const eski = self.equip[yer];
      if (eski && (!sablon(eski.tpl) || !sade(eski))) continue;
      const simdi = pve(yer, eski), esik = simdi * 1.005;      // yarım puanın altı fark sayılmaz
      // silah: asıl saldırısı düşük olan, ancak efsunlarıyla belirgin (yüzde 5) öndeyse; asıl saldırısı yüksek olan başa baş ise de takılır
      const sal = i => i ? Math.round(12 * NADIR[i.rarity][2]) : 0;
      const pay = it => yer !== 'weapon' || !eski || sal(it) === sal(eski) ? 1 : sal(it) < sal(eski) ? 0.955 : 1.03;
      let iyi = null, iyiP = esik, ileri = null, ileriP = esik;
      for (const it of self.bag) {
        const s = it && sablon(it.tpl);
        if (!s || s.yer !== yer || (s.cls && s.cls !== G.cls) || !sade(it)) continue;
        const p = pve(yer, it) * pay(it) * (H.giyilen[it.id] && pay(it) <= 1 ? 0.99 : 1);     // kim çıkarmış olursa olsun iyiyse tak; yüzde 1 pay: iki eşya arasında gidip gelmesin
        if (p <= esik) continue;
        if (self.level < NADIR[it.rarity][0]) { if (p > ileriP) { ileri = it; ileriP = p; } continue; }
        if (p > iyiP) { if ((D.dene[it.id + '/' + self.level] || 0) < 5) { iyi = it; iyiP = p; } else dokunma[it.id] = 1; }
      }
      if (ileri) dokunma[ileri.id] = 1;       // seviyesi gelince takılacak en iyisi: satma
      if (!iyi) continue;
      if (!dene) D.dene[iyi.id + '/' + self.level] = (D.dene[iyi.id + '/' + self.level] || 0) + 1;     // oyun geri çevirirse 5 kez dene
      dokunma[iyi.id] = 1;
      yolla({t: 'equip', item: iyi.id});
      if (eski) (H.bot = H.bot || {})[eski.id] = 1;            // bunu bot çıkardı: yine en iyisi olursa geri takabilir
      if (H.bot) delete H.bot[iyi.id];
      if (eski && a.cikan && !eski.locked) { H.kilit[eski.id] = 1; yolla({t: 'lock', item: eski.id, on: true}); }
      sonuc.takilan.push({tpl: iyi.tpl, rarity: iyi.rarity, eski: 100, yeni: Math.round(100 * iyiP / simdi)});
    }
  }
  if (a.kilit) for (const it of self.bag) {
    if (sonuc.kilit.length >= 10) break;
    const taki = !!it && !/^([wah]_[a-z]+|boots)$/.test(it.tpl || '');      // kolye, küpe, bilezik, kemer: rengine ve efsununa bakmadan kilitle
    if (!it || it.locked || H.kilit[it.id] || !taki && (a.pazar || !a.renk.includes(it.rarity))) continue;
    const e = taki ? it.ench || [] : (it.ench || []).filter(e => e.t in a.koru && Number.isFinite(e.tier) && e.tier >= a.koru[e.t]);
    if (!e.length && !taki) continue;
    H.kilit[it.id] = 1;
    yolla({t: 'lock', item: it.id, on: true});
    sonuc.kilit.push({tpl: it.tpl, rarity: it.rarity, ench: e.map(x => [x.t, x.v])});
  }
  if (!dene) {
    for (const k of ['giyilen', 'kilit']) { const l = Object.keys(H[k]); for (const id of l.slice(0, Math.max(0, l.length - 500))) delete H[k][id]; }
    try { localStorage.setItem('oaEsya', JSON.stringify(H)); } catch (e) { }
  }
  return JSON.stringify(sonuc);
})(%s, %s)
"""
ESYA_RENK = {"white": "Beyaz", "blue": "Mavi", "orange": "Turuncu", "crimson": "Kızıl", "unique": "Eşsiz", "infinite": "Sonsuz", "purple": "Mor Kök", "emerald": "Zümrüt"}
ESYA_AD = {"w_guardian": "Kılıç", "w_hunter": "Yay", "w_arcanist": "Asa", "w_ninja": "Çift Hançer", "w_priest": "Topuz",
           "a_guardian": "Plaka Zırh", "a_hunter": "Deri Yelek", "a_arcanist": "Cübbe", "a_ninja": "Gölge Zırhı", "a_priest": "Kutsal Zırh",
           "h_guardian": "Miğfer", "h_hunter": "Başlık", "h_arcanist": "Taç", "h_ninja": "Peçe", "h_priest": "Kutsal Miğfer",
           "boots": "Çizme", "necklace": "Kolye", "earring": "Küpe", "bracelet": "Bilezik", "belt": "Kemer"}


def esya_adi(e: dict) -> str:
    return "%s %s" % (ESYA_RENK.get(e.get("rarity"), e.get("rarity")), ESYA_AD.get(e.get("tpl"), e.get("tpl")))


def esya_bakim_ayar(ayar: dict) -> str:
    return json.dumps({"kusan": bool(ayar.get("esya_kusan", False)), "kilit": bool(ayar.get("esya_kilitle", False)),
                       "cikan": bool(ayar.get("cikan_kilitle", False)), "pazar": False,
                       "koru": efsun_koruma(ayar), "renk": efsun_renk(ayar)})


# Can kritikken uzaklaş: 16 yönden, önü açık olup canavarlardan en uzakta kalanı seç. Zindanda ve kulede karışmaz.
CEKIL_JS = r"""
(() => {
  const G = window.__oaOyun; if (!G || !G.ents || !G.layout || !G.layout.def || G.stopped) return JSON.stringify({n: 0});
  const L = G.layout, w = L.w | 0, h = L.h | 0, K = 64, cv = [];
  for (const e of G.ents.values()) if (e.kind === 2 && e.hp > 0 && Math.hypot(e.x - G.px, e.y - G.py) < 1000) cv.push(e);
  const n = cv.filter(e => Math.hypot(e.x - G.px, e.y - G.py) < 350).length;
  const S = window.__oaSinir, U = (x, y) => Math.hypot(x - S.x, y - S.y), dis = (x, y) => S && Date.now() - S.t < 10000 && U(x, y) > S.r && U(x, y) > U(G.px, G.py) - 1;
  const bos = (x, y) => { const a = Math.floor(x / K), b = Math.floor(y / K); return a >= 1 && b >= 1 && a < w - 1 && b < h - 1 && !(L.blocked && L.blocked[b * w + a]) && !dis(x, y); };
  let en = null;
  for (let i = 0; i < 16; i++) {
    const c = Math.cos(i * Math.PI / 8), s = Math.sin(i * Math.PI / 8);
    let u = 0; while (u < 420 && bos(G.px + c * (u + 30), G.py + s * (u + 30))) u += 30;
    if (u < 120) continue;
    const x = G.px + c * u, y = G.py + s * u;
    const uz = (a, b) => cv.reduce((m, e) => Math.min(m, Math.hypot(e.x - a, e.y - b)), 1000);
    const p = uz(x, y) + 0.5 * uz(G.px + c * u / 2, G.py + s * u / 2) + u * 0.2;
    if (!en || p > en.p) en = {p, x, y};
  }
  return JSON.stringify({n, harita: L.def.id, x: en && en.x, y: en && en.y});
})()
"""
# İbreli çubuk: başlangıç anı ve yeşil aralık oyunun kendi bilgisinden (çubuk 1 sn sürer; z0-z1 yeşil). Ekrandan aranmaz.
IBRE_ZAMAN_JS = r"""
(() => {
  const e = document.querySelector('.qte'), k = e && Object.keys(e).find(x => x.startsWith('__reactFiber$'));
  let f = k ? e[k] : null;
  for (let i = 0; f && i < 6; i++, f = f.return) {
    let h = f.memoizedState;
    for (let j = 0; h && typeof h === 'object' && 'next' in h && j < 12; j++, h = h.next) {
      const v = h.memoizedState;
      if (v && typeof v === 'object' && 'z0' in v && 'start' in v) return (v.z0 + v.z1) / 2 - (performance.now() - v.start) / 1000;
    }
  }
  return null;
})()
"""
# Yere düşen küreler (güç, hız, saldırı hızı, fırtına, şifa). Üstüne yürüyünce alınır, 15 sn durur; yalnız kendimizinkiler.
KURE_JS = r"""
(() => {
  const G = window.__oaOyun; if (!G || !G.ents || G.stopped) return JSON.stringify([]);
  const l = [];
  for (const [id, e] of G.ents) if (e.kind === 3 && String(e.icon).startsWith('orb_') && e.owner === G.charId)
    l.push({id, tur: String(e.icon).slice(4), x: e.x, y: e.y, uz: Math.hypot(e.x - G.px, e.y - G.py)});
  return JSON.stringify(l.sort((a, b) => a.uz - b.uz));
})()
"""
KURE_ADI = {"power": "Güç", "speed": "Hız", "storm": "Fırtına", "heal": "Şifa", "haste": "Saldırı hızı"}
# seviyeye uygun haritaya git, uygun canavar yuvasına yürü. Yuvalar oyunun kendi harita bilgisinden
# (layout.zones: yer, yarıçap, canavar seviyesi, sayı). Kara Bölge açık PvP olduğu için hiç seçilmez.
YER_JS = r"""
(() => {
  const G = window.__oaOyun; if (!G || !G.layout || !G.layout.def || G.stopped) return JSON.stringify({ok: false});
  let B = window.__oaYerB;                              // seviye ve grup: 5 sn'de bir arayüzden okunur
  if (!B || performance.now() - B.at > 5000) {
    let sv = 0, muc = 0, il = 0, oto = false, grup = [], n = 0;
    const kok = document.getElementById('root') || document.body;
    const kk = Object.keys(kok).find(x => x.startsWith('__reactContainer$'));
    const yigin = kk ? [kok[kk]] : [];
    while (yigin.length && n < 60000) {
      const f = yigin.pop(); n++;
      let h = f.memoizedState;
      for (let i = 0; h && typeof h === 'object' && 'next' in h && i < 60; i++, h = h.next) {
        const v = h.memoizedState;
        if (!v || typeof v !== 'object') continue;
        if (!sv && Array.isArray(v.bag) && 'gems' in v && v.equip) { sv = v.level; muc = v.gems; oto = !!v.autoOn; il = v.level + (v.xpNext > 0 ? Math.min(0.999, v.xp / v.xpNext) : 0); }
        if (Array.isArray(v.members) && 'leader' in v && v.members.every(m => m && 'eid' in m)) grup = v.members.map(m => m.name);
      }
      if (f.sibling) yigin.push(f.sibling);
      if (f.child) yigin.push(f.child);
    }
    if (!sv) return JSON.stringify({ok: false});
    B = window.__oaYerB = {at: performance.now(), sv, grup, muc, il, oto};
  }
  let yakin = 0; const oyuncu = [];
  if (G.ents) for (const [id, e] of G.ents) {
    if (e.kind === 2 && e.hp > 0 && Math.hypot(e.x - G.px, e.y - G.py) < 900) yakin++;
    if (e.kind === 1 && id !== G.selfId && e.hp > 0 && !B.grup.includes(e.name)) oyuncu.push([e.x, e.y]);
  }
  return JSON.stringify({ok: true, harita: G.layout.def.id, sv: B.sv, muc: B.muc || 0, px: G.px, py: G.py, yakin, oyuncu, grup: B.grup.length, grup_ad: B.grup, il: B.il, oto: B.oto,
    yuva: (G.layout.zones || []).map(z => ({ad: z.name, x: z.x, y: z.y, r: z.r, sv: (z.level[0] + z.level[1]) / 2, n: z.count, mon: z.monster}))});
})()
"""
YER_HARITA = ("bazaar", "forest", "frozen", "coast", "autumn", "lake", "black", "meadow", "jade")     # buralardan ayrılabilir (zindanlardan değil)


# Kendisi boss'a git: açık haritalardaki bossların giriş seviyeleri (zindan bossları ve Boss Saldırısı bunun dışında)
RAPOR_DOSYA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "oto_atak_rapor_%d.json" % KOPYA)
BOSS_HARITA_SV = {"bazaar": 1, "forest": 10, "frozen": 20, "worldboss": 30, "black": 40, "coast": 50, "valley": 50, "exile": 40}


def boss_sec(liste: list, simdi: float, sv: int, harita: str, px: float, py: float, muc: float, yasak=(), kara: bool = False) -> dict:
    """Gidilecek boss: canlı ya da yola çıkma vakti gelmiş. simdi: sunucu saati (ms). Yoksa {}."""
    aday = []
    for b in liste or []:
        h = b.get("map")
        if b.get("off") or b.get("id") in yasak or sv < BOSS_HARITA_SV.get(h, 999) or (h == "black" and not kara):
            continue
        ayni = h == harita
        if not ayni and muc < 60:                        # gidiş dönüş ışınlanması; dönecek mücevher kalmazsa orada kalır
            continue
        if b.get("alive"):
            if not ayni and (b.get("hp") or 0) < 15:     # varana kadar biter
                continue
            kalan = 0.0
        elif b.get("nextAt") and h != "worldboss":       # Kadim Sunak'a yalnız boss doğunca girilir
            kalan = (b["nextAt"] - simdi) / 1000
            if not -60 < kalan <= 13 + int(b["nextAt"] / 1000) % 3:      # 10-15 sn kala yola çık: erken gidip bekleme
                continue
        else:
            continue
        aday.append(((not b.get("alive"), not ayni, -(b.get("level") or 0)), b))
    return min(aday, key=lambda x: x[0])[1] if aday else {}


def boss_hiz(olcu: list, sure: float = 120.0) -> float:
    """Boss'un canı saniyede yüzde kaç iniyor. olcu: [(saniye, can)]; yeterli ölçüm yoksa None."""
    if not olcu or olcu[-1][0] - olcu[0][0] < sure * 0.95:
        return None
    son = olcu[-1]
    ilk = next(x for x in reversed(olcu) if son[0] - x[0] >= sure * 0.95)
    return max(0.0, (ilk[1] - son[1]) / (son[0] - ilk[0]))


def boss_birak(olcu: list, sure: float) -> float:
    """Boss kalan sürede (sn) bitmeyecekse şu anki can azalma hızı, yoksa None. Can azalması herkesin vuruşunu içerir.
    30. saniyede ancak açık ara yetişmiyorsa bırakır; arada kalan durumu 1. dakikada kesinleştirir."""
    for pencere, pay in ((60.0, 1.2), (30.0, 2.0)):
        hiz = boss_hiz(olcu, pencere)
        if hiz is not None:
            return hiz if olcu[-1][1] > hiz * pay * sure else None
    return None


def boss_zor_mu(z: dict, b: dict, simdi: float) -> bool:
    """Bırakılan boss'a dönmek hâlâ erken mi: kendi hızımız + şu an oradakilerin hızı 10 dakikada bitirmeye yetmiyorsa evet."""
    can = float(b.get("hp") or 0)
    z["olcu"] = [x for x in z["olcu"] if simdi - x[0] < 150] + [(simdi, can)]
    return can > 600 * (z["hiz"] + (boss_hiz(z["olcu"]) or 0.0))


# Boss doğduğu yerden bu kadar (piksel) uzaklaşırsa geri döner ve canı tam dolar: kaçarken %85'inin dışına çıkma
BOSS_IP = {"fox_king": 560, "forest_boss": 600, "frozen_boss": 640, "black_stone": 400, "coast_boss": 660, "em_boss": 1100, "world_boss": 1500, "sk_final": 1100}
SINIR_JS = "window.__oaSinir = {x: %.1f, y: %.1f, r: %.1f, t: Date.now()}"


# Harita bossunu hedef al; menzil dışındaysa ona yürü. %s: boss adı (JSON)
BOSS_VUR_JS = r"""
(() => {
  const G = window.__oaOyun, ad = %s; if (!G || !G.ents) return '{}';
  let en = null;
  for (const e of G.ents.values()) if (e.kind === 2 && e.hp > 0 && e.name === ad && (!en || (e.maxHp || 0) > (en.maxHp || 0))) en = e;
  if (!en) return JSON.stringify({ok: true, gor: false});
  const c = {ok: true, gor: true, x: en.x, y: en.y, uz: Math.hypot(en.x - G.px, en.y - G.py), can: en.maxHp ? Math.round(10000 * en.hp / en.maxHp) / 100 : null};
  if (c.uz > 700) return JSON.stringify(Object.assign(c, {durum: 'uzak'}));
  if (G.targetId !== en.id) { try { G.setTarget(en.id); } catch (e) { G.targetId = en.id; } }
  let menzil = 400, uz = c.uz;
  try { menzil = G.pressReach().reach; } catch (e) { }
  try { uz = G.reachDist(en); } catch (e) { }
  if (uz > menzil - 20) { G.moveTarget = {x: en.x, y: en.y}; G.autoAttack = false; return JSON.stringify(Object.assign(c, {durum: 'yaklas'})); }
  G.moveTarget = null;
  return JSON.stringify(Object.assign(c, {durum: 'vur'}));
})()
"""


# Görevler: sunucunun görev listesi oyunun belleğinde durur (dışarı açık değil); yalnızca okunur.
GOREV_TANIM_JS = """function(...a) {
  const L = []; let Z = null;                            // iki liste var: oyunun varsayılanı ve sunucudan gelen
  for (const v of a) try { if (Array.isArray(v.quests) && v.crafts && v.statQuests) L.push(v); if (v.bazaar && v.forest && v.bazaar.npcs) Z = v; } catch (e) { }
  if (!L.length || !Z) return '{}';
  const cev = F => {
    const s = F.statQuests, q = F.quests.map(x => ({id: x.id, ad: x.name, sv: x.minLevel, on: x.prereq || null, tek: x.repeat, off: !!x.off, ver: x.giver, al: x.turnin, h: x.objs, sec: !!(x.stat && x.stat.pick)}));
    let o = null;
    for (const x of s.tiers || []) { q.push({id: x.id, ad: x.name, sv: x.lv, on: s.chain ? o : null, tek: 'none', off: !!x.off || !s.enabled || !!s.testMode, ver: s.npc, al: s.npc, h: x.objs, sec: !!s.pick}); if (!x.off) o = x.id; }
    return q; };
  return JSON.stringify({liste: L.map(cev), yer: Object.fromEntries(Object.entries(Z).flatMap(([k, v]) => (v.npcs || []).map(n => [n.id, k])).reverse()),
    mon: Object.fromEntries(Object.entries(Z).map(([k, v]) => [k, (v.spawns || []).map(x => x.monster)]))});
}"""
GOREV_JS = r"""
(() => {
  const G = window.__oaOyun; if (!G || !G.layout || !G.layout.def) return '{}';
  const kok = document.getElementById('root') || document.body, kk = Object.keys(kok).find(x => x.startsWith('__reactContainer$'));
  const yigin = kk ? [kok[kk]] : []; let n = 0, s = null;
  while (yigin.length && !s && n < 60000) {
    const f = yigin.pop(); n++; let h = f.memoizedState;
    for (let i = 0; h && typeof h === 'object' && 'next' in h && i < 60; i++, h = h.next) { const v = h.memoizedState; if (v && typeof v === 'object' && Array.isArray(v.bag) && 'gems' in v && v.equip) { s = v; break; } }
    if (f.sibling) yigin.push(f.sibling); if (f.child) yigin.push(f.child);
  }
  if (!s) return '{}';
  const q = s.quests || {}; const g = new Date(Date.now() + 108e5).toISOString().slice(0, 10);
  return JSON.stringify({ok: true, harita: G.layout.def.id, px: G.px, py: G.py, sv: s.level, muc: s.gems, il: s.level + (s.xpNext > 0 ? Math.min(0.999, s.xp / s.xpNext) : 0), oto: !!s.autoOn, mat: s.materials || {}, a: q.a || {}, d: q.d || {}, gun: g, at: s.mount || {}, kd: (s.kd && s.kd.k) || 0,
    npc: Object.fromEntries((G.layout.npcs || []).map(x => [x.id, [x.x, x.y]]))});
})()
"""
RUN_JS = r"""
(() => {
  const kok = document.getElementById('root') || document.body, kk = Object.keys(kok).find(x => x.startsWith('__reactContainer$'));
  const y = kk ? [kok[kk]] : []; let n = 0, s = null;
  while (y.length && !s && n < 60000) {
    const f = y.pop(); n++; let h = f.memoizedState;
    for (let i = 0; h && typeof h === 'object' && 'next' in h && i < 60; i++, h = h.next) { const v = h.memoizedState; if (v && typeof v === 'object' && Array.isArray(v.bag) && 'gems' in v && v.equip) { s = v; break; } }
    if (f.sibling) y.push(f.sibling); if (f.child) y.push(f.child);
  }
  if (!s) return '{}';
  return JSON.stringify({ok: true, sv: s.level, eq: (s.runes && s.runes.eq) || {}, mat: Object.fromEntries(Object.entries(s.materials || {}).filter(([k, v]) => k.startsWith('rune_') && v > 0))});
})()
"""
RUN_ADI = {"kudret": ("Kızıl Kudret", "saldırı"), "siper": ("Safir Siper", "savunma"), "yasam": ("Zümrüt Yaşam", "azami can")}


def run_isleri(d: dict) -> list:
    """Yapılacak rün işleri: parça bas, çantadaki rünü takılı olana kat. 50. seviyeden önce panel kapalı."""
    if not d.get("ok") or d.get("sv", 0) < 50:
        return []
    m, c = d["mat"], []
    for k in RUN_ADI:
        if m.get("rune_frag_" + k):
            c.append({"t": "rune", "op": "press", "k": k})
        elif d["eq"].get(k):
            r = next((x for x in m if re.fullmatch("rune_%s_\\d+" % k, x)), None)
            if r:
                c.append({"t": "rune", "op": "feed", "key": r})
    return c


AZRAIL_MALZEME = {"evo_scroll", "master_scroll"}            # Azrail Sandığı'ndan çıkan görev malzemeleri
GOREV_HARITA = ("bazaar", "forest", "frozen", "coast")      # görev için canavar kesilecek haritalar


def gorev_liste(listeler: list, s: dict) -> list:
    """Sunucunun listesi: karakterin aldığı / bitirdiği görevleri tanıyan. Hiçbiri tanımıyorsa oyunun varsayılanı olmayan."""
    bilinen = set(s["a"]) | set(s["d"])
    # sınav görevleri (sq_) iki listede de olabilir: önce köy görevlerine bak
    return max(listeler, key=lambda l: (len({q["id"] for q in l if not q["id"].startswith("sq_")} & bilinen), all(q["id"] != "q_fox" for q in l)))


def at_gorevi(s: dict, yasak=()) -> tuple:
    """Atı olmayan için Seyis Arda: ('al'/'teslim', görev, npc) ya da (). Arada canavarlar kasarken sayılır."""
    m = s.get("at")
    if not isinstance(m, dict) or m.get("owned") or "seyis_at" in yasak or s["sv"] < 10:
        return ()
    q = {"id": "seyis_at", "ad": "Seyis Arda'dan at", "sec": False}
    if not m.get("quest"):
        return "al", q, "arda"
    return ("teslim", q, "arda") if (m["quest"].get("kills") or 0) >= 100 and s["muc"] >= (100 if s["harita"] == "bazaar" else 160) else ()


def muhur_gorevi(s: dict, son_gun: str, yasak=()) -> tuple:
    """Günde bir kez Mühür Parçası teslimi (5 parça = 1 Sancak Sandığı, günde en çok 60 parça; krallık gerekir)."""
    if (s["mat"].get("seal_piece") or 0) < 5 or not s.get("kd") or s["sv"] < 40 or son_gun == s["gun"] or "muhur" in yasak or "elci" not in s["npc"] and s["harita"] == "bazaar":
        return ()
    return "teslim", {"id": "muhur", "ad": "Elçi Aybike'ye Mühür Parçaları", "sec": False}, "elci"


def gorev_kalan(q: dict, s: dict) -> list:
    """Bitmemiş hedefler: (hedef, eksik sayı)."""
    p = (s["a"].get(q["id"]) or {}).get("p") or []
    c = []
    for i, h in enumerate(q["h"]):
        v = s["mat"].get(h["key"], 0) if h["kind"] == "collect" else s["sv"] if h["kind"] == "level" else p[i] if i < len(p) else 0
        if v < h["n"]:
            c.append((h, h["n"] - v))
    return c


def gorev_sec(tanim: dict, s: dict, yasak=(), kule: bool = True) -> tuple:
    """Sıradaki iş: ('teslim' | 'al', görev, npc), ('kes', görev, (harita, canavar, sayı)), ('kule', görev, hedef) ya da ()."""
    qs = [q for q in tanim["q"] if q["id"] not in yasak]
    npc = lambda n: tanim["yer"].get(n) == "bazaar"          # yalnız köydeki NPC'ler
    for q in qs:
        if q["id"] in s["a"] and npc(q["al"]) and not gorev_kalan(q, s):
            return "teslim", q, q["al"]
    for q in qs:
        bitti = s["d"].get(q["id"])
        if not q["off"] and q["id"] not in s["a"] and s["sv"] >= q["sv"] and npc(q["ver"]) and (not q["on"] or s["d"].get(q["on"])) \
                and not (bitti == s["gun"] if q["tek"] == "daily" else bitti):
            return "al", q, q["ver"]
    for q in qs:
        if q["id"] not in s["a"]:
            continue
        for h, eksik in gorev_kalan(q, s):
            if h["kind"] != "kill":
                continue
            mon = None if h["key"] == "any" else h["key"]
            har = h.get("map") or "any"
            aday = [x for x in GOREV_HARITA if har in ("any", x) and s["sv"] >= BOSS_HARITA_SV[x] and (not mon or mon in tanim["mon"].get(x, []))]
            if aday and (mon or har != "any"):
                return "kes", q, (aday[0], mon, eksik)
    for q in qs:                                             # canavarlar bitti: kule katı ya da parşömen kaldıysa Kadim Kule (Azrail'e kadar)
        if kule and q["id"] in s["a"]:
            for h, _ in gorev_kalan(q, s):
                if h["kind"] == "tower" or h["kind"] == "collect" and h["key"] in AZRAIL_MALZEME:
                    return "kule", q, h
    return ()


def yer_harita(sv: int, ust: str = "coast") -> str:
    """Seviyeye uygun av haritası."""
    return (ust if ust in ("coast", "autumn") else "coast") if sv >= 50 else "frozen" if sv >= 20 else "forest" if sv >= 10 else "bazaar"


def yer_kalabalik(z: dict, oyuncu: list) -> int:
    """Yuvada (ve hemen çevresinde) kaç yabancı oyuncu var. Grup arkadaşları sayılmaz."""
    return sum(math.hypot(z["x"] - x, z["y"] - y) <= z["r"] + 300 for x, y in oyuncu)


def yer_sec(yuvalar: list, sv: int, px: float, py: float, fark: float = 2, yasak=(), oyuncu=(), en_cok: int = 1) -> dict:
    """En uygun yuva: canavarı en çok sv+fark ve bunların en yükseklerinden (2 seviye içinde). Aralarından en çok en_cok
    yabancı oyuncu olanların en yakını; boş yuva için biraz daha yürür. Hepsi kalabalıksa en tenhası. Boss yuvaları sayılmaz."""
    y = [z for z in yuvalar if z["n"] >= 5]
    if not y:
        return {}
    uygun = [z for z in y if z["sv"] <= sv + fark]
    if uygun:
        en = max(z["sv"] for z in uygun)
        uygun = [z for z in uygun if z["sv"] >= en - 2]
    else:
        en = min(z["sv"] for z in y)
        uygun = [z for z in y if z["sv"] <= en + 1]
    uygun = [z for z in uygun if z["ad"] not in yasak] or uygun      # hepsi yasaklıysa yine bunlardan: güçlü canavara gitme
    uz = lambda z: math.hypot(z["x"] - px, z["y"] - py)
    kac = {z["ad"]: yer_kalabalik(z, oyuncu) for z in uygun}
    tenha = [z for z in uygun if kac[z["ad"]] <= en_cok]
    if tenha:
        return min(tenha, key=lambda z: uz(z) + 2000 * kac[z["ad"]])
    return min(uygun, key=lambda z: (kac[z["ad"]], uz(z)))


# En verimli yer: her canavar türünde birkaç dakika kasıp gelen TP, öz ve giden iksir ölçülür.
def yer_tur(z: dict) -> str:
    """Yuvanın canavar türü: 'Gelgit Yengeci 15' ve 'Gelgit Yengeci 5' aynı türdür."""
    return "%s|%g" % (re.sub(r"\s*\d+$", "", z["ad"]), z["sv"])


def yer_adaylar(yuvalar: list, sv: int, fark: float = 2, en_cok: int = 4) -> list:
    """Ölçülecek türler: gücünün yettiği en yüksek seviyeliler (en üsttekinin en çok 6 seviye altı)."""
    g = {yer_tur(z): z["sv"] for z in yuvalar if z["n"] >= 5 and z["sv"] <= sv + fark}
    ust = max(g.values(), default=0)
    return sorted((k for k in g if g[k] >= ust - 6), key=lambda k: -g[k])[:en_cok]


IKSIR_OZ = 11                    # Market'te bir kırmızı iksirin öz fiyatı
KOLAY_HARITA = {"coast": "frozen", "autumn": "frozen", "frozen": "forest"}      # öz bitmeye yakınken inilecek harita


def iksir_acigi(x: dict) -> float:
    """Bu yerde kasarken yedek saatte kaç iksir azalır (kazanılan öz iksire çevrilmiş sayılır; eksi: artıyor)."""
    return (x.get("iksir") or 0) - (x.get("oz") or 0) / IKSIR_OZ


HAZAN_TP = {50: 128, 52: 143, 54: 141}      # Hazan canavarının seviyesi: verdiği TP


def hazan_kesim(tur: str, tp: float, sv: int) -> float:
    """Hazan Vadisi'nde malzeme bütün canavarlarda aynı şansla düşer: en iyi yer en çok canavar kesilen yerdir. TP'den kaç
    canavar kesildiğini bulur (seviyen canavardan 5'ten fazla yüksekse oyun TP'yi kısar). tur: 'ad|seviye'."""
    try:
        lv = int(float(str(tur).rsplit("|", 1)[1]))
        x = HAZAN_TP[lv]
    except (IndexError, ValueError, KeyError):
        return 0.0
    fark = sv - lv
    return tp / (x * (max(0.1, 1 - (fark - 5) * 0.12) if fark > 5 else 1.2 if fark < -3 else 1))


def yer_en_iyi(olcum: dict, adaylar: list, tasarruf: bool = False) -> str:
    """Önce TP; TP'si en iyiye %10 yakın olanlarda öz; onda da yakınsa az iksir. Ölüm elemez: kaybı yalnız süre, o da ölçümde."""
    k = [x for x in adaylar if x in olcum]
    if tasarruf and k:                                   # öz azaldı: yedeği eritmeyenler, yoksa en az eriten
        k = [x for x in k if iksir_acigi(olcum[x]) <= 0 and olcum[x]["tp"] > 0] or [min(k, key=lambda x: (olcum[x]["tp"] <= 0, iksir_acigi(olcum[x])))]
    if len(k) > 1 and all(olcum[x].get("kes") for x in k):         # Hazan Vadisi: malzeme için
        return max(k, key=lambda x: olcum[x]["kes"])
    for ad in ("tp", "oz"):
        en = max((olcum[x][ad] for x in k), default=0)
        k = [x for x in k if olcum[x][ad] >= en * 0.9]
    return min(k, key=lambda x: olcum[x].get("iksir") or 0) if k else ""


# Oyuna giriş: karakter seçme ekranında verilen karakteri (onPlay), kanal ekranında verilen kanal kartını seçer. islem: 'oku' | 'gir'.
# Krallık Savaşı molası. Oyunun kendi "Kanal / karakter değiştir" çıkışı ("col-exit" olayı) kullanılır; dönüşte aynı
# karakter (onPlay) ve aynı kanal kartı seçilir. islem: 'oku' | 'cik' | 'gir'.
MOLA_JS = r"""
((islem, kar, kanal) => {
  const kok = document.getElementById('root'); if (!kok) return JSON.stringify({ekran: 'yok'});
  const kk = Object.keys(kok).find(x => x.startsWith('__reactContainer$'));
  let yigin = kk ? [kok[kk]] : [], oyun = null, sec = null, n = 0;
  while (yigin.length && n < 60000 && !oyun && !sec) {
    const f = yigin.pop(); n++;
    const p = f.memoizedProps;
    if (p && typeof p === 'object') {
      if (p.ticket !== undefined && p.charId !== undefined && p.channel !== undefined && typeof p.onExit === 'function') oyun = p;
      else if (typeof p.onPlay === 'function' && p.me && Array.isArray(p.me.characters)) sec = p;
    }
    if (f.sibling) yigin.push(f.sibling);
    if (f.child) yigin.push(f.child);
  }
  if (oyun) {
    const G = window.__oaOyun, d = {ekran: 'oyun', kar: oyun.charId, kanal: oyun.channel,
      harita: G && !G.stopped && G.layout && G.layout.def ? G.layout.def.id : ''};
    if (islem === 'cik') { window.dispatchEvent(new Event('col-exit')); d.cikti = true; }
    return JSON.stringify(d);
  }
  if (sec) {
    const c = sec.me.characters.find(x => String(x.id) === String(kar));
    if (islem === 'gir' && c) sec.onPlay(c.id);
    return JSON.stringify({ekran: 'karakter', var: !!c});
  }
  const kart = [...document.querySelectorAll('button.ch-card[data-n]')];
  if (kart.length) {
    if (document.querySelector('.ch-queue')) return JSON.stringify({ekran: 'kanal', sira: true});
    const b = kart.find(x => x.dataset.n === String(kanal));
    if (islem === 'gir' && b && !b.disabled) b.click();
    return JSON.stringify({ekran: 'kanal', acik: !!(b && !b.disabled)});
  }
  if (document.querySelector('input[type=password]')) return JSON.stringify({ekran: 'giris'});
  return JSON.stringify({ekran: 'yukleniyor'});
})(%s)
"""
# Girişte karakteri ve kanalı seçme (kısayolla açılınca).
# Oyunda o an açık olan karakterin adı; pencere başlığına (görev çubuğu) da yazılır. Karakter değişirse ad da değişir.
KARAKTER_JS = r"""
((no) => { const oku = () => {
  const e = document.querySelector('.plate'); if (!e) return '';
  let f = e[Object.keys(e).find(k => k.startsWith('__reactFiber$'))];
  for (let d = 0; f && d < 6; d++, f = f.return) {
    let h = f.memoizedState;
    for (let i = 0; h && typeof h === 'object' && 'next' in h && i < 80; i++, h = h.next) {
      const v = h.memoizedState;
      if (v && typeof v === 'object' && typeof v.name === 'string' && v.cls && v.id !== undefined && !v.bag) return v.name + '|' + v.cls;
    }
  }
  return '';
  };
  const ad = oku(), b = (ad.split('|')[0] || no) + ' · Core of Life 3D';
  if (document.title !== b) document.title = b;
  return ad;
})("Bot %d")
"""
GIRIS_JS = r"""
((islem, kar, kanal) => {
  const kok = document.getElementById('root'); if (!kok) return JSON.stringify({ekran: 'yok'});
  const kk = Object.keys(kok).find(x => x.startsWith('__reactContainer$'));
  let yigin = kk ? [kok[kk]] : [], oyun = null, sec = null, n = 0;
  while (yigin.length && n < 60000 && !oyun && !sec) {
    const f = yigin.pop(); n++;
    const p = f.memoizedProps;
    if (p && typeof p === 'object') {
      if (p.ticket !== undefined && p.charId !== undefined && p.channel !== undefined && typeof p.onExit === 'function') oyun = p;
      else if (typeof p.onPlay === 'function' && p.me && Array.isArray(p.me.characters)) sec = p;
    }
    if (f.sibling) yigin.push(f.sibling);
    if (f.child) yigin.push(f.child);
  }
  if (oyun) {
    const G = window.__oaOyun, d = {ekran: 'oyun', kar: oyun.charId, kanal: oyun.channel,
      harita: G && !G.stopped && G.layout && G.layout.def ? G.layout.def.id : ''};
    return JSON.stringify(d);
  }
  if (sec) {
    const c = sec.me.characters.find(x => String(x.id) === String(kar) || (kar && String(x.name || '').toLowerCase() === String(kar).toLowerCase()));
    if (islem === 'gir' && c) sec.onPlay(c.id);
    return JSON.stringify({ekran: 'karakter', var: !!c});
  }
  const kart = [...document.querySelectorAll('button.ch-card[data-n]')];
  if (kart.length) {
    if (document.querySelector('.ch-queue')) return JSON.stringify({ekran: 'kanal', sira: true});
    const b = kart.find(x => x.dataset.n === String(kanal)) || (kanal === '' ? kart.find(x => !x.disabled) : null);
    if (islem === 'gir' && b && !b.disabled) b.click();
    return JSON.stringify({ekran: 'kanal', acik: !!(b && !b.disabled)});
  }
  if (document.querySelector('input[type=password]')) return JSON.stringify({ekran: 'giris'});
  return JSON.stringify({ekran: 'yukleniyor'});
})(%s)
"""
ZINDAN_HARITA = ("tower", "forge", "cave", "dragontower", "icetower", "dragon", "crypt")


def saat_dk(t, varsayilan: int) -> int:
    """"21:25" → gün içi dakika."""
    try:
        a, b = str(t).replace(".", ":").split(":")
        a, b = int(a), int(b)
        return a * 60 + b if 0 <= a < 24 and 0 <= b < 60 else varsayilan
    except ValueError:
        return varsayilan


def tr_dk() -> float:
    """Türkiye saatiyle (UTC+3) gün içi dakika."""
    return ((time.time() + 3 * 3600) % 86400) / 60


# Durdurunca: programın oyuna verdiği yürüme işlerini (hedefe yürü, bir noktaya yürü, otomatik saldırı) sil;
# yoksa karakter durdurduktan sonra birkaç saniye o noktaya/hedefe yürümeye devam ediyordu.
DUR_JS = r"""
(() => {
  const G = window.__oaOyun;
  window.__oaYuruKes = 0;
  if (!G || G.stopped) return 'yok';
  G.moveTarget = null; G.walkToTarget = false; G.autoAttack = false;
  if ('pendingGather' in G) G.pendingGather = -1;
  if ('interactNpc' in G) G.interactNpc = null;
  try { if (G.input && typeof G.input.reset === 'function') G.input.reset(); } catch (e) {}   // basılı kalmış tuşlar
  return 'ok';
})()
"""
# Gerçek klavyede bırakılmış ama oyunda basılı kalmış tuşları bırak
TAKILI_JS = r"""
(() => {
  const G = window.__oaOyun, K = G && G.input && G.input.keys;
  if (!K || !K.has) return 0;
  let n = 0;
  for (const c of %s) if (K.has(c)) { n++;
    window.dispatchEvent(new KeyboardEvent('keyup', {code: c, key: c.replace(/^(Key|Digit)/, '')})); K.delete(c); }
  return n;
})()
"""
# Yakın dövüşçü: Tab ile seçilen canavar menzil dışındaysa oyun saldırı tuşuyla yürümüyor ("Hedef çok uzak").
# Canavara tıklamış gibi oyunun kendi "hedefe yürü + otomatik saldır"ını açar. Kaçış (KACIS) beklerken ya da
# program bir yere yürütürken (moveTarget) dokunmaz.
YAKLAS_JS = r"""
(() => {
  const G = window.__oaOyun;
  if (!G || !G.ents || G.stopped || !G.targetId) return 'yok';
  let t = G.ents.get(G.targetId);
  if (!t || t.kind !== 2) return 'yok';
  if (performance.now() < (G.autoPauseUntil || 0)) return 'elle';   // oyuncu kendisi yürüyor: karışma
  if (G.walkToTarget || G.moveTarget || window.__oaYuruKes) return 'ok';
  let menzil, d;
  try { menzil = G.selfRange() - 8; d = G.reachDist(t); } catch (e) { return 'yok'; }
  if (d <= menzil) return 'ok';
  // Tab uzaktakini seçtiyse: daha yakın canlı canavar varsa onu seç
  let en = null, ed = Infinity;
  const kulede = !!(G.layout && G.layout.def && G.layout.def.id === 'tower'), oda = p => Math.floor(p.x / 2560) + 10 * Math.floor(p.y / 2560);
  for (const m of G.ents.values()) {
    if (m.kind !== 2 || (m.hp !== undefined && m.hp <= 0) || m.dead) continue;
    if (kulede && oda(m) !== oda({x: G.px, y: G.py})) continue;
    const md = G.reachDist(m);
    if (md < ed) { ed = md; en = m; }
  }
  if (en && en.id !== t.id && ed < d - 30) {
    try { G.setTarget(en.id); } catch (e) { G.targetId = en.id; }
    t = en; d = ed;
  }
  if (d <= menzil) return 'yakin';
  if (d > 700) return 'uzak';                  // çok uzak: peşinden koşma
  G.walkToTarget = true;                       // yalnız yürü; saldırıyı program basar (otomatik av açılmaz)
  return 'yuru';
})()
"""
# Kulelerde yalnızca boss: boss katı / aşaması değilse hedefi bırak ve vurma; boss aşamasında en büyük canlı
# canavarı (boss) hedef al, menzilde değilse ona doğru yürü. Saldırı tuşu menzil dışındaki hedef yerine en yakın
# canavarı seçtiği için yalnızca boss menzildeyken basılır.
BOSS_HEDEF_JS = r"""
(() => {
  const G = window.__oaOyun, S = window.__oaB || {};
  if (!G || !G.ents) return JSON.stringify({ok: false});
  const harita = G.layout && G.layout.def ? G.layout.def.id : '';
  let vakit = false, bilgi = true;
  if (harita === 'tower') { const k = S.kule; bilgi = !!(k && k.f); vakit = !!(k && k.puzzle === 'boss' && !k.done); }
  else if (harita === 'forge') { const k = S.kor; bilgi = !!(k && k.on); vakit = !!(k && k.on && k.stage === 'boss'); }
  else if (harita === 'cave') { const k = S.magara; bilgi = !!(k && k.on); vakit = !!(k && k.on && k.stage === 'boss'); }
  else if (harita === 'dragon') { const k = S.ejder; bilgi = !!(k && k.on); vakit = !!(k && k.on && k.stage === 'boss'); }
  else if (harita === 'icetower') { const k = S.buz; bilgi = !!(k && k.on); vakit = !!(k && k.on && k.stage === 'boss'); }
  else if (harita === 'crypt') { const k = S.mahzen; bilgi = !!(k && k.on); vakit = !!(k && k.on && k.stage === 'boss' && !k.shield); }
  else return JSON.stringify({ok: true, kule: false});
  if (!vakit) {
    if (G.targetId) { try { G.setTarget(0); } catch (e) { G.targetId = 0; } }
    G.autoAttack = false; G.walkToTarget = false;
    return JSON.stringify({ok: true, kule: true, durum: 'bekle', bilgi: bilgi, harita: harita});
  }
  let en = null;
  const oda = p => Math.floor(p.x / 2560) + 10 * Math.floor(p.y / 2560);
  for (const e of G.ents.values()) {
    if (e.kind !== 2 || !(e.hp > 0)) continue;
    if (Math.hypot(e.x - G.px, e.y - G.py) > 1600) continue;
    if (harita === 'tower' && oda(e) !== oda({x: G.px, y: G.py})) continue;      // yan odanın canavarı
    if (!en || (e.maxHp || 0) > (en.maxHp || 0)) en = e;
  }
  if (!en) return JSON.stringify({ok: true, kule: true, durum: 'yok', harita: harita, px: G.px, py: G.py,
                                   slot: S.magara ? S.magara.slot : 0});
  if (G.targetId !== en.id) { try { G.setTarget(en.id); } catch (e) { G.targetId = en.id; } }
  let menzil = 400, uz = Math.hypot(en.x - G.px, en.y - G.py);
  try { menzil = G.pressReach().reach; } catch (e) { }
  try { uz = G.reachDist(en); } catch (e) { }
  const ad = en.name || 'Boss', can = en.maxHp ? Math.round(100 * en.hp / en.maxHp) : null;
  if (uz > menzil - 20) {
    G.moveTarget = {x: en.x, y: en.y}; G.autoAttack = false;
    return JSON.stringify({ok: true, kule: true, durum: 'yaklas', ad: ad, can: can});
  }
  G.moveTarget = null;
  return JSON.stringify({ok: true, kule: true, durum: 'vur', ad: ad, can: can});
})()
"""
# Yakamoz Mağarası: sunucu {"t":"cave", on, slot, stage(path/boss/chest/open), seal, sec:[[kalan,toplam]x4], boss, awake,
# chest(ms; -1 açıldı), close} gönderir. Yol 4 bölüm; hepsi temizlenince mühür açılır, Deryahan tahtta; ölünce
# sandık 3,2 sn sonra açılabilir ({"t":"cave","op":"open"}, sandığın 230 px yakınında), açan herkese ödül dağıtır.
MAGARA_JS = r"""
(() => {
  const S = window.__oaB || (window.__oaB = {list: null, at: 0, skew: 0, ws: null});
  const DK = window.__oaMagaraDin || (window.__oaMagaraDin = new WeakSet());
  if (S.ws && !DK.has(S.ws)) {
    DK.add(S.ws);
    S.ws.addEventListener('message', ev => {
      let t = ev.data;
      if (typeof t !== 'string') {
        try { if (!(t instanceof ArrayBuffer) || t.byteLength < 12 || new Uint8Array(t, 0, 1)[0] !== 123) return;
          const bas = new TextDecoder().decode(new Uint8Array(t, 0, 16)); if (!/"t"\s*:\s*"cave"/.test(bas)) return;
          t = new TextDecoder().decode(t); } catch (e) { return; } }
      if (t.charCodeAt(0) !== 123 || !/^\{\s*"t"\s*:\s*"cave"/.test(t)) return;
      try { S.magara = JSON.parse(t); } catch (e) { }
    });
  }
  const G = window.__oaOyun;
  let yakin = 1e9;
  if (G && G.ents) for (const e of G.ents.values()) {
    if (e.kind !== 2 || !(e.hp > 0)) continue;
    const d = Math.hypot(e.x - G.px, e.y - G.py); if (d < yakin) yakin = d;
  }
  return JSON.stringify({magara: S.magara || null, yakin: yakin});
})()
"""
MAGARA_ISTE_JS = "(() => { const S = window.__oaB; if (S && S.ws && S.ws.readyState === 1) { S.ws.send('{\"t\":\"cave\",\"op\":\"state\"}'); return true; } return false; })()"
MAGARA_GIR_JS = MAGARA_ISTE_JS.replace('state', 'enter')
MAGARA_AC_JS = MAGARA_ISTE_JS.replace('state', 'open')
MAGARA_CIK_JS = MAGARA_ISTE_JS.replace('state', 'leave')
# yol: giriş → 4 bölüm → mühür → taht (kare, mağara diliminin başına göre); dilim yüksekliği 46 kare
MAGARA_YOL = [[(7, 39), (12, 40), (16, 38.5), (21, 37)], [(21, 37), (18, 31), (13, 28), (11, 22)],
              [(11, 22), (14, 15), (20, 12.5), (27, 12)], [(27, 12), (34, 15), (39, 20), (44, 26), (50, 32)],
              [(50, 32), (50.5, 27), (50, 22), (50, 18), (50, 11)]]


def magara_yol(slot: int):
    """Yol noktaları (piksel) ve her bölümün yol üzerindeki son nokta sırası (0-3 bölümler, 4 taht)."""
    ty = max(0, min(5, int(slot))) * 46
    nokta, son = [], []
    for i, parca in enumerate(MAGARA_YOL):
        for j, (x, y) in enumerate(parca):
            if nokta and j == 0:
                continue
            nokta.append((x * 64, (ty + y) * 64))
        son.append(len(nokta) - 1)
    return nokta, son, (50.5 * 64, (ty + 5.1) * 64)       # sandık


# Uzak yürüyüş: oyunun yol bulucusu uzun mesafede (ve hedef kare doluysa, ör. NPC'nin durduğu kare) yol bulamayıp
# karakteri yerinde kıpırdatıyordu. Haritanın dolu kare bilgisinden (layout.blocked) yolu burada bulup karakteri
# 6 karelik adımlarla götür; hedef kare doluysa yanındaki en yakın boş kareye git.
YOL_JS = r"""
((hx, hy) => {
  const G = window.__oaOyun; if (!G || !G.layout) return JSON.stringify({ok: false});
  const L = G.layout, w = L.w | 0, h = L.h | 0, B = L.blocked, K = 64;
  if (w < 3 || h < 3 || !B || B.length < w * h) return JSON.stringify({ok: false});
  const bos = (x, y) => x >= 1 && y >= 1 && x < w - 1 && y < h - 1 && !(B && B[y * w + x]);
  const sx = Math.floor(G.px / K), sy = Math.floor(G.py / K);
  let tx = Math.floor(hx / K), ty = Math.floor(hy / K);
  if (!bos(tx, ty)) {
    let en = null;
    for (let r = 1; r <= 4 && !en; r++) for (let dy = -r; dy <= r; dy++) for (let dx = -r; dx <= r; dx++)
      if (!en && bos(tx + dx, ty + dy)) en = [tx + dx, ty + dy];
    if (en) { tx = en[0]; ty = en[1]; }
  }
  if (sx === tx && sy === ty) return JSON.stringify({ok: true, x: tx * K + 32, y: ty * K + 32, kalan: 0});
  const onceki = new Int32Array(w * h).fill(-1), bas = sy * w + sx, hedef = ty * w + tx;
  const kuyruk = new Int32Array(w * h); let a = 0, z = 0; kuyruk[z++] = bas; onceki[bas] = bas;
  const D = [[1,0],[-1,0],[0,1],[0,-1],[1,1],[1,-1],[-1,1],[-1,-1]];
  while (a < z) {
    const c = kuyruk[a++]; if (c === hedef) break;
    const cx = c %% w, cy = (c / w) | 0;
    for (const [dx, dy] of D) {
      const nx = cx + dx, ny = cy + dy; if (!bos(nx, ny)) continue;
      if (dx && dy && (!bos(cx + dx, cy) || !bos(cx, cy + dy))) continue;   // köşeden kesme
      const n = ny * w + nx; if (onceki[n] >= 0) continue;
      onceki[n] = c; kuyruk[z++] = n;
    }
  }
  if (!(onceki[hedef] >= 0)) return JSON.stringify({ok: true, x: hx, y: hy, kalan: -1});
  const yol = []; for (let c = hedef, i = 0; c !== bas && c >= 0 && i < w * h; c = onceki[c], i++) yol.push(c);
  if (!yol.length) return JSON.stringify({ok: true, x: hx, y: hy, kalan: -1});
  yol.reverse();
  const n = yol[Math.min(yol.length - 1, 5)];
  return JSON.stringify({ok: true, x: (n %% w) * K + 32, y: ((n / w) | 0) * K + 32, kalan: yol.length});
})(%.1f, %.1f)
"""
# Binek: oyun ekranındaki at düğmesi (H ile aynı). Bineği olmayanda düğme yoktur.
AT_JS = r"""
((bin) => {
  const b = document.querySelector('button.mount-slot'); if (!b) return 'yok';
  if (b.classList.contains('on') === bin) return 'tamam';
  b.dispatchEvent(new PointerEvent('pointerdown', {bubbles: true, cancelable: true, button: 0, isPrimary: true})); return 'basildi';
})(%s)
"""
# ---------------- Ejder Kulesi ----------------
# Sunucu {"t":"dragon", on, f, stage(w1/w2/w3/puzzle/boss/done), pending, puzzle, solved, braz(yanan bitler), crys[4],
# lava{n,of,safe[],at,next}, posts, eggs[[id,kalan,toplam,i]], stat{sealed,prog[],cur,at}, rit{left,tot,seers[id]},
# boss(%), fly(ms), close, adv, end, r} gönderir. 10 kat: Kızgın Sürü, Sönen Mangallar, Dört Zincir, Kristal Işığı,
# Yükselen Lav, Ejder Yumurtaları, Ateş Nefesi, Kâhin Ayini, Pul Serdarı, Yalazhan. Giriş: Pazar Köyü, Ejderha
# Tapınak Bekçisi (kişi başı 1 Ejder Kulesi Anahtarı, 30 dk bekleme).
EJDER_JS = r"""
(() => {
  const S = window.__oaB || (window.__oaB = {list: null, at: 0, skew: 0, ws: null});
  const DK = window.__oaEjderDin2 || (window.__oaEjderDin2 = new WeakSet());
  if (S.ws && !DK.has(S.ws)) {
    DK.add(S.ws);
    S.ws.addEventListener('message', ev => {
      let t = ev.data;
      if (typeof t !== 'string') {
        try { if (!(t instanceof ArrayBuffer) || t.byteLength < 12 || new Uint8Array(t, 0, 1)[0] !== 123) return;
          const bas = new TextDecoder().decode(new Uint8Array(t, 0, 20)); if (!/"t"\s*:\s*"(dragon|ice|crypt)"/.test(bas)) return;
          t = new TextDecoder().decode(t); } catch (e) { return; } }
      if (t.charCodeAt(0) !== 123) return;
      const m = /^\{\s*"t"\s*:\s*"(dragon|ice|crypt)"/.exec(t); if (!m) return;
      try { const o = JSON.parse(t); if (m[1] === 'ice') { S.buz = o; S.buzAt = Date.now(); }
        else if (m[1] === 'crypt') { S.mahzen = o; S.mahzenAt = Date.now(); } else S.ejder = o; } catch (e) { }
    });
  }
  return JSON.stringify({ejder: S.ejder || null, buz: S.buz || null, buz_yas: S.buzAt ? Date.now() - S.buzAt : 0,
    mahzen: S.mahzen || null, mahzen_yas: S.mahzenAt ? Date.now() - S.mahzenAt : 0});
})()
"""
EJDER_ISTE_JS = "(() => { const S = window.__oaB; if (S && S.ws && S.ws.readyState === 1) { S.ws.send('{\"t\":\"dragon\",\"op\":\"state\"}'); return true; } return false; })()"
EJDER_GIR_JS = EJDER_ISTE_JS.replace('state', 'enter')
EJDER_CIK_JS = EJDER_ISTE_JS.replace('state', 'leave')
# Buzul Kulesi (oyun güncellemesi): Ejder Kulesi'nin aynısı, {"t":"ice"} ile; harita 'icetower', aynı bekçi ve anahtar.
# Katlar: Ayaz Sürüsü, Uçuşan Kristaller, Buz Suretleri, Simge Taşları, Gezen Işık, Dev Kar Topu, Buz Sarkıtları,
# Gömülü Rünler, Buzul Serdarı, Ayazhan. Bulmaca bilgisi: shards{got,of,pts[[id,x,y]]}, mirror{ids,cur,left},
# sym{got,of,cur}, warm{prog,t}, ball{n,of,x,y}, icicle{broken,next}, dig{found[],of,heat,prog}.
BUZ_ISTE_JS = EJDER_ISTE_JS.replace('dragon', 'ice')
BUZ_GIR_JS = BUZ_ISTE_JS.replace('state', 'enter')
BUZ_CIK_JS = BUZ_ISTE_JS.replace('state', 'leave')
# Kadim Mahzen: aynı düzen, {"t":"crypt"}; harita 'crypt', Pazar Köyü Zindan Bekçisi, en az 5. rütbe. 5 kat: Kum Vanaları
# valve{shut(bit),prog[4],sand}, Kral Terazisi scale{w[6],on(bit),target,sum,round,of}, Kralın Bakışı
# gaze{got(bit),st(shut/warn/look),left}, Gezgin Ruh shell{round,phase(show/mix/pick/gap),slot,swaps}, Kumhan
# shield{left,jars[id]} / beam{x,y,a,dir,n,el,warn,step,tot} / rage.
MAHZEN_ISTE_JS = EJDER_ISTE_JS.replace('dragon', 'crypt')
MAHZEN_GIR_JS = MAHZEN_ISTE_JS.replace('state', 'enter')
MAHZEN_CIK_JS = MAHZEN_ISTE_JS.replace('state', 'leave')
MAHZEN_CANAVAR = ("Sargılı Ölü", "Mahzen Akrebi", "Karanlık Yele", "Mezar Bekçisi")

# Hedefi program seçer: kimlikle (id) ya da adla (en yakın canlı); menzilde değilse (yaklas) ona doğru yürür.
HEDEF_SEC_JS = r"""
((id, ad, yaklas) => {
  const G = window.__oaOyun; if (!G || !G.ents) return JSON.stringify({durum: 'yok'});
  let en = null;
  if (id) { const e = G.ents.get(id); if (e && e.kind === 2 && e.hp > 0) en = e; }
  if (!en && ad) {
    let ed = 1e9;
    for (const e of G.ents.values()) {
      if (e.kind !== 2 || !(e.hp > 0) || e.name !== ad) continue;
      const d = Math.hypot(e.x - G.px, e.y - G.py); if (d < ed) { ed = d; en = e; }
    }
  }
  if (!en) return JSON.stringify({durum: 'yok'});
  if (G.targetId !== en.id) { try { G.setTarget(en.id); } catch (e) { G.targetId = en.id; } }
  let menzil = 400, uz = Math.hypot(en.x - G.px, en.y - G.py);
  try { menzil = G.pressReach().reach; } catch (e) { }
  try { uz = G.reachDist(en); } catch (e) { }
  if (uz > menzil - 20) {
    if (yaklas) { G.moveTarget = {x: en.x, y: en.y}; G.autoAttack = false; G.walkToTarget = false; }
    return JSON.stringify({durum: 'uzak', ad: en.name || ''});
  }
  return JSON.stringify({durum: 'vur', ad: en.name || ''});
})(%d, %s, %s)
"""

# Yerdeki uyarılardan kaç: oyun her saldırıdan önce yere şekil çizer (game.fx.shapes: circle/ring/line; burn = yanan
# zemin; t0 + dur anında vurur). Karakter bir şeklin içindeyse odanın içinde, şekillerin dışında, en yakın ve hedefe
# (varsa) menzilde kalan güvenli noktaya yürü.
KACIS_JS = r"""
((cx, cy, R, hedefMenzil, engelle, ic, dis) => {
  const G = window.__oaOyun; if (!G || !G.fx || !Array.isArray(G.fx.shapes)) return JSON.stringify({ok: false});
  const simdi = performance.now(), L = G.layout;
  if (!L || !L.def) return JSON.stringify({ok: true, tehlike: false});
  const zindan = ['tower', 'forge', 'cave', 'dragon', 'icetower', 'crypt'].indexOf(L.def.id) >= 0;
  if (!(zindan ? ic : dis)) return JSON.stringify({ok: true, tehlike: false});
  if (hedefMenzil < 0) { try { hedefMenzil = G.pressReach().reach - 30; } catch (e) { hedefMenzil = 350; } }
  // kaçarken / beklerken kapattığımız "hedefe yürü"yü geri aç: oyun bunu yalnızca tıklayınca açıyor, kapalı kalırsa
  // karakter uzaktaki boss'a hiç gitmiyor ("Hedef çok uzak" uyarısı)
  const geriAl = () => { const k = window.__oaYuruKes; if (!k) return;
    if (G.targetId !== k || !G.ents.get(k) || G.walkToTarget) { window.__oaYuruKes = 0; return; }   // hedef değişti / zaten yürüyor
    if (G.moveTarget) return;                                     // kaçış noktasına henüz varmadı: sonra
    window.__oaYuruKes = 0; G.walkToTarget = true;
    if (zindan || window.__oaYuruOto) G.autoAttack = true; };      // dışarıda otomatik saldırıyı biz açmayız: kendi kendine ava çıkıyor
  if (L.def.id === 'crypt') {         // Kralın Bakışı: gözleri açıkken kıpırdama (canavarlar da donuk)
    const B = window.__oaB || {}, z = B.mahzen && B.mahzen.gaze;
    if (z && z.st === 'look' && Date.now() - (B.mahzenAt || 0) < z.left + 150) return JSON.stringify({ok: true, tehlike: false});
  }
  let sek = G.fx.shapes.filter(s => (s.kind === 'circle' || s.kind === 'ring' || s.kind === 'line'
                                      || (s.kind === 'burn' && zindan))   // dışarıda yanan zemin kendi Ejder Nefesi'miz
                                      && simdi - s.t0 < s.dur);
  if (L.def.id === 'crypt') {         // Kumhan'ın Dönen Pala'sı 0,65 sn sonra bir kez daha vurur: işareti sönünce hemen geri girme
    const P = window.__oaPala || (window.__oaPala = new Map());
    for (const s of G.fx.shapes) if (s.kind === 'circle' && Math.abs(s.r - 300) < 2 && !P.has(s.t0))
      P.set(s.t0, {kind: 'circle', x: s.x, y: s.y, r: s.r, t0: s.t0, dur: s.dur + 800});
    for (const [k, p] of P) if (simdi - p.t0 >= p.dur) P.delete(k); else if (simdi - p.t0 >= p.dur - 800) sek.push(p);
  }
  // boss alanının dışında kaldıysak hemen içeri yürü: boss peşimizden çıkarsa canı dolar (2,5 sn'de giremezse 5 sn bırak)
  const iceri = () => {
    const S = window.__oaSinir, simdi2 = Date.now(), I = window.__oaIceri || (window.__oaIceri = {bas: 0, ara: 0});
    const u = S ? Math.hypot(G.px - S.x, G.py - S.y) : 0;
    if (!S || simdi2 - S.t > 10000 || u <= S.r || simdi2 < I.ara) { I.bas = 0; return false; }
    I.bas = I.bas || simdi2;
    if (simdi2 - I.bas > 2500) { I.bas = 0; I.ara = simdi2 + 5000; geriAl(); return false; }
    if (G.walkToTarget || G.autoAttack) { window.__oaYuruKes = G.targetId; window.__oaYuruOto = !!G.autoAttack; }
    G.autoAttack = false; G.walkToTarget = false; G.pendingGather = -1;
    G.moveTarget = {x: S.x + (G.px - S.x) / u * S.r * 0.7, y: S.y + (G.py - S.y) / u * S.r * 0.7};
    return true;
  };
  if (!sek.length) { if (iceri()) return JSON.stringify({ok: true, tehlike: true, iceri: true}); geriAl(); return JSON.stringify({ok: true, tehlike: false}); }
  const icinde = (x, y, s, pay) => {
    const dx = x - s.x, dy = y - s.y;
    if (s.kind === 'line') {
      const c = Math.cos(s.a), n = Math.sin(s.a), v = dx * c + dy * n, k = Math.abs(-dx * n + dy * c);
      return v >= -pay && v <= s.r + pay && k <= 70 + pay;
    }
    const d = Math.hypot(dx, dy);
    if (s.kind === 'ring') return d <= s.r + pay && d >= s.r2 - pay;
    return d <= s.r + pay;
  };
  const tehlikeli = (x, y, pay) => sek.some(s => icinde(x, y, s, pay));
  const px = G.px, py = G.py;
  if (!tehlikeli(px, py, 30)) {
    // tehlikede değiliz ama menzil dışındaki hedefe yürürken işaretin içine girecekse dur: işaret sönene kadar kenarda
    // bekle. Yoksa kaç-geri dön-yine kaç diye ileri geri gidip geliyordu (çok elitli ejder katları). Programın kendi
    // yürüyüşlerine (lav taşı, bulmaca) dokunma: onlar zaten güvenli yere gidiyor.
    const h0 = G.targetId ? G.ents.get(G.targetId) : null;
    let hx = null, hy = null;
    if (h0 && !G.moveTarget && Math.hypot(h0.x - px, h0.y - py) > hedefMenzil) { hx = h0.x; hy = h0.y; }
    if (hx !== null && engelle) {
      const d = Math.hypot(hx - px, hy - py);
      // yalnızca kısa süreli uyarı işaretleri (yanan zemin 'burn' sürekli yenilenir: onu sayarsak boss'a hiç gidemiyor)
      const kisa = sek.filter(s => s.kind !== 'burn');
      if (d > 1) for (const adim of [60, 120]) {
        const x = px + (hx - px) / d * Math.min(adim, d), y = py + (hy - py) / d * Math.min(adim, d);
        if (kisa.some(s => icinde(x, y, s, 20))) {
          if (G.walkToTarget) { window.__oaYuruKes = G.targetId; window.__oaYuruOto = !!G.autoAttack; }
          G.walkToTarget = false; return JSON.stringify({ok: true, tehlike: false, dur: true}); }
      }
    }
    geriAl();
    return JSON.stringify({ok: true, tehlike: false, n: sek.length});
  }
  const bos = (x, y) => { if (!L || !L.blocked || !L.w) return true; const tx = Math.floor(x / 64), ty = Math.floor(y / 64);
    return tx > 0 && ty > 0 && tx < L.w - 1 && ty < L.h - 1 && !L.blocked[ty * L.w + tx]; };
  const hedef = G.targetId ? G.ents.get(G.targetId) : null;
  const baska = sek.filter(s => !icinde(px, py, s, 0));   // zaten içinde olduğumuz işaretten nasılsa geçeceğiz; ötekilerden geçme
  let en = null, enPuan = 1e12;
  for (const rad of [80, 130, 190, 250, 320, 400, 480, 560]) {
    for (let k = 0; k < 24; k++) {
      const a = k / 24 * Math.PI * 2, x = px + Math.cos(a) * rad, y = py + Math.sin(a) * rad;
      if (R > 0 && Math.hypot(x - cx, y - cy) > R - 70) continue;
      if (!bos(x, y) || tehlikeli(x, y, 55)) continue;
      if (rad > 130 && baska.some(s => icinde((x + px) / 2, (y + py) / 2, s, 0))) continue;
      let puan = rad;
      const S = window.__oaSinir; if (S && Date.now() - S.t < 10000 && Math.hypot(x - S.x, y - S.y) > S.r) puan += 2000 + 5 * (Math.hypot(x - S.x, y - S.y) - S.r);   // boss'u yerinden çıkarma
      if (hedef && hedefMenzil > 0) { const d = Math.hypot(x - hedef.x, y - hedef.y); if (d > hedefMenzil) puan += (d - hedefMenzil) * 0.5; }
      if (puan < enPuan) { enPuan = puan; en = [x, y]; }
    }
    if (en && rad >= 250 && enPuan < 2000) break;
  }
  if (!en) return JSON.stringify({ok: true, tehlike: true, yok: true});
  if (G.walkToTarget || G.autoAttack) { window.__oaYuruKes = G.targetId; window.__oaYuruOto = !!G.autoAttack; }
  G.autoAttack = false; G.walkToTarget = false; G.pendingGather = -1;
  G.moveTarget = {x: en[0], y: en[1]};
  return JSON.stringify({ok: true, tehlike: true, x: en[0], y: en[1]});
})(%.1f, %.1f, %.1f, %.1f, %d, %d, %d)
"""


def ejder_kat(f: int) -> dict:
    """Ejder Kulesi katının yerleşimi (oyundaki So()); piksel."""
    f = max(1, min(10, int(f)))
    if f == 10:
        tx, ty, R = 113, 45, 17
    else:
        t = f - 1
        sat, sut = t // 3, t % 3
        rr = sut if sat % 2 == 0 else 2 - sut
        tx, ty, R = 15 + rr * 30, 15 + sat * 30, 10
    Ta = lambda n: n * 64 + 32
    o, l = Ta(tx), Ta(ty)
    c = -math.pi / 2

    def nd(adet, yar, bas):
        return [(o + math.cos(bas + k / adet * math.pi * 2) * yar * 64, l + math.sin(bas + k / adet * math.pi * 2) * yar * 64)
                for k in range(adet)]
    kristal = [(Ta(tx - 4.5), Ta(ty + 3)), (Ta(tx - 1.5), Ta(ty - 2.5)), (Ta(tx + 2), Ta(ty + 3)), (Ta(tx + 5), Ta(ty - 2.5))]
    return {"f": f, "cx": o, "cy": l, "r": R * 64, "giris": (o, Ta(ty + R - 3)), "kapi": (o, Ta(ty - R + 2)),
            "mangal_tas": nd(5, 4, c), "kristal_tas": [(x, y + (2 if y > l else -2) * 64) for x, y in kristal],
            "taslar": nd(5, 5.6, c + math.pi / 5) + [(o, l)], "heykel": nd(4, R - 1.4, -math.pi / 4),
            "muhur": nd(4, R - 4.2, -math.pi / 4), "nefes_aci": [-math.pi / 4 + k / 4 * math.pi * 2 + math.pi for k in range(4)],
            "sunak_run": nd(3, 4.4, c)}


def mangal_coz(yanan: int):
    """Sönen Mangallar: sönük bir mangalın taşına basınca o mangal yanar ve bir daha sönmez (oyun güncellemesi;
    eskiden iki yanındakini de değiştiriyordu). Basılacaklar: sönük olanlar."""
    return [i for i in range(5) if not (int(yanan) >> i & 1)]


def buz_kat(f: int) -> dict:
    """Buzul Kulesi katı: Ejder Kulesi'yle aynı odalar + buz bulmacalarının yerleri (oyundaki Qg())."""
    k = dict(ejder_kat(f))
    f = k["f"]
    if f == 10:
        tx, ty = 113, 45
    else:
        t = f - 1
        sat, sut = t // 3, t % 3
        rr = sut if sat % 2 == 0 else 2 - sut
        tx, ty = 15 + rr * 30, 15 + sat * 30
    cx, cy = k["cx"], k["cy"]
    hl = lambda n: n * 64 + 32

    def o(adet, yar, bas):
        return [(cx + math.cos(bas + i / adet * math.pi * 2) * yar * 64, cy + math.sin(bas + i / adet * math.pi * 2) * yar * 64)
                for i in range(adet)]
    k.update(suret=o(4, 5.4, -math.pi / 4), simge=o(4, 4.8, -math.pi / 4), top_hedef=(cx, hl(ty - 5)),
             buz_muhur=o(4, 5.2, -math.pi / 2), gomu=o(8, 6.6, -math.pi / 2 + math.pi / 8) + o(4, 3.2, 0))
    return k


def mahzen_kat(f: int) -> dict:
    """Kadim Mahzen katının yerleşimi (oyundaki c1()); piksel."""
    f = max(1, min(5, int(f)))
    if f == 5:
        tx, ty, hw, hh = 96, 32, 17, 14
    else:
        tx, ty, hw, hh = 18 + (0 if f in (1, 4) else 36), 16 + (0 if f <= 2 else 32), 12, 10
    cx, cy = tx * 64 + 32, ty * 64 + 32

    def h(x, y):
        return (cx + x * 64, cy + y * 64)
    return {"f": f, "cx": cx, "cy": cy, "hh": hh, "giris": h(0, hh - 2), "kapi": h({3: 8, 4: 11, 5: 12}.get(f, 0), -hh + 0.6),
            "vana": [h(-7, -hh + 1.1), h(7, -hh + 1.1), h(-hw + 1.1, 3), h(hw - 1.1, 3)],
            "tas": [h(-8, -2.5), h(-8, 1.5), h(-6, 5.5), h(8, -2.5), h(8, 1.5), h(6, 5.5)],
            "goz": [h(-9, -5), h(9, -4), h(-10, 2.5), h(10, 2.5), h(-4.5, -0.5), h(4.5, 4.5)],
            "lahit": [h((i - 2) * 4, -3.2) for i in range(5)], "lahit_y": cy - 0.9 * 64}


def terazi_coz(w, on: int, hedef: int, yer, px: float, py: float):
    """Kral Terazisi: basılacak sıradaki taş. Toplam hiçbir adımda hedefi aşmaz (önce fazlalar kalkar). None: çözüm yok."""
    en, en_puan = None, 1e18
    n = len(w)
    for m in range(1, 1 << n):
        if sum(w[i] for i in range(n) if m >> i & 1) != hedef:
            continue
        kalk = [i for i in range(n) if on >> i & 1 and not m >> i & 1]
        koy = [i for i in range(n) if m >> i & 1 and not on >> i & 1]
        x, y, yol, ilk = px, py, 0.0, None
        for grup in (kalk, koy):
            grup = grup[:]
            while grup:
                i = min(grup, key=lambda q: math.hypot(yer[q][0] - x, yer[q][1] - y))
                grup.remove(i)
                yol += math.hypot(yer[i][0] - x, yer[i][1] - y) + 200
                x, y = yer[i]
                ilk = i if ilk is None else ilk
        if ilk is not None and yol < en_puan:
            en, en_puan = ilk, yol
    return en


def ruh_yeri(slot: int, degisim) -> int:
    """Gezgin Ruh: lahitler yer değiştirdikten sonra ruhun olduğu lahit."""
    s = int(slot)
    for a, b in degisim or []:
        s = b if s == a else a if s == b else s
    return s


def gomu_sicaklik(uz: float) -> int:
    """Gömülü Rünler göstergesi: 3 Çok sıcak (<=72), 2 Sıcak (<=200), 1 Ilık (<=380), 0 Soğuk."""
    return 3 if uz <= 72 else 2 if uz <= 200 else 1 if uz <= 380 else 0


def heykel_tehlike(kat, cur, x: float, y: float, pay: float = 50) -> bool:
    """Ateş Nefesi: cur numaralı ejder başının alev çizgisinde mi (baştan odanın karşı ucuna, yarı genişlik 70)."""
    if cur is None or cur < 0:
        return False
    hx, hy = kat["heykel"][cur]
    a = kat["nefes_aci"][cur]
    uz = kat["r"] * 2 - 128
    dx, dy = x - hx, y - hy
    v = dx * math.cos(a) + dy * math.sin(a)
    k = abs(-dx * math.sin(a) + dy * math.cos(a))
    return -pay <= v <= uz + pay and k <= 70 + pay


# Grup bilgisi: sunucu {"t":"party", members:[{id, eid, name, map, dead, ...}], leader: karakter id} gönderir.
PARTI_JS = r"""
(() => {
  const S = window.__oaB || (window.__oaB = {list: null, at: 0, skew: 0, ws: null});
  const DK = window.__oaPartiDin || (window.__oaPartiDin = new WeakSet());
  if (S.ws && !DK.has(S.ws)) {
    DK.add(S.ws);
    S.ws.addEventListener('message', ev => {
      let t = ev.data;
      if (typeof t !== 'string') {
        try { if (!(t instanceof ArrayBuffer) || t.byteLength < 12 || new Uint8Array(t, 0, 1)[0] !== 123) return;
          const bas = new TextDecoder().decode(new Uint8Array(t, 0, 20)); if (!/"t"\s*:\s*"party"/.test(bas)) return;
          t = new TextDecoder().decode(t); } catch (e) { return; } }
      if (t.charCodeAt(0) !== 123 || !/^\{\s*"t"\s*:\s*"party"/.test(t)) return;
      try { S.parti = JSON.parse(t); S.partiAt = Date.now(); } catch (e) { }
    });
  }
  const G = window.__oaOyun, P = S.parti;
  if (!P || !Array.isArray(P.members) || P.members.length < 2) return JSON.stringify({grup: false});
  // kendimizi karakter numarasıyla bul (varlık numarası harita değişince değişebilir)
  const ben = P.members.find(m => G && G.charId && m.id === G.charId) || P.members.find(m => G && m.eid && m.eid === G.selfId);
  const lider = P.members.find(m => m.id === P.leader);
  return JSON.stringify({grup: true, ben_lider: !!(ben && lider && ben.id === lider.id), bilinmiyor: !ben,
                         lider: lider ? {ad: lider.name, harita: lider.map || '', olu: !!lider.dead} : null});
})()
"""

# Oyunun ekrana yazdığı uyarılar ({"t":"notice", text, kind}): zindan girişiyle ilgili olanlar Mesajlar'a yazılır
UYARI_JS = r"""
((son) => {
  const S = window.__oaB || (window.__oaB = {list: null, at: 0, skew: 0, ws: null});
  const DK = window.__oaUyariDin || (window.__oaUyariDin = new WeakSet());
  S.uyarilar = S.uyarilar || []; S.uyariNo = S.uyariNo || 0;
  if (S.ws && !DK.has(S.ws)) {
    DK.add(S.ws);
    S.ws.addEventListener('message', ev => {
      let t = ev.data;
      if (typeof t !== 'string') {
        try { if (!(t instanceof ArrayBuffer) || t.byteLength < 12 || new Uint8Array(t, 0, 1)[0] !== 123) return;
          const bas = new TextDecoder().decode(new Uint8Array(t, 0, 20)); if (!/"t"\s*:\s*"notice"/.test(bas)) return;
          t = new TextDecoder().decode(t); } catch (e) { return; } }
      if (t.charCodeAt(0) !== 123 || !/^\{\s*"t"\s*:\s*"notice"/.test(t)) return;
      try { const o = JSON.parse(t); S.uyarilar.push({no: ++S.uyariNo, text: String(o.text || '')}); if (S.uyarilar.length > 30) S.uyarilar.shift(); } catch (e) { }
    });
  }
  return JSON.stringify({no: S.uyariNo, yeni: S.uyarilar.filter(u => u.no > son).map(u => u.text)});
})(%d)
"""
UYARI_KELIME = re.compile(r"gelemedi|gelemeyen|girmek için|yeniden girmek|bekle|anahtar|seviye gerekir|bekçi|katıldın|götürdü|"
                          r"kapalı|açılmadı|dolu|savaştayken", re.I)

# Sandık ödül kartı (Deryahan'ın Altın Sandığı vb.): ekranı kapatır; "Tamam"a bas
SANDIK_KART_JS = r"""
((kapat) => {
  // sandık kartı (Kor/Ejder/Okey) ya da basit ödül penceresi (Deryahan'ın Altın Sandığı: başlık + satırlar + Tamam)
  let ov = document.querySelector('.overlay.chest-ov');
  if (!ov) ov = [...document.querySelectorAll('.overlay')].find(o => {
    const t = o.querySelector('.frame .title'); const bs = o.querySelectorAll('button');
    return t && /Sandı/i.test(t.textContent || '') && bs.length === 1 && /Tamam/i.test(bs[0].textContent || ''); });
  if (!ov) return 'yok';
  if (!kapat) return 'var';
  const b = [...ov.querySelectorAll('button')].find(x => /Tamam/i.test(x.textContent || ''));
  (b || ov).click();
  return 'kapandi';
})(%s)
"""
# ---------------- Yılbaşı Okeyi ----------------
# İstemci {"t":"okey", op: open/start/meld/drop/end, c:[kart]} gönderir; sunucu {"t":"okey", g:{h:[el], n:destede kalan,
# s:puan, x:çıkan kartlar} | null, ev, end:{s, win, thr}} döner. Kart 0-23: sayı = k%8+1, renk = k//8.
# Per: aynı renk ardışık ×4, aynı sayı üç renk ×3, ardışık karışık ×2 (toplam × çarpan). 180+ puan: Okey Sandığı.
OKEY_JS = r"""
((gonder) => {
  const S = window.__oaB || (window.__oaB = {list: null, at: 0, skew: 0, ws: null});
  const DK = window.__oaOkeyDin || (window.__oaOkeyDin = new WeakSet());
  if (S.ws && !DK.has(S.ws)) {
    DK.add(S.ws);
    S.ws.addEventListener('message', ev => {
      let t = ev.data;
      if (typeof t !== 'string') {
        try { if (!(t instanceof ArrayBuffer) || t.byteLength < 8 || new Uint8Array(t, 0, 1)[0] !== 123) return;
          const bas = new TextDecoder().decode(new Uint8Array(t, 0, Math.min(16, t.byteLength))); if (!/"t"\s*:\s*"okey"/.test(bas)) return;
          t = new TextDecoder().decode(t); } catch (e) { return; } }
      if (t.charCodeAt(0) !== 123 || !/^\{\s*"t"\s*:\s*"okey"/.test(t)) return;
      try { const o = JSON.parse(t); S.okey = o; S.okeyNo = (S.okeyNo || 0) + 1; if (o.end) S.okeySon = o.end; } catch (e) { }
    });
  }
  if (gonder && S.ws && S.ws.readyState === 1) S.ws.send(gonder);
  return JSON.stringify({hazir: !!(S.ws && S.ws.readyState === 1), no: S.okeyNo || 0, okey: S.okey || null, son: S.okeySon || null});
})(%s)
"""


def okey_per(t):
    a, b, c = t
    if a == b or b == c or a == c:
        return None
    n = sorted([a % 8 + 1, b % 8 + 1, c % 8 + 1])
    s = n[0] + n[1] + n[2]
    if n[0] == n[2]:
        return ("Üçlü", s * 3)
    if n[1] != n[0] + 1 or n[2] != n[1] + 1:
        return None
    if a // 8 == b // 8 == c // 8:
        return ("Renk Serisi", s * 4)
    return ("Karışık Seri", s * 2)


def _okey_perler(h):
    return [(t, okey_per(t)) for t in itertools.combinations(h, 3) if okey_per(t)]


def _okey_kaba(h, d, s):
    """Hızlı oynayış (olasılık hesabındaki denemeler için)."""
    h, d = list(h), list(d)
    while True:
        while len(h) < 5 and d:
            h.append(d.pop())
        m = _okey_perler(h)
        if m:
            t, (k, p) = max(m, key=lambda x: x[1][1])
            if k != "Karışık Seri" or not d or p >= 24:
                for c in t:
                    h.remove(c)
                s += p
                continue
        if not d:
            if m:
                t, (k, p) = max(m, key=lambda x: x[1][1])
                for c in t:
                    h.remove(c)
                s += p
                continue
            return s

        def fayda(c):
            v = 0.0
            for o in h:
                if o == c:
                    continue
                if o // 8 == c // 8 and abs(o % 8 - c % 8) <= 2:
                    v += 2
                if o % 8 == c % 8:
                    v += 1.5
                if abs(o % 8 - c % 8) == 1:
                    v += 0.5
            return v + (c % 8 + 1) * 0.15
        h.remove(min(h, key=fayda))


def okey_hamle(h, bilinmeyen, s, deneme=60):
    """En iyi hamle: ("meld", [3 kart]) ya da ("drop", [kart]). Her seçenek için kalan desteyi karıştırıp oyunu sonuna
    kadar oynayarak ortalama puanı ölç."""
    secenek = [("meld", list(t)) for t, _ in _okey_perler(h)] + [("drop", [c]) for c in h]
    if not bilinmeyen:
        m = _okey_perler(h)
        if m:
            t, _ = max(m, key=lambda x: x[1][1])
            return ("meld", list(t))
        return ("end", [])
    en = None
    for a in secenek:
        top = 0
        for _ in range(deneme):
            dd = list(bilinmeyen)
            random.shuffle(dd)
            hh, ss = list(h), s
            if a[0] == "meld":
                for c in a[1]:
                    hh.remove(c)
                ss += okey_per(tuple(a[1]))[1]
            else:
                hh.remove(a[1][0])
            top += _okey_kaba(hh, dd, ss)
        if en is None or top > en[0]:
            en = (top, a)
    return en[1]

KULE_ISTE_JS = "(() => { const S = window.__oaB; if (S && S.ws && S.ws.readyState === 1) { S.ws.send('{\"t\":\"tower\",\"op\":\"state\"}'); return true; } return false; })()"
KULE_GIR_JS = "(() => { const S = window.__oaB; if (S && S.ws && S.ws.readyState === 1) { S.ws.send('{\"t\":\"tower\",\"op\":\"enter\"}'); return true; } return false; })()"
KULE_AYRIL_JS = "(() => { const S = window.__oaB; if (S && S.ws && S.ws.readyState === 1) { S.ws.send('{\"t\":\"tower\",\"op\":\"leave\"}'); return true; } return false; })()"
KULE_RENK = ["Kızıl", "Mavi", "Yeşil", "Altın"]
KULE_BILMECE = {"Gece doğar, gündüz kaybolur; gökte tek gözüyle bakar, bazen yarım bazen tam.": "Ay", "Ondan ne kadar çok alırsan o kadar büyür.": "Çukur", "Adımı söyleyen beni hemen bozar.": "Sessizlik", "Peşinden gelir, asla yakalanmaz; ışık olmadan doğmaz.": "Gölge", "Ağzım yok konuşurum, kulağım yok duyarım; dağda seslenene ben cevap veririm.": "Yankı", "Akrebi var ama zehri yok, yelkovanı var ama yelkeni yok.": "Saat", "Dişleri var ama ısırmaz; dağınık saçı düzeltir.": "Tarak", "Her sabah doğar, her akşam batar; yaklaşanı yakar.": "Güneş", "Kapısı yok, kilidi yok; içinde altın bir hazine saklı.": "Yumurta", "Ne kadar kurutursa o kadar ıslanır.": "Havlu"}


def kule_kat(f: int, puzzle: str) -> dict:
    """Katın taşları, kapısı ve girişi (oyundaki qu(): 5x2 oda, her oda 40 kare, kare 64 px)."""
    e = max(0, min(9, f - 1))
    tx, ty = 20 + (e % 5) * 40, 20 + (e // 5) * 40
    c = lambda t: t * 64 + 32
    tas = []
    if puzzle in ("seq", "riddle"):
        tas = [(c(tx + r), c(ty - 2)) for r in (-6, -2, 2, 6)]
    elif puzzle == "altar":
        tas = [(c(tx + r), c(ty + o)) for r, o in ((-7, 2), (7, 2), (0, -5))]
    return {"tas": tas, "giris": (c(tx), c(ty + 8)), "kapi": (c(tx), c(ty - 9)), "merkez": (c(tx), c(ty))}


# Zindan bekleme süreleri: sunucuya {"t":"cave","op":"state"} / {"t":"tower","op":"info"} / {"t":"forge","op":"info"}
# sorulur; cevap {"t":"caveInfo"|"towerInfo"|"forgeInfo", left: ms} gelir (oyunun NPC pencerelerinin sorduğu gibi).
ZINDAN_JS = r"""
(() => {
  const S = window.__oaB; if (!S || !S.ws) return JSON.stringify({hazir: false});
  const DZ = window.__oaZindanDin2 || (window.__oaZindanDin2 = new WeakSet());
  S.zindan = S.zindan || {};
  if (!DZ.has(S.ws)) {
    DZ.add(S.ws);
    S.ws.addEventListener('message', ev => {
      let t = ev.data;
      if (typeof t !== 'string') {
        try { if (!(t instanceof ArrayBuffer) || t.byteLength < 12 || new Uint8Array(t, 0, 1)[0] !== 123) return;
          const bas = new TextDecoder().decode(new Uint8Array(t, 0, 20)); if (!/"t"\s*:\s*"(cave|tower|forge|dragon|ice|crypt)Info"/.test(bas)) return;
          t = new TextDecoder().decode(t); } catch (e) { return; } }
      const m = /^\{\s*"t"\s*:\s*"(cave|tower|forge|dragon|ice|crypt)Info"/.exec(t); if (!m) return;
      try { const o = JSON.parse(t); S.zindan[m[1]] = {left: Number(o.left) || 0, at: Date.now(), acik: ('open' in o) ? !!o.open : true}; } catch (e) { }
    });
  }
  const G = window.__oaOyun, H = G && G.layout && G.layout.def ? G.layout.def.id : '';
  return JSON.stringify({hazir: S.ws.readyState === 1, zindan: S.zindan, simdi: Date.now(), harita: H});
})()
"""
ZINDAN_ISTE_JS = ("(() => { const S = window.__oaB; if (!S || !S.ws || S.ws.readyState !== 1) return false; "
                  "S.ws.send('{\"t\":\"cave\",\"op\":\"state\"}'); S.ws.send('{\"t\":\"tower\",\"op\":\"info\"}'); "
                  "S.ws.send('{\"t\":\"forge\",\"op\":\"info\"}'); S.ws.send('{\"t\":\"dragon\",\"op\":\"info\"}'); "
                  "S.ws.send('{\"t\":\"ice\",\"op\":\"info\"}'); S.ws.send('{\"t\":\"crypt\",\"op\":\"info\"}'); return true; })()")


# Kor Kulesi: sunucu {"t":"forge", on, f, stage(w1/w2/puzzle/w3/boss/done), pending, alive, puzzle(mold/ember),
# mold:{n, show:[sembol|-1], found}, ember:{spot, carrier, cool, done, need}, members, close} gönderir.
# 3 kat: 1. kat Döküm Kalıpları, 2. kat Kor Taşıma, 3. kat Karademir. Oyuncu kuleye (slot) ve kata göre oda değişir.
KOR_JS = r"""
(() => {
  const S = window.__oaB || (window.__oaB = {list: null, at: 0, skew: 0, ws: null});
  const DK = window.__oaKorDin || (window.__oaKorDin = new WeakSet());
  if (S.ws && !DK.has(S.ws)) {
    DK.add(S.ws);
    S.ws.addEventListener('message', ev => {
      let t = ev.data;
      if (typeof t !== 'string') {
        try { if (!(t instanceof ArrayBuffer) || t.byteLength < 12 || new Uint8Array(t, 0, 1)[0] !== 123) return;
          const bas = new TextDecoder().decode(new Uint8Array(t, 0, 16)); if (!/"t"\s*:\s*"forge"/.test(bas)) return;
          t = new TextDecoder().decode(t); } catch (e) { return; } }
      if (t.charCodeAt(0) !== 123 || !/^\{\s*"t"\s*:\s*"forge"/.test(t)) return;
      try { S.kor = JSON.parse(t); S.korAt = performance.now(); } catch (e) { }
    });
  }
  return JSON.stringify({kor: S.kor || null, yas: S.korAt ? performance.now() - S.korAt : 1e9});
})()
"""
KOR_ISTE_JS = "(() => { const S = window.__oaB; if (S && S.ws && S.ws.readyState === 1) { S.ws.send('{\"t\":\"forge\",\"op\":\"state\"}'); return true; } return false; })()"
KOR_GIR_JS = "(() => { const S = window.__oaB; if (S && S.ws && S.ws.readyState === 1) { S.ws.send('{\"t\":\"forge\",\"op\":\"enter\"}'); return true; } return false; })()"
KOR_SEMBOL = ["Kılıç", "Kalkan", "Çekiç", "Alev", "Yıldız"]


def kor_kat(slot: int, f: int) -> dict:
    """Kor Kulesi odası (oyundaki Hr(): 6 kule x 3 kat; oda 36x44 kare aralıkla, kare 64 px). Değerler piksel."""
    slot = max(0, min(5, int(slot)))
    f = max(1, min(3, int(f)))
    tx, ty = 18 + (f - 1) * 36, 22 + slot * 44
    c = lambda t: t * 64 + 32
    tas = [(c(tx + l), c(ty + k)) for l in (-2, 2, -6, 6, 0) for k in (-4, 0)]
    koz = []
    for i in range(8):
        a = -math.pi / 2 + (i - 3.5) * .62
        koz.append((c(tx + math.cos(a) * 7.2), c(ty + 1 + math.sin(a) * 6.4)))
    # taşlara değmeden yürünecek ara noktalar (taşlardan en az 2 kare uzak): x=-4/0/4 dikey, y=-6/-2/2 yatay yollar
    dugum = {}
    for x in (-4, 0, 4):
        for y in (-6, -2, 2):
            dugum[(x, y)] = (c(tx + x), c(ty + y))
    for x in (-6, -2, 2, 6):
        dugum[(x, -2)] = (c(tx + x), c(ty - 2))
    for x in (-4, 4):
        dugum[(x, 5)] = (c(tx + x), c(ty + 5))
    dugum[(0, 7)] = (c(tx), c(ty + 7))
    return {"tas": tas, "koz": koz, "ors": (c(tx), c(ty + 3)), "giris": (c(tx), c(ty + 7)), "kapi": (c(tx), c(ty - 8)),
            "merkez": (c(tx), c(ty)), "dugum": dugum, "park": (c(tx), c(ty + 7))}


def _parca_uzaklik(a, b, p) -> float:
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    L = dx * dx + dy * dy
    t = 0.0 if L == 0 else max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / L))
    return math.hypot(ax + t * dx - p[0], ay + t * dy - p[1])


def kor_yol(bas, hedef, engeller, dugumler, pay=80.0):
    """bas'tan hedefe, engellere (taşlar, örs) pay pikselden fazla yaklaşmadan giden yolun ilk ara noktası.
    Düz gidilebiliyorsa hedefin kendisi. Ara noktalar arası düz çizgiler (Dijkstra)."""
    def acik(a, b):
        return all(_parca_uzaklik(a, b, e) >= pay for e in engeller)

    def acik_bas(b):
        # başlangıç bir engelin payı içindeyse: o engelden uzaklaşan (ona hiç yaklaşmayan) yol açık sayılır
        for e in engeller:
            d0 = math.hypot(bas[0] - e[0], bas[1] - e[1])
            d = _parca_uzaklik(bas, b, e)
            if d0 < pay:
                if d < d0 - 2:
                    return False
            elif d < pay:
                return False
        return True
    if acik_bas(hedef):
        return hedef
    nokta = list(dugumler)
    n = len(nokta)
    INF = float("inf")
    uz = [INF] * n
    ilk = [None] * n
    for i, q in enumerate(nokta):
        if acik_bas(q):
            uz[i] = math.hypot(q[0] - bas[0], q[1] - bas[1])
            ilk[i] = q
    bitti = [False] * n
    en_iyi, en_iyi_ilk = INF, None
    for _ in range(n):
        i = min((j for j in range(n) if not bitti[j]), key=lambda j: uz[j], default=None)
        if i is None or uz[i] == INF:
            break
        bitti[i] = True
        if acik(nokta[i], hedef):
            t = uz[i] + math.hypot(hedef[0] - nokta[i][0], hedef[1] - nokta[i][1])
            if t < en_iyi:
                en_iyi, en_iyi_ilk = t, ilk[i]
        for j in range(n):
            if not bitti[j] and acik(nokta[i], nokta[j]):
                t = uz[i] + math.hypot(nokta[j][0] - nokta[i][0], nokta[j][1] - nokta[i][1])
                if t < uz[j]:
                    uz[j], ilk[j] = t, ilk[i]
    return en_iyi_ilk if en_iyi_ilk is not None else hedef
ZINDANLAR = [("cave", "Yakamoz Mağarası", "Rün Sahili"), ("tower", "Kadim Kule", "Pazar Köyü"), ("forge", "Kor Kulesi", "Pazar Köyü"),
             ("dragon", "Ejder Kulesi", "Pazar Köyü"), ("ice", "Buzul Kulesi", "Pazar Köyü"), ("crypt", "Kadim Mahzen", "Pazar Köyü")]


NTFY_ADRES = "https://ntfy.sh/"
KOPYA_AD = "Oto Atak" if KOPYA == 1 else "Oto Atak %d" % KOPYA


def telefon_bildir(konu: str, baslik: str, metin: str, oncelik: int = 4, sonuc=None) -> None:
    """ntfy.sh üzerinden telefona bildirim (arka planda; ağ yoksa sessizce geçer). sonuc(ok, hata) isteğe bağlı."""
    konu = (konu or "").strip()
    if not konu:
        if sonuc:
            sonuc(False, "kanal adı boş")
        return

    def gonder():
        import urllib.request
        try:
            veri = json.dumps({"topic": konu, "title": baslik, "message": metin, "priority": int(oncelik),
                               "tags": ["video_game"]}).encode("utf-8")
            iste = urllib.request.Request(NTFY_ADRES, data=veri, method="POST",
                                          headers={"Content-Type": "application/json", "User-Agent": "OtoAtak"})
            with urllib.request.urlopen(iste, timeout=10) as y:
                y.read()
            if sonuc:
                sonuc(True, "")
        except Exception as e:
            if sonuc:
                sonuc(False, repr(e))
    threading.Thread(target=gonder, daemon=True).start()


class ArkaPlanGonderici:
    """Tuşları Chrome/Edge'in uzaktan hata ayıklama bağlantısıyla (CDP) doğrudan oyun sekmesine gönderir.
    Tarayıcı OtoAtak_Tarayici.bat ile (port 9222) açılmış olmalı. Pencere arkadayken de çalışır."""
    PORT = 9221 + KOPYA

    def __init__(self):
        self.ws = None
        self.basili = set()        # programın kendi basılı tuttuğu tuşlar (KeyW, Digit1 ...)
        self._id = 0
        self._kilit = threading.RLock()    # saldırı ve yürüme aynı anda tuş gönderir
        self._ibre_kanal = None
        self._kare = None          # ekran yayınının son karesi
        self._kare_no = 0
        self._yayin = 0            # açık yayın isteği sayısı
        self._yayin_boyut = [0, 0]

    def baglan(self, ara: str, odak: bool = True) -> str:
        """odak: sayfa kendini hep önde sansın (arka planda tuş basmak için). Yalnızca okuyan bağlantılarda kapalı."""
        import urllib.request
        import websocket   # websocket-client
        with urllib.request.urlopen(f"http://127.0.0.1:{self.PORT}/json", timeout=3) as y:
            sekmeler = [t for t in json.loads(y.read().decode("utf-8")) if t.get("type") == "page"]
        if ara:
            sekmeler = [t for t in sekmeler if ara.lower() in (t.get("url", "") + t.get("title", "")).lower()]
        if not sekmeler:
            raise RuntimeError("oyun sekmesi bulunamadı")
        hedef = sekmeler[0]
        self.hedef_id = hedef.get("id", "")
        self.baslik = hedef.get("title", "")
        self.ws = websocket.create_connection(hedef["webSocketDebuggerUrl"], timeout=5, suppress_origin=True)
        if odak:
            self.istek("Emulation.setFocusEmulationEnabled", {"enabled": True})
        return hedef.get("title") or hedef.get("url", "")

    def istek(self, yontem: str, param: dict) -> dict:
        with self._kilit:
            self._id += 1
            no = self._id
            self.ws.send(json.dumps({"id": no, "method": yontem, "params": param}))
            while True:
                m = json.loads(self.ws.recv())
                if m.get("id") == no:
                    return m.get("result", {})
                self._olay(m)

    def _olay(self, m: dict) -> None:
        """Gelen olaylar: ekran yayını karesi gelirse sakla ve hemen onayla (onaylanmazsa yayın durur)."""
        if m.get("method") == "Page.screencastFrame":
            p = m.get("params", {})
            self._kare = (p.get("data", ""), p.get("metadata", {}), time.monotonic())
            self._kare_no += 1
            self._id += 1
            self.ws.send(json.dumps({"id": self._id, "method": "Page.screencastFrameAck",
                                     "params": {"sessionId": p.get("sessionId")}}))

    def yayin_ac(self) -> None:
        """Ekran yayınını aç (iç içe çağrılabilir). Bölge ekran görüntüsü yerine bu kullanılır:
        bölge görüntüsü Chrome'da sayfayı geçici olarak küçültüp beyaz ekran yapıyordu."""
        with self._kilit:
            if self._yayin == 0:
                gb = self.istek("Runtime.evaluate", {"expression": "JSON.stringify([innerWidth, innerHeight])", "returnByValue": True})
                self._yayin_boyut = json.loads(gb["result"]["value"])
                self.istek("Page.startScreencast", {"format": "jpeg", "quality": 85, "everyNthFrame": 1,
                                                    "maxWidth": int(self._yayin_boyut[0]), "maxHeight": int(self._yayin_boyut[1])})
            self._yayin += 1

    def yayin_kapat(self) -> None:
        with self._kilit:
            self._yayin = max(0, self._yayin - 1)
            if self._yayin == 0:
                try:
                    self.istek("Page.stopScreencast", {})
                except Exception:
                    pass

    def tek_kare(self, sure: float = 1.5):
        """Ekran yayınından tek bir tam ekran karesi: (jpeg base64, sayfa genişliği) ya da None."""
        self.yayin_ac()
        try:
            k = self.yeni_kare(self._kare_no, sure)
            return (k[0], self._yayin_boyut[0]) if k else None
        finally:
            self.yayin_kapat()

    def kirp_png(self, veri: str, bolge: dict, gen: float) -> bytes:
        import base64
        u = self.istek("Runtime.evaluate", {"expression": IBRE_JS + ";window.__oaKirp('data:image/jpeg;base64," + veri + "',"
                                             + json.dumps(bolge) + "," + str(gen) + ")", "awaitPromise": True, "returnByValue": True})
        url = (u.get("result") or {}).get("value") or ""
        return base64.b64decode(url.split(",", 1)[1]) if "," in url else b""

    def yeni_kare(self, onceki_no: int, sure: float):
        """Ekran yayınından onceki_no'dan sonra gelen bir kare bekler: (veri, üstbilgi, alınma anı, no) ya da None."""
        with self._kilit:
            son = time.monotonic() + sure
            while self._kare_no <= onceki_no and time.monotonic() < son:
                self.ws.settimeout(max(0.01, son - time.monotonic()))
                try:
                    self._olay(json.loads(self.ws.recv()))
                except Exception:
                    break
                finally:
                    self.ws.settimeout(5)
            if self._kare_no <= onceki_no or not self._kare:
                return None
            return self._kare + (self._kare_no,)

    def tani_kaydet(self, klasor: str) -> str:
        """Oyun sayfasının mini harita ve beceri çubuğu yapısını kaydeder (geliştirme için)."""
        import base64
        os.makedirs(klasor, exist_ok=True)
        ad = time.strftime("%H%M%S")
        js = r"""(() => {
          const W = innerWidth, H = innerHeight, out = {W, H, mini: [], cubuk: [], tuval: []};
          const tarif = el => { const r = el.getBoundingClientRect();
            return {tag: el.tagName, id: el.id, sinif: String(el.className || '').slice(0, 80),
                    x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height),
                    yazi: (el.childElementCount ? '' : (el.textContent || '').trim().slice(0, 20)),
                    src: (el.src || '').slice(0, 120)}; };
          // mini harita bölgesi (sağ üst köşe): o noktadaki öğeler
          for (const [fx, fy] of [[0.96, 0.06], [0.95, 0.08], [0.97, 0.05]])
            for (const el of document.elementsFromPoint(fx * W, fy * H).slice(0, 6)) out.mini.push(tarif(el));
          // beceri çubuğu (alt orta): kısa yazılı öğeler
          for (const el of document.querySelectorAll('body *')) {
            const r = el.getBoundingClientRect();
            if (!r.width || r.top < H * 0.85 || r.left < W * 0.3 || r.right > W * 0.7) continue;
            if (el.childElementCount && !['IMG', 'CANVAS'].includes(el.tagName)) {
              if (out.cubuk.length < 400) out.cubuk.push(Object.assign(tarif(el), {kap: 1}));
              continue; }
            if (out.cubuk.length < 400) out.cubuk.push(tarif(el));
          }
          for (const c of document.querySelectorAll('canvas')) out.tuval.push(tarif(c));
          // ibreli hasar çubuğu (açıksa)
          out.ibre = window.__oaIbreBul ? window.__oaIbreBul() : null;
          for (const el of document.querySelectorAll('div,span,p')) {
            const t = el.textContent || '';
            if (/yeşilde/i.test(t) && t.length < 80) {
              let p = el; for (let k = 0; k < 3 && p.parentElement; k++) p = p.parentElement;
              out.ibre_html = p.outerHTML.slice(0, 4000); break; }
          }
          return JSON.stringify(out);
        })()"""
        r = self.istek("Runtime.evaluate", {"expression": IBRE_JS + ";" + js, "returnByValue": True})
        veri = json.loads(r["result"]["value"])
        with open(os.path.join(klasor, f"tani_{ad}.json"), "w", encoding="utf-8") as f:
            json.dump(veri, f, ensure_ascii=False, indent=1)
        try:
            nv = Navigasyon(self)
            nv._hazirla()
            nt = nv._cagir("window.__oaNav.tani()") or {}
            nt["ekran_goruntusunden"] = nv.resimle
            cizim = nt.pop("cizim", "")
            veri["nav"] = nt
            if cizim.startswith("data:image/png;base64,"):
                with open(os.path.join(klasor, f"tani_{ad}_harita_okunan.png"), "wb") as f:
                    f.write(base64.b64decode(cizim.split(",", 1)[1]))
            with open(os.path.join(klasor, f"tani_{ad}.json"), "w", encoding="utf-8") as f:
                json.dump(veri, f, ensure_ascii=False, indent=1)
        except Exception as e:
            veri["nav_hata"] = repr(e)
        W, H = veri["W"], veri["H"]
        kare = self.tek_kare(2.0)
        if kare:
            jpg, gen = kare
            with open(os.path.join(klasor, f"tani_{ad}_ekran.jpg"), "wb") as f:
                f.write(base64.b64decode(jpg))
            for adi, kirp in (("mini", {"x": W * 0.90, "y": 0, "width": W * 0.10, "height": H * 0.14}),
                              ("cubuk", {"x": W * 0.35, "y": H * 0.88, "width": W * 0.30, "height": H * 0.12})):
                png = self.kirp_png(jpg, kirp, gen)
                if png:
                    with open(os.path.join(klasor, f"tani_{ad}_{adi}.png"), "wb") as f:
                        f.write(png)
        return ad

    def ibre_tani_kaydet(self, klasor: str) -> str:
        import base64
        os.makedirs(klasor, exist_ok=True)
        ad = time.strftime("%H%M%S")
        r = self.istek("Runtime.evaluate", {"expression": IBRE_JS + ";window.__oaIbreTani()", "awaitPromise": True,
                                             "returnByValue": True})
        veri = (r.get("result") or {}).get("value")
        with open(os.path.join(klasor, f"ibre_{ad}.json"), "w", encoding="utf-8") as f:
            json.dump(veri, f, ensure_ascii=False, indent=1)
        try:
            ilk = (veri or {}).get("ornekler", [{}])[0].get("liste", [{}])[0]
            kirp = {"x": max(0, ilk["x"] - 20), "y": max(0, ilk["y"] - 20), "width": ilk["w"] + 40, "height": ilk["h"] + 40}
            kare = self.tek_kare(1.0)
            if kare:
                png = self.kirp_png(kare[0], kirp, kare[1])
                with open(os.path.join(klasor, f"ibre_{ad}.png"), "wb") as f:
                    f.write(png)
        except Exception:
            pass
        return ad

    def cubuk_yokla(self) -> bool:
        """Çubuk ekranda mı? Tek, çok kısa bakış (bekletmez). Ekran yayını gerekirse açık tutulur;
        izleme bitince cubuk_yokla_bitir() çağrılmalı."""
        with self._kilit:
            if not getattr(self, "_yokla_bolge", None):
                b = self.istek("Runtime.evaluate", {"expression": IBRE_JS + ";JSON.stringify(window.__oaCubukBolge())",
                                                     "returnByValue": True})
                self._yokla_bolge = json.loads(b["result"]["value"])
            bolge = self._yokla_bolge
            # 0) çubuk sayfa öğesiyse doğrudan yerinden oku (en kesin yol)
            u = self.istek("Runtime.evaluate", {"expression": IBRE_JS + ";JSON.stringify(window.__oaSayfaOzet())",
                                                 "returnByValue": True})
            oz = json.loads((u.get("result") or {}).get("value") or "null") or {}
            so = getattr(self, "_sayfa_ozet", None) or {"yazi": "", "yesil": False, "ibre": False, "yapi": ""}
            self._sayfa_ozet = {"yazi": so["yazi"] or oz.get("yazi", ""), "yesil": so["yesil"] or oz.get("yesil", False),
                                "ibre": so["ibre"] or oz.get("ibre", False), "yapi": so.get("yapi") or oz.get("yapi", "")}
            if oz.get("ibre"):
                self._ibre_kanal = "dom"
                return True
            if self._ibre_kanal == "dom":
                return False
            # 1) oyunun çizim döngüsünden okuma (pencere arkada olsa da her kare)
            if self._ibre_kanal in (None, "gl"):
                u = self.istek("Runtime.evaluate", {"expression": IBRE_JS + ";window.__oaGLIzle(" + json.dumps(bolge) + ", 2000)",
                                                     "returnByValue": True})
                o = json.loads((u.get("result") or {}).get("value") or "null")
                if o and o.get("ok"):
                    self._ibre_kanal = "gl"
                    return True
                if o and o.get("hata"):
                    self._gl_hata = o.get("hata")      # okunamıyor (kilitli): diğer yollara geç
                elif self._ibre_kanal == "gl" or o is None:
                    return False                       # henüz ölçüm yok ya da çubuk yok
            if self._ibre_kanal != "ekran":
                u = self.istek("Runtime.evaluate", {"expression": IBRE_JS + ";window.__oaTuvalOku(" + json.dumps(bolge) + ")",
                                                     "returnByValue": True})
                o = (u.get("result") or {}).get("value")
                if o and o.get("ok"):
                    return True
                if self._ibre_kanal == "tuval":
                    return False
            if not getattr(self, "_yokla_yayin", False):
                self.yayin_ac()
                self._yokla_yayin = True
                self._yokla_no = self._kare_no
            k = self.yeni_kare(self._yokla_no, 0.02)
            if not k:
                return False
            self._yokla_no = k[3]
            self._yokla_son = k[0]
            if not hasattr(self, "_yokla_kareler"):
                self._yokla_kareler = []
            self._yokla_kareler = (self._yokla_kareler + [(time.monotonic(), k[0])])[-16:]
            u = self.istek("Runtime.evaluate", {"expression": IBRE_JS + ";window.__oaKareAnaliz('data:image/jpeg;base64," + k[0] + "',"
                                                 + json.dumps(bolge) + "," + str(self._yayin_boyut[0]) + ")",
                                                 "awaitPromise": True, "returnByValue": True})
            return bool(((u.get("result") or {}).get("value") or {}).get("ok"))

    def cubuk_tani(self, klasor: str) -> str:
        """Çubuk görülmediğinde: programın baktığı bölgeyi ve tam ekranı kaydet."""
        import base64
        os.makedirs(klasor, exist_ok=True)
        ad = time.strftime("%H%M%S")
        bolge = getattr(self, "_yokla_bolge", None) or {}
        jpg = getattr(self, "_yokla_son", None)
        gen = self._yayin_boyut[0]
        if not jpg:
            kare = self.tek_kare(1.0)
            if kare:
                jpg, gen = kare
        bilgi = {"bolge": bolge, "kanal": self._ibre_kanal, "yayin_boyut": self._yayin_boyut,
                 "gl_hata": getattr(self, "_gl_hata", None)}
        try:
            v = self.istek("Runtime.evaluate", {"expression": "JSON.stringify({gorunurluk: document.visibilityState, odak: document.hasFocus(), "
                                                 "dongu_kare: window.__oaGL ? (window.__oaGL.sayac || 0) : -1, "
                                                 "son: window.__oaGL ? window.__oaGL.son : null})", "returnByValue": True})
            bilgi["cizim"] = json.loads(v["result"]["value"])
        except Exception as e:
            bilgi["cizim_hata"] = repr(e)
        try:
            v = self.istek("Runtime.evaluate", {"expression": "JSON.stringify({W: innerWidth, H: innerHeight, dpr: devicePixelRatio})",
                                                 "returnByValue": True})
            bilgi["sayfa"] = json.loads(v["result"]["value"])
            if bolge:
                u = self.istek("Runtime.evaluate", {"expression": IBRE_JS + ";JSON.stringify(window.__oaTuvalOku(" + json.dumps(bolge) + "))",
                                                     "returnByValue": True})
                bilgi["katman_sonuc"] = (u.get("result") or {}).get("value")
        except Exception as e:
            bilgi["hata"] = repr(e)
        # çubuğun yerindeki sayfa öğeleri (çubuk sayfanın bir parçası mı?)
        try:
            if bolge:
                js = """(() => { const b = %s, out = [];
                  for (const fy of [0.55, 0.65, 0.75, 0.85]) for (const fx of [0.3, 0.5, 0.7]) {
                    const x = b.x + b.width * fx, y = b.y + b.height * fy;
                    out.push({x: Math.round(x), y: Math.round(y), ogeler: document.elementsFromPoint(x, y).slice(0, 5).map(e => {
                      const r = e.getBoundingClientRect(), st = getComputedStyle(e);
                      return {tag: e.tagName, sinif: String(e.className || '').slice(0, 60), w: Math.round(r.width), h: Math.round(r.height),
                              bg: st.backgroundColor, yazi: (e.innerText || '').trim().slice(0, 40)}; })}); }
                  return JSON.stringify(out); })()""" % json.dumps(bolge)
                u = self.istek("Runtime.evaluate", {"expression": js, "returnByValue": True})
                bilgi["sayfa_ogeleri"] = json.loads((u.get("result") or {}).get("value") or "[]")
        except Exception as e:
            bilgi["oge_hata"] = repr(e)
        # 4'ten sonra bakılan kareler (çubuk açıkken görülmüş olmalı)
        kareler = list(getattr(self, "_yokla_kareler", []))
        bilgi["kare_sayisi"] = len(kareler)
        if kareler:
            t0 = kareler[0][0]
            bilgi["kare_zamanlari"] = [round(t - t0, 3) for t, _ in kareler]
            for i, (t, kjpg) in enumerate(kareler):
                try:
                    if bolge:
                        png = self.kirp_png(kjpg, bolge, gen)
                        if png:
                            with open(os.path.join(klasor, f"gorulmedi_{ad}_kare{i:02d}.png"), "wb") as f:
                                f.write(png)
                except Exception:
                    pass
        with open(os.path.join(klasor, f"gorulmedi_{ad}.json"), "w", encoding="utf-8") as f:
            json.dump(bilgi, f, ensure_ascii=False, indent=1)
        if jpg:
            with open(os.path.join(klasor, f"gorulmedi_{ad}_ekran.jpg"), "wb") as f:
                f.write(base64.b64decode(jpg))
            if bolge:
                png = self.kirp_png(jpg, bolge, gen)
                if png:
                    with open(os.path.join(klasor, f"gorulmedi_{ad}_bolge.png"), "wb") as f:
                        f.write(png)
        return ad

    def cubuk_istat(self) -> dict:
        try:
            v = self.istek("Runtime.evaluate", {"expression": "JSON.stringify(window.__oaGL ? (window.__oaGL.istat || {}) : null)",
                                                 "returnByValue": True})
            return json.loads(v["result"]["value"]) or {"yok": True}
        except Exception as e:
            return {"hata": repr(e)}

    def cubuk_yokla_bitir(self) -> None:
        self._yokla_kareler = []
        with self._kilit:
            try:
                self.istek("Runtime.evaluate", {"expression": "window.__oaGL && (window.__oaGL.aktif = 0)", "returnByValue": True})
            except Exception:
                pass
            if getattr(self, "_yokla_yayin", False):
                self._yokla_yayin = False
                self.yayin_kapat()
            self._yokla_bolge = None

    def ibre_piksel_bas(self, tus: str, bekle: float = 1.5, tani_klasor: str = "") -> dict:
        """Çubuğu ekran görüntüsünden izler: önce `bekle` sn içinde çubuğun çıkmasını bekler,
        sonra ibre yeşile girerken (hızına göre önceden) tuşa basar. Bağlantı tutulur.
        tani_klasor verilirse her görüntü ve bulunan değerler oraya kaydedilir."""
        import base64
        gunluk = []
        if tani_klasor:
            os.makedirs(tani_klasor, exist_ok=True)

        cikis = 0.0

        def kaydet(sonuc):
            sonuc["cikis"] = cikis
            if yayin:
                self.yayin_kapat()
            if sonuc.get("gorundu") and kanal:
                self._ibre_kanal = kanal
            sonuc["kanal"] = kanal
            if tani_klasor:
                try:
                    with open(os.path.join(tani_klasor, "gunluk.json"), "w", encoding="utf-8") as f:
                        json.dump({"bolge": bolge, "sonuc": sonuc, "kareler": gunluk}, f, ensure_ascii=False, indent=1)
                except Exception:
                    pass
            return sonuc

        with self._kilit:
            b = self.istek("Runtime.evaluate", {"expression": IBRE_JS + ";JSON.stringify(window.__oaCubukBolge())",
                                                 "returnByValue": True})
            bolge = json.loads(b["result"]["value"])
            if self._ibre_kanal == "dom":
                u = self.istek("Runtime.evaluate", {"expression": IBRE_JS + ";window.__oaIbreBekle(15)",
                                                     "awaitPromise": True, "returnByValue": True})
                o = (u.get("result") or {}).get("value") or {}
                if o.get("ok"):
                    self.tus(tus, True)
                    time.sleep(0.03)
                    self.tus(tus, False)
                o.update({"gorundu": True, "kanal": "dom", "ok": bool(o.get("ok"))})
                return o
            if self._ibre_kanal == "gl":
                # çizim döngüsünden okuyan yol: sayfa içinde bekle, ibre yeşile girerken dön, hemen bas
                self.istek("Runtime.evaluate", {"expression": IBRE_JS + ";window.__oaGLIzle(" + json.dumps(bolge) + ", 5000)",
                                                "returnByValue": True})
                u = self.istek("Runtime.evaluate", {"expression": IBRE_JS + ";window.__oaGLBekle(15)",
                                                     "awaitPromise": True, "returnByValue": True})
                o = (u.get("result") or {}).get("value") or {}
                if o.get("ok"):
                    self.tus(tus, True)
                    time.sleep(0.03)
                    self.tus(tus, False)
                self.istek("Runtime.evaluate", {"expression": "window.__oaGL && (window.__oaGL.aktif = 0)", "returnByValue": True})
                return {"ok": bool(o.get("ok")), "gorundu": True, "kanal": "gl", "neden": o.get("neden")}
            bolge["scale"] = 1
            bas = time.monotonic()
            son = None
            ornek = []
            gorundu = False

            def x_esit(o_, s_):
                return abs(o_.get("x", -1) - s_[0]) < 0.5
            kanal = self._ibre_kanal       # "tuval" | "ekran" | None (henüz bilinmiyor)
            yayin = False
            kare_no = self._kare_no
            gb = self.istek("Runtime.evaluate", {"expression": "JSON.stringify([innerWidth, innerHeight])", "returnByValue": True})
            gen_, boy_ = json.loads(gb["result"]["value"])
            while True:
                simdi = time.monotonic()
                if (not gorundu and simdi - bas > bekle) or simdi - bas > bekle + 5.0:
                    return kaydet({"ok": False, "gorundu": gorundu})
                t0c = time.monotonic()
                o, g = None, {}
                # 1) ekran görüntüsü almadan çizim katmanını oku (pencere hiç etkilenmez, çok hızlı)
                if kanal != "ekran":
                    u = self.istek("Runtime.evaluate", {"expression": IBRE_JS + ";window.__oaTuvalOku(" + json.dumps(bolge) + ")",
                                                         "returnByValue": True})
                    o = (u.get("result") or {}).get("value")
                    t_cekim = time.monotonic()
                    if o and o.get("ok"):
                        kanal = "tuval"
                    elif kanal == "tuval":
                        o = o or {}
                    else:
                        o = None
                # 2) olmazsa ekran görüntüsü (captureBeyondViewport kapalı: açıkken Chrome sayfayı geçici
                #    olarak bu bölge boyutuna küçültüyor, oyun penceresi sol üstte küçük bir kutu gibi görünüyordu)
                if o is None:
                    # ekran yayını: Chrome'un çizdiği kareler sayfaya dokunmadan gelir
                    # (bölge ekran görüntüsü sayfayı geçici olarak yeniden boyutlandırıp beyaz ekran yapıyordu)
                    if not yayin:
                        self.yayin_ac()
                        gen_ = self._yayin_boyut[0] or gen_
                        yayin = True
                    k = self.yeni_kare(kare_no, 0.3)
                    if not k:
                        continue
                    veri, ust, alindi, kare_no = k
                    g = {"data": veri}
                    ts = ust.get("timestamp")
                    t_cekim = (time.monotonic() - (time.time() - ts)) if ts else alindi
                    u = self.istek("Runtime.evaluate", {"expression": IBRE_JS + ";window.__oaKareAnaliz('data:image/jpeg;base64," + veri + "'," + json.dumps(bolge) + "," + str(gen_) + ")",
                                                         "awaitPromise": True, "returnByValue": True})
                    o = (u.get("result") or {}).get("value") or {}
                    if o.get("ok") and kanal is None:
                        kanal = "ekran"
                if tani_klasor and len(gunluk) < 60:
                    sira = len(gunluk)
                    if g.get("data"):
                        try:
                            with open(os.path.join(tani_klasor, "kare_%02d.jpg" % sira), "wb") as f:
                                f.write(base64.b64decode(g.get("data", "")))
                        except Exception:
                            pass
                    gunluk.append({"sira": sira, "t": round(t_cekim - bas, 3), "cekim_sn": round(t_cekim - t0c, 3),
                                   "analiz_sn": round(time.monotonic() - t_cekim, 3), "kanal": kanal, "bulunan": o})
                if not o.get("ok"):
                    if gorundu and son and time.monotonic() - son[1] > 0.6:
                        return kaydet({"ok": False, "gorundu": True})      # çubuk kapandı
                    continue
                if not gorundu and "yu" in o:
                    # çubuk bulundu: bundan sonra yalnızca çubuğun kendi şeridini çek (çok daha hızlı)
                    ust = bolge["y"] + o["yu"] - 12
                    bolge = dict(bolge, y=ust, height=(o["ya"] - o["yu"]) + 24)
                    ornek = []
                if not gorundu:
                    cikis = time.monotonic() - bas
                gorundu = True
                x, yl, yr = o["x"], o["yl"], o["yr"]
                # görüntünün ait olduğu an (ölçümle bulundu):
                #  ekran görüntüsü → isteğin döndüğü an; katman okuma → isteğin başı (son çizilen kare)
                t_img = t_cekim
                if kanal == "tuval" and ornek and x_esit(o, ornek[-1]):
                    time.sleep(0.008)          # oyun henüz yeni kare çizmedi: aynı kareyi ikinci kez sayma
                    continue
                ornek.append((x, t_img))
                ornek = ornek[-4:]
                # ibre uçta geri döndüyse eski örnekleri at
                if len(ornek) >= 3:
                    d1 = ornek[-2][0] - ornek[-3][0]
                    d2 = ornek[-1][0] - ornek[-2][0]
                    if d1 * d2 < 0:
                        ornek = ornek[-2:]
                v = 0.0
                if len(ornek) >= 2:                  # en küçük kareler ile hız (px/sn)
                    mt = sum(t for _, t in ornek) / len(ornek)
                    mx = sum(xx for xx, _ in ornek) / len(ornek)
                    pay_ = sum((t - mt) ** 2 for _, t in ornek)
                    if pay_ > 0:
                        v = sum((t - mt) * (xx - mx) for xx, t in ornek) / pay_
                son = (x, t_cekim)
                orta, yari = (yl + yr) / 2, (yr - yl) / 2
                GEC = 0.01                           # tuşun oyuna ulaşması (bir sonraki kare)
                if kanal == "tuval":
                    GEC = -0.02                      # katmandaki kare tuştan bir kare önce çizilmiş oluyor (ölçümle)
                elif g.get("data") and kanal == "ekran":
                    GEC = 0.03                       # ekran yayını karesi gecikmeli gelir (ölçümle, ortalama)
                simdi_x = x + v * (time.monotonic() - t_img)
                if abs(simdi_x + v * GEC - orta) <= yari * 0.7:
                    self.tus(tus, True)
                    time.sleep(0.03)
                    self.tus(tus, False)
                    return kaydet({"ok": True, "gorundu": True, "x": x, "v": v, "simdi_x": simdi_x})
                # ibre yeşile doğru gidiyorsa varış anını hesapla, 0,35 sn içindeyse beklemeden zamanla
                # (en az 3 aynı yönde görüntü: iki görüntü arasında uçta geri dönüş olduysa hız yanlış çıkar)
                tutarli = len(ornek) >= 3 and (ornek[-1][0] - ornek[-2][0]) * (ornek[-2][0] - ornek[-3][0]) > 0
                if tutarli and abs(v) > 1 and (orta - simdi_x) / v > 0:
                    varis = (orta - simdi_x) / v - GEC
                    if varis < 0.35:
                        time.sleep(max(0.0, varis))
                        self.tus(tus, True)
                        time.sleep(0.03)
                        self.tus(tus, False)
                        return kaydet({"ok": True, "gorundu": True, "zamanli": True, "x": x, "v": v, "varis": varis})

    def ibre_bas(self, tus: str, gecikme_ms: float = 30.0) -> dict:
        """İbre yeşile girene kadar bekler ve hemen tuşa basar. Bağlantı baştan sona tutulur:
        yürüme gibi başka bir iş araya girip basışı geciktiremez."""
        with self._kilit:
            sonuc = self.ibre_bekle(gecikme_ms)
            if sonuc.get("ok"):
                self.tus(tus, True)
                time.sleep(0.03)
                self.tus(tus, False)
            return sonuc

    def ibre_bekle(self, gecikme_ms: float = 30.0) -> dict:
        """İbre yeşile girene kadar sayfada bekler (en çok 5 sn)."""
        r = self.istek("Runtime.evaluate", {"expression": IBRE_JS + ";window.__oaIbreBekle(%f)" % gecikme_ms,
                                             "awaitPromise": True, "returnByValue": True})
        try:
            return r["result"]["value"] or {}
        except (KeyError, TypeError):
            return {}

    def one_getir(self) -> bool:
        """Oyun penceresini öne getirir: küçültülmüşse açar, oyun sekmesini seçer, Windows'ta diğer pencerelerin üstüne alır."""
        try:
            w = self.istek("Browser.getWindowForTarget", {"targetId": self.hedef_id} if self.hedef_id else {})
            if w.get("windowId"):
                b = self.istek("Browser.getWindowBounds", {"windowId": w["windowId"]}).get("bounds", {})
                if b.get("windowState") == "minimized":
                    self.istek("Browser.setWindowBounds", {"windowId": w["windowId"], "bounds": {"windowState": "normal"}})
            self.istek("Page.bringToFront", {})
            u = self.istek("Runtime.evaluate", {"expression": "document.title", "returnByValue": True})
            self.baslik = (u.get("result") or {}).get("value") or self.baslik
        except Exception:
            pass
        return pencere_one_getir(self.baslik)

    def hud_oku(self) -> dict:
        r = self.istek("Runtime.evaluate", {"expression": IBRE_JS + ";" + HUD_JS, "returnByValue": True})
        try:
            return json.loads(r["result"]["value"])
        except (KeyError, TypeError, ValueError):
            return {}

    def tikla(self, x: float, y: float) -> None:
        """Sayfada (x, y) noktasına gerçek fare tıklaması (arka planda da çalışır)."""
        for tur in ("mouseMoved", "mousePressed", "mouseReleased"):
            p = {"type": tur, "x": x, "y": y, "button": "left", "clickCount": 1}
            if tur == "mouseMoved":
                p = {"type": tur, "x": x, "y": y}
            self.istek("Input.dispatchMouseEvent", p)
            time.sleep(0.03)

    def dirilis_bul(self, yer: str = "burada") -> dict:
        r = self.istek("Runtime.evaluate", {"expression": DIRIL_JS.replace("__YER__", "sehir" if yer == "sehir" else "burada"),
                                             "returnByValue": True})
        try:
            return json.loads(r["result"]["value"])
        except (KeyError, TypeError, ValueError):
            return {}

    def tus(self, ad: str, bas: bool) -> None:
        if ad == "Tab":
            p = {"key": "Tab", "code": "Tab", "windowsVirtualKeyCode": 9}
        elif ad == "Space":
            p = {"key": " ", "code": "Space", "windowsVirtualKeyCode": 32, "text": " "}
        elif ad.startswith("F") and ad[1:].isdigit():
            p = {"key": ad, "code": ad, "windowsVirtualKeyCode": 111 + int(ad[1:])}
        elif ad.isdigit():
            p = {"key": ad, "code": "Digit" + ad, "windowsVirtualKeyCode": ord(ad), "text": ad}
        else:
            p = {"key": ad, "code": "Key" + ad.upper(), "windowsVirtualKeyCode": ord(ad.upper()), "text": ad}
        p["type"] = "keyDown" if bas else "keyUp"
        (self.basili.add if bas else self.basili.discard)(p["code"])
        if not bas:
            p.pop("text", None)
        self.istek("Input.dispatchKeyEvent", p)

    def kapat(self) -> None:
        try:
            if self.ws:
                self.ws.close()
        except Exception:
            pass
        self.ws = None


# Mini haritadan konum takibi. Sayfaya bir kez yüklenir (window.__oaNav), sonra her çağrıda konumu verir.
# Mini harita karakterle birlikte kayar (ok ortada sabit, harita yönü dönmez). İki görüntü arasındaki kayma
# ölçülerek konum bulunur; kayıtta saklanan harita parçalarıyla karşılaştırılarak kayma (sapma) düzeltilir.
NAV_JS = r"""
if (!window.__oaNav || window.__oaNavSurum !== '__SURUM__') { window.__oaNavSurum = '__SURUM__'; window.__oaNav = (() => {
  const N = 75;
  let off = document.createElement('canvas'); off.width = N; off.height = N;
  let cx = off.getContext('2d', {willReadFrequently: true});
  // kilitli tuval çizilince yardımcı tuval de kalıcı kilitlenir: ekran görüntüsü için temiz bir tane
  const temizTuval = () => { off = document.createElement('canvas'); off.width = N; off.height = N;
    cx = off.getContext('2d', {willReadFrequently: true}); };
  const bul = () => {
    for (const c of document.querySelectorAll('canvas')) {
      const r = c.getBoundingClientRect();
      if (r.width > 80 && r.width < 400 && Math.abs(r.width - r.height) < 4 && r.top < innerHeight * 0.3 && r.left > innerWidth * 0.6) return c;
    }
    return null;
  };
  // Kaynak: mini harita tuvali. Tuval başka sunucudan resim içerdiği için okunamıyorsa (güvenlik kilidi)
  // Python tarafı ekran görüntüsünü verir (S.resim); o zaman elmas çerçevenin dışı ve kenarı yok sayılır.
  const kare = () => {
    const c = bul(); if (!c && !S.resim) return null;
    cx.clearRect(0, 0, N, N);
    let d;
    try {
      cx.drawImage(S.resim || c, 0, 0, N, N);
      d = cx.getImageData(0, 0, N, N).data;
    } catch (e) { S.kilitli = true; temizTuval(); return null; }
    const g = new Uint8Array(N * N), m = new Uint8Array(N * N);
    for (let i = 0; i < N * N; i++) {
      const r = d[4 * i], gg = d[4 * i + 1], b = d[4 * i + 2], x = i % N, y = (i / N) | 0, dx = x - N / 2, dy = y - N / 2;
      g[i] = Math.min(255, 0.3 * r + 0.59 * gg + 0.11 * b);
      const turuncu = r > 160 && r - gg > 50 && r - b > 50;     // canavar noktaları, menzil çemberi
      const beyaz = r > 190 && gg > 190 && b > 190;              // ok
      const disari = S.resim && Math.abs(dx) + Math.abs(dy) > N * 0.40;     // elmas çerçeve ve dışı
      m[i] = (dx * dx + dy * dy < 49 || turuncu || beyaz || disari || d[4 * i + 3] < 200) ? 0 : 1;
    }
    return {g, m};
  };
  const sad = (A, B, sx, sy) => {        // A(x,y) ile B(x+sx, y+sy) farkı
    let s = 0, n = 0;
    for (let y = 3; y < N - 3; y++) { const y2 = y + sy; if (y2 < 3 || y2 >= N - 3) continue;
      for (let x = 3; x < N - 3; x++) { const x2 = x + sx; if (x2 < 3 || x2 >= N - 3) continue;
        const i = y * N + x, j = y2 * N + x2; if (!A.m[i] || !B.m[j]) continue; s += Math.abs(A.g[i] - B.g[j]); n++; } }
    return n > 500 ? s / n : 1e9;
  };
  const eslestir = (A, B, mx, my, R) => {
    let en = 1e9, bx = mx, by = my; const t = {};
    for (let sy = my - R; sy <= my + R; sy++) for (let sx = mx - R; sx <= mx + R; sx++) {
      const v = sad(A, B, sx, sy); t[sx + ',' + sy] = v; if (v < en) { en = v; bx = sx; by = sy; } }
    const f = (x, y) => t[x + ',' + y]; let ox = 0, oy = 0;
    const l = f(bx - 1, by), r = f(bx + 1, by), u = f(bx, by - 1), a = f(bx, by + 1);
    if (l !== undefined && r !== undefined && l < 1e8 && r < 1e8) { const k = l - 2 * en + r; if (k > 0) ox = Math.max(-0.5, Math.min(0.5, 0.5 * (l - r) / k)); }
    if (u !== undefined && a !== undefined && u < 1e8 && a < 1e8) { const k = u - 2 * en + a; if (k > 0) oy = Math.max(-0.5, Math.min(0.5, 0.5 * (u - a) / k)); }
    return {x: bx + ox, y: by + oy, hata: en};
  };
  const b64 = a => { let s = ''; for (let i = 0; i < a.length; i++) s += String.fromCharCode(a[i]); return btoa(s); };
  const ac = s => { const b = atob(s), a = new Uint8Array(b.length); for (let i = 0; i < b.length; i++) a[i] = b.charCodeAt(i); return a; };
  const S = {ref: null, rx: 0, ry: 0, x: 0, y: 0, kareler: [], son: 0, resim: null, kilitli: false};
  return {
    durum() { const c = bul(); if (!c) return {bulundu: false};
      const r = c.getBoundingClientRect(); kare(); return {bulundu: true, kilitli: S.kilitli, rect: [r.left, r.top, r.width, r.height]}; },
    // ekran görüntüsünü (data: adresi) kaynak olarak yükle
    resimYukle(url) { return new Promise(res => { const im = new Image(); im.onload = () => { S.resim = im; res(true); };
      im.onerror = () => res(false); im.src = url; }); },
    sifirla() { S.ref = kare(); S.rx = S.ry = S.x = S.y = 0; return !!S.ref; },
    // kayma ölç → konum; kayıtlı harita parçası varsa ona göre düzelt
    guncelle() {
      const K = kare(); if (!K) return {ok: false};
      if (!S.ref) { S.ref = K; S.rx = S.x; S.ry = S.y; return {ok: true, x: S.x, y: S.y}; }
      const e = eslestir(S.ref, K, 0, 0, 9);
      S.sonhata = e.hata;
      if (e.hata > 60) return {ok: true, x: S.x, y: S.y, zayif: true, hata: e.hata};
      S.x = S.rx - e.x; S.y = S.ry - e.y;
      let duz = false;
      if (S.kareler.length && performance.now() - S.son > 400) {
        S.son = performance.now();
        let en = null, ed = 1e9;
        for (const k of S.kareler) { const d = Math.hypot(k.x - S.x, k.y - S.y); if (d < ed) { ed = d; en = k; } }
        if (en && ed < 12) {
          const b = eslestir(en.A, K, Math.round(en.x - S.x), Math.round(en.y - S.y), 3);
          if (b.hata < 35) { S.x = en.x - b.x; S.y = en.y - b.y; duz = true; S.ref = K; S.rx = S.x; S.ry = S.y; }
        }
      }
      if (!duz && Math.hypot(e.x, e.y) > 5) { S.ref = K; S.rx = S.x; S.ry = S.y; }
      return {ok: true, x: S.x, y: S.y, duz, hata: e.hata};
    },
    kare_al() { const K = kare(); return K ? {x: S.x, y: S.y, g: b64(K.g), m: b64(K.m)} : null; },
    // tanı: mini haritadan okunan görüntü ve istatistik
    tani() {
      const c = bul(); if (!c) return {bulundu: false};
      const K = kare(); const r = c.getBoundingClientRect();
      if (!K) return {bulundu: true, okundu: false, kilitli: S.kilitli, ekran: [r.left, r.top, r.width, r.height]};
      let gorunur = 0, toplam = 0, enk = 255, enb = 0;
      if (K) for (let i = 0; i < N * N; i++) { gorunur += K.m[i]; toplam += K.g[i]; enk = Math.min(enk, K.g[i]); enb = Math.max(enb, K.g[i]); }
      let tur = '?'; try { tur = c.getContext('2d') ? '2d' : 'diğer'; } catch (e) { tur = 'hata'; }
      return {bulundu: true, w: c.width, h: c.height, ekran: [r.left, r.top, r.width, r.height], tur,
              okundu: !!K, gorunur_oran: K ? gorunur / (N * N) : 0, ort: K ? toplam / (N * N) : 0, enk, enb,
              cizim: off.toDataURL('image/png'), konum: [S.x, S.y], parca: S.kareler.length};
    },
    yukle(liste) { S.kareler = liste.map(k => ({x: k.x, y: k.y, A: {g: ac(k.g), m: ac(k.m)}})); return S.kareler.length; },
    // kayıtlı parçalar arasında en iyi eşleşmeyi bulup konumu oradan başlat
    konumla() {
      const K = kare(); if (!K || !S.kareler.length) return {ok: false};
      let en = null;
      for (const k of S.kareler) { const b = eslestir(k.A, K, 0, 0, 10); if (!en || b.hata < en.b.hata) en = {k, b}; }
      if (!en || en.b.hata > 40) return {ok: false, hata: en ? en.b.hata : -1};
      S.x = en.k.x - en.b.x; S.y = en.k.y - en.b.y; S.ref = K; S.rx = S.x; S.ry = S.y;
      return {ok: true, x: S.x, y: S.y, hata: en.b.hata};
    },
  };
})(); }
""".replace("__SURUM__", SURUM)


class Navigasyon:
    """Mini harita ile konum, rota kaydı (nokta nokta) ve rotaya göre yön tuşu seçimi."""
    YONLER = {("w",): None, ("s",): None, ("a",): None, ("d",): None,
              ("w", "a"): None, ("w", "d"): None, ("s", "a"): None, ("s", "d"): None}

    def __init__(self, gonderici):
        self.g = gonderici
        self.resimle = None     # None: henüz bilinmiyor · True: ekran görüntüsünden oku
        self.rect = None

    def _hazirla(self) -> None:
        """Tuval okunamıyorsa (kilitli), mini haritanın ekran görüntüsünü alıp kaynak yap."""
        if self.resimle is None:
            d = self._cagir("window.__oaNav.durum()") or {}
            self.resimle = bool(d.get("kilitli"))
            self.rect = d.get("rect")
        if self.resimle and self.rect:
            # ekran yayını açık kalır; her seferinde en son kareden mini harita kırpılır
            if not getattr(self, "_yayin_acik", False):
                self.g.yayin_ac()
                self._yayin_acik = True
                self._son_no = 0
            k = self.g.yeni_kare(self._son_no, 0.3)
            if not k:
                return
            self._son_no = k[3]
            x, y, w, h = self.rect
            png = self.g.kirp_png(k[0], {"x": x, "y": y, "width": w, "height": h}, self.g._yayin_boyut[0])
            if png:
                import base64
                url = "data:image/png;base64," + base64.b64encode(png).decode()
                self.g.istek("Runtime.evaluate", {"expression": NAV_JS + ";window.__oaNav.resimYukle(" + json.dumps(url) + ")",
                                                  "awaitPromise": True, "returnByValue": True})

    def _cagir(self, ifade: str):
        r = self.g.istek("Runtime.evaluate", {"expression": NAV_JS + ";JSON.stringify(" + ifade + ")",
                                               "returnByValue": True})
        try:
            return json.loads(r["result"]["value"])
        except (KeyError, TypeError, ValueError):
            return None

    def sifirla(self) -> bool:
        self._hazirla()
        return bool(self._cagir("window.__oaNav.sifirla()"))

    def konum(self):
        self._hazirla()
        k = self._cagir("window.__oaNav.guncelle()")
        self.son = k or {}
        return (k["x"], k["y"]) if k and k.get("ok") else None

    def kare_al(self):
        self._hazirla()
        return self._cagir("window.__oaNav.kare_al()")

    def yukle(self, kareler: list) -> int:
        return self._cagir("window.__oaNav.yukle(" + json.dumps(kareler) + ")") or 0

    def konumla(self):
        self._hazirla()
        k = self._cagir("window.__oaNav.konumla()")
        return (k["x"], k["y"]) if k and k.get("ok") else None


def yon_sec(vektor: dict, dx: float, dy: float):
    """İstenen harita yönüne (dx, dy) en iyi giden tuş birleşimi. vektor: {"w": [x, y], ...} (sn başına px)."""
    import math
    boy = math.hypot(dx, dy)
    if boy < 1e-6:
        return None
    en, ed = None, -2.0
    for tuslar in Navigasyon.YONLER:
        vx = sum(vektor[t][0] for t in tuslar)
        vy = sum(vektor[t][1] for t in tuslar)
        vb = math.hypot(vx, vy)
        if vb < 1e-6:
            continue
        cos = (vx * dx + vy * dy) / (vb * boy)
        if cos > ed:
            ed, en = cos, tuslar
    return en


class OtoAtak:
    def __init__(self):
        self.ayar = ayar_yukle()
        self.klavye = keyboard.Controller()
        self.calisiyor = False
        self.kapat = False
        self._kopuk = False              # tarayıcı bağlantısı koptu: döngü yeniden bağlanır
        self.balik = {"tutulan": {}, "kacan": 0}     # bu açılıştan beri
        self._balik_faz = ""
        self._balik_sonraki = 0.0
        self._balik_son_sonuc = ""
        self._balik_sonuc_t = 0.0
        self._balik_yok_t = 0.0
        self._balik_yok_yazildi = False
        self._balik_engel_yazildi = False
        self.bahce = {"toplanan": {}}
        self.kule = {"azrail": 0, "karademir": 0, "deryahan": 0, "yalazhan": 0, "ayazhan": 0, "kumhan": 0}
        self._buz_aday, self._buz_var_t = None, 0.0
        self._hazir_an = {}
        self._magara_sayildi = False
        self._magara_ac_t = 0.0
        self._magara_cik_t = 0.0
        self._magara_i = None
        self._magara_slot = None
        self._koy_harita = None
        self._giris_deneme = None
        self.sinif = ""                       # hunter: okçu
        self.karakter = ""                    # oyunda açık olan karakterin adı
        self._giris_yasak = {}
        self._mahzen_olum = 0                 # bu seferde Kadim Mahzen'de kaç kez ölündü
        self._uyari_no = 0
        self._takip_neden = ""
        self._okey_calisiyor = False
        self.okey_durum = ""
        self._uyari_t = 0.0
        self._ejder_son = None
        self._ejder_orta = None
        self._ejder_inis = None
        self._ejder_sayildi = False
        self._ejder_cik_t = 0.0
        self._ozel_hedef = False
        self._kacis_t = 0.0
        self._kart_t = 0.0
        self._kart_ilk = 0.0
        self._kacis_bekle = self._kacis_serbest = 0.0
        self._kacis_son = 0.0
        self._yuru_bas = 0.0
        self._isinlan_t = 0.0
        self._kule_bilgi_t = 0.0
        self._kule_orta_kat = 0
        self._kule_kes_kat = 0
        self._kule_kes_t = 0.0
        self._cik_kontrol_t = 0.0
        self._ht_zaman = 0.0
        self._bm_zaman = 0.0
        self._bm_son = None
        self._bm_dinle_t = 0.0
        self._bm_yazi = ""
        self._boss_vur = False
        self._ht_son = "yok"
        self._ht_uyari = 0.0
        self._cik_bas_t = 0.0
        self._kule_cikis_t = 0.0
        self._kule_ayril_t = 0.0
        self._atla_t = self._atla_son = 0.0                # Azrail atlanarak çıkış (son istek, son çıkış)
        self._azrail_bos_t = self._azrail_yaz_t = 0.0      # 10. katta Azrail'siz (boş) odada geçen süre
        self._oda_t, self._oda_son = 0.0, "yok"            # kulede hedef kendi odasında mı
        self._kule_orta_t = 0.0
        self._kule_koy_t = time.monotonic()
        self._kule_son_giris = ""
        self._kor_son = None
        self._kor_bilinen = {}
        self._kor_cik = -1
        self._kor_sayildi = False
        self._kor_orta = None
        self._kor_orta_t = 0.0
        self._kor_kipir = None
        self._kule_durum = ""
        self._kule_son_kat = 0
        self._kule_si_son = -1
        self._kule_iste_t = 0.0
        self._kule_gir_t = 0.0
        self._kule_azrail_sayildi = False
        self._bahce_durum = ""
        self._bahce_hedef = None
        self._bahce_hedef_t = 0.0
        self._bahce_atla = {}
        self._bahce_iste_t = 0.0
        self._bahce_kanca = False
        self._bahce_son_uyari = ""
        self._xp_son = None
        self._rapor, self._rapor_t, self._rapor_son, self._rapor_ilk = None, 0.0, {}, True
        self.ozet = {"tp": 0, "seviye": 0, "olum": 0, "sure": 0.0, "bas": 0.0, "oz": 0, "muc": 0}
        self._para_son = {}   # bu açılıştan beri
        self._kilit = threading.Lock()
        self._sonraki = {}
        self.son_tuslar = []
        self.basis_sayisi = 0
        self.arka = None
        self.hata = ""
        self.bilgi = ""           # can / hedef özeti (pencerede gösterilir)
        self.mesajlar = []        # mesaj kutusu satırları
        self.mesaj_no = 0         # şimdiye kadar eklenen satır sayısı
        self._bitis = 0.0
        self._hud = {}
        self._hud_zaman = 0.0
        self._hud_ok = False
        self._hareket_sifirla = True
        self._tekrar = {}                # beceri → (tuş, [tekrar zamanları])
        self.yuruyor = False             # yürüme tuşları basılıyken True
        self._son_beceri = ""            # en son basılan beceri tuşu (ibreli çubuğu o açar)
        self._ibre_ara = self._ibre_an = 0.0      # çubuk beklenen son an / yeşilin ortasına denk gelen an
        self._kure_hedef, self._kure_t, self._kure_yasak, self._kure_yolda = None, 0.0, {}, False
        self._es_istenen, self._es_bas = "", 0.0
        self._es_kat, self._es_il, self._es_yer, self._es_davet_kim = False, None, None, ""
        self._es_id, self._es_davet, self._es_grup_t, self._es_say, self._es_yak = None, 0.0, 0.0, 0, False
        self._es_bek, self._es_vaz, self._es_yaz_t = 0.0, False, 0.0
        self._es_dur, self._es_sav, self._es_dur_t, self._es_cik_t, self._oto_kapat_t = False, False, 0.0, 0.0, 0.0
        self._yum_t, self._yum_say = 0.0, 0
        self._cekil_bas, self._cekil_t, self._cekil_ara = 0.0, 0.0, 0.0
        self._bg, self._bg_son, self._bg_t, self._bg_iste, self._bg_yasak = None, None, 0.0, 0.0, {}      # kendisi boss'a gitme
        self._bg_zor = {}
        self._gorev_t, self._gorev_npc, self._gorev_kes, self._gorev_yasak = 0.0, None, None, {}
        self._sandik_t = self._at_t = 0.0
        self._muhur_gun, self._sandik_evo = None, None
        self._zg, self._zg_gan, self._zg_t = None, [], 0.0
        self._run_eq = None
        self._at_yol = (0.0, -1)
        self._kg, self._kg_yasak = None, 0.0             # görev için Kadim Kule çıkışı (Kuleler modu geçici çalışır)
        self._gorev_tanim, self._gorev_tanim_t, self._gorev_yazildi = None, 0.0, set()
        self._tasarruf = self._kolay = False              # öz koruması: az iksir isteyen yerde kasılıyor / bir alt haritada
        self._oz_t = 0.0
        self._ibre_izle = 0.0            # bu zamana kadar çubuğu ekran görüntüsünden izle
        self._uyari_bekliyor = False      # kontrol penceresi açık: tuşa basmadan bekle
        self._uyari_gitti = None
        self._gorulmedi_tani = 2          # kendiliğinden tanı kaydı kapalı (yalnızca F5 ile)
        self._gorulmedi_ust_uste = 0     # üst üste görülmeyen çubuk sayısı
        self._ibre_kapali = False        # 3 kez görülmezse bu oturumda çubuk izlenmez
        self._ibre_isabet = 0
        self._ibre_tani_sayi = 2         # kendiliğinden tanı kaydı kapalı (yalnızca F5 ile)         # çubuk yazısı görülüp ibre bulunamazsa kendiliğinden tanı (en çok 2)
        self.kaydediyor = False          # rota kaydı (F6)
        self._kayit = []
        self._kayit_durum = ""
        self._kayit_t = 0.0

    def _oynat(self, s: float) -> float:
        r = float(self.ayar["rastgele"])
        return s * random.uniform(1 - r, 1 + r)

    def _pynput_tusu(self, ad: str):
        if ad == "Tab":
            return keyboard.Key.tab
        if ad == "Space":
            return keyboard.Key.space
        if ad.startswith("F") and ad[1:].isdigit():
            return getattr(keyboard.Key, ad.lower())
        return ad

    def _bas(self, ad: str) -> None:
        self.son_tuslar = (self.son_tuslar + [ad])[-8:]
        self.basis_sayisi += 1
        # basılı tutma: arka planda tuş olay olarak gider, ~2 kare yeter; ön planda (Windows klavyesi) daha uzun
        sure = random.uniform(0.035, 0.05) if self.arka is not None else random.uniform(0.06, 0.09)
        if self.arka is not None:
            try:
                self.arka.tus(ad, True)
                time.sleep(sure)
                self.arka.tus(ad, False)
            except Exception:
                self._kopuk = True             # döngü yeniden bağlanmayı dener (hemen durmaz)
                return
        else:
            t = self._pynput_tusu(ad)
            self.klavye.press(t)
            time.sleep(sure)
            self.klavye.release(t)
        time.sleep(self._oynat(float(self.ayar["tus_arasi"])))

    def _tus_durum(self, ad: str, bas: bool) -> None:
        """Bir tuşu basılı tut / bırak (yürüme için)."""
        if self.arka is not None:
            self.arka.tus(ad, bas)
        else:
            t = self._pynput_tusu(ad)
            (self.klavye.press if bas else self.klavye.release)(t)


    def _yuru(self, tuslar, sn: float) -> float:
        """Tuşları sn kadar basılı tutar; gerçekten yürünen süreyi döndürür (durdurulursa daha az)."""
        bas = time.monotonic()
        self.yuruyor = True
        for t in tuslar:
            self._tus_durum(t, True)
        try:
            while time.monotonic() - bas < sn:
                if not self.calisiyor or self.kapat or not self._hareket_acik():
                    break
                time.sleep(0.03)
        finally:
            for t in tuslar:
                try:
                    self._tus_durum(t, False)
                except Exception:
                    pass
            self.yuruyor = False
        return time.monotonic() - bas

    # yön → (x, y) birim vektörü (çapraz yürüyüşte de hız aynı kabul edilir)
    VEKTOR = {("w",): (0, 1), ("s",): (0, -1), ("a",): (-1, 0), ("d",): (1, 0),
              ("w", "a"): (-0.7071, 0.7071), ("w", "d"): (0.7071, 0.7071),
              ("s", "a"): (-0.7071, -0.7071), ("s", "d"): (0.7071, -0.7071)}

    # ---- rota kaydı (F6) ----
    def kayit_degistir(self) -> None:
        if self.kaydediyor:
            self.kayit_bitir()
        else:
            if self.calisiyor:
                self.durdur()
            self._kayit = []
            self._kayit_durum = ""
            self._kayit_t = time.monotonic()
            self._nrota = None
            self.kaydediyor = True
            self.hata = ""
            if self.ayar.get("arka_plan"):
                threading.Thread(target=self._nav_kayit, daemon=True).start()

    def _nav_kayit(self) -> None:
        """Kayıt sırasında mini haritadan konumu izler: rota noktaları, harita parçaları, tuş→yön öğrenme."""
        import math
        g = ArkaPlanGonderici()
        try:
            g.baglan(str(self.ayar.get("sekme_ara", "")).strip())
            nav = Navigasyon(g)
            if not nav.sifirla():
                self.hata = "Mini harita bulunamadı: rota tuş süreleriyle kaydediliyor."
                return
            noktalar, kareler = [[0.0, 0.0]], []
            k0 = nav.kare_al()
            if k0:
                kareler.append(k0)
            topla = {t: [0.0, 0.0, 0.0] for t in "wasd"}     # tek tuşlu anlarda: dx, dy, süre
            onceki, ot = (0.0, 0.0), time.monotonic()
            while self.kaydediyor and not self.kapat:
                time.sleep(0.2)
                p = nav.konum()
                if p is None:
                    continue
                simdi = time.monotonic()
                tus = self._kayit_durum
                if len(tus) == 1 and simdi - ot < 0.5:
                    v = topla[tus]
                    v[0] += p[0] - onceki[0]; v[1] += p[1] - onceki[1]; v[2] += simdi - ot
                onceki, ot = p, simdi
                if math.dist(p, noktalar[-1]) >= 1.5:
                    noktalar.append([round(p[0], 2), round(p[1], 2)])
                if not kareler or min(math.dist(p, (k["x"], k["y"])) for k in kareler) > 4:
                    k = nav.kare_al()
                    if k:
                        kareler.append(k)
            vektor = {}
            for t, (dx, dy, sn) in topla.items():
                if sn > 0.3:
                    vektor[t] = [dx / sn, dy / sn]
            # eksik tuş: tersinden tahmin et (W ↔ S, A ↔ D)
            for t, ters in (("w", "s"), ("s", "w"), ("a", "d"), ("d", "a")):
                if t not in vektor and ters in vektor:
                    vektor[t] = [-vektor[ters][0], -vektor[ters][1]]
            self._nrota = {"noktalar": noktalar, "kareler": kareler, "vektor": vektor}
        except Exception as e:
            self.hata = "Mini harita kaydı yapılamadı (%s): rota tuş süreleriyle kaydedildi." % e.__class__.__name__
        finally:
            g.kapat()

    def kayit_tus(self, harf: str, bas: bool) -> None:
        """Oyuncunun gerçek W/A/S/D basışları (tuş tekrarları yok sayılır)."""
        if not self.kaydediyor:
            return
        yeni = set(self._kayit_durum)
        (yeni.add if bas else yeni.discard)(harf)
        yeni = "".join(sorted(yeni))
        if yeni == self._kayit_durum:
            return
        simdi = time.monotonic()
        self._kayit.append([self._kayit_durum, round(simdi - self._kayit_t, 3)])
        self._kayit_durum = yeni
        self._kayit_t = simdi

    def kayit_bitir(self) -> None:
        self.kaydediyor = False
        if self._kayit_durum:
            self._kayit.append([self._kayit_durum, round(time.monotonic() - self._kayit_t, 3)])
        k = [list(x) for x in self._kayit if x[1] > 0.02]
        while k and k[0][0] == "":        # baştaki ve sondaki bekleme atılır
            k.pop(0)
        while k and k[-1][0] == "":
            k.pop()
        if k:
            self.ayar["rota"] = k
            self.ayar["hareket_tur"] = "rota"
            ayar_kaydet(self.ayar)
            # mini harita rotası (kayıt iş parçacığı bitince yazılır)
            def yaz():
                for _ in range(30):
                    if self._nrota is not None:
                        break
                    time.sleep(0.1)
                try:
                    if self._nrota and len(self._nrota["noktalar"]) >= 2:
                        with open(ROTA_DOSYA, "w", encoding="utf-8") as f:
                            json.dump(self._nrota, f)
                    elif os.path.exists(ROTA_DOSYA):
                        os.remove(ROTA_DOSYA)          # eski haritalı rota yeni kayda uymaz
                except OSError:
                    pass
            threading.Thread(target=yaz, daemon=True).start()
        else:
            self.hata = "Rota boş: kayıt sırasında W/A/S/D ile yürümedin."

    def rota_ozet(self) -> str:
        k = self.ayar.get("rota") or []
        if not k:
            return "Kayıtlı rota yok"
        ek = " · haritalı" if os.path.exists(ROTA_DOSYA) else ""
        return "Rota: %d adım, %.1f sn%s" % (len(k), sum(x[1] for x in k), ek)

    def _nokta_rota_yuru(self) -> bool:
        """Mini harita konumuyla rotayı izler (yol takibi).
        - Yol bir çizgi olarak izlenir: karakter yol üzerinde biraz ilerideki noktayı hedefler (zikzak yok).
        - Tuşların haritadaki yönü yürürken sürekli ölçülüp güncellenir (kamera dönse de uyum sağlar).
        - Harita okunamıyor/eşleşme zayıfsa durur, körlemesine yürümez.
        - Beklenen hızın çok altında ilerliyorsa sırayla sağa, sola, geriye kaçıp yeniden dener.
        False: kullanılamadı (eski tuş süresi yöntemine geçilir)."""
        import math
        try:
            with open(ROTA_DOSYA, encoding="utf-8") as f:
                rota = json.load(f)
        except (OSError, ValueError):
            return False
        if self.arka is None or len(rota.get("noktalar", [])) < 2:
            return False
        nav = Navigasyon(self.arka)
        nav.yukle(rota.get("kareler", []))
        p = nav.konumla()
        if p is None:
            nav.sifirla()                     # kayıt (0, 0) noktasından başlamıştı
            p = (0.0, 0.0)
            self.bilgi = "Harita parçası tanınmadı: rotanın başında olduğun kabul edildi."
        vektor = {k: list(v) for k, v in (rota.get("vektor") or {}).items()}
        for t, ters in (("w", "s"), ("s", "w"), ("a", "d"), ("d", "a")):
            if t not in vektor and ters in vektor:
                vektor[t] = [-vektor[ters][0], -vektor[ters][1]]
        if len(vektor) < 4:
            for t in ("w", "d"):              # öğrenilmemiş tuşlar: kısa deneme yürüyüşü
                a0 = nav.konum() or p
                sure = self._yuru((t,), 0.8)
                b0 = nav.konum() or a0
                vektor[t] = [(b0[0] - a0[0]) / max(sure, 0.1), (b0[1] - a0[1]) / max(sure, 0.1)]
            vektor["s"] = [-vektor["w"][0], -vektor["w"][1]]
            vektor["a"] = [-vektor["d"][0], -vektor["d"][1]]
        hiz = max(0.3, sum(math.hypot(*v) for v in vektor.values()) / 4)    # px/sn

        # yol: ileri-geri ise ileri + geri dönüş tek halka; değilse noktalar halka
        pts = [tuple(x) for x in rota["noktalar"]]
        yol = pts + pts[-2:0:-1] if self.ayar.get("rota_ileri_geri", True) else pts
        n = len(yol)
        ileri = min(4.0, max(2.0, hiz * 1.2))         # ne kadar ileriyi hedefleyeceği (px)

        def en_yakin(p, bas, pencere):
            # yalnızca ileriye doğru ara: ileri-geri rotada gidiş ve dönüş aynı noktalardan geçer,
            # geriye bakarsa dönüş yolunun sonunu seçip başa takılır
            en, ei = 1e9, bas
            for k in range(0, pencere):
                j = (bas + k) % n
                d = math.dist(p, yol[j])
                if d < en:
                    en, ei = d, j
            return ei, en

        # başta: gidiş yolunda (ilk yarı) en yakın nokta
        i, _ = en_yakin(p, 0, len(pts))
        gunluk_yol = os.path.join(os.path.dirname(os.path.abspath(__file__)), "oto_atak_rota_gunluk.txt")
        try:
            gunluk = open(gunluk_yol, "w", encoding="utf-8")
            gunluk.write("v%s vektor=%s hiz=%.2f nokta=%d parca=%d baslangic=%s\n" % (
                SURUM, json.dumps({k: [round(x, 2) for x in v] for k, v in vektor.items()}), hiz, len(pts),
                len(rota.get("kareler", [])), p))
        except OSError:
            gunluk = None
        t_bas = time.monotonic()
        basili, bas_t = (), 0.0
        olcum = None                                   # (tuşlar, konum, zaman) hız ölçümü
        izle_p, izle_t = p, time.monotonic()           # takılma izleme
        kacis = 0
        zayif_sayac = 0

        def tus_ayarla(tuslar):
            nonlocal basili, bas_t, olcum
            tuslar = tuslar or ()
            if tuslar == basili:
                return
            for t in basili:
                if t not in tuslar:
                    self._tus_durum(t, False)
            for t in tuslar:
                if t not in basili:
                    self._tus_durum(t, True)
            basili, bas_t = tuslar, time.monotonic()
            olcum = (tuslar, None, 0.0)
            self.yuruyor = bool(tuslar)

        try:
            while self.calisiyor and self._hareket_acik() and not self.kapat:
                time.sleep(0.12)
                yeni = nav.konum()
                son = getattr(nav, "son", {}) or {}
                simdi = time.monotonic()
                # --- güven: harita okunamıyorsa dur
                if yeni is None or son.get("zayif"):
                    zayif_sayac += 1
                    if zayif_sayac >= 8:
                        tus_ayarla(())
                        self.bilgi = "Mini harita okunamıyor: yürüme durdu (saldırı devam ediyor)."
                    continue
                zayif_sayac = 0
                p = yeni

                # --- tuş yönlerini öğren (aynı tuşlar en az 0,4 sn basılıyken)
                if olcum and olcum[0] == basili and basili:
                    if olcum[1] is None:
                        olcum = (basili, p, simdi)
                    elif simdi - olcum[2] >= 0.4:
                        dt = simdi - olcum[2]
                        ox, oy = (p[0] - olcum[1][0]) / dt, (p[1] - olcum[1][1]) / dt
                        obs = math.hypot(ox, oy)
                        if obs > hiz * 0.5:          # gerçekten yürüdü (beceri/itilme anı değil)
                            tah = [sum(vektor[t][0] for t in basili), sum(vektor[t][1] for t in basili)]
                            hx, hy = (ox - tah[0]) / len(basili), (oy - tah[1]) / len(basili)
                            for t in basili:
                                vektor[t][0] += 0.15 * hx
                                vektor[t][1] += 0.15 * hy
                                ters = {"w": "s", "s": "w", "a": "d", "d": "a"}[t]
                                vektor[ters] = [-vektor[t][0], -vektor[t][1]]
                        olcum = (basili, p, simdi)

                # --- yol üzerinde ilerleme ve hedef nokta
                i, sapma = en_yakin(p, i, 25)
                j, kalan = i, ileri
                while kalan > 0:
                    k = (j + 1) % n
                    if not self.ayar.get("rota_ileri_geri", True) and k == 0 and j == n - 1:
                        pass                              # halka: sondan başa bağlanır
                    kalan -= math.dist(yol[j], yol[k])
                    j = k
                    if j == i:
                        break
                hedef = yol[j]
                dx, dy = hedef[0] - p[0], hedef[1] - p[1]

                # --- takılma: 1,5 sn'de beklenenin %30'undan az ilerleme
                if simdi - izle_t >= 1.5:
                    ilerleme = math.dist(p, izle_p)
                    if basili and ilerleme < hiz * 1.5 * 0.3 and not self._hud_bekleme():
                        kacis += 1
                        yan = [(-dy, dx), (dy, -dx), (-dx, -dy)][(kacis - 1) % 3]   # sol, sağ, geri
                        tus_ayarla(yon_sec(vektor, *yan))
                        bitis = time.monotonic() + 0.7
                        while time.monotonic() < bitis and self.calisiyor:
                            time.sleep(0.05)
                        tus_ayarla(())
                    else:
                        kacis = 0
                    izle_p, izle_t = nav.konum() or p, time.monotonic()
                    continue

                # --- yön seçimi (titremesin: yeni yön belirgin şekilde iyi değilse en az 0,3 sn koru)
                secim = yon_sec(vektor, dx, dy)
                if basili and secim != basili and time.monotonic() - bas_t < 0.3:
                    secim = basili
                elif basili and secim != basili:
                    def uyum(tt):
                        vx = sum(vektor[t][0] for t in tt); vy = sum(vektor[t][1] for t in tt)
                        return (vx * dx + vy * dy) / ((math.hypot(vx, vy) or 1) * (math.hypot(dx, dy) or 1))
                    if uyum(secim) < uyum(basili) + 0.08:
                        secim = basili
                tus_ayarla(secim)
                self.bilgi = "Rota: %d/%d · yoldan %.1f px uzakta" % (i + 1, n, sapma)
                if gunluk and simdi - t_bas < 600:
                    gunluk.write("%.1f p=(%.1f,%.1f) i=%d sapma=%.1f hedef=(%.1f,%.1f) tus=%s hata=%s duz=%s\n" % (
                        simdi - t_bas, p[0], p[1], i, sapma, hedef[0], hedef[1], "".join(basili),
                        round(son.get("hata", -1), 1) if isinstance(son.get("hata"), (int, float)) else "-", son.get("duz")))
        finally:
            for t in basili:
                try:
                    self._tus_durum(t, False)
                except Exception:
                    pass
            self.yuruyor = False
            if gunluk:
                gunluk.close()
        return True

    def _hud_bekleme(self) -> bool:
        """İbreli çubuk gibi karakteri bilerek durduran bir an mı?"""
        return bool(self._hud.get("ibre"))

    def _rota_yuru(self) -> None:
        for tuslar, sure in self._rota_sirasi():
            if not (self.calisiyor and self._hareket_acik()) or self.kapat:
                return
            if tuslar:
                self._yuru(tuple(tuslar), float(sure))
            else:
                son = time.monotonic() + float(sure)
                while time.monotonic() < son and self.calisiyor and not self.kapat:
                    time.sleep(0.03)
        son = time.monotonic() + self._oynat(float(self.ayar["hareket_bekle"]))
        while time.monotonic() < son and self.calisiyor and not self.kapat:
            time.sleep(0.05)

    def hareket_dongu(self) -> None:
        """Çember içinde gezinme. Konum, yürünen süreden tahmin edilir (birim: yürüme saniyesi).
        Her adımda bir öncekinden farklı bir yön seçilir; yalnızca çemberin içinde kalan yönler seçilebilir,
        kenara gelince merkeze doğru yürür. F7 ile durdurup başlatınca merkez sıfırlanmaz (karakter yerinde)."""
        x = y = 0.0
        onceki = None
        calisti = False
        while not self.kapat:
            if not (self.calisiyor and self._hareket_acik()):
                calisti = False
                time.sleep(0.1)
                continue
            if not calisti and self._hareket_sifirla:
                x = y = 0.0          # yeni başlatma: bulunduğu yer yeni merkez
                onceki = None
                self._hareket_sifirla = False
            calisti = True
            if self.ayar.get("hareket_tur") == "rota":
                if self.ayar.get("rota"):
                    try:
                        if not self._nokta_rota_yuru():
                            self._rota_yuru()
                    except Exception:
                        time.sleep(0.5)
                else:
                    time.sleep(0.2)
                continue
            try:
                R = max(0.3, float(self.ayar["hareket_sure"]))
                adaylar = []
                for yon, (vx, vy) in self.VEKTOR.items():
                    if yon == onceki:
                        continue
                    t = random.uniform(0.35, 0.8) * R
                    nx, ny = x + vx * t, y + vy * t
                    if (nx * nx + ny * ny) ** 0.5 <= R:
                        adaylar.append((yon, t))
                if adaylar:
                    yon, t = random.choice(adaylar)
                else:
                    # kenardayız: merkeze en çok yaklaştıran yön
                    yon = min(self.VEKTOR, key=lambda k: (x + self.VEKTOR[k][0]) ** 2 + (y + self.VEKTOR[k][1]) ** 2)
                    t = max(0.2, min((x * x + y * y) ** 0.5, R * 0.6))
                yurunen = self._yuru(yon, t)
                vx, vy = self.VEKTOR[yon]
                x += vx * yurunen
                y += vy * yurunen
                onceki = yon
                son = time.monotonic() + self._oynat(float(self.ayar["hareket_bekle"]))
                while time.monotonic() < son and self.calisiyor and not self.kapat:
                    time.sleep(0.05)
            except Exception:
                time.sleep(0.5)

    def baslat(self) -> bool:
        if getattr(self, "izinsiz", False):
            self.log("Oto Atak izni bitti: programı kapatıp yeniden açınca e-pin girebilirsin.")
            return False
        self.hata = ""
        self.bilgi = ""
        if self.arka is not None:
            self.arka.kapat()
            self.arka = None
        # Oyun OtoAtak_Tarayici.bat ile açıksa kutu işaretsiz olsa da arka plan moduna geç
        # (ön plan modunda tuşlar öndeki pencereye gider: başka programa yazı yazılır)
        g = ArkaPlanGonderici()
        try:
            ad = g.baglan(str(self.ayar.get("sekme_ara", "")).strip())
            self.arka = g
            self.son_tuslar = ["[" + ad[:30] + "]"]
            if not self.ayar.get("arka_plan"):
                self.ayar["arka_plan"] = True
                ayar_kaydet(self.ayar)
        except Exception as e:
            g.kapat()
            if self.ayar.get("arka_plan"):
                self.hata = "Tarayıcıya bağlanılamadı: önce OtoAtak_Tarayici.bat ile aç (%s)" % e.__class__.__name__
                self.log(self.hata)
                return False
        simdi = time.monotonic()
        with self._kilit:
            self._sonraki = {"hedef": simdi, "atak": simdi, "iksir": 0.0, "hedef_akilli": 0.0, "toplama": simdi}
            self._tekrar = {}
            for i, _ in enumerate(self.ayar["beceriler"]):
                self._sonraki[f"b{i}"] = simdi + 0.5 * i
            for i, _ in enumerate(self.ayar["guclendirmeler"]):
                self._sonraki[f"g{i}"] = simdi + 1.0 + i     # başta bir kez basılır
            dk = float(self.ayar.get("dur_dk", 0) or 0)
            self._bitis = simdi + dk * 60 if dk > 0 else 0.0
            self._hareket_sifirla = True     # F7'ye basılan yer çemberin merkezi
            self._xp_son = None              # elle oynanan sırada kazanılan TP sayılmasın
            self._para_son = {}
            self._kopuk = False
            self._yer_sifirla()
            self.ozet["bas"] = simdi
            self.calisiyor = True
        if self._rapor_ilk:
            self._rapor_ilk = False
            y = self.rapor_yazi()
            if y:
                self.log("Rapor: " + y.replace("\n", " · "))
        self.log("Başladı · %s modu%s." % ("ARKA PLAN" if self.arka is not None else "ÖN PLAN (tuşlar öndeki pencereye gider)",
                                            {"balik": " · BALIK TUTMA", "bahce": " · BAHÇE TOPLAMA", "kule": " · KULELER"}.get(self.ayar.get("mod"), "")))
        if self.ayar.get("mod") in ("balik", "bahce", "kule") and self.arka is None:
            self.log("Balık / bahçe yalnızca arka plan modunda çalışır: oyunu OtoAtak_Tarayici.bat ile aç.")
        self._balik_yok_t, self._balik_yok_yazildi, self._balik_sonraki = 0.0, False, 0.0
        self._bahce_kanca, self._bahce_son_uyari, self._bahce_atla, self._bahce_hedef = False, "", {}, None
        return True

    def log(self, t: str, rutin: bool = False) -> None:
        """Pencerenin mesaj kutusuna saatli satır ekler. Rutin olaylar (iksir, çubuk yakalandı vb.) yazılmaz;
        kutuda yalnızca başlama/durma, hatalar ve önemli olaylar görünür."""
        if rutin:
            return
        self.mesajlar.append(time.strftime("%H:%M:%S ") + t)
        try:
            self._rapor_olay(t)
        except Exception:
            pass
        self.mesaj_no += 1
        if len(self.mesajlar) > 300:
            del self.mesajlar[:100]

    def _hareket_acik(self) -> bool:
        """Gezinme açık mı (balık tutarken yürünmez: sudan uzaklaşır)."""
        return not getattr(self, "molada", False) and not getattr(self, "_yer_yolda", False) and not getattr(self, "_kure_yolda", False) and not getattr(self, "_cekil_bas", 0) and not getattr(self, "_bg", None) and time.monotonic() - self._kacis_son > 1.5 and not self._kg and bool(self.ayar.get("hareket_aktif")) and self.ayar.get("mod") not in ("balik", "bahce", "kule")

    # ---- balık tutma ----
    def _balik_oku(self) -> dict:
        u = self.arka.istek("Runtime.evaluate", {"expression": BALIK_JS, "returnByValue": True})
        return json.loads((u.get("result") or {}).get("value") or "{}")

    def _balik_adim(self) -> None:
        """Olta At → bekle → tutma oyunu (Boşluk ile) → sonucu say → biraz bekle → yeniden at."""
        try:
            d = self._balik_oku()
        except Exception:
            self._kopuk = True
            return
        faz = d.get("faz")
        simdi = time.monotonic()
        self._balik_faz = faz
        if faz == "tut":
            self._balik_oyna()
            return
        if faz == "sonuc":
            anahtar = d.get("yazi", "")
            if self._balik_son_sonuc != anahtar or simdi - self._balik_sonuc_t > 4:
                self._balik_son_sonuc, self._balik_sonuc_t = anahtar, simdi
                if d.get("ok"):
                    ad = anahtar.split(" tuttun")[0].strip() or "Balık"
                    adet = 1
                    if "×" in anahtar:
                        try:
                            adet = int(anahtar.split("×")[-1].strip())
                        except ValueError:
                            pass
                    self.balik["tutulan"][ad] = self.balik["tutulan"].get(ad, 0) + adet
                else:
                    self.balik["kacan"] += 1
                self._balik_sonraki = simdi + self._oynat(float(self.ayar.get("balik_ara", 1.5)))
            time.sleep(0.2)
            return
        if faz in ("bekle", "vurdu"):
            self._balik_yok_t = 0.0
            time.sleep(0.05)
            return
        if faz == "hazir":
            self._balik_yok_t = 0.0
            if simdi >= self._balik_sonraki:
                if d.get("acik", True):
                    self.arka.tikla(d["x"], d["y"])
                else:
                    # düğmenin üstünde başka bir şey var: oraya tıklamak onu açardı (ör. arena/etkinlik)
                    self.arka.istek("Runtime.evaluate", {"expression": BALIK_BAS_JS, "returnByValue": True})
                    if not self._balik_engel_yazildi:
                        self._balik_engel_yazildi = True
                        self.log("\"Olta At\" düğmesinin üstünde başka bir pencere var (%s); ona tıklanmadan oltaya basıldı."
                                 % (d.get("engel") or "?"))
                self.son_tuslar = (self.son_tuslar + ["Olta"])[-8:]
                self.basis_sayisi += 1
                self._balik_sonraki = simdi + 3.0      # sonuç gelmezse 3 sn sonra yeniden dene
            time.sleep(0.1)
            return
        # düğme yok: suya uzak, olta yok ya da başka pencere açık
        if not self._balik_yok_t:
            self._balik_yok_t = simdi
        elif simdi - self._balik_yok_t > 20 and not self._balik_yok_yazildi:
            self._balik_yok_yazildi = True
            self.log("\"Olta At\" düğmesi görünmüyor: Şelale Gölü'nde suya yakın dur, oltan olsun, açık pencereleri kapat.")
        time.sleep(0.3)

    def _balik_oyna(self) -> None:
        """Tutma oyunu: sayfanın kararına göre Boşluk'u basılı tut / bırak (çubuk kapanana kadar)."""
        basili = False
        bas = time.monotonic()
        try:
            while self.calisiyor and not self.kapat and time.monotonic() - bas < 95:
                d = self._balik_oku()
                if d.get("faz") != "tut":
                    break
                tut = bool(d.get("tut"))
                if tut != basili:
                    self.arka.tus("Space", tut)
                    basili = tut
                time.sleep(0.004)
        except Exception:
            self._kopuk = True
        finally:
            if basili:
                try:
                    self.arka.tus("Space", False)
                except Exception:
                    pass

    # ---- Şifa Bahçesi ----
    def _bahce_adim(self) -> None:
        """Olgun bitkilerden en yakınını seç; oyun karakteri oraya yürütüp toplar. Bitince sıradakine geç."""
        try:
            self._bahce_hook()
            u = self.arka.istek("Runtime.evaluate", {"expression": BAHCE_JS, "returnByValue": True})
            d = json.loads((u.get("result") or {}).get("value") or "{}")
        except Exception:
            self._kopuk = True
            return
        simdi = time.monotonic()
        for key, n in d.get("yeni", [])[:10]:
            ad = BAHCE_OTLAR.get(key, key)
            self.bahce["toplanan"][ad] = self.bahce["toplanan"].get(ad, 0) + int(n)
            self._bahce_hedef = None
        if not d.get("oyun"):
            self._bahce_durum = "oyun sayfası okunamadı"
            self._bahce_uyar("Oyun bilgisine ulaşılamadı. Oyun sayfasını bir kez yenile (F5).")
            time.sleep(1.0)
            return
        if d.get("harita") != "bazaar":
            self._bahce_durum = "Pazar Köyü'nde değilsin"
            self._bahce_uyar("Bahçe toplama için Pazar Köyü'ndeki Şifa Bahçesi'ne git.")
            time.sleep(1.0)
            return
        if d.get("kalan") is None:
            self._bahce_durum = "bahçe bilgisi bekleniyor"
            if simdi >= self._bahce_iste_t:
                self._bahce_iste_t = simdi + 5
                self.arka.istek("Runtime.evaluate", {"expression": BAHCE_ISTE_JS, "returnByValue": True})
            time.sleep(0.5)
            return
        if d.get("orak") is False:
            self._bahce_durum = "orak yok"
            self._bahce_uyar("Bitki toplamak için orak gerekir: Şifacı Reyhan'dan al.")
            time.sleep(2.0)
            return
        if d.get("yuruyor") or d.get("topluyor"):
            self._bahce_durum = "toplanıyor" if d.get("topluyor") else "bitkiye yürüyor"
            # aynı bitkiye çok uzun süre gidemiyorsa (çite takıldı) bırak, başkasını dene
            if self._bahce_hedef is not None and simdi - self._bahce_hedef_t > 20:
                self._bahce_atla[self._bahce_hedef] = simdi + 60
                self._bahce_hedef = None
                self.arka.istek("Runtime.evaluate", {"expression": "window.__oaOyun && (window.__oaOyun.pendingGather = -1, window.__oaOyun.moveTarget = null)",
                                                     "returnByValue": True})
            time.sleep(0.15)
            return
        siralar = self.ayar.get("bahce_siralar") or [True] * 4
        px, py = float(d.get("px") or 0), float(d.get("py") or 0)
        kalan = d["kalan"]
        en, en_m, en_yakin_sure = None, 1e18, None
        for i, (sira, x, y) in enumerate(BAHCE_BITKILER):
            if i >= len(kalan) or not (sira < len(siralar) and siralar[sira]):
                continue
            if kalan[i] > 0:
                en_yakin_sure = kalan[i] if en_yakin_sure is None else min(en_yakin_sure, kalan[i])
                continue
            if self._bahce_atla.get(i, 0) > simdi:
                continue
            m = (x - px) ** 2 + (y - py) ** 2
            if m < en_m:
                en, en_m = i, m
        if en is None:
            self._bahce_durum = ("olgun bitki yok · ilki %s sonra" % sure_yazi(en_yakin_sure / 1000)) if en_yakin_sure else "olgun bitki yok"
            time.sleep(1.0)
            return
        self._bahce_hedef, self._bahce_hedef_t = en, simdi
        self._bahce_atla[en] = simdi + 6          # aynı bitkiyi hemen yeniden seçme (sonuç gelene kadar)
        self.arka.istek("Runtime.evaluate", {"expression": "window.__oaOyun && window.__oaOyun.gatherNearby(%d)" % en, "returnByValue": True})
        self.son_tuslar = (self.son_tuslar + ["Ot %d.%d" % (BAHCE_BITKILER[en][0] + 1, en % 10 + 1)])[-8:]
        self.basis_sayisi += 1
        self._bahce_durum = "%d. sıra %d. bitkiye gidiliyor" % (BAHCE_BITKILER[en][0] + 1, en % 10 + 1)
        time.sleep(0.4)

    def _bahce_hook(self) -> None:
        """Bağlantı dinleyicisi kurulu olsun (boss takibi açık olmasa da)."""
        if not self._bahce_kanca:
            self.arka.istek("Runtime.evaluate", {"expression": BOSS_WS_JS, "returnByValue": True})
            self._bahce_kanca = True

    def _bahce_uyar(self, metin: str) -> None:
        if self._bahce_son_uyari != metin:
            self._bahce_son_uyari = metin
            self.log(metin)

    # ---- Kadim Kule ----
    def _kule_oku(self) -> dict:
        if not self._bahce_kanca:
            self.arka.istek("Runtime.evaluate", {"expression": BOSS_WS_JS, "returnByValue": True})
            self._bahce_kanca = True
        u = self.arka.istek("Runtime.evaluate", {"expression": KULE_JS, "returnByValue": True})
        return json.loads((u.get("result") or {}).get("value") or "{}")

    def _azrail_yok(self, d, k, simdi) -> bool:
        """10. kata Azrail kesildikten sonra varan hesap: oyun katı tamam saymıyor, karakter boş odada 15 dk bekliyor.
        Oda 12 sn boş kalırsa kuleden çık. True: çıkılıyor."""
        if k.get("done") or k.get("puzzle") != "boss" or int(d.get("oda") or 0) > 0 or d.get("oda") is None:
            self._azrail_bos_t = 0.0
            return False
        if not self._azrail_bos_t:
            self._azrail_bos_t = simdi
        if simdi - self._azrail_bos_t < 12:
            return False
        self._kule_durum = "10. kat boş (Azrail önceden kesilmiş) · kuleden çıkılıyor"
        if simdi >= self._kule_ayril_t:
            self._kule_ayril_t = simdi + 8
            if simdi - self._azrail_yaz_t > 120 or not self._azrail_yaz_t:
                self._azrail_yaz_t = simdi
                self.log("10. kata varıldığında Azrail kesilmişti: boş odada beklenmiyor, kuleden çıkılıyor.")
            self.arka.istek("Runtime.evaluate", {"expression": KULE_AYRIL_JS, "returnByValue": True})
        return True

    def _oda_adim(self) -> bool:
        """Kadim Kule'de hedef yalnız kendi odasından seçilsin. True: odada canavar yok (bu tur saldırma)."""
        simdi = time.monotonic()
        if simdi >= self._oda_t:
            try:
                u = self.arka.istek("Runtime.evaluate", {"expression": KULE_ODA_JS, "returnByValue": True})
                self._oda_son = str((u.get("result") or {}).get("value") or "yok")
            except Exception:
                self._oda_son = "yok"
            self._oda_t = simdi + (0.3 if self._oda_son in ("tamam", "secildi", "bos") else 2.0)
            if self._oda_son in ("secildi", "bos"):
                self._hud_zaman = self._ht_zaman = 0.0
        return self._oda_son == "bos"

    def _kule_git(self, x: float, y: float) -> None:
        # oyun, hedef seçiliyken / otomatik saldırı açıkken hedefe yürümeyi moveTarget'a tercih eder (dalgadan kalan
        # hedef karakteri bulmacada kilitliyordu): yürümeyi devralırken bunları da bırak (elle yürüyünce oyunun yaptığı gibi)
        self.arka.istek("Runtime.evaluate", {"expression": "(() => { const G = window.__oaOyun; if (G) { G.pendingGather = -1; "
                                             "G.autoAttack = false; G.walkToTarget = false; G.interactNpc = null; "
                                             "if (G.targetId) { try { G.setTarget(0); } catch (e) { G.targetId = 0; } } "
                                             "G.moveTarget = {x: %.1f, y: %.1f}; } })()" % (x, y), "returnByValue": True})

    def _yol_git(self, x: float, y: float) -> int:
        """Uzak bir noktaya haritadan bulunan yolla yürü (adım adım). Kalan kare sayısı (-1: yol yok, düz git)."""
        try:
            u = self.arka.istek("Runtime.evaluate", {"expression": YOL_JS % (x, y), "returnByValue": True})
            v = json.loads((u.get("result") or {}).get("value") or "{}")
        except Exception:
            v = {}
        if not v.get("ok"):
            self._kule_git(x, y)
            return -1
        self._kule_git(float(v["x"]), float(v["y"]))
        self._at_yol = (time.monotonic(), int(v.get("kalan", -1)))
        return int(v.get("kalan", -1))

    def _at_adim(self, yolda: bool) -> None:
        """Yol 15 kareden uzunsa bineğe bin; 6 kare kala, beklerken ve saldırırken in (binekte beceri atılamıyor)."""
        simdi = time.monotonic()
        if simdi < self._at_t or not self.ayar.get("at_kullan", True) or self.arka is None:
            return
        an, kalan = self._at_yol
        if yolda and simdi - an < 1.0:
            if kalan < 0 or 6 < kalan < 15:              # yol bilinmiyor ya da arada: olduğu gibi kalsın
                return
            bin = kalan >= 15
        else:
            bin = False
        try:
            r = (self.arka.istek("Runtime.evaluate", {"expression": AT_JS % ("true" if bin else "false"), "returnByValue": True}).get("result") or {}).get("value")
        except Exception:
            r = None
        # basınca oyunun cevabını bekle (yoksa ikinci basış geri alır)
        self._at_t = simdi + (1.5 if r == "basildi" else 60.0 if r == "yok" else 0.4 if yolda else 2.0)
        if r == "basildi":
            self.log("Ata binildi." if bin else "Attan inildi.", rutin=True)

    def _kule_dur(self) -> None:
        self.arka.istek("Runtime.evaluate", {"expression": "window.__oaOyun && (window.__oaOyun.moveTarget = null)", "returnByValue": True})

    def _kule_tasa(self, px, py, tas, alt_y) -> str:
        """Taşa yanlış taşların üstünden geçmeden yürü: önce taşların altındaki şeride, sonra yukarı taşa."""
        x, y = tas
        if abs(px - x) < 26 and abs(py - y) < 40:
            return "tasta"
        if abs(px - x) < 26:                        # taşın tam altındayız: yukarı çık
            self._kule_git(x, y)
            return "cikiyor"
        if py < alt_y - 40:                        # taş sırasındayız: önce aşağı in (bulunduğumuz yerden dikey)
            self._kule_git(px, alt_y)
            return "iniyor"
        self._kule_git(x, alt_y)                   # şeritte yana yürü
        return "seritte"

    def _kule_adim(self) -> bool:
        """True: bu tur kule işi yapıldı (saldırma). False: saldırı katı, normal saldırı akışı çalışsın."""
        try:
            d = self._kule_oku()
        except Exception:
            self._kopuk = True
            return True
        simdi = time.monotonic()
        if not d.get("oyun"):
            self._kule_durum = "oyun sayfası okunamadı"
            self._bahce_uyar("Oyun bilgisine ulaşılamadı. Oyun sayfasını bir kez yenile (F5).")
            time.sleep(1.0)
            return True
        if simdi >= self._uyari_t:                         # oyunun giriş uyarılarını Mesajlar'a yaz (saniyede bir)
            self._uyari_t = simdi + 1.0
            try:
                u = self.arka.istek("Runtime.evaluate", {"expression": UYARI_JS % self._uyari_no, "returnByValue": True})
                uv = json.loads((u.get("result") or {}).get("value") or "{}")
                if int(uv.get("no") or 0) < self._uyari_no:
                    self._uyari_no = 0                     # sayfa yenilendi
                else:
                    self._uyari_no = int(uv.get("no") or 0)
                for t in uv.get("yeni") or []:
                    if UYARI_KELIME.search(t):
                        self.log("Oyun: " + t)
            except Exception:
                pass
        harita = d.get("harita")
        if harita in ("tower", "forge", "cave", "dragon", "icetower", "crypt"):
            self._giris_deneme = None                      # giriş başarılı
        if harita in ("tower", "forge"):
            self._kule_koy_t = simdi                       # köye dönüş anı buradan sayılır
        if harita == "forge":
            return self._kor_adim(d, simdi)
        if harita == "cave":
            self._kule_koy_t = simdi
            return self._magara_adim(d, simdi)
        if harita == "dragon":
            self._kule_koy_t = simdi
            return self._ejder_adim(d, simdi)
        if harita == "icetower":
            self._kule_koy_t = simdi
            return self._ejder_adim(d, simdi, buz=True)
        if harita == "crypt":
            self._kule_koy_t = simdi
            return self._mahzen_adim(d, simdi)
        if harita != "tower":
            self._kule_koy(harita, simdi, d)
            time.sleep(1.0)
            return True
        k = d.get("kule")
        if not k or not k.get("f"):
            self._kule_durum = "kat bilgisi bekleniyor"
            if simdi >= self._kule_iste_t:
                self._kule_iste_t = simdi + 4
                self.arka.istek("Runtime.evaluate", {"expression": KULE_ISTE_JS, "returnByValue": True})
            time.sleep(0.4)
            return True
        f, bulmaca = int(k.get("f")), str(k.get("puzzle") or "kill")
        ad = {"kill": "Kat Muhafızları", "seq": "Mühür Sırası", "key": "Kayıp Anahtar", "riddle": "Bilmece",
              "altar": "Ruh Sunakları", "boss": "Azrail"}.get(bulmaca, bulmaca)
        if f != self._kule_son_kat:
            self._kule_son_kat = f
            self.log("Kadim Kule · %d. kat — %s" % (f, ad), rutin=True)
        if k.get("done"):
            self._kule_durum = "%d. kat tamam, üst kata geçiliyor" % f if bulmaca != "boss" else "Azrail yenildi! Köye dönülüyor"
            if bulmaca == "boss" and not self._kule_azrail_sayildi:
                self._kule_azrail_sayildi = True
                self.kule["azrail"] += 1
                self.log("Azrail yenildi! (bu oturumda %d)" % self.kule["azrail"])
                self._kule_cikis_t = simdi
            if bulmaca == "boss":
                # Azrail ölünce: kapıya yürü (oyun kapıda hemen köye gönderir); olmazsa oyundaki "Kuleden çık"ı kullan
                gx, gy = kule_kat(f, bulmaca)["kapi"]
                self._yol_git(gx, gy)
                self._kule_durum = "Azrail yenildi! Kapıdan çıkılıyor"
                if simdi - self._kule_cikis_t > 15 and simdi >= self._kule_ayril_t:
                    self._kule_ayril_t = simdi + 10
                    self.arka.istek("Runtime.evaluate", {"expression": KULE_AYRIL_JS, "returnByValue": True})
                    self._kule_durum = "Azrail yenildi! \"Kuleden çık\" ile köye dönülüyor"
            time.sleep(0.5)
            return True
        self._kule_azrail_sayildi = False
        if bulmaca == "boss" and self.ayar.get("azrail_atla") and not self._kg:
            self._kule_durum = "10. kat · Azrail atlanıyor, kuleden çıkılıyor"
            if simdi >= self._atla_t:
                self._atla_t = simdi + 5
                if simdi - self._atla_son > 20:
                    self.log("10. kata gelindi: Azrail kesilmeden çıkılıyor, yeni tura girilecek.")
                    if self._atla_son and simdi - self._atla_son < 150:      # grup arkadaşı hâlâ 10. katta: oyun yine oraya sokuyor
                        self._giris_yasak["tower"] = simdi + 180
                    self._atla_son = simdi
                self.arka.istek("Runtime.evaluate", {"expression": KULE_AYRIL_JS, "returnByValue": True})
            time.sleep(0.5)
            return True
        if self._azrail_yok(d, k, simdi):
            time.sleep(0.5)
            return True
        if bulmaca in ("kill", "key", "boss"):
            # yeni kata girince önce odanın ortasına yürü (giriş kapısında kalınca uzaktaki canavarlara yetişilmiyor)
            if self._kule_orta_kat != f and not self.ayar.get("sadece_boss"):
                if self._kule_orta_t == 0.0:
                    self._kule_orta_t = simdi
                mx, my = kule_kat(f, bulmaca)["merkez"]
                px, py = float(d.get("px") or 0), float(d.get("py") or 0)
                if math.hypot(mx - px, my - py) > 90 and simdi - self._kule_orta_t < 12:
                    self._yol_git(mx, my)
                    self._kule_durum = "%d. kat · %s · odanın ortasına gidiliyor" % (f, ad)
                    time.sleep(0.25)
                    return True
                self._kule_orta_kat, self._kule_orta_t = f, 0.0
                self._kule_dur()
            self._kule_durum = "%d. kat · %s · %s/%s" % (f, ad, k.get("have", 0), k.get("need", "?"))
            return False                                   # saldırı akışı
        # bulmaca katı: önce kattaki canavarları kes (en çok kule_kes_dk dakika; kat süresi 5 dk, bulmacaya vakit kalsın)
        if f != self._kule_kes_kat:
            self._kule_kes_kat, self._kule_kes_t = f, simdi
        if self.ayar.get("kule_once_kes", True) and not self.ayar.get("sadece_boss"):
            gecen = simdi - self._kule_kes_t
            sinir = max(0.5, min(4.0, float(self.ayar.get("kule_kes_dk", 3.5)))) * 60
            lim = k.get("lim")
            kalan_ms = (float(lim) - float(d.get("yas") or 0)) if lim is not None else None
            canavar = int(d.get("canavar") or 0)
            if canavar > 0 and gecen < sinir and (kalan_ms is None or kalan_ms > 80000):
                if self._kule_orta_kat != f:              # önce odanın ortasına
                    if self._kule_orta_t == 0.0:
                        self._kule_orta_t = simdi
                    mx, my = kule_kat(f, bulmaca)["merkez"]
                    px0, py0 = float(d.get("px") or 0), float(d.get("py") or 0)
                    if math.hypot(mx - px0, my - py0) > 90 and simdi - self._kule_orta_t < 12:
                        self._yol_git(mx, my)
                        self._kule_durum = "%d. kat · %s · odanın ortasına gidiliyor" % (f, ad)
                        time.sleep(0.25)
                        return True
                    self._kule_orta_kat, self._kule_orta_t = f, 0.0
                self._kule_durum = "%d. kat · %s · önce canavarlar kesiliyor (%d kaldı, %d sn sonra bulmaca)" % (
                    f, ad, canavar, max(0, sinir - gecen))
                return False                               # saldırı akışı
        if self.ayar.get("sadece_boss"):
            # yan hesap: bulmacayı ana hesap çözer (oyun aynı kattaki grup arkadaşlarını da geçirir); taşlara gitme
            self._kule_dur()
            self._kule_durum = "%d. kat · %s · bulmaca ana hesapta (yalnızca boss)" % (f, ad)
            time.sleep(0.4)
            return True
        kat = kule_kat(f, bulmaca)
        px, py = float(d.get("px") or 0), float(d.get("py") or 0)
        tas = kat["tas"]
        if not tas:
            return False
        alt_y = tas[0][1] + 150 if bulmaca != "altar" else kat["merkez"][1] + 64 * 6
        if bulmaca == "seq":
            seq, si = k.get("seq") or [], int(k.get("si") or 0)
            if si >= len(seq):
                time.sleep(0.3)
                return True
            hedef = int(seq[si])
            # aynı taş arka arkaya geliyorsa: taştan inip yeniden bas
            if self._kule_si_son == si - 1 and si > 0 and int(seq[si - 1]) == hedef and abs(py - tas[hedef][1]) < 60:
                self._kule_git(px, alt_y)
                self._kule_durum = "aynı taş: inip yeniden basılıyor"
                time.sleep(0.3)
                return True
            self._kule_si_son = si
            sonuc = self._kule_tasa(px, py, tas[hedef], alt_y)
            self._kule_durum = "%d. kat · Mühür Sırası %d/%d → %s taş (%s)" % (f, si + 1, len(seq), KULE_RENK[hedef % 4], sonuc)
            time.sleep(0.25)
            return True
        if bulmaca == "riddle":
            r = k.get("riddle") or {}
            cevap = KULE_BILMECE.get(str(r.get("q", "")))
            secenek = [str(x) for x in (r.get("opts") or [])]
            if not cevap or cevap not in secenek:
                self._kule_durum = "bilmece tanınmadı: %s" % str(r.get("q", ""))[:40]
                self._bahce_uyar("Kule bilmecesi tanınmadı (oyun güncellenmiş olabilir): \"%s\" — elle çöz." % str(r.get("q", ""))[:60])
                time.sleep(1.0)
                return True
            i = secenek.index(cevap)
            sonuc = self._kule_tasa(px, py, tas[i], alt_y)
            self._kule_durum = "%d. kat · Bilmece → \"%s\" (%s)" % (f, cevap, sonuc)
            time.sleep(0.25)
            return True
        if bulmaca == "altar":
            alt = int(k.get("alt") or 0)
            kalan = [i for i in range(3) if not alt & (1 << i)]
            if not kalan:
                time.sleep(0.3)
                return True
            # en yakın yanmamış sunak; üstündeyken 3 sn bekle (oyun sayar)
            i = min(kalan, key=lambda j: (tas[j][0] - px) ** 2 + (tas[j][1] - py) ** 2)
            x, y = tas[i]
            if (x - px) ** 2 + (y - py) ** 2 > 30 ** 2:
                self._kule_git(x, y)
                self._kule_durum = "%d. kat · %d. sunağa gidiliyor (%d/3 yandı)" % (f, i + 1, 3 - len(kalan))
            else:
                self._kule_dur()
                self._kule_durum = "%d. kat · %d. sunakta bekleniyor (%d/3 yandı)" % (f, i + 1, 3 - len(kalan))
            time.sleep(0.25)
            return True
        return False

    def _kule_koy(self, harita, simdi, d=None) -> None:
        """Zindan dışındayken: Pazar Köyü'nde (Kadim Kule, Kor Kulesi) ya da Rün Sahili'nde (Yakamoz Mağarası)
        bekçinin yanına yürü, bekleme süresi dolana sırayla gir. Buradakilerin hiçbiri hazır değilken öbür haritadaki
        zindan 30 sn içinde hazır olacaksa (ve buradakilerden en az 1 dk önce) oraya ışınlan."""
        YER = {"tower": "bazaar", "forge": "bazaar", "cave": "coast", "dragon": "bazaar", "ice": "bazaar", "crypt": "bazaar"}
        ad = {"tower": "Kadim Kule", "forge": "Kor Kulesi", "cave": "Yakamoz Mağarası", "dragon": "Ejder Kulesi", "ice": "Buzul Kulesi",
              "crypt": "Kadim Mahzen"}
        GIR = {"tower": KULE_GIR_JS, "forge": KOR_GIR_JS, "cave": MAGARA_GIR_JS, "dragon": EJDER_GIR_JS, "ice": BUZ_GIR_JS,
               "crypt": MAHZEN_GIR_JS}
        NPC = {"bazaar": (38 * 64 + 32, 30 * 64 + 32, "Zindan Bekçisi'nin"), "coast": (61 * 64 + 32, 21 * 64 + 32, "Mağara Bekçisi Rüstem'in")}
        NPC_Z = {"dragon": (28 * 64 + 32, 27 * 64 + 32, "Ejderha Tapınak Bekçisi'nin"),
                 "ice": (28 * 64 + 32, 27 * 64 + 32, "Ejderha Tapınak Bekçisi'nin")}
        HARITA_AD = {"bazaar": "Pazar Köyü", "coast": "Rün Sahili"}
        HARITA_YON = {"bazaar": "Pazar Köyü'ne", "coast": "Rün Sahili'ne"}
        self._magara_slot, self._magara_i = None, None
        secili = ["tower"] if self._kg else [z for z, k in (("tower", "kule_kadim"), ("forge", "kule_kor"), ("cave", "kule_magara"), ("dragon", "kule_ejder"),
                                 ("ice", "kule_buz"), ("crypt", "kule_mahzen")) if self.ayar.get(k, k not in ("kule_ejder", "kule_buz", "kule_mahzen"))]
        if harita != self._koy_harita:
            self._koy_harita, self._kule_koy_t, self._yuru_bas = harita, simdi, 0.0
        if not secili:
            self._kule_durum = "hiçbir zindan seçili değil"
            return
        if self.ayar.get("sadece_boss") and self.ayar.get("lider_takip", False) and self._lider_takip(harita, simdi, d, NPC, NPC_Z, GIR, YER, ad, HARITA_YON):
            return
        if not harita:
            self._kule_durum = "harita okunamadı (oyun sekmesini yenile: F5)"
            return
        if harita not in NPC:
            self._kule_durum = "zindanda değilsin (%s)" % HARITA_ADI.get(harita, harita)
            self._bahce_uyar("Kule modu: Pazar Köyü'nde Zindan Bekçisi'nin ya da Rün Sahili'nde Mağara Bekçisi Rüstem'in yanında dur.")
            return
        if not self.ayar.get("kule_yeniden", True) and not self._kg:
            self._kule_durum = "%s (yeniden giriş kapalı)" % HARITA_AD[harita]
            return
        # bekleme sürelerini sor (oyunun bekçi pencerelerinin sorduğu gibi), cevabı oku
        try:
            u = self.arka.istek("Runtime.evaluate", {"expression": ZINDAN_JS, "returnByValue": True})
            z = json.loads((u.get("result") or {}).get("value") or "{}")
        except Exception:
            z = {}
        if simdi >= self._kule_bilgi_t and z.get("hazir"):
            self._kule_bilgi_t = simdi + 10
            self.arka.istek("Runtime.evaluate", {"expression": "(() => { const S = window.__oaB; if (!S || !S.ws || S.ws.readyState !== 1) return false; "
                                                 "S.ws.send('{\"t\":\"tower\",\"op\":\"info\"}'); S.ws.send('{\"t\":\"forge\",\"op\":\"info\"}'); "
                                                 "S.ws.send('{\"t\":\"cave\",\"op\":\"state\"}'); S.ws.send('{\"t\":\"dragon\",\"op\":\"info\"}'); "
                                                 "S.ws.send('{\"t\":\"ice\",\"op\":\"info\"}'); S.ws.send('{\"t\":\"crypt\",\"op\":\"info\"}'); return true; })()",
                                                 "returnByValue": True})
        bilgi, simdi_ms = z.get("zindan") or {}, float(z.get("simdi") or time.time() * 1000)
        kalan = {}
        for k in secili:
            b = bilgi.get(k)
            kalan[k] = None if not b else max(0.0, float(b.get("left") or 0) - (simdi_ms - float(b.get("at") or simdi_ms)))
            if b and b.get("acik") is False:
                kalan[k] = 1e9                              # Ejder Kulesi bu hesaba henüz açılmamış
        if self._kg and (kalan.get("tower") or 0) > 120000:   # kulenin bekleme süresi var: o arada kasmaya dön
            self._kg_bitir("Görev: Kadim Kule %d dk sonra açılacak, o zamana kadar kasılıyor." % math.ceil(kalan["tower"] / 60000), kalan["tower"] / 1000)
            return
        # girişi reddedilen zindan (ör. Ejder Kulesi anahtarı yok): bir süre sırada sayma, öbürleri beklemesin
        if self._giris_deneme and simdi - self._giris_deneme[1] > 8:
            k0 = self._giris_deneme[0]
            self._giris_deneme = None
            sure = 900 if k0 in ("dragon", "ice", "crypt") else 120
            self._giris_yasak[k0] = simdi + sure
            ad0 = {"tower": "Kadim Kule", "forge": "Kor Kulesi", "cave": "Yakamoz Mağarası", "dragon": "Ejder Kulesi",
                   "ice": "Buzul Kulesi", "crypt": "Kadim Mahzen"}.get(k0, k0)
            self.log("%s girişi olmadı%s. %d dk sonra yeniden denenecek, o zamana kadar diğer zindanlara devam." % (
                ad0, " (anahtar yok, seviye düşük ya da bekçiden uzak olabilir)" if k0 in ("dragon", "ice") else
                " (en az 5. rütbe gerekir)" if k0 == "crypt" else "", sure // 60))
            if k0 == "ice":
                self._bahce_uyar("Buzul Kulesi'ne girilemedi: Sv.50 ve çantada Ejder Kulesi Anahtarı gerekir. 15 dk sonra yeniden denenecek.")
            if k0 == "dragon":
                self._bahce_uyar("Ejder Kulesi'ne girilemedi: çantanda Ejder Kulesi Anahtarı var mı? 15 dk sonra yeniden denenecek.")
        for k0 in list(kalan):
            if self._giris_yasak.get(k0, 0) > simdi:
                kalan[k0] = (self._giris_yasak[k0] - simdi) * 1000
        burada = [k for k in secili if YER[k] == harita]
        diger = [k for k in secili if YER[k] != harita]
        hazir = [k for k in burada if kalan[k] is not None and kalan[k] <= 0]
        if not hazir and burada and all(kalan[k] is None for k in burada) and simdi - self._kule_koy_t > 8:
            hazir = burada[:]                      # süre bilgisi gelmedi: denemekten zarar yok, oyun bekleme süresini söyler
        elif simdi - self._kule_koy_t > 40:        # yalnızca birinin bilgisi gelmiyor: onu da sonsuza dek bekletme
            hazir += [k for k in burada if kalan[k] is None]
        # her zindanın hazır olduğu an (tarayıcı saati, ms): en uzun süredir hazır bekleyene öncelik
        for k0 in secili:
            b0 = bilgi.get(k0)
            if not b0 or self._giris_yasak.get(k0, 0) > simdi:
                continue
            an = float(b0.get("at") or simdi_ms) + float(b0.get("left") or 0)
            if float(b0.get("left") or 0) > 0 or k0 not in self._hazir_an:
                self._hazir_an[k0] = an
            else:
                self._hazir_an[k0] = min(self._hazir_an[k0], an)
        yazi = " · ".join("%s: %s" % (ad[k], "hazır" if kalan[k] is not None and kalan[k] <= 0 else
                                      ("?" if kalan[k] is None else "%d:%02d" % divmod(int(kalan[k] / 1000), 60))) for k in secili)
        self._kule_durum = "%s · bekleniyor · %s" % (HARITA_AD[harita], yazi)
        # öbür haritaya ışınlan: buradakiler hazır değilken öbürü yakında hazır olacaksa, ya da öbür haritadaki zindan
        # buradaki hazır olanlardan daha uzun süredir bekliyorsa (yoksa Pazar Köyü'ndeki kuleler sırayı hep kapar,
        # Rün Sahili'ndeki Yakamoz Mağarası'na hiç sıra gelmez)
        diger_hazir = [k for k in diger if kalan[k] is not None and kalan[k] <= 0 and k in self._hazir_an]
        eski = (bool(diger_hazir) and bool(hazir) and all(k in self._hazir_an for k in hazir) and
                min(self._hazir_an[k] for k in diger_hazir) + 30000 < min(self._hazir_an[k] for k in hazir))
        if (not hazir or eski) and diger:
            bd = [kalan[k] for k in diger if kalan[k] is not None]
            bb = [kalan[k] for k in burada if kalan[k] is not None]
            en_b = min(bb) if bb else (0 if burada else 1e12)
            if eski or (bd and min(bd) <= 30000 and min(bd) + 60000 < en_b):
                hedef = "coast" if harita == "bazaar" else "bazaar"
                if simdi >= self._isinlan_t:
                    self._isinlan_t = simdi + 30
                    js = ("(() => { const S = window.__oaB; if (!S || !S.ws || S.ws.readyState !== 1) return false; "
                          "S.ws.send(JSON.stringify({t: 'travel', map: '%s', req: Math.random().toString(36).slice(2) + Date.now().toString(36), "
                          "confirm: false})); return true; })()" % hedef)
                    self.arka.istek("Runtime.evaluate", {"expression": js, "returnByValue": True})
                    self.log("%s ışınlanılıyor (%s)." % (HARITA_YON[hedef], ad[[k for k in diger if kalan[k] == min(bd)][0]]))
                self._kule_durum = "%s ışınlanılıyor · %s" % (HARITA_YON[hedef], yazi)
                return
        # bekçinin yanına yürü (ışınlanınca harita girişine düşülüyor)
        sonraki = (sorted(hazir, key=lambda k: k == self._kule_son_giris) or
                   sorted(burada, key=lambda k: kalan[k] if kalan[k] is not None else 1e12) or [None])[0]
        if d is not None and d.get("px") is not None:
            nx, ny, nad = NPC_Z.get(sonraki) or NPC[harita]
            px, py = float(d.get("px") or 0), float(d.get("py") or 0)
            if math.hypot(nx - px, ny - py) > 200:
                if not self._yuru_bas:
                    self._yuru_bas = simdi
                if simdi - self._yuru_bas < 150:
                    self._yol_git(nx, ny + 128)          # bekçinin önüne (bekçinin karesi dolu)
                    self._kule_durum = "%s yanına yürünüyor · %s" % (nad, yazi)
                    return
                self._bahce_uyar("%s yanına yürünemedi: karakteri bekçinin yanına sen götür." % nad)
            else:
                self._yuru_bas = 0.0
        if hazir and simdi - self._kule_koy_t < 20:
            self._kule_durum = "%s gelindi, grup arkadaşları bekleniyor (%d sn) · %s" % (
                HARITA_YON[harita], 20 - (simdi - self._kule_koy_t), yazi)
            return
        if not hazir or simdi < self._kule_gir_t:
            return
        hazir.sort(key=lambda k: k == self._kule_son_giris)      # sırayla: en son girilmeyen önce
        k = sonraki if sonraki in hazir else hazir[0]
        u = self.arka.istek("Runtime.evaluate", {"expression": GIR[k], "returnByValue": True})
        gitti = bool((u.get("result") or {}).get("value"))
        self._kule_gir_t = simdi + (20 if gitti else 2)
        if gitti:
            self._kule_son_giris = k
            self._giris_deneme = (k, simdi)
            if k == "crypt":
                self._mahzen_olum = 0
            self._kule_durum = "%s: giriliyor" % ad[k]
            self.log(self._kule_durum, rutin=True)

    # ---- Ejder Kulesi ----
    def _hedef_sec(self, kimlik=0, ad="", yaklas=True) -> str:
        """Programın seçtiği hedef (Tab'a basılmaz). 'vur' / 'uzak' / 'yok'."""
        try:
            u = self.arka.istek("Runtime.evaluate", {"expression": HEDEF_SEC_JS % (int(kimlik or 0), json.dumps(ad or ""),
                                                                                    "true" if yaklas else "false"),
                                                     "returnByValue": True})
            v = json.loads((u.get("result") or {}).get("value") or "{}")
        except Exception:
            return "yok"
        d = v.get("durum", "yok")
        self._ozel_hedef = d in ("vur", "uzak")
        return d

    def _ejder_bas(self, px, py, kat, hedef_xy, son_i, simdi, ad) -> str:
        """Bir basma taşına bas (mangal / kristal): üstüne çık; basınca (ya da zaten üstündeysek) odanın ortasından
        dolaşarak in, sonraki basışa hazırlan. Taşlar arası düz yürüyüş başka taşa basabilir: ortadan geç."""
        hx, hy = hedef_xy
        cx, cy = kat["cx"], kat["cy"]
        if self._ejder_inis is not None:
            ix, iy, it = self._ejder_inis
            if math.hypot(ix - px, iy - py) < 95 and simdi - it < 6:
                self._kule_git(cx, cy)                    # bastığımız taştan ortaya in
                return "taştan iniliyor"
            self._ejder_inis = None
        if math.hypot(hx - px, hy - py) < 30:
            self._ejder_inis = (hx, hy, simdi)
            self._kule_git(cx, cy)
            return "%s · basıldı" % ad
        # hedef taş ile aynı yönde değilsek önce ortaya
        a1 = math.atan2(py - cy, px - cx)
        a2 = math.atan2(hy - cy, hx - cx)
        fark = abs((a1 - a2 + math.pi) % (2 * math.pi) - math.pi)
        if math.hypot(px - cx, py - cy) > 110 and fark > 0.45:
            self._kule_git(cx, cy)
            return "%s · ortadan geçiliyor" % ad
        self._kule_git(hx, hy)
        return "%s · yürünüyor" % ad

    def _ejder_adim(self, d, simdi, buz=False) -> bool:
        """Ejder Kulesi (buz=True: Buzul Kulesi): dalgalarda ve boss'ta False (saldırı akışı); sınavları çözer."""
        try:
            u = self.arka.istek("Runtime.evaluate", {"expression": EJDER_JS, "returnByValue": True})
            v = json.loads((u.get("result") or {}).get("value") or "{}")
        except Exception:
            self._kopuk = True
            return True
        k = v.get("buz" if buz else "ejder")
        kule_ad, boss_ad, sayac = ("Buzul Kulesi", "Ayazhan", "ayazhan") if buz else ("Ejder Kulesi", "Yalazhan", "yalazhan")
        if not k or not k.get("on") or not k.get("f"):
            self._kule_durum = "%s bilgisi bekleniyor" % kule_ad
            if simdi >= self._kule_iste_t:
                self._kule_iste_t = simdi + 4
                self.arka.istek("Runtime.evaluate", {"expression": BUZ_ISTE_JS if buz else EJDER_ISTE_JS, "returnByValue": True})
            time.sleep(0.4)
            return True
        f, asama, bekleyen, bulmaca = int(k.get("f")), str(k.get("stage") or ""), k.get("pending"), str(k.get("puzzle") or "")
        kat = buz_kat(f) if buz else ejder_kat(f)
        px, py = float(d.get("px") or 0), float(d.get("py") or 0)
        ad = ({"pack": "Ayaz Sürüsü", "shards": "Uçuşan Kristaller", "mirror": "Buz Suretleri", "symbols": "Simge Taşları",
               "warmth": "Gezen Işık", "snowball": "Dev Kar Topu", "icicles": "Buz Sarkıtları", "dig": "Gömülü Rünler",
               "warden": "Buzul Serdarı", "boss": "Ayazhan"} if buz else
              {"horde": "Kızgın Sürü", "braziers": "Sönen Mangallar", "chains": "Dört Zincir", "crystals": "Kristal Işığı",
               "lava": "Yükselen Lav", "eggs": "Ejder Yumurtaları", "statues": "Ateş Nefesi", "ritual": "Kâhin Ayini",
               "warden": "Pul Serdarı", "boss": "Yalazhan"}).get(bulmaca, bulmaca)
        if (buz, f) != self._ejder_son:
            self._ejder_son, self._ejder_orta, self._ejder_inis = (buz, f), None, None
            self._buz_aday, self._buz_var_t = None, 0.0
            self.log("%s · %d. kat — %s" % (kule_ad, f, ad), rutin=True)
        on = "%d. kat · %s" % (f, ad)
        if asama == "done":
            if f >= 10:
                if not self._ejder_sayildi:
                    self._ejder_sayildi = True
                    self.kule[sayac] += 1
                    self.log("%s yenildi! (bu oturumda %d) Kapıdan çıkılıyor." % (boss_ad, self.kule[sayac]))
                    self._ejder_cik_t = simdi
                self._yol_git(*kat["kapi"])
                self._kule_durum = "%s yenildi · kapıdan çıkılıyor" % boss_ad
                if simdi - self._ejder_cik_t > 15 and simdi >= self._kule_ayril_t:
                    self._kule_ayril_t = simdi + 10
                    self.arka.istek("Runtime.evaluate", {"expression": BUZ_CIK_JS if buz else EJDER_CIK_JS, "returnByValue": True})
            else:
                self._kule_durum = on + " · kat temiz, üst kata geçiliyor"
            time.sleep(0.4)
            return True
        self._ejder_sayildi = False
        sinav = asama == "puzzle" and not bekleyen and not k.get("solved")
        # dalga başında (ve sınavdan sonra) odanın ortasına (yalnızca boss modunda değil)
        if not sinav:
            orta = (f, "son" if asama == "puzzle" or (asama.startswith("w") and asama != "w1") else "ilk")
            if self._ejder_orta != orta and not self.ayar.get("sadece_boss"):
                if not self._kor_orta_t:
                    self._kor_orta_t = simdi
                if math.hypot(kat["cx"] - px, kat["cy"] - py) > 110 and simdi - self._kor_orta_t < 12:
                    self._yol_git(kat["cx"], kat["cy"])
                    self._kule_durum = on + " · odanın ortasına gidiliyor"
                    time.sleep(0.25)
                    return True
                self._ejder_orta, self._kor_orta_t = orta, 0.0
            self._kule_durum = on + " · %s · %s canavar" % (
                {"w1": "1. dalga", "w2": "2. dalga", "w3": "3. dalga", "boss": "boss", "puzzle": "sınav bitti"}.get(asama, asama),
                k.get("alive", 0)) + ((" · boss %%%s" % k.get("boss")) if k.get("boss") is not None else "") + (
                " · havada (%d sn)" % (int(k.get("fly") or 0) / 1000) if k.get("fly") else "")
            return False
        if self.ayar.get("sadece_boss"):
            self._kule_dur()
            self._kule_durum = on + " · sınav ana hesapta (yalnızca boss)"
            time.sleep(0.4)
            return True
        # ---- sınavlar ----
        if buz:
            return self._buz_sinav(k, bulmaca, kat, px, py, simdi, on, v)
        if bulmaca == "braziers":
            basilacak = mangal_coz(int(k.get("braz") or 0))
            if not basilacak:
                self._kule_durum = on + " · mangallar yandı"
                return False
            i = min(basilacak, key=lambda j: math.hypot(kat["mangal_tas"][j][0] - px, kat["mangal_tas"][j][1] - py))
            self._kule_durum = on + " · " + self._ejder_bas(px, py, kat, kat["mangal_tas"][i], i, simdi,
                                                             "%d. mangal taşı (%d basış kaldı)" % (i + 1, len(basilacak)))
            time.sleep(0.2)
            return True
        if bulmaca == "crystals":
            o = [int(x) % 4 for x in (k.get("crys") or [0, 0, 0, 0])]
            i = next((j for j in range(len(o)) if o[j] != 0), None)
            if i is None:
                return False
            self._kule_durum = on + " · " + self._ejder_bas(px, py, kat, kat["kristal_tas"][i], i, simdi,
                                                             "%d. kristal (%d çeyrek tur kaldı)" % (i + 1, (4 - o[i]) % 4))
            time.sleep(0.2)
            return True
        if bulmaca == "lava":
            lv = k.get("lava") or {}
            guvenli = [int(x) for x in (lv.get("safe") or []) if 0 <= int(x) < len(kat["taslar"])]
            if guvenli:
                i = min(guvenli, key=lambda j: math.hypot(kat["taslar"][j][0] - px, kat["taslar"][j][1] - py))
                tx, ty = kat["taslar"][i]
                if math.hypot(tx - px, ty - py) > 25:
                    self._kule_git(tx, ty)
                else:
                    self._kule_dur()
                self._kule_durum = on + " · lav kabarıyor → %d. bazalt taşı (%d/%s)" % (i + 1, lv.get("n", 0), lv.get("of", 5))
                time.sleep(0.15)
                return True
            self._kule_durum = on + " · lav taşkını bekleniyor (%d/%s)" % (lv.get("n", 0), lv.get("of", 5))
            return False                                   # arada yavrulara vur
        if bulmaca == "statues":
            st = k.get("stat") or {}
            muhurlu, cur = int(st.get("sealed") or 0), st.get("cur", -1)
            cur = int(cur) if cur is not None else -1
            kalan = [j for j in range(4) if not muhurlu >> j & 1]
            if not kalan:
                return False
            guvenli = [j for j in kalan if not heykel_tehlike(kat, cur, *kat["muhur"][j])]
            prog = st.get("prog") or [0, 0, 0, 0]
            if guvenli:
                # en çok ilerlemiş (ya da en yakın) güvenli rün
                i = max(guvenli, key=lambda j: (float(prog[j] or 0), -math.hypot(kat["muhur"][j][0] - px, kat["muhur"][j][1] - py)))
                mx, my = kat["muhur"][i]
                if math.hypot(mx - px, my - py) > 25:
                    self._kule_git(mx, my)
                else:
                    self._kule_dur()
                self._kule_durum = on + " · %d. ejder başı mühürleniyor (%d/4)" % (i + 1, 4 - len(kalan))
            else:
                # bütün kalan rünler alev çizgisinde: çizginin dışına (odanın ortasının yanına) çekil
                a = kat["nefes_aci"][cur] + math.pi / 2
                kx, ky = kat["cx"] + math.cos(a) * 200, kat["cy"] + math.sin(a) * 200
                self._kule_git(kx, ky)
                self._kule_durum = on + " · alev çizgisinden çekiliniyor"
            time.sleep(0.15)
            return True
        if bulmaca == "ritual":
            rit = k.get("rit") or {}
            kahin = [int(x or 0) for x in (rit.get("seers") or [])]
            i = next((j for j in range(len(kahin)) if kahin[j]), None)
            if i is None:
                return False
            rx, ry = kat["sunak_run"][i]
            if math.hypot(rx - px, ry - py) > 30:
                self._kule_git(rx, ry)
                self._kule_durum = on + " · %d. kâhinin rününe gidiliyor" % (i + 1)
                time.sleep(0.2)
                return True
            self._kule_dur()
            self._hedef_sec(kahin[i], "", False)
            self._kule_durum = on + " · %d. kâhine vuruluyor (ayin %d sn)" % (i + 1, int(rit.get("left") or 0) / 1000)
            return False
        if bulmaca == "chains":
            if int(k.get("posts") or 0) > 0:
                durum = self._hedef_sec(0, "Zincir Direği", True)
                self._kule_durum = on + " · zincir direkleri (%s kaldı)" % k.get("posts")
            else:
                durum = self._hedef_sec(0, "Zincirli Muhafız", True)
                self._kule_durum = on + " · Zincirli Muhafız"
            if durum == "uzak":
                time.sleep(0.2)
                return True
            return False
        if bulmaca == "eggs":
            yum = sorted((e for e in (k.get("eggs") or []) if e and int(e[0])), key=lambda e: float(e[1]))
            if yum:
                durum = self._hedef_sec(int(yum[0][0]), "", True)
                self._kule_durum = on + " · yumurta kırılıyor (%d kaldı, çatlamaya %d sn)" % (len(yum), float(yum[0][1]) / 1000)
                if durum == "uzak":
                    time.sleep(0.2)
                    return True
            return False
        return False

    def _mahzen_adim(self, d, simdi) -> bool:
        """Kadim Mahzen: dalgalarda False (saldırı akışı); dört sınavı çözer, Kumhan'ın kalkanı ve ışınlarını karşılar."""
        try:
            u = self.arka.istek("Runtime.evaluate", {"expression": EJDER_JS, "returnByValue": True})
            v = json.loads((u.get("result") or {}).get("value") or "{}")
        except Exception:
            self._kopuk = True
            return True
        if self._mahzen_olum >= 3:            # karakter burası için zayıf: bir saat boyunca ölüp durma, çık
            if simdi >= self._kule_ayril_t:
                self._kule_ayril_t = simdi + 5
                if self._giris_yasak.get("crypt", 0) <= simdi:
                    self._giris_yasak["crypt"] = simdi + 3 * 3600
                    self.log("Kadim Mahzen'de 3 kez ölündü: bu karakter için şu an ağır. Çıkılıyor; 3 saat girilmeyecek, diğer zindanlara devam.")
                self.arka.istek("Runtime.evaluate", {"expression": MAHZEN_CIK_JS, "returnByValue": True})
            self._kule_dur()
            self._kule_durum = "Kadim Mahzen'de 3 kez ölündü · çıkılıyor"
            time.sleep(0.4)
            return True
        k = v.get("mahzen")
        if not k or not k.get("on") or not k.get("f"):
            self._kule_durum = "Kadim Mahzen bilgisi bekleniyor"
            if simdi >= self._kule_iste_t:
                self._kule_iste_t = simdi + 4
                self.arka.istek("Runtime.evaluate", {"expression": MAHZEN_ISTE_JS, "returnByValue": True})
            time.sleep(0.4)
            return True
        yas = float(v.get("mahzen_yas") or 0)
        f, asama, bulmaca = int(k["f"]), str(k.get("stage") or ""), str(k.get("puzzle") or "")
        kat = mahzen_kat(f)
        px, py = float(d.get("px") or 0), float(d.get("py") or 0)
        ad = {"valves": "Kum Vanaları", "scale": "Kral Terazisi", "gaze": "Kralın Bakışı", "shell": "Gezgin Ruh", "king": "Kumhan"}.get(bulmaca, bulmaca)
        if ("mahzen", f) != self._ejder_son:
            self._ejder_son, self._ejder_orta = ("mahzen", f), None
            self._mz = {"hedef": None, "savas": 0.0, "ara": 0.0, "ust": 0.0}
            self.log("Kadim Mahzen · %d. kat — %s" % (f, ad), rutin=True)
        on = "%d. kat · %s" % (f, ad)
        if asama == "done":
            if f >= 5:
                if not self._ejder_sayildi:
                    self._ejder_sayildi = True
                    self.kule["kumhan"] += 1
                    self.log("Kumhan yenildi! (bu oturumda %d) Kapıdan çıkılıyor." % self.kule["kumhan"])
                    self._ejder_cik_t = simdi
                self._yol_git(*kat["kapi"])
                self._kule_durum = "Kumhan yenildi · kapıdan çıkılıyor"
                if simdi - self._ejder_cik_t > 15 and simdi >= self._kule_ayril_t:
                    self._kule_ayril_t = simdi + 10
                    self.arka.istek("Runtime.evaluate", {"expression": MAHZEN_CIK_JS, "returnByValue": True})
            else:
                self._kule_durum = on + " · kat temiz, alt kata iniliyor"
            time.sleep(0.4)
            return True
        self._ejder_sayildi = False
        yalniz_boss = bool(self.ayar.get("sadece_boss"))
        if asama == "boss":
            return self._mahzen_boss(k, yas, px, py, on)
        if not (asama == "puzzle" and not k.get("pending") and not k.get("solved")):
            orta = (f, asama)                              # her dalganın başında bir kez odanın ortasına
            if self._ejder_orta != orta and not yalniz_boss:
                if not self._kor_orta_t:
                    self._kor_orta_t = simdi
                if math.hypot(kat["cx"] - px, kat["cy"] - py) > 130 and simdi - self._kor_orta_t < 12:
                    self._yol_git(kat["cx"], kat["cy"])
                    self._kule_durum = on + " · odanın ortasına gidiliyor"
                    time.sleep(0.25)
                    return True
                self._ejder_orta, self._kor_orta_t = orta, 0.0
            self._kule_durum = on + " · %s · %s canavar" % (
                {"w1": "1. dalga", "w2": "2. dalga", "puzzle": "sınav bitti"}.get(asama, asama), k.get("alive", 0))
            return False
        if yalniz_boss:
            self._kule_dur()
            self._kule_durum = on + " · sınav ana hesapta (yalnızca boss)"
            time.sleep(0.4)
            return True
        return self._mahzen_sinav(k, bulmaca, kat, px, py, simdi, yas, on)

    def _mahzen_vur(self) -> bool:
        """Yerinden kıpırdamadan menzildeki bir mahzen canavarına vur (hedefi seçer)."""
        for ad in MAHZEN_CANAVAR:
            if self._hedef_sec(0, ad, False) == "vur":
                return True
        self._ozel_hedef = False
        return False

    def _mahzen_boss(self, k, yas, px, py, on) -> bool:
        isin, kalkan = k.get("beam") or None, k.get("shield") or None
        yalniz_boss = bool(self.ayar.get("sadece_boss"))
        if isin and float(isin.get("el") or 0) + yas < float(isin.get("tot") or 0) and self.ayar.get("kacis", True):
            # dönen ışınlar Kumhan'ın dibine (90 piksel) ulaşmıyor: süpürme bitene kadar dibinde dur
            bx, by = float(isin.get("x") or 0), float(isin.get("y") or 0)
            self._kule_durum = on + " · ışın süpürmesi: Kumhan'ın dibinde"
            if math.hypot(bx - px, by - py) > 45:
                self._kule_git(bx, by)
                time.sleep(0.1)
                return True
            if self._hedef_sec(0, "Kumhan", False) == "vur":
                return False
            time.sleep(0.1)
            return True
        if kalkan and not yalniz_boss:
            durum = self._hedef_sec(0, "Ruh Kavanozu", True)
            self._kule_durum = on + " · kum kalkanı: Ruh Kavanozu kırılıyor (%d kaldı, %d sn)" % (
                len(kalkan.get("jars") or []), max(0.0, float(kalkan.get("left") or 0) - yas) / 1000)
            if durum == "uzak":
                time.sleep(0.15)
                return True
            return False
        self._kule_durum = on + " · boss %%%s · %s canavar%s" % (k.get("boss", "?"), k.get("alive", 0), " · öfkeli" if k.get("rage") else "")
        return False

    def _mahzen_sinav(self, k, bulmaca, kat, px, py, simdi, yas, on) -> bool:
        z = self._mz
        uz = lambda n: math.hypot(n[0] - px, n[1] - py)
        # terazi ve bakış salonlarında canavar birikince araya kısa savaş koy (en çok 20 sn; sonra en az 15 sn bulmaca)
        if bulmaca in ("scale", "gaze"):
            canli = int(k.get("alive") or 0)
            if z["savas"]:
                if canli > 1 and simdi - z["savas"] < 20 and not (bulmaca == "gaze" and (k.get("gaze") or {}).get("st") != "shut"):
                    self._kule_durum = on + " · biriken canavarlar kesiliyor (%d)" % canli
                    return False
                if canli <= 1 or simdi - z["savas"] >= 20:
                    z["savas"], z["ara"] = 0.0, simdi + 15
                    self.arka.istek("Runtime.evaluate", {"expression": DUR_JS, "returnByValue": True})
            elif canli >= 3 and simdi >= z["ara"]:
                z["savas"] = simdi
        if bulmaca == "valves":
            vn = k.get("valve") or {}
            kapali, prog = int(vn.get("shut") or 0), vn.get("prog") or [0] * 4
            acik = [i for i in range(4) if not kapali >> i & 1]
            if not acik:
                return False
            if z["hedef"] not in acik:
                z["hedef"] = min(acik, key=lambda i: uz(kat["vana"][i]) - 400 * float(prog[i] or 0))
            i = z["hedef"]
            self._kule_durum = on + " · %d. vana kapatılıyor (%d/4, kum %%%d)" % (i + 1, 4 - len(acik), 100 * float(vn.get("sand") or 0))
            if uz(kat["vana"][i]) > 45:
                self._yol_git(*kat["vana"][i])
                time.sleep(0.15)
                return True
            self._kule_dur()
            if self._mahzen_vur():                         # vananın önünde beklerken yanındakine vur
                return False
            time.sleep(0.15)
            return True
        if bulmaca == "scale":
            t = k.get("scale") or {}
            w, konan, hedef = [int(x) for x in t.get("w") or []], int(t.get("on") or 0), int(t.get("target") or 0)
            if not w:
                return False
            anahtar = (tuple(w), hedef, konan)
            if z.get("durum") != anahtar:                  # taş oturdu (ya da yeni sayı): sıradakini seç
                z.update(durum=anahtar, hedef=terazi_coz(w, konan, hedef, kat["tas"], px, py), ust=0.0)
            i = z["hedef"]
            if i is None:
                time.sleep(0.2)
                return True
            self._kule_durum = on + " · %d. taşa gidiliyor (kefede %s, hedef %d · tur %d/%s)" % (
                i + 1, t.get("sum", "?"), hedef, int(t.get("round") or 0) + 1, t.get("of", 2))
            tx, ty = kat["tas"][i]
            serit = lambda yy: (kat["cx"] + (-3.6 if tx < kat["cx"] else 3.6) * 64, yy)
            if uz((tx, ty)) < 62:
                # taşın üstündeyiz ama basılmadı (zaten üstündeydik): inip yeniden bas
                z["ust"] = z["ust"] or simdi
                if simdi - z["ust"] > 1.1:
                    z["in"] = simdi + 1.0
                    z["ust"] = 0.0
                if z.get("in", 0) > simdi:
                    self._kule_git(*serit(ty))
                elif uz((tx, ty)) > 25:
                    self._kule_git(tx, ty)
                time.sleep(0.12)
                return True
            if z.get("in", 0) > simdi and uz((tx, ty)) < 110:
                self._kule_git(*serit(ty))
                time.sleep(0.1)
                return True
            # taşlar kenarlarda: ortadaki şeritten geç, başka taşın üstünden geçme
            yan = abs(px - kat["cx"]) > 4.3 * 64
            if yan and (abs(py - ty) > 40 or (px < kat["cx"]) != (tx < kat["cx"])):
                self._kule_git(kat["cx"] + (-3.6 if px < kat["cx"] else 3.6) * 64, py)
            elif abs(py - ty) > 30:
                self._kule_git(*serit(ty))
            else:
                self._kule_git(tx, ty)
            time.sleep(0.12)
            return True
        if bulmaca == "gaze":
            g = k.get("gaze") or {}
            kalan = float(g.get("left") or 0) - yas
            st, var = g.get("st"), int(g.get("got") or 0)
            if st == "look" or (st == "warn" and kalan < 350) or (st not in ("shut", "warn")):
                self.arka.istek("Runtime.evaluate", {"expression": DUR_JS, "returnByValue": True})
                self._kule_durum = on + " · kralın gözleri açık: kıpırdamadan bekleniyor"
                time.sleep(0.1)
                return True
            acik = [i for i in range(6) if not var >> i & 1]
            if not acik:
                return False
            if z["hedef"] not in acik:
                z["hedef"] = min(acik, key=lambda i: uz(kat["goz"][i]))
            i = z["hedef"]
            self._kule_durum = on + " · göz taşına koşuluyor (%d/6)" % (6 - len(acik))
            if uz(kat["goz"][i]) < 40:                     # üstündeyiz ama sayılmadı: ortaya doğru in, yeniden bas
                z["ust"] = z["ust"] or simdi
                if simdi - z["ust"] > 1.2:
                    z["ust"] = 0.0
                    self._kule_git(kat["cx"], kat["cy"])
                    time.sleep(0.6)
                    return True
            else:
                z["ust"] = 0.0
            self._kule_git(*kat["goz"][i])
            time.sleep(0.1)
            return True
        if bulmaca == "shell":
            r = k.get("shell") or {}
            i = ruh_yeri(int(r.get("slot") or 0), r.get("swaps"))
            tx, ty = kat["lahit"][max(0, min(4, i))]
            if r.get("phase") == "pick":
                self._kule_durum = on + " · ruh %d. lahitte: taşına basılıyor (%d/%s)" % (i + 1, int(r.get("round") or 0) + 1, r.get("of", 3))
                if abs(px - tx) > 30 and py < kat["lahit_y"] - 50:
                    self._kule_git(px, kat["lahit_y"])     # başka taşın üstünden geçmeden önce aşağı in
                elif abs(px - tx) > 30:
                    self._kule_git(tx, kat["lahit_y"])
                elif uz((tx, ty)) < 30:
                    z["ust"] = z["ust"] or simdi           # üstündeyiz ama basılmadı: inip yeniden bas
                    if simdi - z["ust"] > 1.0:
                        z["ust"] = 0.0
                        self._kule_git(tx, kat["lahit_y"])
                        time.sleep(0.6)
                else:
                    self._kule_git(tx, ty)
            else:
                # lahitler durana kadar doğru lahdin önünde, taşların altındaki şeritte bekle (taşın üstünde durulursa basış sayılmıyor)
                z["ust"] = 0.0
                self._kule_durum = on + " · ruh izleniyor (tur %d/%s)" % (int(r.get("round") or 0) + 1, r.get("of", 3))
                if py < kat["lahit_y"] - 50 and abs(px - tx) > 30:
                    self._kule_git(px, kat["lahit_y"])
                elif uz((tx, kat["lahit_y"])) > 25:
                    self._kule_git(tx, kat["lahit_y"])
                else:
                    self._kule_dur()
            time.sleep(0.1)
            return True
        return False

    def _buz_sinav(self, k, bulmaca, kat, px, py, simdi, on, v) -> bool:
        """Buzul Kulesi bulmacaları. True: bu tur iş yapıldı (saldırma); False: saldırı akışına bırak."""
        cx, cy = kat["cx"], kat["cy"]
        uz = lambda x, y: math.hypot(x - px, y - py)
        if bulmaca == "shards":                         # süzülen kristallerin üstünden geç
            sh = k.get("shards") or {}
            nok = [(float(p[1]), float(p[2])) for p in (sh.get("pts") or []) if len(p) >= 3]
            if not nok:
                return False
            x, y = min(nok, key=lambda q: uz(*q))
            self._kule_git(x, y)
            self._kule_durum = on + " · kristal toplanıyor (%s/%s)" % (sh.get("got", 0), sh.get("of", "?"))
            time.sleep(0.12)
            return True
        if bulmaca == "mirror":                         # yalnız uyanan (parlayan) surete vur
            m = k.get("mirror") or {}
            ids, cur = [int(x or 0) for x in (m.get("ids") or [])], int(m.get("cur", -1) if m.get("cur") is not None else -1)
            if 0 <= cur < len(ids) and ids[cur]:
                durum = self._hedef_sec(ids[cur], "", True)
                self._kule_durum = on + " · %d. suret uyandı (%d sn)" % (cur + 1, int(m.get("left") or 0) / 1000)
                if durum == "uzak":
                    time.sleep(0.2)
                    return True
                return False
            self._kule_dur()
            self.arka.istek("Runtime.evaluate", {"expression": "(() => { const G = window.__oaOyun; if (G) { try { G.setTarget(0); } catch (e) { } "
                                                 "G.autoAttack = false; G.walkToTarget = false; } })()", "returnByValue": True})
            if uz(cx, cy) > 120:
                self._kule_git(cx, cy)
            self._kule_durum = on + " · sıradaki suretin uyanması bekleniyor (%d kaldı)" % sum(1 for x in ids if x)
            time.sleep(0.3)
            return True
        if bulmaca == "symbols":                        # ortadaki simgenin taşına bas
            sy = k.get("sym") or {}
            cur = int(sy.get("cur", -1) if sy.get("cur") is not None else -1)
            if not 0 <= cur < len(kat["simge"]):
                return False
            ad = ("Kar Tanesi", "Ay", "Yıldız", "Şimşek")[cur] if cur < 4 else str(cur)
            self._kule_durum = on + " · " + self._ejder_bas(px, py, kat, kat["simge"][cur], cur, simdi,
                                                             "%s taşı (%s/%s)" % (ad, sy.get("got", 0), sy.get("of", "?")))
            time.sleep(0.15)
            return True
        if bulmaca == "warmth":                         # gezen sıcak ışığın içinde kal
            w = k.get("warm") or {}
            t = (float(w.get("t") or 0) + float(v.get("buz_yas") or 0)) / 1000 + 0.6    # biraz önünden git
            x = cx + math.sin(t * 0.22) * 5 * 64
            y = cy + math.sin(t * 0.33) * 4.2 * 64
            if uz(x, y) > 35:
                self._kule_git(x, y)
            else:
                self._kule_dur()
            self._kule_durum = on + " · sıcak ışığın içinde (%%%d)" % int(float(w.get("prog") or 0) * 100)
            time.sleep(0.12)
            return True
        if bulmaca == "snowball":                       # kar topunu arkasından iterek rüne götür
            b = k.get("ball") or {}
            if b.get("x") is None:
                return False
            bx, by = float(b["x"]), float(b["y"])
            gx, gy = kat["top_hedef"]
            dx, dy = gx - bx, gy - by
            dl = math.hypot(dx, dy) or 1.0
            ux_, uy_ = dx / dl, dy / dl
            arka_x, arka_y = bx - ux_ * 115, by - uy_ * 115      # topun arkası (itme mesafesinin dışı)
            # oyuncu topun arkasında, doğru hizada mı? (top→oyuncu ile hedef→top aynı yönde)
            ox, oy = px - bx, py - by
            ol = math.hypot(ox, oy) or 1.0
            hiza = (-ox * ux_ - oy * uy_) / ol                 # 1: tam arkada
            if hiza > 0.93 and ol < 150:
                self._kule_git(bx + ux_ * 70, by + uy_ * 70)  # içinden geç: top hedefe yuvarlanır
                durum = "itiliyor"
            elif uz(arka_x, arka_y) < 30:
                self._kule_git(bx + ux_ * 70, by + uy_ * 70)
                durum = "itiliyor"
            else:
                # arkaya geçerken topa çarpma: topun yanından dolaş
                yan = 1 if (ox * uy_ - oy * ux_) >= 0 else -1
                kx, ky = bx + uy_ * yan * 150 - ux_ * 40, by - ux_ * yan * 150 - uy_ * 40
                if ol < 130 and hiza < 0.5:
                    self._kule_git(kx, ky)
                    durum = "topun yanından dolaşılıyor"
                else:
                    self._kule_git(arka_x, arka_y)
                    durum = "topun arkasına geçiliyor"
            self._kule_durum = on + " · kar topu %s (%s/%s, rüne %d px)" % (durum, b.get("n", 0), b.get("of", "?"), dl)
            time.sleep(0.1)
            return True
        if bulmaca == "icicles":                        # kırılmamış mührün yanında dur; daire çıkınca kaçış çeker
            ic = k.get("icicle") or {}
            kirik = int(ic.get("broken") or 0)
            kalan = [j for j in range(len(kat["buz_muhur"])) if not kirik >> j & 1]
            if not kalan:
                return False
            if time.monotonic() - self._kacis_son < 1.9:   # daireden yeni kaçtık: sarkıt düşene kadar dışarıda bekle
                self._kule_dur()
                self._kule_durum = on + " · sarkıt düşüyor, dışarıda bekleniyor"
                time.sleep(0.1)
                return True
            j = min(kalan, key=lambda q: uz(*kat["buz_muhur"][q]))
            mx, my = kat["buz_muhur"][j]
            ml = math.hypot(cx - mx, cy - my) or 1.0
            hx, hy = mx + (cx - mx) / ml * 55, my + (cy - my) / ml * 55
            if uz(hx, hy) > 30:
                self._kule_git(hx, hy)
            else:
                self._kule_dur()
            self._kule_durum = on + " · %d. donmuş mührün yanında (%d/%d kırıldı)" % (j + 1, len(kat["buz_muhur"]) - len(kalan),
                                                                                    len(kat["buz_muhur"]))
            time.sleep(0.12)
            return True
        if bulmaca == "dig":                            # sıcaklık göstergesiyle gömülü rünleri bul
            dg = k.get("dig") or {}
            bulunan = {int(x) for x in (dg.get("found") or [])}
            n = len(kat["gomu"])
            if self._buz_aday is None:
                self._buz_aday = set(range(n))
            self._buz_aday -= bulunan
            if not self._buz_aday:
                self._buz_aday = set(range(n)) - bulunan
            heat = int(dg.get("heat") or 0)
            # gidilecek aday: en yakın
            j = min(self._buz_aday, key=lambda q: uz(*kat["gomu"][q]))
            gx, gy = kat["gomu"][j]
            if uz(gx, gy) > 28:
                self._buz_var_t = 0.0
                self._kule_git(gx, gy)
                self._kule_durum = on + " · %d. noktaya gidiliyor (%d/%s bulundu)" % (j + 1, len(bulunan), dg.get("of", "?"))
            else:
                self._kule_dur()
                if not self._buz_var_t:
                    self._buz_var_t = simdi
                if heat == 3:
                    self._kule_durum = on + " · çok sıcak! rün çıkıyor (%%%d)" % int(float(dg.get("prog") or 0) * 100)
                elif simdi - self._buz_var_t > 0.9:
                    # buradaki ölçüme uymayan adayları ele: hedef olsalar gösterge daha sıcak olurdu
                    self._buz_aday = {q for q in self._buz_aday if q != j and gomu_sicaklik(uz(*kat["gomu"][q])) <= heat}
                    if not self._buz_aday:
                        self._buz_aday = set(range(n)) - bulunan - {j}
                    self._buz_var_t = 0.0
                    self._kule_durum = on + " · burada yok (%s), sıradaki nokta" % ("Soğuk", "Ilık", "Sıcak", "Çok sıcak")[heat]
                else:
                    self._kule_durum = on + " · gösterge okunuyor"
            time.sleep(0.12)
            return True
        return False

    def _lider_takip(self, harita, simdi, d, NPC, NPC_Z, GIR, YER, ad, HARITA_YON) -> bool:
        """Yan hesap: grup liderinin bulunduğu yere git. Lider bir zindandaysa o zindanın bekçisine yürüyüp gir (oyun
        grubun koşusuna katar); lider köydeyse aynı haritada bekçinin yanında bekle. True: bu tur iş yapıldı."""
        try:
            u = self.arka.istek("Runtime.evaluate", {"expression": PARTI_JS, "returnByValue": True})
            p = json.loads((u.get("result") or {}).get("value") or "{}")
        except Exception:
            return False
        if not p.get("grup") or p.get("ben_lider") or p.get("bilinmiyor") or not p.get("lider"):
            neden = ("grupta değilsin ya da grup bilgisi henüz gelmedi" if not p.get("grup") else
                     "bu hesap grubun lideri" if p.get("ben_lider") else
                     "kendini grup listesinde bulamadı" if p.get("bilinmiyor") else "lider bulunamadı")
            if neden != self._takip_neden:
                self._takip_neden = neden
                self.log("Lider takibi çalışmıyor: %s (kendi sırasıyla devam)." % neden)
            return False
        self._takip_neden = ""
        L = p["lider"]
        lh = str(L.get("harita") or "").split("#")[0]
        if lh == "icetower":
            lh = "ice"
        lad = L.get("ad") or "lider"
        if lh in ("tower", "forge", "cave", "dragon", "ice", "crypt"):
            if self.ayar.get({"tower": "kule_kadim", "forge": "kule_kor", "cave": "kule_magara", "dragon": "kule_ejder", "ice": "kule_buz",
                              "crypt": "kule_mahzen"}[lh], lh not in ("dragon", "ice", "crypt")) is False:
                yer = {"tower": "Kadim Kule'de", "forge": "Kor Kulesi'nde", "cave": "Yakamoz Mağarası'nda", "dragon": "Ejder Kulesi'nde",
                       "ice": "Buzul Kulesi'nde", "crypt": "Kadim Mahzen'de"}[lh]
                self._kule_durum = "%s %s; bu zindan bu hesapta kapalı, bekleniyor" % (lad, yer)
                return True
            hedef_harita = YER[lh]
        elif lh == "coast" and not self.ayar.get("kule_magara", True):
            # Rün Sahili'nde yalnızca Yakamoz Mağarası var: tiki kapalıysa ışınlanma, Pazar Köyü'nde bekle
            if harita != "bazaar":
                hedef_harita, lh = "bazaar", None
            else:
                self._kule_dur()
                self._kule_durum = "%s Rün Sahili'nde; Yakamoz Mağarası bu hesapta kapalı, Pazar Köyü'nde bekleniyor" % lad
                return True
        elif lh in ("bazaar", "coast"):
            hedef_harita, lh = lh, None
        else:
            self._kule_durum = "lider (%s) zindanda ya da köyde değil, bekleniyor" % lad
            return True
        if harita not in ("bazaar", "coast"):
            self._kule_durum = "lider takibi: köye dönülmesi bekleniyor"
            return True
        if harita != hedef_harita:
            if simdi >= self._isinlan_t:
                self._isinlan_t = simdi + 30
                js = ("(() => { const S = window.__oaB; if (!S || !S.ws || S.ws.readyState !== 1) return false; "
                      "S.ws.send(JSON.stringify({t: 'travel', map: '%s', req: Math.random().toString(36).slice(2) + Date.now().toString(36), "
                      "confirm: false})); return true; })()" % hedef_harita)
                self.arka.istek("Runtime.evaluate", {"expression": js, "returnByValue": True})
                self.log("Lider takibi: %s ışınlanılıyor (%s orada)." % (HARITA_YON[hedef_harita], lad))
            self._kule_durum = "lider takibi: %s ışınlanılıyor" % HARITA_YON[hedef_harita]
            return True
        nx, ny, nad = (NPC_Z.get(lh) if lh else None) or NPC[harita]
        px, py = (float(d.get("px") or 0), float(d.get("py") or 0)) if d else (nx, ny)
        if math.hypot(nx - px, ny - py) > 200:
            self._yol_git(nx, ny + 128)
            self._kule_durum = "lider takibi: %s yanına yürünüyor" % nad
            return True
        if lh is None:
            self._kule_dur()
            self._kule_durum = "lider takibi: %s ile %s, bekçinin yanında bekleniyor" % (
                lad, {"bazaar": "Pazar Köyü'nde", "coast": "Rün Sahili'nde"}[harita])
            return True
        if simdi >= self._kule_gir_t:
            self._kule_gir_t = simdi + 8
            self.arka.istek("Runtime.evaluate", {"expression": GIR[lh], "returnByValue": True})
            self.log("Lider takibi: %s içeride (%s), girmeye çalışılıyor." % (lad, ad[lh]), rutin=True)
        yon = {"tower": "Kadim Kule'ye", "forge": "Kor Kulesi'ne", "cave": "Yakamoz Mağarası'na", "dragon": "Ejder Kulesi'ne",
               "ice": "Buzul Kulesi'ne", "crypt": "Kadim Mahzen'e"}[lh]
        self._kule_durum = "lider takibi: %s giriliyor (%s içeride)" % (yon, lad)
        return True

    # ---- Yakamoz Mağarası ----
    def _magara_adim(self, d, simdi) -> bool:
        """Mağarada: yakında canavar varsa saldırı akışı (False); yoksa yol boyunca sıradaki bölüme / tahta yürü;
        Deryahan ölünce sandığa gidip aç, sonra çık."""
        try:
            u = self.arka.istek("Runtime.evaluate", {"expression": MAGARA_JS, "returnByValue": True})
            v = json.loads((u.get("result") or {}).get("value") or "{}")
        except Exception:
            self._kopuk = True
            return True
        m = v.get("magara")
        if not m or not m.get("on"):
            self._kule_durum = "mağara bilgisi bekleniyor"
            if simdi >= self._kule_iste_t:
                self._kule_iste_t = simdi + 4
                self.arka.istek("Runtime.evaluate", {"expression": MAGARA_ISTE_JS, "returnByValue": True})
            time.sleep(0.4)
            return True
        px, py = float(d.get("px") or 0), float(d.get("py") or 0)
        nokta, son, sandik = magara_yol(int(m.get("slot") or 0))
        asama = str(m.get("stage") or "")
        if asama in ("chest", "open"):
            if not self._magara_sayildi:
                self._magara_sayildi = True
                self.kule["deryahan"] += 1
                self.log("Deryahan yenildi! (bu oturumda %d) Sandığa gidiliyor." % self.kule["deryahan"])
                self._magara_ac_t = 0.0
                self._magara_cik_t = 0.0
            if asama == "chest":
                if math.hypot(sandik[0] - px, sandik[1] - py) > 150:
                    self._yol_git(*sandik)
                    self._kule_durum = "Deryahan yenildi · sandığa gidiliyor"
                elif int(m.get("chest") or 0) <= 0 and simdi >= self._magara_ac_t:
                    self._magara_ac_t = simdi + 3
                    self.arka.istek("Runtime.evaluate", {"expression": MAGARA_AC_JS, "returnByValue": True})
                    self._kule_durum = "altın sandık açılıyor"
                else:
                    self._kule_dur()
                    self._kule_durum = "altın sandık uyanıyor"
            else:
                if not self._magara_cik_t:
                    self._magara_cik_t = simdi + 4             # ödül penceresi görünsün
                self._kule_durum = "sandık açıldı · mağaradan çıkılıyor"
                if simdi >= self._magara_cik_t:
                    self._magara_cik_t = simdi + 10
                    self.arka.istek("Runtime.evaluate", {"expression": MAGARA_CIK_JS, "returnByValue": True})
            time.sleep(0.4)
            return True
        self._magara_sayildi = False
        if (m.get("slot"), self._magara_slot) and m.get("slot") != self._magara_slot:
            self._magara_slot, self._magara_i = m.get("slot"), None
        if asama == "path" and self.ayar.get("sadece_boss"):
            # yan hesap: yol canavarlarına girmesin, girişte beklesin; mühür açılınca boss'a yürür
            self._kule_dur()
            self._kule_durum = "Yakamoz Mağarası · yol temizleniyor, girişte bekleniyor (yalnızca boss)"
            time.sleep(0.4)
            return True
        bolum = next((i for i, x in enumerate(m.get("sec") or []) if x and int(x[0]) > 0), None)
        hedef_i = son[bolum] if (asama == "path" and bolum is not None) else son[4]
        yer = "bölüm %d/4" % (bolum + 1) if (asama == "path" and bolum is not None) else "Deryahan"
        yakin = float(v.get("yakin") or 1e9)
        # odanın içine gir: bölümün (ya da tahtın) ortasına 260 px'ten uzaksak ve dibimizde (220 px) canavar yoksa
        # yürümeye devam et (uzaktan vuran karakter oda girişinde durup içerideki canavarlara yetişemiyordu)
        ox, oy = nokta[hedef_i]
        if math.hypot(ox - px, oy - py) > 260 and yakin > 220:
            uz = lambda i: math.hypot(nokta[i][0] - px, nokta[i][1] - py)
            j = min(range(len(nokta)), key=uz)
            if self._magara_i is None or (j < self._magara_i - 1 and uz(self._magara_i) > 700):
                self._magara_i = j
            while self._magara_i < hedef_i and uz(self._magara_i) < 100:
                self._magara_i += 1
            self._kule_git(*nokta[min(self._magara_i, hedef_i)])
            self._kule_durum = "Yakamoz Mağarası · %s · odanın içine giriliyor" % yer
            time.sleep(0.3)
            return True
        if yakin < 650:
            self._kule_durum = "Yakamoz Mağarası · %s · savaş" % yer + (
                (" · Deryahan %%%s" % m.get("boss")) if m.get("boss") is not None else "")
            return False                                    # saldırı akışı
        # yakında canavar yok: yolda bir sonraki noktaya yürü
        # yol sırası yalnızca ileri gider (iki nokta arasında gidip gelmesin); ölüp girişe dönünce yeniden bulunur
        uz = lambda i: math.hypot(nokta[i][0] - px, nokta[i][1] - py)
        j = min(range(len(nokta)), key=uz)
        if self._magara_i is None or (j < self._magara_i - 1 and uz(self._magara_i) > 700):
            self._magara_i = j
        while self._magara_i < hedef_i and uz(self._magara_i) < 100:
            self._magara_i += 1
        hx, hy = nokta[min(self._magara_i, hedef_i)]
        self._kule_git(hx, hy)
        self._kule_durum = "Yakamoz Mağarası · %s · yürünüyor" % yer
        time.sleep(0.3)
        return True

    # ---- Kor Kulesi ----
    def _kor_git(self, px, py, hedef, kat, engel) -> None:
        x, y = kor_yol((px, py), hedef, engel, kat["dugum"].values())
        self._kule_git(x, y)

    def _kor_adim(self, d, simdi) -> bool:
        """Kor Kulesi: dalgalarda ve Karademir'de False (saldırı akışı); bulmacada kalıpları/közü çöz."""
        try:
            u = self.arka.istek("Runtime.evaluate", {"expression": KOR_JS, "returnByValue": True})
            v = json.loads((u.get("result") or {}).get("value") or "{}")
        except Exception:
            self._kopuk = True
            return True
        k = v.get("kor")
        if not k or not k.get("on") or not k.get("f"):
            self._kule_durum = "Kor Kulesi bilgisi bekleniyor"
            if simdi >= self._kule_iste_t:
                self._kule_iste_t = simdi + 4
                self.arka.istek("Runtime.evaluate", {"expression": KOR_ISTE_JS, "returnByValue": True})
            time.sleep(0.4)
            return True
        f, asama, bekleyen = int(k.get("f")), str(k.get("stage") or ""), k.get("pending")
        kat = kor_kat(int(k.get("slot") or 0), f)
        px, py = float(d.get("px") or 0), float(d.get("py") or 0)
        asama_ad = {"w1": "1. dalga", "w2": "2. dalga", "puzzle": "bulmaca", "w3": "3. dalga (elitler)",
                    "boss": "Karademir", "done": "kat temiz"}.get(asama, asama)
        anahtar = (int(k.get("slot") or 0), f)
        if anahtar != self._kor_son:
            self._kor_son = anahtar
            self._kor_bilinen = {}
            self._kor_cik = -1
            self.log("Kor Kulesi · %d. kat" % f + (" — Karademir" if f >= 3 else ""), rutin=True)
        if asama == "done":
            if f >= 3:
                if not self._kor_sayildi:
                    self._kor_sayildi = True
                    self.kule["karademir"] += 1
                    self.log("Karademir yenildi! (bu oturumda %d) Kapıdan çıkılıyor." % self.kule["karademir"])
                self._kule_durum = "Karademir yenildi, kapıdan çıkılıyor"
                self._kor_git(px, py, kat["kapi"], kat, [kat["ors"]])
            else:
                self._kule_durum = "%d. kat temiz, üst kata geçiliyor" % f
            time.sleep(0.4)
            return True
        self._kor_sayildi = False
        if asama in ("w1", "w2"):
            self._kor_bilinen = {}                        # her bulmaca temiz hafızayla başlasın (eski koşudan kalmasın)
            self._kor_kipir = None
        cozucu = bool(self.ayar.get("kor_bulmaca", KOPYA == 1)) or int(k.get("members") or 1) <= 1
        bulmaca_vakti = asama == "puzzle" and not bekleyen
        # bulmaca öncesi (ya da çözen biz değilsek bulmaca boyunca) taşlardan uzak dur: kapı girişinde bekle
        if (bekleyen == "puzzle" and not cozucu) or (bulmaca_vakti and not cozucu):
            if math.hypot(px - kat["park"][0], py - kat["park"][1]) > 40:
                self._kor_git(px, py, kat["park"], kat, kat["tas"][:6] + [kat["ors"]])
            else:
                self._kule_dur()
            self._kule_durum = "%d. kat · bulmacayı grup arkadaşı çözüyor, girişte bekleniyor" % f
            time.sleep(0.3)
            return True
        if not bulmaca_vakti:
            # kata girince (ve bulmacadan sonra elit dalgadan önce) odanın ortasına yürü: canavarlar etraftaki
            # yarıklardan çıkıyor, kapı girişinden çoğuna yetişilmiyor. Örsün çevresinden dolaşarak git.
            orta = (int(k.get("slot") or 0), f, "son" if asama in ("puzzle", "w3") else "ilk")
            if self._kor_orta != orta and asama in ("w1", "w2", "puzzle", "w3", "boss") and not self.ayar.get("sadece_boss"):
                if not self._kor_orta_t:
                    self._kor_orta_t = simdi
                mx, my = kat["merkez"]
                if math.hypot(mx - px, my - py) > 90 and simdi - self._kor_orta_t < 12:
                    self._kor_git(px, py, (mx, my - 64), kat, [kat["ors"]])
                    self._kule_durum = "%d. kat · %s · odanın ortasına gidiliyor" % (f, asama_ad)
                    time.sleep(0.25)
                    return True
                self._kor_orta, self._kor_orta_t = orta, 0.0
                self._kule_dur()
            alive = k.get("alive", 0)
            self._kule_durum = "%d. kat · %s · %s canavar" % (f, asama_ad, alive) + (
                (" · Karademir %%%s" % k.get("boss")) if k.get("boss") is not None else "")
            return False                                   # saldırı akışı
        if k.get("puzzle") == "ember":
            e = k.get("ember") or {}
            if e.get("spot", -1) is not None and int(e.get("spot", -1)) >= 0:
                x, y = kat["koz"][int(e["spot"]) % 8]
                self._yol_git(x, y)
                self._kule_durum = "%d. kat · Kor Taşıma %s/%s · köze gidiliyor" % (f, e.get("done", 0), e.get("need", 3))
            elif e.get("carrier"):
                self._yol_git(*kat["ors"])                # örsün karesi dolu: yanındaki boş kareye (110 px yeter)
                self._kule_durum = "%d. kat · Kor Taşıma %s/%s · köz örse taşınıyor (%d sn)" % (
                    f, e.get("done", 0), e.get("need", 3), int(float(e.get("cool") or 0) / 1000))
            else:
                self._kule_dur()
                self._kule_durum = "%d. kat · Kor Taşıma %s/%s · yeni köz bekleniyor" % (f, e.get("done", 0), e.get("need", 3))
            time.sleep(0.2)
            return True
        # Döküm Kalıpları: açılan sembolleri hatırla, eşleri sırayla aç
        m = k.get("mold") or {}
        n = int(m.get("n") or 0)
        goster = list(m.get("show") or [])
        bulundu = int(m.get("found") or 0)
        if not n or len(goster) != n:
            time.sleep(0.3)
            return True
        tas = kat["tas"][:n]
        for i, sm in enumerate(goster):
            if sm is not None and int(sm) >= 0:
                self._kor_bilinen[i] = int(sm)
        acik = [i for i in range(n) if not bulundu >> i & 1 and goster[i] is not None and int(goster[i]) >= 0]
        uzak = lambda i: math.hypot(tas[i][0] - px, tas[i][1] - py)
        ustunde = next((i for i in range(n) if uzak(i) < 58), -1)
        # takılma bekçisi: bulmacada 8 sn kıpırdamadıysak hafızayı sıfırla ve durumu oyundan yeniden iste
        if self._kor_kipir is None or math.hypot(px - self._kor_kipir[0], py - self._kor_kipir[1]) > 24:
            self._kor_kipir = (px, py, simdi)
        elif simdi - self._kor_kipir[2] > 8:
            self._kor_kipir = (px, py, simdi)
            self._kor_bilinen = {i: int(goster[i]) for i in range(n) if goster[i] is not None and int(goster[i]) >= 0}
            self._kor_cik = -1
            self.arka.istek("Runtime.evaluate", {"expression": KOR_ISTE_JS, "returnByValue": True})
            self.log("Döküm Kalıpları: 8 sn ilerleme yok, taş hafızası sıfırlandı.", rutin=True)
        if len(acik) >= 2:                                 # yanlış eşleşme: taşlar kapanana kadar bekle
            self._kule_dur()
            self._kule_durum = "%d. kat · Döküm Kalıpları · taşlar kapanıyor" % f
            time.sleep(0.25)
            return True
        kalan = [i for i in range(n) if not bulundu >> i & 1]
        bilinmeyen = [i for i in kalan if i not in self._kor_bilinen]
        hedef = -1
        if len(acik) == 1:
            p = acik[0]
            es = [i for i in kalan if i != p and self._kor_bilinen.get(i) == self._kor_bilinen.get(p)]
            hedef = es[0] if es else (min((i for i in bilinmeyen if i != p), key=uzak, default=-1))
        else:
            ciftler = [i for i in kalan if any(j != i and self._kor_bilinen.get(j) == self._kor_bilinen.get(i)
                                               for j in kalan if j in self._kor_bilinen and i in self._kor_bilinen)]
            hedef = min(ciftler, key=uzak) if ciftler else min(bilinmeyen, key=uzak, default=-1)
        if hedef < 0:
            # hafıza oyunla çelişiyor (eski bilgi): hafızayı oyunun gösterdiğine indir, kalan kapalı taşlardan birine git
            self._kor_bilinen = {i: int(goster[i]) for i in range(n) if goster[i] is not None and int(goster[i]) >= 0}
            adaylar = [i for i in kalan if i not in acik]
            if not adaylar:
                time.sleep(0.3)
                return True
            hedef = min(adaylar, key=uzak)
            self.log("Döküm Kalıpları: taş hafızası tutmadı, sıfırlandı.", rutin=True)
        # hedef taşın üstündeysek ama taş kapalıysa (sayılmadı): inip yeniden bas
        if ustunde == hedef and hedef not in acik:
            if self._kor_cik != hedef:
                self._kor_cik = hedef
            hx, hy = tas[hedef]
            self._kule_git(hx, hy + 2 * 64 if hy < kat["merkez"][1] - 64 else hy - 2 * 64)
            self._kule_durum = "%d. kat · Döküm Kalıpları · taştan inip yeniden basılıyor" % f
            time.sleep(0.25)
            return True
        if self._kor_cik == hedef and uzak(hedef) < 90:
            hx, hy = tas[hedef]
            self._kule_git(hx, hy + 2 * 64 if hy < kat["merkez"][1] - 64 else hy - 2 * 64)
            time.sleep(0.25)
            return True
        self._kor_cik = -1
        # yalnızca kapalı taşlardan kaçın (bulunmuş / açık taşa basmak oyunda bir şey yapmaz); yanından geçtiğimiz
        # taşı da sayma (başlangıç noktası onun payının içindeyse hiçbir yol açık görünmüyor, karakter gidip geliyordu)
        engel = [t for i, t in enumerate(tas) if i != hedef and i != ustunde and not bulundu >> i & 1 and i not in acik] \
            + [kat["ors"]]
        self._kor_git(px, py, tas[hedef], kat, engel)
        es_ad = KOR_SEMBOL[self._kor_bilinen[hedef] % 5] if hedef in self._kor_bilinen else "?"
        self._kule_durum = "%d. kat · Döküm Kalıpları %d/%d çift · %d. taşa (%s)" % (
            f, bin(bulundu).count("1") // 2, n // 2, hedef + 1, es_ad)
        time.sleep(0.2)
        return True

    def telefon(self, baslik: str, metin: str, oncelik: int = 4) -> None:
        konu = str(self.ayar.get("telefon_konu", "") or "")
        if konu:
            telefon_bildir(konu, "%s · %s" % (self.karakter or KOPYA_AD, baslik), metin, oncelik,
                           lambda ok, h: (not ok) and self.log("Telefona bildirim gönderilemedi: " + h))

    def kontrol_kalan(self):
        """Sonraki bot kontrolüne kalan süre (sn) aralığı (en erken, en geç) ya da None (henüz bilinmiyor)."""
        t = float(self.ayar.get("son_kontrol") or 0)
        if not t:
            return None
        gecen = time.time() - t
        return 55 * 60 - gecen, 65 * 60 - gecen

    def _boss_modu(self):
        """Kulelerde yalnızca boss: None (kulede değil, normal akış), 'bekle', 'yaklas', 'yok' ya da 'vur'."""
        simdi = time.monotonic()
        if simdi - self._bm_zaman < 0.25:
            return self._bm_son
        try:
            if simdi >= self._bm_dinle_t:              # kule / Kor Kulesi mesajlarını dinlemeye başla
                self._bm_dinle_t = simdi + 3
                self._kule_oku()
                self.arka.istek("Runtime.evaluate", {"expression": KOR_JS, "returnByValue": True})
                self.arka.istek("Runtime.evaluate", {"expression": MAGARA_JS, "returnByValue": True})
                self.arka.istek("Runtime.evaluate", {"expression": EJDER_JS, "returnByValue": True})
            u = self.arka.istek("Runtime.evaluate", {"expression": BOSS_HEDEF_JS, "returnByValue": True})
            v = json.loads((u.get("result") or {}).get("value") or "{}")
        except Exception:
            v = {}
        sonuc = None
        if v.get("ok") and not v.get("kule"):
            sonuc = "disari"
            if self._bm_yazi != "disari":
                self._bm_yazi = "disari"
                self.log("Yalnızca boss açık: zindan dışında saldırılmıyor.", rutin=True)
        elif v.get("ok") and v.get("kule"):
            sonuc = v.get("durum")
            if sonuc == "bekle" and not v.get("bilgi") and simdi >= self._kule_iste_t:
                self._kule_iste_t = simdi + 4                 # kat bilgisi henüz gelmedi: oyundan iste
                self.arka.istek("Runtime.evaluate", {"expression": {"tower": KULE_ISTE_JS, "forge": KOR_ISTE_JS, "dragon": EJDER_ISTE_JS, "icetower": BUZ_ISTE_JS, "crypt": MAHZEN_ISTE_JS}.get(v.get("harita"), MAGARA_ISTE_JS),
                                                     "returnByValue": True})
            if sonuc == "yok" and v.get("harita") == "cave":
                # mağarada boss uzakta (ör. ölüp girişte doğduysa): yol boyunca tahta yürü
                nokta, son, _s = magara_yol(int(v.get("slot") or 0))
                px, py = float(v.get("px") or 0), float(v.get("py") or 0)
                uz = lambda i: math.hypot(nokta[i][0] - px, nokta[i][1] - py)
                j = min(range(len(nokta)), key=uz)
                if self._magara_i is None or (j < self._magara_i - 1 and uz(self._magara_i) > 700):
                    self._magara_i = j
                while self._magara_i < son[4] and uz(self._magara_i) < 100:
                    self._magara_i += 1
                self._kule_git(*nokta[min(self._magara_i, son[4])])
            yazi = {"bekle": "boss katı bekleniyor (vurmuyor)", "yok": "boss aranıyor",
                    "yaklas": "%s'a yaklaşılıyor" % v.get("ad", "boss"),
                    "vur": "%s'a vuruluyor (%%%s)" % (v.get("ad", "boss"), v.get("can"))}.get(sonuc, "")
            if yazi != self._bm_yazi:
                self._bm_yazi = yazi
                if sonuc in ("bekle", "vur"):
                    self.log("Yalnızca boss: " + yazi, rutin=True)
        self._bm_son, self._bm_zaman = sonuc, simdi
        return sonuc

    def _hedef_turu(self) -> str:
        """'canavar' / 'oyuncu' (bırakıldı) / 'bos' / 'yok' (oyun bilgisi okunamadı). 0,2 sn önbellekli."""
        simdi = time.monotonic()
        if simdi - self._ht_zaman < 0.2:
            return self._ht_son
        try:
            u = self.arka.istek("Runtime.evaluate", {"expression": HEDEF_TURU_JS, "returnByValue": True})
            v = str((u.get("result") or {}).get("value") or "yok")
        except Exception:
            v = "yok"
        if v == "oyuncu" and simdi - self._ht_uyari > 10:
            self._ht_uyari = simdi
            self.log("Hedef bir oyuncuydu: bırakıldı (oyuncuya saldırma açık).")
        self._ht_son, self._ht_zaman = v, (0.0 if v == "oyuncu" else simdi)
        return v

    def _zindan_cik(self) -> bool:
        """Saldırı modunda: Kadim Kule'de Azrail ya da Kor Kulesi'nde Karademir yenildiyse kapıya yürüyüp çık.
        True: çıkış işi yapılıyor (bu tur saldırma)."""
        try:
            d = self._kule_oku()
        except Exception:
            return False
        harita, simdi = d.get("harita"), time.monotonic()
        if harita == "tower":
            k = d.get("kule") or {}
            if self._azrail_yok(d, k, simdi):
                return True
            if not (k.get("done") and k.get("puzzle") == "boss"):
                self._cik_bas_t = 0.0
                return False
            f, istek, kapi = int(k.get("f") or 10), KULE_AYRIL_JS, kule_kat(int(k.get("f") or 10), "boss")["kapi"]
        elif harita == "forge":
            try:
                u = self.arka.istek("Runtime.evaluate", {"expression": KOR_JS, "returnByValue": True})
                k = (json.loads((u.get("result") or {}).get("value") or "{}").get("kor")) or {}
            except Exception:
                return False
            if not (k.get("on") and k.get("stage") == "done" and int(k.get("f") or 0) >= 3):
                self._cik_bas_t = 0.0
                return False
            kat = kor_kat(int(k.get("slot") or 0), 3)
            istek = "(() => { const S = window.__oaB; if (S && S.ws && S.ws.readyState === 1) { S.ws.send('{\"t\":\"forge\",\"op\":\"leave\"}'); return true; } return false; })()"
            kapi = kor_yol((float(d.get("px") or 0), float(d.get("py") or 0)), kat["kapi"], [kat["ors"]], kat["dugum"].values())
        elif harita in ("dragon", "icetower", "crypt"):
            son_kat = 5 if harita == "crypt" else 10
            try:
                u = self.arka.istek("Runtime.evaluate", {"expression": EJDER_JS, "returnByValue": True})
                k = (json.loads((u.get("result") or {}).get("value") or "{}").get({"dragon": "ejder", "icetower": "buz"}.get(harita, "mahzen"))) or {}
            except Exception:
                return False
            if not (k.get("on") and k.get("stage") == "done" and int(k.get("f") or 0) >= son_kat):
                self._cik_bas_t = 0.0
                return False
            istek = {"dragon": EJDER_CIK_JS, "icetower": BUZ_CIK_JS}.get(harita, MAHZEN_CIK_JS)
            kapi = mahzen_kat(5)["kapi"] if harita == "crypt" else ejder_kat(10)["kapi"]
        elif harita == "cave":
            try:
                u = self.arka.istek("Runtime.evaluate", {"expression": MAGARA_JS, "returnByValue": True})
                k = (json.loads((u.get("result") or {}).get("value") or "{}").get("magara")) or {}
            except Exception:
                return False
            if not (k.get("on") and k.get("stage") in ("chest", "open")):
                self._cik_bas_t = 0.0
                return False
            # sandığı açan herkese ödül verir: açılınca (ya da 25 sn sonra) mağaradan çık
            if not self._cik_bas_t:
                self._cik_bas_t = simdi
                self.log("Deryahan yenildi: sandık açılınca mağaradan çıkılacak.")
                self._zindan_bitti(ZINDAN_BOSS["cave"])
            # sandık açılınca herkese ödül dağıtılır: açılmadan çıkma (mağara 2 dk sonra zaten kapanır)
            if k.get("stage") == "open" and simdi - self._cik_bas_t > 3 or simdi - self._cik_bas_t > 100:
                self.arka.istek("Runtime.evaluate", {"expression": MAGARA_CIK_JS, "returnByValue": True})
            self._cik_kontrol_t = simdi + 3
            return False
        else:
            self._cik_bas_t = 0.0
            return False
        if not self._cik_bas_t:
            self._cik_bas_t = simdi
            self.log("Kule bitti: kapıdan köye dönülüyor.")
            self._zindan_bitti(ZINDAN_BOSS[harita])
        self._yol_git(*kapi)
        if simdi - self._cik_bas_t > 15:
            self.arka.istek("Runtime.evaluate", {"expression": istek, "returnByValue": True})
        self._cik_kontrol_t = simdi + 1
        time.sleep(0.5)
        return True

    # ---- Yılbaşı Okeyi ----
    def okey_baslat(self, en_cok: int = 99) -> None:
        if self._okey_calisiyor:
            return
        self._okey_calisiyor = True
        self.okey_durum = "Okey: bağlanılıyor…"
        threading.Thread(target=self._okey_dongu, args=(en_cok,), daemon=True).start()

    def okey_durdur(self) -> None:
        self._okey_calisiyor = False

    def _okey_dongu(self, en_cok: int) -> None:
        g = ArkaPlanGonderici()
        try:
            g.baglan(str(self.ayar.get("sekme_ara", "")).strip())
            g.istek("Runtime.evaluate", {"expression": BOSS_WS_JS, "returnByValue": True})
        except Exception as e:
            self.okey_durum = "Okey: oyun sayfasına bağlanılamadı (%s)" % e
            self.log(self.okey_durum)
            self._okey_calisiyor = False
            return

        def oku(gonder=None):
            u = g.istek("Runtime.evaluate", {"expression": OKEY_JS % (json.dumps(json.dumps(gonder)) if gonder else "null"),
                                             "returnByValue": True})
            return json.loads((u.get("result") or {}).get("value") or "{}")

        def gonder_bekle(mesaj, sure=6.0):
            no = int(oku().get("no") or 0)
            oku(mesaj)
            bitis = time.monotonic() + sure
            while time.monotonic() < bitis and self._okey_calisiyor:
                v = oku()
                if int(v.get("no") or 0) > no:
                    return v
                time.sleep(0.15)
            return oku()

        oynanan = kazanilan = 0
        try:
            hazir_bitis = time.monotonic() + 15
            while not oku().get("hazir") and time.monotonic() < hazir_bitis:
                time.sleep(0.5)                            # oyunun bağlantısı yakalansın
            while self._okey_calisiyor and oynanan < en_cok:
                v = gonder_bekle({"t": "okey", "op": "open"})
                oyun = (v.get("okey") or {}).get("g")
                if not oyun:
                    v = gonder_bekle({"t": "okey", "op": "start"})
                    oyun = (v.get("okey") or {}).get("g")
                    if not oyun:
                        self.okey_durum = "Okey: Okey Kartı Seti yok ya da etkinlik kapalı (%d oyun, %d sandık)" % (oynanan, kazanilan)
                        self.log(self.okey_durum)
                        break
                    self.log("Okey: yeni oyun başladı (1 Okey Kartı Seti harcandı).")
                while self._okey_calisiyor:
                    h = [int(c) for c in oyun.get("h") or []]
                    x = [int(c) for c in oyun.get("x") or []]
                    puan = int(oyun.get("s") or 0)
                    bilinmeyen = [c for c in range(24) if c not in h and c not in x]
                    hamle, kartlar = okey_hamle(h, bilinmeyen, puan)
                    ad = lambda c: "%s %d" % (("Kırmızı", "Yeşil", "Mavi")[c // 8], c % 8 + 1)
                    if hamle == "meld":
                        k, p = okey_per(tuple(kartlar))
                        self.okey_durum = "Okey: %d puan · per: %s (%s, +%d)" % (puan, ", ".join(ad(c) for c in kartlar), k, p)
                    elif hamle == "drop":
                        self.okey_durum = "Okey: %d puan · atılıyor: %s (destede %d)" % (puan, ad(kartlar[0]), len(bilinmeyen))
                    else:
                        self.okey_durum = "Okey: %d puan · bitiriliyor" % puan
                    time.sleep(random.uniform(0.7, 1.3))
                    v = gonder_bekle({"t": "okey", "op": hamle, "c": kartlar})
                    o = v.get("okey") or {}
                    if o.get("end") or not o.get("g"):
                        son = o.get("end") or v.get("son") or {}
                        oynanan += 1
                        if son.get("win"):
                            kazanilan += 1
                        self.okey_durum = "Okey bitti: %s puan — %s (%d oyun, %d sandık)" % (
                            son.get("s", puan), "Okey Sandığı kazanıldı!" if son.get("win") else
                            "eşik %s, sandık çıkmadı" % son.get("thr", 180), oynanan, kazanilan)
                        self.log(self.okey_durum)
                        time.sleep(2.0)
                        break
                    oyun = o.get("g")
        except Exception as e:
            self.okey_durum = "Okey: hata %r" % e
            self.log(self.okey_durum)
        finally:
            self._okey_calisiyor = False
            try:
                g.kapat()
            except Exception:
                pass

    def kule_ozet(self) -> str:
        k = self.kule
        return "Bu oturumda yenilen: Azrail %d · Karademir %d · Deryahan %d · Yalazhan %d · Ayazhan %d · Kumhan %d" % (
            k["azrail"], k["karademir"], k["deryahan"], k["yalazhan"], k["ayazhan"], k["kumhan"])

    def bahce_ozet(self) -> str:
        t = self.bahce["toplanan"]
        if not t:
            return "Henüz bitki toplanmadı."
        return "Toplanan: %d (%s)" % (sum(t.values()), ", ".join("%s %d" % (k, v) for k, v in sorted(t.items(), key=lambda x: -x[1])))

    def balik_ozet(self) -> str:
        t = self.balik["tutulan"]
        toplam = sum(t.values())
        if not toplam and not self.balik["kacan"]:
            return "Henüz balık tutulmadı."
        ayrinti = ", ".join("%s %d" % (k, v) for k, v in sorted(t.items(), key=lambda x: -x[1]))
        return "Tutulan: %d%s · Kaçan: %d" % (toplam, (" (" + ayrinti + ")") if ayrinti else "", self.balik["kacan"])

    def _xp_guncelle(self) -> None:
        """TP çubuğundaki artışı topla (yalnızca program çalışırken). Seviye atlayınca çubuk sıfırlanır: aradaki fark eklenir."""
        xp, lv = self._hud.get("xp"), self._hud.get("lv")
        if not xp or not xp[1]:
            return
        if self._xp_son and self.calisiyor:
            pc, pm, plv = self._xp_son
            if lv and plv and lv > plv:
                self.ozet["tp"] += max(0, pm - pc) + xp[0]
                self.ozet["seviye"] += lv - plv
            elif (not lv or lv == plv) and xp[0] >= pc:
                self.ozet["tp"] += xp[0] - pc
        self._xp_son = (xp[0], xp[1], lv)
        self._xp_eksik = (xp[1] - xp[0], lv)

    def _para_guncelle(self) -> None:
        """Öz ve Mücevher artışını topla (yalnızca program çalışırken; harcamalar düşülmez, sayılmaz)."""
        for ad in ("oz", "muc"):
            v = self._hud.get(ad)
            if v is None:
                continue
            onceki = self._para_son.get(ad)
            if onceki is not None and self.calisiyor and v > onceki:
                self.ozet[ad] += v - onceki
            self._para_son[ad] = v

    def ozet_yazi(self) -> str:
        """Pencere için: çalışma süresi, kazanılan TP, saatlik TP, ölüm sayısı."""
        o = self.ozet
        sure = o["sure"] + ((time.monotonic() - o["bas"]) if self.calisiyor and o["bas"] else 0)
        if sure < 1:
            return "Kazanç: henüz çalışmadı"
        tp = o["tp"]
        saatlik = tp * 3600 / sure if sure >= 60 else 0
        y = "Süre %s · TP +%s" % (sure_yazi(sure), sayi_yaz(tp))
        if saatlik:
            y += " (saatte %s)" % sayi_yaz(saatlik)
        if o["seviye"]:
            y += " · %d seviye" % o["seviye"]
        if o.get("oz"):
            y += " · Öz +%s" % sayi_yaz(o["oz"]) + ((" (saatte %s)" % sayi_yaz(o["oz"] * 3600 / sure)) if sure >= 60 else "")
        if o.get("muc"):
            y += " · Mücevher +%s" % sayi_yaz(o["muc"])
        y += " · Ölüm %d" % o["olum"]
        if sum(self.balik["tutulan"].values()):
            y += " · Balık %d" % sum(self.balik["tutulan"].values())
        if sum(self.bahce["toplanan"].values()):
            y += " · Ot %d" % sum(self.bahce["toplanan"].values())
        if saatlik and getattr(self, "_xp_eksik", None) and self._xp_eksik[0] > 0:
            y += " · seviyeye ~%s" % sure_yazi(self._xp_eksik[0] / saatlik * 3600)
        return y

    def durdur(self, neden: str = "", ses: bool = False) -> None:
        with self._kilit:
            if self.calisiyor and self.ozet["bas"]:
                self.ozet["sure"] += time.monotonic() - self.ozet["bas"]
                self.ozet["bas"] = 0.0
            self.calisiyor = False
        self._rapor_tik(True)
        threading.Thread(target=self._durunca_birak, daemon=True).start()
        if neden:
            self.hata = neden
            self.log("Durdu: " + neden)
        if ses:
            bip()
            if neden and self.ayar.get("telefon_dur", True):
                self.telefon("Durdu", neden, 4)

    # ---- Krallık Savaşı molası ----
    def _mola_js(self, islem: str, kar="", kanal="") -> dict:
        arg = ", ".join(json.dumps(x) for x in (islem, str(kar), str(kanal)))
        u = self.arka.istek("Runtime.evaluate", {"expression": MOLA_JS % arg, "returnByValue": True})
        return json.loads((u.get("result") or {}).get("value") or "{}")

    def _mola_vakti(self) -> bool:
        """Çıkış saati geldi mi? Zindandaysa bitmesi için 4 dakikaya kadar beklenir. Çıkış saatinden 5 dakika sonra
        artık çıkılmaz: savaştan önceki 60 dakikada oyunda görülmüş hesapta çıkmak puanı korumaz."""
        gecen = (tr_dk() - saat_dk(self.ayar.get("mola_cik"), 1285)) % 1440
        gun = int((time.time() + 3 * 3600) // 86400)
        if gecen >= 5 or getattr(self, "_mola_gun", None) == gun:
            return False
        if gecen >= 4:
            return True
        if time.monotonic() < getattr(self, "_mola_bak", 0):
            return False
        self._mola_bak = time.monotonic() + 5
        try:
            harita = self._mola_js("oku").get("harita", "")
        except Exception:
            return False
        if harita in ZINDAN_HARITA:
            if getattr(self, "_mola_log", None) != gun:
                self._mola_log = gun
                self.log("Savaş molası: zindanın bitmesi bekleniyor (en çok 4 dk).")
            return False
        return True

    def _savas_molasi(self) -> None:
        self._mola_gun = int((time.time() + 3 * 3600) // 86400)
        try:
            d = self._mola_js("cik")
        except Exception:
            d = {}
        if not d.get("cikti"):
            self.log("Savaş molası: oyundan çıkılamadı (oyun ekranı bulunamadı).")
            self.telefon("Savaş molası", "Oyundan çıkılamadı, elle çıkman gerekiyor.", 4)
            return
        gir = saat_dk(self.ayar.get("mola_gir"), 1355)
        kalan = (gir - tr_dk()) % 1440
        self.molada = True
        self.log("Savaş molası: oyundan çıkıldı. %02d:%02d'de geri girilecek." % (gir // 60, gir % 60))
        try:
            son = time.time() + kalan * 60          # uyku modundan sonra da doğru saat
            while self.calisiyor and not self.kapat and time.time() < son:
                if not self.ayar.get("savas_mola"):
                    self.log("Savaş molası kapatıldı: hemen geri giriliyor.")
                    break
                self.mola_kalan = son - time.time()
                time.sleep(0.5)
            if not self.calisiyor or self.kapat:
                self.log("Savaş molası sırasında durduruldu: oyuna elle girebilirsin.")
                return
            self._moladan_don(d.get("kar"), d.get("kanal"))
        finally:
            self.molada, self.mola_kalan = False, 0

    def _moladan_don(self, kar, kanal) -> None:
        bas = time.monotonic()
        while self.calisiyor and not self.kapat and time.monotonic() - bas < 1200:
            try:
                d = self._mola_js("gir", kar, kanal)
            except Exception:
                g = ArkaPlanGonderici()              # sekme yenilendiyse yeniden bağlan
                try:
                    g.baglan(str(self.ayar.get("sekme_ara", "")).strip())
                    self.arka = g
                except Exception:
                    g.kapat()
                time.sleep(3)
                continue
            if d.get("ekran") == "oyun" and d.get("harita"):
                simdi = time.monotonic()
                self._sonraki.update({"hedef": simdi + 2, "hedef_akilli": 0.0, "atak": simdi + 2})
                self._hud, self._hud_zaman, self._xp_son = {}, 0.0, None
                self._hareket_sifirla, self._bahce_kanca = True, False
                self.log("Savaş molası bitti: oyuna girildi, devam ediliyor.")
                return
            if d.get("ekran") == "oyun":             # yükleniyor: oyun nesnesini bul
                self._ht_zaman = 0.0
                self._hedef_turu()
            elif d.get("ekran") == "giris":
                break
            elif d.get("ekran") == "karakter" and not d.get("var"):
                break
            time.sleep(4)
        if self.calisiyor:
            self.telefon("Savaş molası", "Oyuna geri girilemedi, elle girmen gerekiyor.", 5)
            self.durdur("Savaş molasından sonra oyuna geri girilemedi.", ses=True)

    def _olcum_dosya(self) -> str:
        return os.path.join(os.path.dirname(os.path.abspath(__file__)), "oto_atak_olcum_%d.json" % KOPYA)

    def _olcum_oku(self) -> dict:
        try:
            with open(self._olcum_dosya(), encoding="utf-8") as f:
                d = json.load(f)
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def _olcum_yaz(self) -> None:
        try:
            with open(self._olcum_dosya(), "w", encoding="utf-8") as f:
                json.dump(self._olcum, f, ensure_ascii=False, indent=1)
        except OSError:
            pass

    def _iksir_say(self):
        """Çantadaki iksir (alınanlar düşülmüş): iki okuma arasındaki fark, içilen iksirdir."""
        try:
            u = self.arka.istek("Runtime.evaluate", {"expression": IKSIR_OKU_JS, "returnByValue": True})
            d = json.loads((u.get("result") or {}).get("value") or "{}")
            return d["iksir"] - getattr(self, "_iksir_alinan", 0) if d.get("ok") else None
        except Exception:
            return None

    def _oz_koru(self, d: dict, asil: str, simdi: float, a: dict) -> None:
        """İksir yedeği (iksir + özle alınabilecekler) az saat yetecekse tasarrufa geç, üç katı olunca bırak."""
        if not a.get("oz_koru", False):
            self._tasarruf = self._kolay = False
            return
        if simdi < self._oz_t:
            return
        self._oz_t = simdi + 20
        try:
            saat = max(0.0, float(a.get("oz_koru_saat", 1) or 0))
            u = self.arka.istek("Runtime.evaluate", {"expression": IKSIR_OKU_JS, "returnByValue": True})
            c = json.loads((u.get("result") or {}).get("value") or "{}")
            if not c.get("ok"):
                return
            yedek = float(c["iksir"]) + (float(c["oz"]) / IKSIR_OZ if a.get("iksir_al", False) else 0)
        except Exception:
            return
        if self._olcum is None:
            self._olcum = self._olcum_oku()
        o = self._olcum.get(asil) or {}
        iyi = yer_en_iyi(o, list(o))
        acik = iksir_acigi(o[iyi]) if iyi else 0.0       # en verimli yerde kasarken saatte eriyen yedek
        alt = max(40.0, saat * acik)
        if not self._tasarruf and saat and yedek < alt:
            self._tasarruf = True
            # bu haritada yedeği eritmeyen yer ölçülmüş mü; yoksa bir alt haritaya in
            self._kolay = not any(iksir_acigi(x) <= 0 and x["tp"] > 0 for x in o.values()) and asil in KOLAY_HARITA
            self.log("Öz azaldı (%s iksirlik yedek kaldı): %s." % (sayi_yaz(int(yedek)), (HARITA_ADI[KOLAY_HARITA[asil]] + " haritasında öz toplanacak")
                                                                 if self._kolay else "az iksir isteyen yere geçiliyor"))
        elif self._tasarruf and (yedek >= 3 * alt or not saat):
            self._tasarruf = self._kolay = False
            self.log("Öz toplandı (%s iksirlik yedek): en verimli yere dönülüyor." % sayi_yaz(int(yedek)))

    def _yer_olc(self, d: dict, simdi: float, fark: float) -> list:
        """Türleri sırayla ölç, sonra en verimlisinde kal. Gidilecek türün yuvalarını döndürür."""
        yuva, sv, harita = d["yuva"], int(d["sv"]), d["harita"]
        aday = yer_adaylar(yuva, sv, fark)
        if len(aday) < 2:
            self._olc = None
            return yuva
        if self._olcum is None:
            self._olcum = self._olcum_oku()
        o = self._olcum.setdefault(harita, {})
        for k in [k for k, x in o.items() if sv - x["sv"] >= 3 or time.time() - x["t"] > 3 * 3600]:
            del o[k]                                     # güçlendin ya da ölçüm eskidi: yeniden ölç
        T, ad = self._olc, lambda k: k.split("|")[0]
        if T and (T["harita"] != harita or T["tur"] not in aday):
            T = None
        if T:
            if T["bas"] is not None and simdi - T["son"] > 90:    # mola / kopukluk: baştan ölç
                T["bas"], T["yol"] = None, simdi
            T["son"] = simdi
            h, z = self._yer_hedef, self.ozet
            if T["bas"] is None:
                if h and yer_tur(h) == T["tur"] and not self._yer_yolda:
                    T.update(bas=simdi, tp=z["tp"], oz=z["oz"], olum=z["olum"], iksir=self._iksir_say())
                    self.log("%s ölçülüyor." % ad(T["tur"]))
                elif simdi - T["yol"] > 300:             # varılamadı
                    o[T["tur"]] = {"tp": 0, "oz": 0, "iksir": 0, "zor": True, "sv": sv, "t": time.time()}
                    T = None
            else:
                try:
                    dk = max(1.0, float(self.ayar.get("yer_olc_dk", 5) or 5))
                except (TypeError, ValueError):
                    dk = 5.0
                gecen, olum = simdi - T["bas"], z["olum"] - T["olum"]
                if gecen >= dk * 60:
                    kat, son = 3600 / max(30.0, gecen), self._iksir_say()
                    ik = 0 if son is None or T["iksir"] is None else max(0, T["iksir"] - son)
                    x = o[T["tur"]] = {"tp": round((z["tp"] - T["tp"]) * kat), "oz": round((z["oz"] - T["oz"]) * kat),
                                       "iksir": round(ik * kat), "zor": olum >= 3, "sv": sv, "t": time.time()}
                    if T["harita"] == "autumn":
                        x["kes"] = round(hazan_kesim(T["tur"], x["tp"], sv))
                    self.log("%s: saatte %s TP, %s öz, %s iksir%s." % (ad(T["tur"]), sayi_yaz(x["tp"]), sayi_yaz(x["oz"]), sayi_yaz(x["iksir"]),
                                                                       " (sık ölünüyor)" if x["zor"] else ""))
                    T = None
            if T is None:
                self._olcum_yaz()
                if all(k in o for k in aday):
                    self.log("En verimli yer: %s. Burada kalınıyor." % ad(yer_en_iyi(o, aday, self._tasarruf)))
        kalan = [k for k in aday if k not in o]
        if T is None and kalan:
            T = {"tur": kalan[0], "harita": harita, "bas": None, "yol": simdi, "son": simdi}
        self._olc = T
        tur = T["tur"] if T else yer_en_iyi(o, aday, self._tasarruf)
        return [z for z in yuva if yer_tur(z) == tur] or yuva

    def _es_oku(self) -> dict:
        """Birlikte gezilen hesapların son durumu, tek kayıtta. Kapalıysa ya da 2 dakikadır haber yoksa {}: tek başına gezer."""
        def oku(n):
            try:
                with open(os.path.join(_KLASOR, "oto_atak_es_%d.json" % n), encoding="utf-8") as f:
                    x = json.load(f)
                return x if 0 <= time.time() - float(x["t"]) < 120 and int(x["sv"]) > 0 else {}
            except (OSError, ValueError, TypeError, KeyError):
                return {}
        if KOPYA == 2 and self.ayar.get("es_kat"):           # 3 ile 4 seviyesine yaklaşınca katılır
            uye, il = [oku(3), oku(4)], self._es_il
            if not all(x and x.get("il") for x in uye) or not il:
                return {}
            g = min(float(x["il"]) for x in uye)
            if not self._es_kat and g >= il - 0.5:
                self._es_kat = True
                self.log("%s ile %s yetişti: bundan sonra birlikte gezilecek." % (uye[0].get("ad"), uye[1].get("ad")))
            elif self._es_kat and g < il - 1.5:
                self._es_kat = False
            if not self._es_kat:
                return {}
        elif KOPYA in (3, 4) and self.ayar.get("es_gez"):
            uye = [oku(7 - KOPYA)]
            if not uye[0]:
                return {}
            y = oku(2)
            if y.get("kat"):
                uye.append(y)
        else:
            return {}
        es = dict(uye[0], uye=uye)
        if len(uye) > 1:
            g = min(uye, key=lambda x: float(x.get("il") or 1e9))
            es.update(sv=min(int(x["sv"]) for x in uye), muc=min(x.get("muc", 999) for x in uye), il=g.get("il"), g_dur=g.get("dur"), g_ad=g.get("ad"),
                      dur=any(x.get("dur") for x in uye))
            if KOPYA == 3:                                   # öndeki en uzaktakini bekler
                h, px, py = self._es_yer or ("", 0.0, 0.0)
                u = max(uye, key=lambda x: math.hypot(x["px"] - px, x["py"] - py) if x.get("harita") == h and x.get("px") is not None else 1e9)
                es.update({a: u.get(a) for a in ("ad", "harita", "px", "py")}, kes=next((x["kes"] for x in uye if x.get("kes")), None))
        return es

    def _yumurta_adim(self) -> None:
        """Hoş Geldin Yumurtası'nın ödülü hazırsa al (yeni karakterlerde süreyle dolar)."""
        simdi = time.monotonic()
        if simdi < self._yum_t:
            return
        self._yum_t = simdi + 20
        try:
            v = (self.arka.istek("Runtime.evaluate", {"expression": "(() => { const e = document.querySelector('.egg-hud'); return !e ? 'yok' : e.classList.contains('ready') ? 'hazir' : 'bekle'; })()",
                                                      "returnByValue": True}).get("result") or {}).get("value")
            if v == "hazir":
                if self._yum_say >= 3:                       # alınamıyor (çanta dolu olabilir): seyrek dene
                    if self._yum_say == 3:
                        self.log("Hoş Geldin ödülü alınamadı, çanta dolu olabilir. 10 dakikada bir denenecek.")
                    self._yum_t = simdi + 600
                else:
                    self._yum_t = simdi + 5
                self._yum_say += 1
                self._ws_yolla({"t": "egg_claim", "req": "oa%d" % int(time.time() * 1000)})
            else:
                if self._yum_say:
                    self.log("Hoş Geldin ödülü alındı.")
                self._yum_say = 0
                self._yum_t = simdi + (600 if v == "yok" else 20)
        except Exception:
            pass

    def _ws_yolla(self, m: dict) -> None:
        self.arka.istek("Runtime.evaluate", {"expression": BOSS_WS_JS, "returnByValue": True})
        self.arka.istek("Runtime.evaluate", {"expression": "(() => { const S = window.__oaB; if (!S || !S.ws || S.ws.readyState !== 1) return false; "
                                             "S.ws.send(JSON.stringify(%s)); return true; })()" % json.dumps(m), "returnByValue": True})

    def _oto_kapat(self, acik, simdi: float) -> None:
        """Oyunun kendi oto atağı açıksa karakteri o yönetir, bot yürüyemez: kapat."""
        if acik and simdi >= self._oto_kapat_t:
            self._oto_kapat_t = simdi + 8
            self._ws_yolla({"t": "auto", "on": False})
            self.log("Oyunun kendi oto atağı açıktı, kapatıldı (açıkken bot yürüyemiyor).")

    def _es_denge(self, d: dict, es: dict, simdi: float) -> None:
        """Seviyeleri eşit tut: TP grupta eşit bölündüğü için öne geçen gruptan çıkıp vurmayı bırakır, öbürü yetişince devam eder."""
        a, b = d.get("il"), es.get("il")
        fark = float(a) - float(b) if a and b else 0.0
        if self._es_dur:
            if fark <= 0.005:
                self._es_dur = self._es_sav = False
                self._es_grup_t, self._es_say = 0.0, 0
                self._sonraki.update({"hedef": simdi, "hedef_akilli": 0.0, "atak": simdi})
                self.log("%s yetişti, birlikte devam." % (es.get("g_ad") or es.get("ad") or "Öbür karakter"))
        elif fark > 0.03 and not es.get("g_dur", es.get("dur")):
            self._es_dur = True
            self.log("%s geride (%s / %s): yetişene kadar vurmuyor." % (es.get("g_ad") or es.get("ad") or "Öbür karakter", ("%.2f" % b).replace(".", ","), ("%.2f" % a).replace(".", ",")))
        if self._es_dur and any(x.get("ad") in (d.get("grup_ad") or ()) for x in es["uye"]) and simdi >= self._es_cik_t:
            self._es_cik_t = simdi + 8
            self._ws_yolla({"t": "party", "op": "leave"})

    def _yer_adim(self) -> bool:
        """Yer seçimi + öne geçen karakter dursun. True: saldırma."""
        if self._yer_adim_ic():
            return True
        if not self._es_dur:
            return False
        can = self._can_yuzde()                              # sıkışırsa kendini savunsun
        if can is not None:
            self._es_sav = can < (85 if self._es_sav else 55)
        if self._es_sav:
            return False
        simdi = time.monotonic()
        if simdi >= self._es_dur_t:
            self._es_dur_t = simdi + 1
            self.arka.istek("Runtime.evaluate", {"expression": "(() => { const G = window.__oaOyun; if (G) { G.autoAttack = false; G.walkToTarget = false; G.moveTarget = null; "
                                                 "if (G.targetId) { try { G.setTarget(0); } catch (e) { G.targetId = 0; } } } })()", "returnByValue": True})
        return True

    def _es_grup(self, d: dict, es: dict, simdi: float) -> None:
        """Birlikte gezenleri aynı gruba al: 3 adıyla davet eder, öbürleri yalnız 3.nün davetini kabul eder."""
        if self._es_id is None:
            try:
                g = json.loads((self.arka.istek("Runtime.evaluate", {"expression": GIRIS_JS % '"oku", "", ""', "returnByValue": True}).get("result") or {}).get("value") or "{}")
                self._es_id = int(g["kar"])
            except Exception:
                return
        grup, uye = d.get("grup_ad") or (), es["uye"] if KOPYA == 3 else es["uye"][:1]
        eksik = [x for x in uye if x.get("ad") and x["ad"] not in grup and not x.get("dur")]      # duran, yetişilince alınır
        if eksik and KOPYA != 3 and any(x.get("ad") in grup for x in es["uye"][1:]) and simdi >= self._es_cik_t:      # 3 dışarıda kalmış: gruptakini davet edemez, dağıt
            self._es_cik_t = simdi + 8
            self._ws_yolla({"t": "party", "op": "leave"})
            return
        if not eksik:
            if self._es_say:
                self.log("%s ile grup kuruldu." % " ve ".join(str(x.get("ad")) for x in uye if x.get("ad") in grup))
            self._es_say = 0
            return
        if simdi < self._es_grup_t:
            return
        if KOPYA == 3:
            self._es_davet_kim = eksik[self._es_say % len(eksik)]["ad"]
            m = {"t": "social", "op": "invite", "kind": "party", "name": self._es_davet_kim}
            self._es_davet = time.time()
        elif time.time() - float(es.get("davet") or 0) < 20 and es.get("id") and es.get("davet_kim") in (None, "", str(self.ayar.get("oto_kar") or "")):
            m = {"t": "social", "op": "answer", "kind": "party", "from": int(es["id"]), "accept": True}
        else:
            return
        self._es_say += 1
        self._es_grup_t = simdi + (25 if KOPYA == 3 else 8) + (600 if self._es_say % 6 == 0 else 0)     # olmuyorsa ara ver
        self.arka.istek("Runtime.evaluate", {"expression": BOSS_WS_JS, "returnByValue": True})
        self.arka.istek("Runtime.evaluate", {"expression": "(() => { const S = window.__oaB; if (!S || !S.ws || S.ws.readyState !== 1) return false; "
                                             "S.ws.send(JSON.stringify(%s)); return true; })()" % json.dumps(m), "returnByValue": True})

    def _es_bekle(self, d: dict, es: dict, simdi: float) -> bool:
        """Öne geçen bekler. True: eşi yetişene kadar olduğu yerde kal (saldırı sürer), en çok 3 dakika."""
        ayni = es.get("harita") == d["harita"] and es.get("px") is not None
        uzak = math.hypot(es["px"] - d["px"], es["py"] - d["py"]) if ayni else 1e9
        h = self._yer_hedef
        if ayni and not h and KOPYA == 3:                    # yeri 3 seçer: seçmeden beklerse ikisi de durur
            self._es_bek = 0.0
            return False
        onde = True
        if ayni and h and "x" in h and (self._yer_yolda or self._es_bek):       # yuvaya yakın olan öndedir; geride kalan yürümeyi sürdürür
            onde = math.hypot(h["x"] - d["px"], h["y"] - d["py"]) < math.hypot(h["x"] - es["px"], h["y"] - es["py"])
        if uzak <= (400 if self._es_bek else 800) or not onde:
            if uzak <= 800:
                self._es_vaz = False
            if self._es_bek:
                self._es_bek, self._yer_bas, self._yer_bos, self._yer_dolu = 0.0, simdi, simdi, simdi
                self._yer_yolda = bool(h)
            return False
        if self._es_vaz:
            return False
        if not self._es_bek:
            self._es_bek = simdi
            self.log("%s geride kaldı, bekleniyor." % (es.get("ad") or "Öbür karakter"), rutin=True)
            if self._yer_yolda:
                self._kule_dur()
                self._sonraki.update({"hedef": simdi, "hedef_akilli": 0.0, "atak": simdi})
        if simdi - self._es_bek > 180:
            self.log("%s 3 dakikadır gelemedi, devam ediliyor. Doğrulama kodu çıkmış olabilir." % (es.get("ad") or "Öbür karakter"))
            self._es_bek, self._es_vaz = 0.0, True
            return False
        self._yer_yolda, self._es_yak = False, False
        return True

    def _es_yaz(self, d: dict, sv: int) -> None:
        if not (KOPYA in (3, 4) and self.ayar.get("es_gez") or KOPYA == 2 and self.ayar.get("es_kat")):
            return
        yol = os.path.join(_KLASOR, "oto_atak_es_%d.json" % KOPYA)
        try:
            with open(yol + ".g", "w", encoding="utf-8") as f:
                json.dump({"t": time.time(), "sv": sv, "harita": d["harita"], "px": d["px"], "py": d["py"], "istenen": self._es_istenen,
                           "hedef": (self._yer_hedef or {}).get("ad"), "kes": self._gorev_kes, "yolda": bool(self._yer_yolda),
                           "ad": str(self.ayar.get("oto_kar") or ""), "id": self._es_id, "davet": self._es_davet, "muc": d.get("muc", 999), "il": d.get("il"), "dur": self._es_dur,
                           "kat": self._es_kat, "davet_kim": self._es_davet_kim}, f)
            os.replace(yol + ".g", yol)
        except (OSError, TypeError):
            pass

    def _yer_adim_ic(self) -> bool:
        """Seviyeye uygun yere git. True: yolda (saldırma), False: normal saldırı."""
        simdi = time.monotonic()
        a = self.ayar
        if simdi < self._yer_t:
            return self._yer_yolda
        self._yer_t = simdi + (0.5 if self._yer_yolda else 3.0)
        try:
            u = self.arka.istek("Runtime.evaluate", {"expression": YER_JS, "returnByValue": True})
            d = json.loads((u.get("result") or {}).get("value") or "{}")
        except Exception:
            d = {}
        if not d.get("ok"):
            self._hedef_turu()                           # oyun nesnesini bulur
            self._yer_yolda = False
            return False
        if d["harita"] not in YER_HARITA:                # zindan, arena, savaş: karışma
            self._yer_yolda, self._yer_hedef = False, None
            return False
        self._es_il, self._es_yer = d.get("il"), (d["harita"], float(d["px"]), float(d["py"]))
        es, sv = self._es_oku(), int(d["sv"])
        self._es_yaz(d, sv)
        izle = bool(es) and KOPYA != 3                   # öbürleri 3.nün peşinden gider
        if not es:
            self._es_dur = False
        self._oto_kapat(d.get("oto"), simdi)
        if not es and KOPYA in (3, 4) and a.get("es_gez"):       # yeni açıldı: eşinden ilk haber gelmeden (en çok 20 sn) yola çıkma
            self._es_bas = self._es_bas or simdi
            if simdi - self._es_bas < 20 and hesap_acik(7 - KOPYA):
                self._yer_yolda = False
                return False
        if es:
            self._yer_t = min(self._yer_t, simdi + 1.0)
            self._es_denge(d, es, simdi)
            if not self._es_dur and (KOPYA == 3 or not es["uye"][0].get("dur")):
                self._es_grup(d, es, simdi)
            d["sv"] = min(sv, int(es["sv"]))             # ikisinin de girebildiği yer: geride kalana göre
            for x in es["uye"]:                              # eşini yabancı sayma
                if x.get("harita") == d["harita"] and x.get("px") is not None and d.get("oyuncu"):
                    o = min(d["oyuncu"], key=lambda q: math.hypot(q[0] - x["px"], q[1] - x["py"]))
                    if math.hypot(o[0] - x["px"], o[1] - x["py"]) < 500:
                        d["oyuncu"].remove(o)
        istenen = yer_harita(int(d["sv"]), str(a.get("yer_ust", "coast")))
        self._oz_koru(d, istenen, simdi, a)
        if self._tasarruf and self._kolay:
            istenen = KOLAY_HARITA.get(istenen, istenen)
        kes = None if self._tasarruf else self._gorev_kes    # görev için kesilecek canavar
        if es and not izle and not kes and not self._tasarruf and (es.get("kes") or {}).get("map") in YER_HARITA and sv >= BOSS_HARITA_SV.get(es["kes"]["map"], 999):
            kes = es["kes"]                              # eşin görevi: birlikte kesilir
        if izle:
            kes = None
            if es.get("istenen") in YER_HARITA and sv >= BOSS_HARITA_SV.get(es["istenen"], 1):
                istenen = es["istenen"]
        if kes:
            istenen = kes["map"]
        if es and istenen not in ("bazaar", d["harita"]) and es.get("harita") == d["harita"] and min(d.get("muc", 999), es.get("muc", 999)) < 20:
            istenen, kes = d["harita"], None             # ikisinin de ışınlanma parası olmadan ayrılma
        self._es_istenen = istenen
        if d["harita"] != istenen:
            self._yer_hedef = None
            if self._yer_isin >= 3:                      # üç denemede ışınlanamadı: olduğu yerde devam
                self._yer_yolda = False
                return False
            self._yer_yolda = True
            if simdi >= self._yer_isin_t:
                if self._yer_isin_t and self._yer_isin == 2:
                    self._yer_isin = 3
                    self.log("%s haritasına ışınlanılamadı (mücevher yetmiyor olabilir). Olduğu yerde devam ediliyor." % HARITA_ADI[istenen])
                    self._yer_yolda = False
                    return False
                self._yer_isin += 1 if self._yer_isin_t else 0
                self._yer_isin_t = simdi + 20
                self.arka.istek("Runtime.evaluate", {"expression": BOSS_WS_JS, "returnByValue": True})
                self.arka.istek("Runtime.evaluate", {"expression": "(() => { const S = window.__oaB; if (!S || !S.ws || S.ws.readyState !== 1) return false; "
                    "S.ws.send(JSON.stringify({t: 'travel', map: '%s', req: Math.random().toString(36).slice(2) + Date.now().toString(36), "
                    "confirm: false})); return true; })()" % istenen, "returnByValue": True})
                self.log("Seviye %d: %s haritasına ışınlanılıyor." % (d["sv"], HARITA_ADI[istenen]))
            return True
        self._yer_isin, self._yer_isin_t = 0, 0.0
        self._yer_yasak = {k: t for k, t in self._yer_yasak.items() if t > simdi}
        try:
            fark = float(a.get("yer_fark", 2) or 0)
        except (TypeError, ValueError):
            fark = 2.0
        px, py = float(d["px"]), float(d["py"])
        uz = lambda z: math.hypot(z["x"] - px, z["y"] - py)
        if not es:
            self._es_bek, self._es_vaz = 0.0, False
        elif (not izle or es.get("yolda")) and self._es_bekle(d, es, simdi):
            return False
        elif izle and not es.get("yolda"):
            self._es_bek = 0.0
        if kes and kes["mon"]:
            d["yuva"] = [z for z in d["yuva"] if z.get("mon") == kes["mon"]] or d["yuva"]
        if izle:                                         # yuvayı öndeki seçer; o yoldaysa eldeki yuvada kal
            yv = [z for z in d["yuva"] if z["ad"] == es.get("hedef")] or [z for z in d["yuva"] if self._yer_hedef and z["ad"] == self._yer_hedef["ad"]]
            if not yv:
                self._yer_yolda, self._yer_hedef = False, None
                return False
            d["yuva"], self._yer_yasak = yv[:1], {}
            if self._yer_hedef and self._yer_hedef["ad"] != yv[0]["ad"]:
                self._yer_hedef = None
            if es.get("harita") == d["harita"] and not es.get("yolda") and es.get("hedef") and time.time() - float(es["t"]) < 8:      # öndeki kasıyor: dibinde dur
                u = math.hypot(es["px"] - px, es["py"] - py)
                self._yer_hedef = yv[0]
                if u > (180 if self._es_yak else 450):
                    self._es_yak = self._yer_yolda = True
                    self._yol_git(float(es["px"]), float(es["py"]))
                    return True
                if self._es_yak or self._yer_yolda:
                    self._es_yak = False
                    self._kule_dur()
                    self._sonraki.update({"hedef": simdi, "hedef_akilli": 0.0, "atak": simdi})
                self._yer_yolda, self._yer_bos, self._yer_bas = False, simdi, simdi
                return False
            self._es_yak = False
        elif kes or a.get("yer_olc", True):
            if not kes and es and (self._es_dur or es.get("dur")):      # biri dururken ölçüm yanıltır: aynı yuvada kal
                self._olc = None
                d["yuva"] = [z for z in d["yuva"] if self._yer_hedef and z["ad"] == self._yer_hedef["ad"]] or d["yuva"]
            elif not kes:
                d["yuva"] = self._yer_olc(d, simdi, fark)
            if self._yer_hedef and all(z["ad"] != self._yer_hedef["ad"] for z in d["yuva"]):
                self._yer_hedef = None                   # başka türe geçiliyor
        h = self._yer_hedef
        try:
            en_cok = max(0, int(float(a.get("yer_oyuncu", 1))))
        except (TypeError, ValueError):
            en_cok = 1
        oyuncu = d.get("oyuncu") or []
        if h is not None:                                # başkası kasıyorsa (KS) ve daha tenha yer varsa oraya geç
            if yer_kalabalik(h, oyuncu) <= en_cok:
                self._yer_dolu = simdi
            elif simdi - self._yer_dolu >= (1 if self._yer_yolda else 10):
                y = yer_sec([z for z in d["yuva"] if z["ad"] != h["ad"]], int(d["sv"]), px, py, fark, self._yer_yasak, oyuncu, en_cok)
                if y and yer_kalabalik(y, oyuncu) <= en_cok:
                    self.log("%s kalabalık (%d oyuncu), daha boş yere geçiliyor." % (h["ad"], yer_kalabalik(h, oyuncu)))
                    self._yer_yasak[h["ad"]] = simdi + 180
                    h = None
                self._yer_dolu = simdi
        if h is not None and not self._yer_yolda:        # yuvada: canavar kalmadıysa ya da çok uzaklaştıysa yenisine geç
            if d["yakin"]:
                self._yer_bos = simdi
            if uz(h) <= h["r"] + 1500 and simdi - self._yer_bos < 20:
                return False
            if uz(h) <= h["r"] + 1500:
                self._yer_yasak[h["ad"]] = simdi + 180
            h = None
        if h is not None and simdi - self._yer_bas > 240:
            self.log("%s yuvasına yürünemedi, başka yuva deneniyor." % h["ad"])
            self._yer_yasak[h["ad"]] = simdi + 600
            h = None
        if h is None:
            h = d["yuva"][0] if izle else yer_sec(d["yuva"], int(d["sv"]), px, py, fark, self._yer_yasak, oyuncu, en_cok) or None
            self._yer_hedef, self._yer_bas = h, simdi
            self._yer_dolu = simdi
            if h is None:
                self._yer_yolda = False
                return False
            if uz(h) > h["r"] * 0.7:
                self.log("%s yuvasına yürünüyor (canavar seviyesi %d)." % (h["ad"], h["sv"]))
        if uz(h) <= max(200.0, h["r"] * 0.6):
            if self._yer_yolda:
                self._kule_dur()
                self.log("%s yuvasına gelindi, kasılıyor." % h["ad"])
                self._hareket_sifirla = True             # gezinme çemberinin merkezi burası
                self._sonraki.update({"hedef": simdi, "hedef_akilli": 0.0, "atak": simdi})
            self._yer_yolda, self._yer_bos = False, simdi
            return False
        self._yer_yolda = True
        self._yol_git(h["x"], h["y"])
        return True

    def _ibre_adim(self) -> bool:
        """True: yeşilde basıldı. False: çubuk bekleniyor ya da kapandı, saldırı sürsün."""
        if not self._ibre_an:
            try:
                kalan = (self.arka.istek("Runtime.evaluate", {"expression": IBRE_ZAMAN_JS, "returnByValue": True}).get("result") or {}).get("value")
            except Exception:
                kalan = None
            if kalan is None:
                if time.monotonic() > self._ibre_ara:    # beceri açılmadı
                    self._ibre_ara = 0.0
                return False
            self._ibre_an = time.monotonic() + float(kalan)
        kalan = self._ibre_an - time.monotonic()
        if kalan > 0.25:
            return False
        tus = tus_adi(self.ayar.get("ibre_tus") or self.ayar.get("ibre_beceri") or "4")
        if kalan > -0.3:                                 # daha geç kaldıysa oyun kendisi vurur
            time.sleep(max(0.0, kalan - 0.01))
            self._bas(tus)
            self._ibre_isabet += kalan > -0.12
        self._ibre_ara = self._ibre_an = self._hud_zaman = 0.0
        return True

    def _cekil_adim(self, can) -> bool:
        """Can kritikken canavarlardan uzaklaş. True: çekiliyor (saldırma)."""
        simdi = time.monotonic()
        try:
            alt = max(0.0, min(90.0, float(self.ayar.get("cekil_yuzde", 35) or 0)))
        except (TypeError, ValueError):
            alt = 35.0
        if self._cekil_bas:
            bitti = not can or can >= min(95.0, alt + 35) or simdi - self._cekil_bas > 6
        elif not can or can >= min(90.0, alt + 25) or simdi < self._cekil_ara:
            return False
        else:
            bitti = False
        if not bitti:
            if self._ibre_ara:                           # çubuk açıksa yeşili yine kaçırma
                self._ibre_adim()
            if simdi < self._cekil_t:
                return bool(self._cekil_bas)
            self._cekil_t = simdi + 0.3
            try:
                d = json.loads((self.arka.istek("Runtime.evaluate", {"expression": CEKIL_JS, "returnByValue": True}).get("result") or {}).get("value") or "{}")
            except Exception:
                d = {}
            # kalabalıkta can bir anda biter: 3'ten fazla her canavar için eşik 4 puan yükselir (en çok 25)
            n = int(d.get("n") or 0)
            if not self._cekil_bas and can >= alt + min(25, 4 * max(0, n - 3)):
                return False
            if d.get("harita") in YER_HARITA and d.get("x") is not None and (n or self._cekil_bas):
                if not self._cekil_bas:
                    self._cekil_bas = simdi
                    self.log("Can %%%d: geri çekiliyor." % can, rutin=True)
                self._kule_git(float(d["x"]), float(d["y"]))
                return True
            if not self._cekil_bas:
                return False
        self._cekil_bas, self._cekil_ara = 0.0, simdi + 3       # hemen yeniden kaçma: arada vur
        self._kule_dur()
        self._sonraki.update({"hedef": simdi, "hedef_akilli": 0.0, "atak": simdi})
        return False

    def _kure_adim(self) -> bool:
        """Yakına düşen kendi küremizin üstüne yürü. True: yolda (saldırma)."""
        simdi = time.monotonic()
        if simdi < self._kure_t:
            return self._kure_yolda
        self._kure_t = simdi + (0.2 if self._kure_yolda else 0.5)
        can = self._can_yuzde()
        try:
            l = json.loads((self.arka.istek("Runtime.evaluate", {"expression": KURE_JS, "returnByValue": True}).get("result") or {}).get("value") or "[]")
        except Exception:
            l = []
        self._kure_yasak = {k: s for k, s in self._kure_yasak.items() if s > simdi}
        h = self._kure_hedef
        if h and all(k["id"] != h["id"] for k in l):     # yerden kalktı
            self.log("%s küresi alındı." % KURE_ADI.get(h["tur"], h["tur"]), rutin=True)
            h = None
        elif h and simdi - h["bas"] > 5:
            self._kure_yasak[h["id"]] = simdi + 20
            h = None
        if h is None and can != 0:
            h = next((dict(k, bas=simdi) for k in l if k["uz"] < 600 and k["id"] not in self._kure_yasak
                      and not (k["tur"] == "heal" and can is not None and can > 80)), None)      # can doluyken şifa boşa gider
        self._kure_hedef = h if can != 0 else None
        if self._kure_hedef:
            self._kure_yolda = True
            self._yol_git(h["x"], h["y"])
            return True
        if self._kure_yolda:
            self._kule_dur()
            self._sonraki.update({"hedef": simdi, "hedef_akilli": 0.0, "atak": simdi})
        self._kure_yolda = False
        return False

    def _gorev_tanim_oku(self) -> None:
        """Görev listesini ayrı bağlantıyla okur (birkaç saniye sürer; saldırı döngüsünü bekletmez)."""
        g = ArkaPlanGonderici()
        try:
            g.baglan(str(self.ayar.get("sekme_ara", "")).strip(), odak=False)
            g.ws.settimeout(30)
            f = g.istek("Runtime.evaluate", {"awaitPromise": True, "objectGroup": "oaGorev", "expression":
                "(async () => { const s = [...document.scripts].map(x => x.src).find(x => /assets\\/index-/.test(x)); const m = await import(s); "
                "return Object.values(m).find(v => typeof v === 'function'); })()"})["result"]["objectId"]
            oz = lambda i: g.istek("Runtime.getProperties", {"objectId": i, "ownProperties": True})
            kap = next(x for x in oz(f)["internalProperties"] if x["name"] == "[[Scopes]]")["value"]["objectId"]
            mod = next(x for x in oz(kap)["result"] if x["value"].get("description") == "Module")["value"]["objectId"]
            nes = [p["value"]["objectId"] for p in oz(mod)["result"] if (p.get("value") or {}).get("className") == "Object" and p["value"].get("objectId")]
            r = g.istek("Runtime.callFunctionOn", {"objectId": nes[0], "returnByValue": True, "arguments": [{"objectId": x} for x in nes],
                                                    "functionDeclaration": GOREV_TANIM_JS})
            t = json.loads(r["result"].get("value") or "{}")
            g.istek("Runtime.releaseObjectGroup", {"objectGroup": "oaGorev"})
            if t.get("liste"):
                self._gorev_tanim, self._gorev_tanim_t = t, time.monotonic() + 6 * 3600
        except Exception as e:
            self.log("Görev listesi okunamadı: %r" % e, rutin=True)
        finally:
            g.kapat()

    def _gorev_adim(self):
        """Görevleri al, hedefini kes, teslim et. 'yol': NPC'ye gidiyor (saldırma). None: kasmaya devam (hedef varsa _gorev_kes dolu)."""
        simdi = time.monotonic()
        if simdi < self._gorev_t:
            return "yol" if self._gorev_npc else None
        self._gorev_t = simdi + (0.4 if self._gorev_npc else 20)
        if simdi >= self._gorev_tanim_t:
            self._gorev_tanim_t = simdi + 600                # okunamazsa 10 dk sonra yine dene
            threading.Thread(target=self._gorev_tanim_oku, daemon=True).start()
        if not self._gorev_tanim:
            return None
        try:
            s = json.loads((self.arka.istek("Runtime.evaluate", {"expression": GOREV_JS, "returnByValue": True}).get("result") or {}).get("value") or "{}")
        except Exception:
            s = {}
        if not s.get("ok") or s["harita"] not in YER_HARITA:
            return None
        self._gorev_yasak = {k: v for k, v in self._gorev_yasak.items() if v > simdi}
        san = next((x for x in (("azrail_chest", "Azrail Sandığı"), ("sancak_chest", "Sancak Sandığı")) if (x[0] != "azrail_chest" or self.ayar.get("gorev_yap")) and (s["mat"].get(x[0]) or 0) > 0), None)
        evo = s["mat"].get("evo_scroll") or 0
        if not san and self._sandik_evo and simdi >= self._sandik_t:
            yeni = evo - self._sandik_evo[0]
            self.log("Sandıklar bitti: %s, şu an %d tane var." % ("%d Evrim Parşömeni çıktı" % yeni if yeni > 0 else "Evrim Parşömeni çıkmadı", evo))
            self._sandik_evo = None
        if san and simdi >= self._sandik_t:                  # ödül kartını döngüdeki "Tamam" kapatır
            self._sandik_t = simdi + 15
            self._sandik_evo = self._sandik_evo or (evo,)
            n = min(5, int(s["mat"][san[0]]))
            self.log("%s açılıyor%s." % (san[1], " (%d tane)" % n if n > 1 else ""))
            self.arka.istek("Runtime.evaluate", {"expression": BOSS_WS_JS, "returnByValue": True})
            self.arka.istek("Runtime.evaluate", {"expression": "(() => { const S = window.__oaB; if (!S || !S.ws || S.ws.readyState !== 1) return false; "
                                                 "S.ws.send(JSON.stringify({t: 'use', key: '%s', n: %d, req: Math.random().toString(36).slice(2) + Date.now().toString(36)})); return true; })()" % (san[0], n), "returnByValue": True})
        if "liste" in self._gorev_tanim:
            self._gorev_tanim["q"] = gorev_liste(self._gorev_tanim.pop("liste"), s)
        g = gorev_sec(self._gorev_tanim, s, self._gorev_yasak, bool(self.ayar.get("gorev_kule")) and simdi >= self._kg_yasak) if self.ayar.get("gorev_yap") else None
        if self.ayar.get("at_al", False) and not (g and g[0] == "teslim"):
            g = at_gorevi(s, self._gorev_yasak) or g
        if self.ayar.get("muhur_ver", False):
            parca = s["mat"].get("seal_piece") or 0
            if self._gorev_npc and self._gorev_npc.get("parca", 0) > parca:      # teslim alındı: yarına kadar bir daha gitme
                self.log("Mühür teslim edildi: %d parça, %d Sancak Sandığı geldi." % (self._gorev_npc["parca"] - parca, s["mat"].get("sancak_chest") or 0))
                self._muhur_yaz(s["gun"])
            if not (g and g[0] == "teslim"):
                g = muhur_gorevi(s, self._muhur_oku(), self._gorev_yasak) or g
        for q in self._gorev_tanim["q"] if self.ayar.get("gorev_yap") else ():   # kendisinin yapamayacağı hedefi kalan sınav görevini haber ver
            if q["id"] in s["a"] and q["sec"] and q["id"] not in self._gorev_yazildi:
                k = gorev_kalan(q, s)
                if k and all(h["kind"] not in ("kill", "tower") and h["key"] not in AZRAIL_MALZEME for h, _ in k):
                    self.log("Görev: %s için kalan: %s (kasarken toplanır)." % (q["ad"], ", ".join(
                        "Kadim Kule %d. kat" % h["n"] if h["kind"] == "tower" else "%d %s" % (n, {"master_scroll": "Usta Parşömeni", "kor_seal": "Kor Mührü",
                        "strong_branch": "Güçlü Dal"}.get(h["key"], h["key"])) if h["kind"] == "collect" else "%d. seviye" % h["n"] for h, n in k)))
                else:
                    continue
                self._gorev_yazildi.add(q["id"])
        if g and g[0] == "kule":
            if s["harita"] != "bazaar" and s["muc"] < 60:     # dönüş ışınlanmasına mücevher kalsın
                return None
            self._gorev_kes, self._gorev_npc, self._olc, self._yer_hedef = None, None, None, None
            self._yer_yolda, self._hareket_sifirla, self._kule_koy_t = False, True, simdi
            self._kg = {"f": 0, "boss": False, "ic": 0.0, "bas": simdi, "isin": 0, "isin_t": 0.0, "t": 0.0, "son": True}
            h = g[2]
            self.log("Görev: %s için Kadim Kule'ye giriliyor, Azrail kesilecek (%s)." % (g[1]["ad"], "%d. kat gerekiyor" % h["n"] if h["kind"] == "tower" else
                     "%d/%d %s" % (s["mat"].get(h["key"], 0), h["n"], {"evo_scroll": "Evrim Parşömeni", "master_scroll": "Usta Parşömeni"}[h["key"]])))
            return "yol"
        eski = self._gorev_kes
        self._gorev_kes = dict(zip(("map", "mon", "kalan"), g[2]), id=g[1]["id"]) if g and g[0] == "kes" else None
        if (eski or {}).get("id") != (self._gorev_kes or {}).get("id"):
            self._yer_hedef, self._olc, self._yer_t = None, None, 0.0
            if self._gorev_kes:
                self.log("Görev: %s için %d canavar kesilecek (%s)." % (g[1]["ad"], g[2][2], HARITA_ADI[g[2][0]]))
        if not g or g[0] == "kes" or (s["harita"] != "bazaar" and s["muc"] < 60):      # dönüş ışınlanmasına mücevher kalsın
            if self._gorev_npc:
                self._gorev_npc, self._yer_yolda, self._yer_hedef, self._hareket_sifirla = None, False, None, True
            return None
        n = self._gorev_npc
        if not n or n["is"] != (g[0], g[1]["id"]):
            n = self._gorev_npc = {"is": (g[0], g[1]["id"]), "bas": simdi, "isin": 0, "isin_t": 0.0, "sor": 0.0, "say": 0}
            self._olc, self._yer_hedef = None, None
            self.log("Görev %s: %s%s." % ("teslim ediliyor" if g[0] == "teslim" else "alınıyor", g[1]["ad"],
                                          " (ödül: kalıcı Saldırı)" if g[0] == "teslim" and g[1]["sec"] else ""))
        self._yer_yolda = True
        yer = s["npc"].get(g[2])
        if simdi >= self._es_yaz_t:                          # eşi nerede olduğunu görsün, beklesin
            self._es_yaz_t = simdi + 1
            self._es_yaz(s, int(s["sv"]))
        self._oto_kapat(s.get("oto"), simdi)
        if simdi - n["bas"] > 240 or n["say"] >= 3 or (s["harita"] != "bazaar" and not self._boss_isin(n, "bazaar", simdi)):
            self.log("Görev: %s şu an yapılamadı, bir saat sonra yine denenecek." % g[1]["ad"])
            self._gorev_yasak[g[1]["id"]] = simdi + 3600
        elif s["harita"] == "bazaar" and yer:
            if math.hypot(yer[0] - s["px"], yer[1] - s["py"]) > 200:
                self._yol_git(float(yer[0]), float(yer[1]))
            elif simdi >= n["sor"]:
                self._kule_dur()
                n["sor"], n["say"] = simdi + 3, n["say"] + 1
                if g[1]["id"] == "muhur":
                    n["parca"] = s["mat"]["seal_piece"]
                self.arka.istek("Runtime.evaluate", {"expression": BOSS_WS_JS, "returnByValue": True})
                self.arka.istek("Runtime.evaluate", {"expression": "(() => { const S = window.__oaB; if (!S || !S.ws || S.ws.readyState !== 1) return false; "
                    "S.ws.send(JSON.stringify(Object.assign(%s, {req: Math.random().toString(36).slice(2) + Date.now().toString(36)}))); return true; })()"
                    % json.dumps({"t": "sancak", "op": "give"} if g[1]["id"] == "muhur" else {"t": "mount", "op": "claim" if g[0] == "teslim" else "quest"} if g[1]["id"] == "seyis_at" else {"t": "quest", "op": "turnin" if g[0] == "teslim" else "accept", "id": g[1]["id"],
                                  **({"pick": "atk"} if g[0] == "teslim" and g[1]["sec"] else {})}), "returnByValue": True})
        return "yol"

    def _muhur_dosya(self) -> str:
        return os.path.join(os.path.dirname(os.path.abspath(__file__)), "oto_atak_muhur_%d.txt" % KOPYA)

    def _muhur_oku(self) -> str:
        if self._muhur_gun is None:
            try:
                with open(self._muhur_dosya(), encoding="utf-8") as f:
                    self._muhur_gun = f.read().strip()
            except OSError:
                self._muhur_gun = ""
        return self._muhur_gun

    def _muhur_yaz(self, gun: str) -> None:
        self._muhur_gun = gun
        try:
            with open(self._muhur_dosya(), "w", encoding="utf-8") as f:
                f.write(gun)
        except OSError:
            pass

    def _kg_bitir(self, yazi: str, sure: float = 0) -> None:
        self._kg, self._kg_yasak, self._gorev_t = None, time.monotonic() + sure, 0.0
        self._yer_t, self._yer_hedef, self._hareket_sifirla = 0.0, None, True
        self.log(yazi)

    def _kg_adim(self) -> bool:
        """Görev için Kadim Kule. True: yolda ya da çıkıyor (bu tur başka iş yapma). False: Kuleler modu sürdürsün."""
        kg, simdi = self._kg, time.monotonic()
        if simdi < kg["t"]:
            if kg["son"]:
                time.sleep(0.1)
            return kg["son"]
        kg["t"], kg["son"] = simdi + 0.5, True
        try:
            d = self._kule_oku()
        except Exception:
            self._kopuk = True
            return True
        harita, k = d.get("harita"), d.get("kule") or {}
        if harita == "tower":                                # çıkış yok: Azrail ölünce Kuleler modu kapıdan çıkar
            kg["ic"], kg["f"], kg["son"] = kg["ic"] or simdi, max(kg["f"], int(k.get("f") or 0)), False
            kg["boss"] = kg["boss"] or bool(k.get("done") and k.get("puzzle") == "boss")
        elif not harita:
            pass
        elif kg["ic"]:
            if kg["boss"]:                                   # bekleme süresi girişten sayılır: o arada kas
                self._kg_bitir("Görev: Azrail yenildi, kuleden çıkıldı.", max(60, 15 * 60 + 20 - (simdi - kg["ic"])))
            else:
                self._kg_bitir("Görev: Kadim Kule'de %d. katta kalındı, Azrail yenilemedi. Bir saat sonra yine denenecek." % kg["f"], 3600)
        elif simdi - kg["bas"] > 600 or (harita != "bazaar" and not self._boss_isin(kg, "bazaar", simdi)):
            self._kg_bitir("Görev: Kadim Kule'ye girilemedi. Bir saat sonra yine denenecek.", 3600)
        elif harita == "bazaar":
            kg["son"] = False
        return self._kg is None or kg["son"]

    # ---- rapor: saat saat kazanç ve önemli olaylar (dosyada durur, program kapansa da kalır) ----
    def _rapor_oku(self) -> dict:
        if self._rapor is None:
            try:
                with open(RAPOR_DOSYA, encoding="utf-8") as f:
                    self._rapor = json.load(f)
                self._rapor["saat"], self._rapor["olay"]
            except Exception:
                self._rapor = {"saat": {}, "olay": []}
        return self._rapor

    def _rapor_tik(self, zorla: bool = False) -> None:
        """Son bakıştan beri kazanılanı bulunduğu saate ekle (dakikada bir)."""
        simdi = time.monotonic()
        if simdi < self._rapor_t and not zorla:
            return
        self._rapor_t = simdi + 60
        o = self.ozet
        an = {k: o[k] for k in ("tp", "seviye", "olum", "oz", "muc")}
        an["sn"] = o["sure"] + ((simdi - o["bas"]) if self.calisiyor and o["bas"] else 0)
        eski, self._rapor_son = self._rapor_son, an
        try:
            r = self._rapor_oku()
            h = r["saat"].setdefault(str(int(time.time() // 3600)), {})
            for k, v in an.items():
                h[k] = h.get(k, 0) + max(0, v - eski.get(k, 0))
            alt = int(time.time() // 3600) - 72
            r["saat"] = {k: v for k, v in r["saat"].items() if int(k) > alt}
            r["olay"] = [x for x in r["olay"] if x[0] > alt * 3600][-500:]
            with open(RAPOR_DOSYA + ".yeni", "w", encoding="utf-8") as f:
                json.dump(r, f, ensure_ascii=False)
            os.replace(RAPOR_DOSYA + ".yeni", RAPOR_DOSYA)
        except Exception:
            pass

    def rapor_yazi(self, saat: int = 12) -> str:
        """Son saatlerin özeti. Hiç kayıt yoksa boş."""
        r = self._rapor_oku()
        alt = time.time() - saat * 3600
        h = [v for k, v in list(r["saat"].items()) if (int(k) + 1) * 3600 > alt]
        t = {k: sum(x.get(k, 0) for x in h) for k in ("sn", "tp", "seviye", "olum", "oz", "muc")}
        if t["sn"] < 60:
            return ""
        y = "Son %d saat: %s çalıştı · TP +%s" % (saat, sure_yazi(t["sn"]), sayi_yaz(t["tp"]))
        if t["seviye"]:
            y += " · %d seviye" % t["seviye"]
        y += " · Öz +%s · Mücevher +%s · Ölüm %d" % (sayi_yaz(t["oz"]), sayi_yaz(t["muc"]), t["olum"])
        olay = [x for x in list(r["olay"]) if x[0] > alt]
        boss = {}
        for x in olay:
            if x[1] == "boss":
                boss[x[2]] = boss.get(x[2], 0) + 1
        if boss:
            y += "\nBoss: " + ", ".join(a + (" (%d kez)" % n if n > 1 else "") for a, n in boss.items())
        gan = [x[2] for x in olay if x[1] == "ganimet"]
        if gan:
            y += "\n" + "\n".join(gan[-5:])
        diger = [x[2] for x in olay if x[1] not in ("boss", "ganimet")]
        if diger:
            y += "\n" + " · ".join(diger[-5:])
        return y

    def boss_defteri(self) -> list:
        """Son 3 günün boss'ları, yeniden eskiye: (gün, saat, boss, düşenler)."""
        r = []
        for z, tur, y in list(self._rapor_oku()["olay"]):
            if tur == "ganimet":
                ad, _, ne = y.partition(" ganimeti: ")
                r.append((z, ad, ne))
            elif tur == "boss":
                r.append((z, y, None))
        # "X yenildi" ile "X ganimeti" aynı boss'un iki kaydı: ganimeti yazılmışsa yalnız onu göster
        s = [x for i, x in enumerate(r) if x[2] is not None or not any(o[2] is not None and o[1] == x[1] and 0 <= o[0] - x[0] < 180 for o in r[i + 1:i + 4])]
        bugun = time.strftime("%d.%m")
        s = [(time.strftime("%d.%m", time.localtime(z)), time.strftime("%H:%M", time.localtime(z)), ad, ne if ne is not None else "ganimeti kaydedilmemiş") for z, ad, ne in reversed(s)]
        return [("Bugün" if g == bugun else g, sa, ad, ne) for g, sa, ad, ne in s]

    def _rapor_olay(self, t: str) -> None:
        """Mesajlardan rapora girecekleri ayıkla."""
        z = re.match(r"(\w+) yenildi! \(bu oturumda", t)
        if z:
            self._zindan_bitti(next((x for x in ZINDAN_BOSS.values() if x.startswith(z.group(1))), z.group(1)))
            return
        if t.endswith(" yenildi."):
            tur, y = "boss", t[:-len(" yenildi.")]
        elif " ganimeti: " in t:
            tur, y = "ganimet", t
        elif " seni kesti" in t:
            tur, y = "diger", t.rstrip(".")
        elif t.startswith(("Kuşandı:", "Kilitledi:", "Görev teslim")):
            tur, y = "diger", t.rstrip(".")
        else:
            return
        self._rapor_oku()["olay"].append([int(time.time()), tur, y])

    def _boss_isin(self, bg: dict, harita: str, simdi: float) -> bool:
        """Haritaya ışınlan (20 sn arayla en çok 3 deneme). False: olmadı."""
        if simdi < bg["isin_t"]:
            return True
        if bg["isin"] >= 3:
            return False
        bg["isin"] += 1
        bg["isin_t"] = simdi + 20
        m = {"t": "worldboss", "op": "go"} if harita == "worldboss" else {"t": "travel", "map": harita, "confirm": harita == "black"}
        self.arka.istek("Runtime.evaluate", {"expression": "(() => { const S = window.__oaB; if (!S || !S.ws || S.ws.readyState !== 1) return false; "
            "S.ws.send(JSON.stringify(Object.assign(%s, {req: Math.random().toString(36).slice(2) + Date.now().toString(36)}))); return true; })()"
            % json.dumps(m), "returnByValue": True})
        return True

    def _run_bas(self) -> bool:
        """Rün parçalarını bas. True: bir şey gönderildi, az sonra sonucuna bak."""
        try:
            d = json.loads((self.arka.istek("Runtime.evaluate", {"expression": RUN_JS, "returnByValue": True}).get("result") or {}).get("value") or "{}")
            if not d.get("ok"):
                return False
            if self._run_eq is not None:                     # az önce basıldı: sonucu yaz; olmadıysa bir dakika sonra yine dene
                eski, self._run_eq = self._run_eq, None
                y = ["%s Sv.%d → %d" % (RUN_ADI[k][0], eski.get(k, 0), d["eq"][k]) for k in RUN_ADI if d["eq"].get(k, 0) > eski.get(k, 0)]
                if y:
                    self.log("Rün yükseldi: %s." % ", ".join(y))
                return False
            isler = run_isleri(d)
            if not isler:
                return False
            self.arka.istek("Runtime.evaluate", {"expression": BOSS_WS_JS, "returnByValue": True})
            for m in isler:
                self.arka.istek("Runtime.evaluate", {"expression": "(() => { const S = window.__oaB; if (!S || !S.ws || S.ws.readyState !== 1) return false; "
                    "S.ws.send(JSON.stringify(Object.assign(%s, {req: Math.random().toString(36).slice(2) + Date.now().toString(36)}))); return true; })()" % json.dumps(m), "returnByValue": True})
            self._run_eq = dict(d["eq"])
            return True
        except Exception:
            return False

    def _zindan_bitti(self, ad: str) -> None:
        """Zindan boss'u öldü: önceki 12 sn'de düşenler onun, sonrakiler de bir dakika boyunca eklenir."""
        simdi = time.monotonic()
        if self._zg and self._zg["ad"] == ad:
            return
        if self._zg:
            self._zindan_yaz()
        self._zg = {"ad": ad, "t": simdi, "sandik": []}
        self._rapor_oku()["olay"].append([int(time.time()), "boss", ad])

    def _zindan_yaz(self) -> None:
        z, self._zg = self._zg, None
        l = [x for x in self._zg_gan if -12 < x["t"] - z["t"] < 15]
        self._zg_gan = []
        y = [x for x in (ganimet_yazi(l), " · ".join(z["sandik"])) if x]
        self.log("%s ganimeti: %s" % (z["ad"], " · ".join(y) or "eşya düşmedi"))

    def _zindan_ganimet(self, simdi: float) -> None:
        """Zindan boss'larından ve sandıklarından gelenleri Boss ganimeti sayfasına yaz."""
        if simdi < self._zg_t or self.arka is None or self._bg:
            return
        self._zg_t = simdi + 1.5
        try:
            l = json.loads((self.arka.istek("Runtime.evaluate", {"expression": OLAY_JS, "returnByValue": True}).get("result") or {}).get("value") or "[]")
        except Exception:
            l = []
        for x in l:
            if x["tur"] == "loot" and x["once"] < 60:
                self._zg_gan.append(dict(x, t=simdi - float(x["once"])))
            elif x["tur"] == "sandik" and x["once"] < 600 and ZINDAN_SANDIK.search(x["ad"]):
                y = "%s: %s" % (x["ad"], ", ".join(str(n) for n in x["ne"]) or "boş")
                if self._zg:
                    self._zg["sandik"].append(y)
                else:                                        # sonradan açılan sandık: kendi satırı
                    self.log("%s ganimeti: %s" % (x["ad"], y.partition(": ")[2]))
        if not self._zg:
            self._zg_gan = [x for x in self._zg_gan if simdi - x["t"] < 20]
        elif simdi - self._zg["t"] > 60:
            self._zindan_yaz()

    def _boss_olay(self, simdi: float):
        """Gelen ganimeti biriktir. Bir oyuncu kestiyse (ad, giden Şan) döner."""
        kesen = None
        try:
            l = json.loads((self.arka.istek("Runtime.evaluate", {"expression": OLAY_JS, "returnByValue": True}).get("result") or {}).get("value") or "[]")
            for x in l:
                if x["tur"] == "loot":
                    self._bg["gan"].append(dict(x, t=simdi - float(x["once"])))
                elif x["tur"] == "dead" and x["kesen"] and x["once"] < 60:
                    kesen = (x["kesen"], int(x["san"]))
        except Exception:
            pass
        return kesen

    def _boss_ganimet(self) -> None:
        """Yenilen boss'tan gelenleri mesaj olarak yaz (rapora da girer)."""
        bg = self._bg
        if not bg.get("yendi"):
            return
        bg["yendi"] = False
        oz, muc = self.ozet["oz"] - bg["oz"], self.ozet["muc"] - bg["muc"]
        y = [x for x in (ganimet_yazi(bg["gan"]), "+%s öz" % sayi_yaz(oz) if oz > 0 else "", "+%s mücevher" % sayi_yaz(muc) if muc > 0 else "") if x]
        self.log("%s ganimeti: %s" % (bg["ad"], " · ".join(y) or "eşya düşmedi"))

    def _boss_bitir(self, yazi: str, simdi: float, yasak: float = 0) -> None:
        """Boss işi kapandı: geldiği haritaya dönüşe geç."""
        bg = self._bg
        self.log(yazi)
        if yasak and bg.get("id"):
            self._bg_yasak[bg["id"]] = simdi + yasak
        try:
            bekle = max(0.0, min(300.0, float(self.ayar.get("boss_bekle", 10) or 0)))
        except (TypeError, ValueError):
            bekle = 10.0
        if bg["map"] == "valley":                        # vadide vurulduktan sonraki 10 sn içinde ayrılmak yenilgi sayılıyor
            bekle = max(bekle, 12.0)
        bg["gan"] = [x for x in bg["gan"] if simdi - x["t"] < 12]      # boss ölmeden önceki canavar ganimeti sayılmasın
        bg.update({"don": True, "isin": 0, "isin_t": 0.0, "don_t": simdi + (bekle if bg["vurdu"] and not yasak else 0)})
        self._kule_dur()

    def _boss_git_adim(self):
        """Doğan boss'a git, vur, bitince dön. None: boss işi yok, 'yol': yolda / bekliyor (saldırma), 'vur': boss hedefte."""
        simdi = time.monotonic()
        if simdi < self._bg_t:
            return self._bg_son
        self._bg_t = simdi + (0.25 if self._bg else 3.0)
        self._bg_son = None
        try:
            oku = lambda js: json.loads((self.arka.istek("Runtime.evaluate", {"expression": js, "returnByValue": True}).get("result") or {}).get("value") or "{}")
            d, w = oku(YER_JS), oku(BOSS_WS_JS)
            if w.get("hazir") and simdi >= self._bg_iste:
                self._bg_iste = simdi + (8 if self._bg else 30)
                self.arka.istek("Runtime.evaluate", {"expression": BOSS_ISTE_JS, "returnByValue": True})
        except Exception:
            return None
        if not d.get("ok"):
            self._hedef_turu()                           # oyun nesnesini bulur
            return None
        liste, sunucu = w.get("list") or [], float(w.get("simdi") or 0) + float(w.get("skew") or 0)
        harita, sv, px, py = d["harita"], int(d["sv"]), float(d["px"]), float(d["py"])
        ev = yer_harita(sv, str(self.ayar.get("yer_ust", "coast")))
        sk = {}
        try:
            sk = oku(SK_JS)
            liste = liste + sk_boss(sk, sunucu)
        except Exception:
            if self._bg and self._bg["map"] == "exile":
                return self._bg_son                      # okunamadı: bitti sanma
        bg = self._bg
        if bg is None:
            if harita not in YER_HARITA + ("valley", "worldboss", "exile") or not w.get("at") or w["simdi"] - w["at"] > 120000:
                return None                              # zindanda karışma; liste eskiyse bekle
            self._bg_yasak = {k: s for k, s in self._bg_yasak.items() if s > simdi}
            canli = {x.get("id"): x for x in liste if x.get("alive")}
            self._bg_zor = {k: z for k, z in self._bg_zor.items() if k in canli}
            zor = {k for k, z in self._bg_zor.items() if boss_zor_mu(z, canli[k], simdi)}
            b = boss_sec(liste, sunucu, sv, harita, px, py, float(d.get("muc") or 0), set(self._bg_yasak) | zor, bool(self.ayar.get("boss_kara")))
            if not b and harita not in ("worldboss", "valley"):
                return None
            bg = self._bg = {"id": b.get("id"), "ad": b.get("name"), "map": b.get("map"), "bas": simdi, "don": not b, "isin": 0, "isin_t": 0.0,
                             "geri": ev if harita in ("worldboss", "valley", "exile") else harita, "olum": self.ozet["olum"], "bekle": 0.0, "vurdu": False,
                             "gan": [], "yendi": False, "sz": sunucu, "oz": self.ozet["oz"], "muc": self.ozet["muc"]}
            self._boss_olay(simdi)                       # eskiden kalanları boşalt
            bg["gan"] = []
            self._olc, self._yer_hedef = None, None      # yarım kalan yer ölçümü boss süresiyle bozulmasın
            if b:
                if self._bg_zor.pop(bg["id"], None):
                    self.log("%s artık bitirilebilir, geri dönülüyor." % bg["ad"])
                self.log("%s (Sv. %s) için %s haritasına gidiliyor." % (bg["ad"], b.get("level"), HARITA_ADI.get(bg["map"], bg["map"])))
        self._yer_yolda = True
        self._bg_son = "yol"
        kesen = self._boss_olay(simdi)
        if kesen and not bg["don"]:                      # kesilince 45 sn Şan korumasıyla çık; bu doğuşa dönme
            self.log("%s seni kesti%s." % (kesen[0], ", %d Şan gitti" % kesen[1] if kesen[1] else ""))
            self._boss_bitir("%s bırakılıyor: orada rakip oyuncular var." % bg["ad"], simdi, 12600)
        if bg["don"] and simdi < bg.get("don_t", 0):     # boss'un yerinde biraz bekle; düşen küre varsa al
            if self.ayar.get("kure_topla", True):
                self._kure_adim()
            return "yol"
        if bg["don"]:
            self._boss_ganimet()
            if harita == bg["geri"] or harita not in YER_HARITA + ("valley", "worldboss", "exile") or not self._boss_isin(bg, bg["geri"], simdi):
                self._bg = self._bg_son = None
                self._yer_yolda, self._hareket_sifirla = False, True
                self._sonraki.update({"hedef": simdi, "hedef_akilli": 0.0, "atak": simdi})
            return self._bg_son
        b = next((x for x in liste if x.get("id") == bg["id"] and x.get("map") == bg["map"]), None)
        kalan = None if b is None or not b.get("nextAt") else (b["nextAt"] - sunucu) / 1000
        if b is None or (not b.get("alive") and (kalan is None or kalan > 120)):
            bg["yendi"] = bg["vurdu"]
            kacti = bg["map"] == "exile" and bg["vurdu"] and sk.get("kanal") not in ((sk.get("f") or {}).get("done") or []) and not ((sk.get("son") or {}).get("won") and float(sk["son"].get("at") or 0) > bg["sz"])
            self._boss_bitir("%s %s." % (bg["ad"], "kaçtı, yenilemedi" if kacti else "yenildi" if bg["vurdu"] else "varmadan bitmiş, geri dönülüyor"), simdi)
        elif self.ozet["olum"] - bg["olum"] >= 6:
            self._boss_bitir("%s 6 kez öldürdü, bu seferlik bırakılıyor." % bg["ad"], simdi, 3600)
        elif simdi - bg["bas"] > (1860 if bg["map"] == "exile" else 900):
            self._boss_bitir("%s süresinde bitmedi, bırakılıyor." % bg["ad"], simdi, 1800)
        elif harita != bg["map"]:
            if not self._boss_isin(bg, bg["map"], simdi):
                self._boss_bitir("%s haritasına ışınlanılamadı, boss atlanıyor." % HARITA_ADI.get(bg["map"], bg["map"]), simdi, 1800)
        else:
            bg.update({"isin": 0, "isin_t": 0.0})
            try:
                v = oku(BOSS_VUR_JS % json.dumps(bg["ad"]))
            except Exception:
                v = {}
            if v.get("gor"):
                bg["bekle"] = 0.0
                if v["durum"] == "uzak":
                    self._yol_git(v["x"], v["y"])
                    return "yol"
                self._yer_yolda = False                  # boss'un yanında: can azalınca geri çekilme çalışsın
                if simdi >= bg.get("sinir_t", 0):
                    bg["sinir_t"] = simdi + 2
                    self.arka.istek("Runtime.evaluate", {"expression": SINIR_JS % (float(b["x"]), float(b["y"]), 0.85 * BOSS_IP.get(bg["id"], 560)), "returnByValue": True})
                if v["durum"] == "vur":
                    if not bg["vurdu"]:
                        self.log("%s hedefte, vuruluyor." % bg["ad"])
                    bg["vurdu"] = True
                    self._bg_son = "vur"
                    o, can = bg.setdefault("olcu", []), v.get("can")
                    if self.ayar.get("boss_zor", True) and can is not None and (not o or simdi - o[-1][0] >= 2):
                        o.append((simdi, float(can)))
                        hiz = boss_birak(o, (1860 if bg["map"] == "exile" else 900) - (simdi - bg["bas"]))
                        if hiz is not None:
                            self._bg_zor[bg["id"]] = {"hiz": hiz, "olcu": []}
                            self._boss_bitir("%s bırakılıyor: canı %%%d, bu hızla %s. Yardım gelirse geri dönülecek." % (
                                bg["ad"], can, "%d dakika sürer" % (can / hiz / 60) if hiz > 0.002 else "bitmiyor"), simdi, 1)
                            return "yol"
            elif math.hypot(b["x"] - px, b["y"] - py) > 250:
                self._yol_git(float(b["x"]), float(b["y"]))
            else:                                        # yerinde: doğmasını bekle
                if not bg["bekle"]:
                    bg["bekle"] = simdi
                    self._kule_dur()
                if simdi - bg["bekle"] > (25 if b.get("alive") else 180):
                    self._boss_bitir("%s yerinde yok, bırakılıyor." % bg["ad"], simdi, 900)
        return self._bg_son

    def _yer_sifirla(self) -> None:
        self._bg, self._bg_son, self._bg_t, self._bg_iste, self._bg_yasak = None, None, 0.0, 0.0, {}
        self._bg_zor = {}
        self._gorev_t, self._gorev_npc, self._gorev_kes, self._gorev_yasak = 0.0, None, None, {}
        self._sandik_t = self._at_t = 0.0
        self._muhur_gun, self._sandik_evo = None, None
        self._zg, self._zg_gan, self._zg_t = None, [], 0.0
        self._run_eq = None
        self._at_yol = (0.0, -1)
        self._kg, self._kg_yasak = None, 0.0             # görev için Kadim Kule çıkışı (Kuleler modu geçici çalışır)
        self._kure_hedef, self._kure_t, self._kure_yasak, self._kure_yolda = None, 0.0, {}, False
        self._ibre_ara = self._ibre_an = self._cekil_bas = self._cekil_t = self._cekil_ara = 0.0
        self._yer_t = self._yer_dolu = self._yer_bas = self._yer_bos = self._yer_isin_t = 0.0
        self._yer_yolda, self._yer_hedef, self._yer_isin, self._yer_yasak = False, None, 0, {}
        self._olc, self._olcum = None, None
        self._oz_t = 0.0                                 # tasarruf hâli durdur/başlat ile unutulmaz

    def _olu(self) -> bool:
        """Ölüyken oyun kuşanmayı, satışı ve alışverişi geri çevirir."""
        self._hud_zaman = 0.0
        self._hud_guncelle()
        return self._can_yuzde() == 0

    def _esya_bakim(self) -> None:
        """Daha güçlü eşyayı kuşan; güzel efsunluyu ve üstünden çıkanı kilitle. Giyilenler hep not edilir: hiç satılmazlar."""
        a = self.ayar
        try:
            self.arka.istek("Runtime.evaluate", {"expression": BOSS_WS_JS, "returnByValue": True})
            u = self.arka.istek("Runtime.evaluate", {"expression": ESYA_BAKIM_JS % (esya_bakim_ayar(a), "false"), "returnByValue": True})
            d = json.loads((u.get("result") or {}).get("value") or "{}")
        except Exception:
            return
        for e in d.get("takilan") or []:
            self.log("Kuşandı: %s (canavara karşı %%%d daha güçlü)." % (esya_adi(e), e["yeni"] - e["eski"]))
        for e in d.get("cikan") or []:
            self.log("Üstünden çıkan eşya kilitlendi: %s." % esya_adi(e))
        bilgi = {k: (ad, birim) for k, ad, birim, _d in EFSUNLAR}
        for e in d.get("kilit") or []:
            self.log("Kilitledi: %s (%s)." % (esya_adi(e), ", ".join("%s %s%s" % (*bilgi.get(t, (t, ""))[:2], v) for t, v in e["ench"]) or "efsunsuz"))
        if d.get("neden") == "formul" and not getattr(self, "_kusan_uyarildi", False):
            self._kusan_uyarildi = True
            self.log("Kendiliğinden kuşanma durdu: oyunun güç hesabı değişmiş.")

    def _iksir_al(self) -> None:
        """Kırmızı iksir azalınca Market'ten özle al (öz yetmezse yettiği kadar)."""
        a = self.ayar

        def js(ifade):
            return (self.arka.istek("Runtime.evaluate", {"expression": ifade, "returnByValue": True}).get("result") or {}).get("value")
        try:
            d = json.loads(js(IKSIR_OKU_JS) or "{}")
            if not d.get("ok") or d["iksir"] > max(0, float(a.get("iksir_al_alt", 3) or 0)):
                return
            self._sonraki["iksir_al"] = time.monotonic() + 30      # alınan iksir görünmeden ikinci kez alma
            js(BOSS_WS_JS)                                         # bağlantı kancası
            actim = js(IKSIR_MARKET_JS % "true")
            try:
                time.sleep(0.4)
                adet = int(max(1, min(1000, float(a.get("iksir_al_adet", 200) or 200))))
                s = json.loads(js(IKSIR_AL_JS % json.dumps([adet, d["oz"]])) or "{}")
                if s.get("ok"):                          # gerçekten geldi mi (ölüyken oyun geri çevirir)
                    time.sleep(0.8)
                    if (json.loads(js(IKSIR_OKU_JS) or "{}").get("iksir") or 0) <= d["iksir"]:
                        self._sonraki["iksir_al"] = time.monotonic() + 5
                        return
            finally:
                if actim:
                    js(IKSIR_MARKET_JS % "false")
        except Exception:
            return
        if s.get("ok"):
            self._iksir_uyari = None
            self._iksir_alinan = getattr(self, "_iksir_alinan", 0) + s["n"]
            self.log("Kırmızı iksir alındı: %d adet, %d öz." % (s["n"], s["n"] * s["fiyat"]))
        elif s.get("neden") != getattr(self, "_iksir_uyari", None):
            self._iksir_uyari = s.get("neden")
            self.log({"oz": "İksir alınamadı: öz yetmiyor.", "fiyat": "İksir alınamadı: Market'te fiyat okunamadı."}.get(s.get("neden"), "İksir alınamadı: bağlantı yok, yeniden denenecek."))

    def _hizli_sat(self) -> None:
        r = [x for x in self.ayar.get("hizli_sat_r", []) if x in ("white", "blue", "orange", "crimson")]
        if not r:
            return
        try:
            self.arka.istek("Runtime.evaluate", {"expression": BOSS_WS_JS, "returnByValue": True})   # bağlantı kancası
            u = self.arka.istek("Runtime.evaluate", {"expression": HIZLI_SAT_JS % (json.dumps(r), json.dumps(efsun_koruma(self.ayar)),
                                                                                         json.dumps(efsun_renk(self.ayar)),
                                                                                         json.dumps(bool(self.ayar.get("beyaz4_sat", False))), "false"),
                                                            "returnByValue": True})
            d = json.loads((u.get("result") or {}).get("value") or "{}")
        except Exception:
            return
        if d.get("ok") and d.get("n"):
            ad = {"white": "beyaz", "blue": "mavi", "orange": "turuncu", "crimson": "kızıl"}
            self.log("Hızlı sat: %d eşya satıldı (%s)%s." % (d["n"], ", ".join(ad[x] for x in r),
                     ", %d güzel efsunlu saklandı" % d["korunan"] if d.get("korunan") else ""))
        elif not d.get("ok") and d.get("neden") == "canta" and not getattr(self, "_sat_uyarildi", False):
            self._sat_uyarildi = True
            self.log("Hızlı sat: çanta okunamadı (oyun güncellenmiş olabilir).")

    def _durunca_birak(self) -> None:
        """Durdurunca: yürüme tuşlarını bırak, oyundaki yürüme/otomatik saldırı işlerini sil."""
        time.sleep(0.15)                   # döngüler kendi tuşlarını bıraksın
        if self.calisiyor:
            return
        for t in ("w", "a", "s", "d"):
            try:
                self._tus_durum(t, False)
            except Exception:
                pass
        if self.arka is not None:
            try:
                self.arka.istek("Runtime.evaluate", {"expression": DUR_JS, "returnByValue": True})
                if not self.calisiyor:         # dururken oyun kendi haline dönsün (pencere değişince tuşları bıraksın)
                    self.arka.istek("Emulation.setFocusEmulationEnabled", {"enabled": False})
            except Exception:
                pass

    def tus_bekcisi(self) -> None:
        """Oyuncu bir tuşa basılıyken başka pencereye geçip orada bırakırsa, oyun bıraktığını görmez (program sayfayı
        hep önde gösterdiği için) ve karakter o yöne yürümeye devam ederdi. Gerçek klavyede bırakılan tuşu oyunda da bırakır."""
        if sys.platform != "win32":
            return
        import ctypes
        oku = ctypes.windll.user32.GetAsyncKeyState
        oku.restype = ctypes.c_short
        kodlar = {v: "Key" + chr(v) for v in range(0x41, 0x5B)}
        kodlar.update({v: "Digit" + chr(v) for v in range(0x30, 0x3A)})
        kodlar.update({0x25: "ArrowLeft", 0x26: "ArrowUp", 0x27: "ArrowRight", 0x28: "ArrowDown", 0x20: "Space"})
        basik, bekleyen = set(), {}
        while not self.kapat:
            time.sleep(0.05)
            simdi = time.monotonic()
            for vk, kod in kodlar.items():
                d = oku(vk)
                if d & 0x8000:
                    basik.add(kod)
                    bekleyen.pop(kod, None)
                elif kod in basik or d & 1:
                    basik.discard(kod)
                    bekleyen[kod] = simdi + 0.15
            hazir = [k for k, t in bekleyen.items() if simdi >= t]
            if hazir:
                for k in hazir:
                    del bekleyen[k]
                self._takili_birak(hazir)

    def _takili_birak(self, kodlar) -> None:
        g = self.arka
        if g is None or not self.calisiyor:
            return
        kodlar = [k for k in kodlar if k not in g.basili]
        if kodlar:
            try:
                g.istek("Runtime.evaluate", {"expression": TAKILI_JS % json.dumps(kodlar), "returnByValue": True})
            except Exception:
                pass

    # ---- ekran bilgisi (arka plan modu) ----
    def _hud_guncelle(self) -> None:
        if self.arka is None or time.monotonic() - self._hud_zaman < 0.3:
            return
        self._hud_zaman = time.monotonic()
        try:
            self._hud = self.arka.hud_oku()
            self._hud_hata = 0
        except Exception:
            self._hud = {}
            self._hud_hata = getattr(self, "_hud_hata", 0) + 1
            if self._hud_hata >= 3 and self.calisiyor:     # üst üste okunamıyor: bağlantı kopmuş
                self._hud_hata = 0
                self._kopuk = True
        self._xp_guncelle()
        self._para_guncelle()
        can, hedef = self._hud.get("can"), self._hud.get("hedef")
        self._hud_ok = can is not None
        if self._hud_ok:
            yuzde = 100.0 * can[0] / max(1, can[1])
            h = ("hedef %d%%" % (100 * hedef[0] / max(1, hedef[1]))) if hedef else "hedef yok"
            self.bilgi = "Can %d%% · %s" % (yuzde, h)
        else:
            self.bilgi = "Ekrandaki can yazısı okunamadı (iksir/akıllı hedef kapalı)"

    def _can_yuzde(self):
        c = self._hud.get("can")
        return None if not c else 100.0 * c[0] / max(1, c[1])

    def _hedef_var(self):
        h = self._hud.get("hedef")
        return bool(h) and h[0] > 0

    def _dirilis(self) -> None:
        """Karakter öldü: yeniden doğ düğmesine bas, can gelince devam et (en çok 60 sn)."""
        self.ozet["olum"] += 1
        self.log("Karakter öldü. Yeniden doğma düğmesi aranıyor…")
        bip(1)
        bitis = time.monotonic() + 60
        dugmeler_yazildi = False
        # zindanda (kule, Kor Kulesi, mağara) her zaman "burada" doğ: oyun katın / mağaranın girişinde doğurur.
        # "Şehirde doğ" zindandan atar.
        yer = self.ayar.get("dirilis_yer", "burada")
        try:
            u = self.arka.istek("Runtime.evaluate", {"expression": "(() => { const G = window.__oaOyun; "
                                                     "return G && G.layout && G.layout.def ? G.layout.def.id : ''; })()",
                                                     "returnByValue": True})
            harita = str((u.get("result") or {}).get("value") or "")
            zindanda = harita in ("tower", "forge", "cave", "dragon", "icetower", "crypt")
            if harita == "crypt":
                self._mahzen_olum += 1
        except Exception:
            zindanda = False
        if zindanda:
            yer = "burada"
        # doğunca yeniden odanın ortasına / yol boyunca boss'a yürüsün
        self._kule_orta_kat, self._kor_orta, self._magara_i = 0, None, None
        while time.monotonic() < bitis and self.calisiyor and not self.kapat:
            try:
                d = self.arka.dirilis_bul(yer)
                if d.get("bekle"):
                    pass                                   # "Burada doğ (5)": geri sayımın bitmesini bekle
                elif d.get("ok"):
                    self.arka.tikla(d["x"], d["y"])
                    self.log("'%s' düğmesine basıldı." % d.get("yazi", ""), rutin=True)
                    time.sleep(2.0)
                elif not dugmeler_yazildi:
                    dugmeler_yazildi = True
                    self.log("Yeniden doğma düğmesi bulunamadı. Ekrandaki düğmeler: %s"
                             % (", ".join(d.get("dugmeler", [])) or "(yok)"))
                self._hud_zaman = 0.0
                self._hud_guncelle()
                c = self._can_yuzde()
                if c is not None and c > 0:
                    self.log("Yeniden doğdu (can %%%d). Devam ediliyor." % c + (
                        " Zindanda: yeniden boss'a / odanın ortasına yürünecek." if zindanda else ""))
                    simdi = time.monotonic()
                    self._sonraki.update({"hedef": simdi, "hedef_akilli": 0.0, "atak": simdi})
                    self._hareket_sifirla = True
                    if self.ayar.get("iksir_al", False):       # ölüyken alışveriş olmuyor: doğar doğmaz bak
                        self._iksir_al()
                    return
            except Exception as e:
                self.log("Yeniden doğma hatası: %r" % e)
            time.sleep(1.0)
        if self.calisiyor:
            self.durdur("Karakter öldü ve 60 sn içinde yeniden doğulamadı.", ses=True)

    def _yeniden_baglan(self) -> None:
        """Oyun sekmesi yenilendi / kapandı / tarayıcı koptu: 10 dakika boyunca birkaç saniyede bir yeniden bağlanmayı dene."""
        self.log("Tarayıcı bağlantısı koptu. Yeniden bağlanılıyor…")
        bas = time.monotonic()
        while self.calisiyor and not self.kapat and time.monotonic() - bas < 600:
            g = ArkaPlanGonderici()
            try:
                g.baglan(str(self.ayar.get("sekme_ara", "")).strip())
                g.istek("Runtime.evaluate", {"expression": "1", "returnByValue": True})
            except Exception:
                g.kapat()
                time.sleep(3.0)
                continue
            eski, self.arka = self.arka, g
            try:
                if eski is not None:
                    eski.kapat()
            except Exception:
                pass
            simdi = time.monotonic()
            self._sonraki.update({"hedef": simdi, "hedef_akilli": 0.0, "atak": simdi})
            self._hud, self._hud_zaman, self._xp_son = {}, 0.0, None
            self._hareket_sifirla = True
            self.log("Yeniden bağlandı (%d sn sonra). Devam ediliyor." % (simdi - bas))
            return
        if self.calisiyor:
            self.durdur("Tarayıcı bağlantısı koptu ve 10 dakika içinde yeniden bağlanılamadı.", ses=True)

    def dongu(self) -> None:
        while not self.kapat:
            if not self.calisiyor:
                time.sleep(0.05)
                continue
            if self._kopuk:
                self._kopuk = False
                self._yeniden_baglan()
                continue
            a = self.ayar
            if self._kg:
                if a.get("gorev_yap") and a.get("yer_aktif") and a.get("mod") == "saldiri" and not a.get("sadece_boss"):
                    a = dict(a, mod="kule")                  # yalnız bu tur için; kayıtlı ayar değişmez
                else:
                    self._kg = None
            simdi = time.monotonic()
            if self._bitis and simdi >= self._bitis:
                self.durdur("Süre doldu, durduruldu.", ses=True)
                continue
            if a.get("savas_mola") and self.arka is not None and self._mola_vakti():
                self._savas_molasi()
                continue
            satis = a.get("hizli_sat") and self.arka is not None and simdi >= self._sonraki.get("hizli_sat", 0)
            if self.arka is not None and (satis or simdi >= self._sonraki.get("esya_bakim", 0)):    # satıştan hemen önce de bak
                if self._olu():
                    satis = False
                    self._sonraki["esya_bakim"] = simdi + 1
                else:
                    self._sonraki["esya_bakim"] = simdi + 60
                    self._esya_bakim()
            if a.get("iksir_al", False) and self.arka is not None and simdi >= self._sonraki.get("iksir_al", 0):
                self._sonraki["iksir_al"] = simdi + 10
                self._iksir_al()
            if satis and self._olu():
                satis = False
            if satis:
                self._sonraki["hizli_sat"] = simdi + max(0.5, float(a.get("hizli_sat_dk", 3) or 3)) * 60
                self._hizli_sat()
            self._hud_guncelle()
            self._zindan_ganimet(simdi)
            if a.get("run_bas", False) and self.arka is not None and simdi >= self._sonraki.get("run", 0):
                self._sonraki["run"] = simdi + (3 if self._run_bas() else 60)
            can = self._can_yuzde() if self._hud_ok else None
            k_kalan = self.kontrol_kalan()
            if k_kalan and a.get("telefon_yakin", True) and not getattr(self, "_yakin_bildirildi", False) \
                    and -600 < k_kalan[0] <= 180 and a.get("telefon_konu"):
                self._yakin_bildirildi = True
                self.telefon("Kontrol yaklaşıyor", "Bot kontrolü birkaç dakika içinde gelebilir (son kontrolden %d dk geçti)."
                             % ((time.time() - float(a["son_kontrol"])) / 60), 4)

            # 1) uyarılar: ölüm ya da bot kontrolü → dur, sesle haber ver
            if a["uyari_aktif"] and self.arka is not None:
                if can is not None and can <= 0:
                    if a.get("olunce_diril", True):
                        self._dirilis()
                    else:
                        self.ozet["olum"] += 1
                        self.durdur("Karakter öldü — durduruldu.", ses=True)
                    continue
                if self._hud.get("uyari"):
                    # kontrol penceresi: hiçbir tuşa basma, sesle haber ver; oyuncu cevaplayınca kendiliğinden devam et
                    if not getattr(self, "_uyari_bekliyor", False):
                        self._uyari_bekliyor = True
                        self.log("Ekranda kontrol penceresi var: \"%s\" — beklemede. Sen cevaplayınca kendiliğinden devam edecek." % self._hud.get("uyari"))
                        bip()
                        if a.get("telefon_kontrol", True):
                            self.telefon("BOT KONTROLÜ", "Ekranda doğrulama kodu var! 5 dakika içinde gir, yoksa oyundan atılırsın.", 5)
                        if a.get("kontrolde_one_getir", True):
                            try:
                                self.arka.one_getir()
                            except Exception:
                                pass
                    self._uyari_gitti = None
                    time.sleep(0.3)
                    continue
                if getattr(self, "_uyari_bekliyor", False):
                    if self._uyari_gitti is None:
                        self._uyari_gitti = simdi
                    if simdi - self._uyari_gitti < 2.0:     # pencere tamamen kapansın
                        time.sleep(0.2)
                        continue
                    self._uyari_bekliyor = False
                    self.log("Kontrol penceresi kapandı — devam ediliyor.")
                    self.ayar["son_kontrol"] = time.time()
                    self._yakin_bildirildi = False
                    ayar_kaydet(self.ayar)

            # balık modu: saldırı yerine balık tut
            if a.get("mod") == "balik" and self.arka is not None:
                self._balik_adim()
                continue
            if a.get("mod") == "bahce" and self.arka is not None:
                self._bahce_adim()
                continue
            # saldırı modunda (ör. kuleye grupla giren yan karakter): kule bitince kendiliğinden çık
            if a.get("mod") == "saldiri" and a.get("zindan_cik", True) and self.arka is not None \
                    and time.monotonic() >= self._cik_kontrol_t:
                self._cik_kontrol_t = time.monotonic() + 3
                if self._zindan_cik():
                    continue

            # 2) iksir
            if a["iksir_aktif"] and can is not None and can < float(a["iksir_yuzde"]) and simdi >= self._sonraki["iksir"]:
                self._bas(tus_adi(a["iksir_tus"]))
                self.log("İksir içildi (can %%%d)." % can, rutin=True)
                self._sonraki["iksir"] = time.monotonic() + float(a["iksir_bekleme"])
                continue

            self._rapor_tik()

            # 2a) can kritik: canavarlardan uzaklaş (iksir yukarıda içilmeye devam eder)
            if a.get("cekil", True) and a.get("mod") == "saldiri" and self.arka is not None and not a.get("sadece_boss") and not self._yer_yolda:
                if self._cekil_adim(can):
                    time.sleep(0.05)
                    continue

            # sandık ödül kartı açıksa 3 sn sonra "Tamam"a bas (ödülü görmeye vakit kalsın)
            if self.arka is not None and time.monotonic() >= self._kart_t:
                self._kart_t = time.monotonic() + 1.0
                try:
                    u = self.arka.istek("Runtime.evaluate", {"expression": SANDIK_KART_JS % (
                        "true" if self._kart_ilk and time.monotonic() - self._kart_ilk >= 3 else "false"), "returnByValue": True})
                    kd = str((u.get("result") or {}).get("value") or "yok")
                except Exception:
                    kd = "yok"
                if kd == "var":
                    self._kart_ilk = self._kart_ilk or time.monotonic()
                elif kd == "kapandi":
                    self.log("Sandık ödül penceresi kapatıldı (Tamam).", rutin=True)
                    self._kart_ilk = 0.0
                else:
                    self._kart_ilk = 0.0

            if self.arka is not None:
                self._yumurta_adim()

            # zindanda yerdeki uyarı işaretlerinden kaç (boss saldırıları): tehlikedeyken hiçbir tuşa basma, yürü
            if (a.get("kacis", True) or a.get("kacis_dis", True)) and self.arka is not None and a.get("mod") in ("saldiri", "kule") \
                    and time.monotonic() >= self._kacis_t:
                self._kacis_t = time.monotonic() + 0.1
                try:
                    u = self.arka.istek("Runtime.evaluate", {"expression": KACIS_JS % (0, 0, 0, -1, int(time.monotonic() >= self._kacis_serbest),
                                                                                                      int(bool(a.get("kacis", True))), int(bool(a.get("kacis_dis", True)))), "returnByValue": True})
                    kv = json.loads((u.get("result") or {}).get("value") or "{}")
                except Exception:
                    kv = {}
                if kv.get("tehlike"):
                    if time.monotonic() - self._kacis_son > 3:
                        self.log("Yerde uyarı işareti: güvenli yere kaçılıyor.", rutin=True)
                    self._kacis_son = time.monotonic()
                    self._kule_durum = "uyarı işaretinden kaçılıyor"
                    time.sleep(0.08)
                    continue
                if kv.get("dur"):                          # hedefe giden yol işaretin içinden geçiyor: sönene kadar bekle
                    if not self._kacis_bekle:
                        self._kacis_bekle = time.monotonic()
                    if time.monotonic() - self._kacis_bekle < 2.5:   # en çok 2,5 sn (uyarılar 1-2 sn sürer); sonra yürü
                        self._kule_durum = "uyarı işaretinin sönmesi bekleniyor"
                        time.sleep(0.1)
                        continue
                    self._kacis_serbest, self._kacis_bekle = time.monotonic() + 4, 0.0   # 4 sn beklemeden yürü
                else:
                    self._kacis_bekle = 0.0

            # kule modu: bulmaca katlarında taşlara bas; muhafız/anahtar/Azrail katlarında aşağıdaki saldırıya devam
            self._ozel_hedef = False
            if a.get("mod") == "kule" and self.arka is not None:
                self._at_adim(False)
                if self._kg and self._kg_adim():
                    continue
                if self._kule_adim():
                    continue

            # doğan boss'a git (kayıtlı rota ve yalnızca boss açıkken karışmaz)
            bg = None
            if a.get("boss_git") and a.get("mod") == "saldiri" and self.arka is not None and not a.get("sadece_boss") \
                    and not (a.get("hareket_aktif") and a.get("hareket_tur") == "rota"):
                bg = self._boss_git_adim()
                if bg:
                    self._gorev_npc = None               # boss araya girdi: NPC yolculuğu sonra baştan (süresi dolmuş sayılmasın)
                if bg == "yol":
                    self._at_adim(True)
                    time.sleep(0.1)
                    continue
            else:
                self._bg = None

            # görevler: NPC'ye git gel; canavar hedefi varsa aşağıdaki yer seçimi oraya götürür
            if (a.get("gorev_yap") or a.get("muhur_ver") or a.get("at_al")) and a.get("yer_aktif") and not bg and a.get("mod") == "saldiri" and self.arka is not None and not a.get("sadece_boss") \
                    and not (a.get("hareket_aktif") and a.get("hareket_tur") == "rota"):
                if self._gorev_adim() == "yol":
                    self._at_adim(True)
                    time.sleep(0.1)
                    continue
            elif not bg:
                self._gorev_npc = self._gorev_kes = None

            # seviyeye uygun yere git (kayıtlı rota ve yalnızca boss açıkken karışmaz)
            if a.get("yer_aktif") and not bg and a.get("mod") == "saldiri" and self.arka is not None and not a.get("sadece_boss") \
                    and not (a.get("hareket_aktif") and a.get("hareket_tur") == "rota"):
                if self._yer_adim():
                    self._at_adim(True)
                    time.sleep(0.1)
                    continue
            else:
                self._yer_yolda = False

            if a.get("mod") == "saldiri" and (bg or a.get("yer_aktif")):      # vardı: saldırmadan önce attan in
                self._at_adim(False)

            # yere düşen küreyi al (yolda ya da ibre beklerken değil)
            if a.get("kure_topla", True) and not bg and a.get("mod") == "saldiri" and self.arka is not None and not a.get("sadece_boss") and not self._ibre_ara:
                if self._kure_adim():
                    time.sleep(0.1)
                    continue
            else:
                self._kure_yolda = False

            # yalnızca boss'a vur (yan karakterler): zindan dışında hiç saldırma; zindanda yalnızca boss aşamasında
            # boss'u hedef al. (Kuleler modunda zindan dışı işleri yukarıdaki kule adımı yapıyor.)
            self._boss_vur = bg == "vur"
            if a.get("mod") in ("saldiri", "kule") and a.get("sadece_boss") and self.arka is not None:
                bm = self._boss_modu()
                if bm in ("bekle", "yaklas", "yok", "disari"):
                    time.sleep(0.2)
                    continue
                self._boss_vur = bm == "vur"

            # 2) ibreli çubuk: açılınca yeşilin ortasına denk gelen anı hesapla, o ana kadar saldırmaya devam et, tam anında bas
            if self._ibre_ara and self.arka is not None and self._ibre_adim():
                continue

            # Kadim Kule: duvarın arkasındaki katın canavarını hedef alma
            if self.arka is not None and a.get("mod") in ("saldiri", "kule") and not self._boss_vur and not self._ozel_hedef and self._oda_adim():
                time.sleep(0.1)
                continue

            # 3) toplama: sırayla birkaç hedef seç, her birine bir kez vurup üstüne çek
            if a["toplama_aktif"] and simdi >= self._sonraki["toplama"] and not self._boss_vur and not self._ozel_hedef:
                for _ in range(max(1, int(a["toplama_sayi"]))):
                    if not self.calisiyor:
                        break
                    self._bas(tus_adi(a["hedef_tus"]))
                    time.sleep(random.uniform(0.15, 0.25))      # hedef değişsin
                    if a.get("oyuncuya_saldirma", True) and self.arka is not None:
                        self._ht_zaman = 0.0
                        if self._hedef_turu() in ("oyuncu", "bos"):
                            continue                            # canavar seçilmedi: vurma
                    self._bas(tus_adi(a["toplama_tus"]))
                    time.sleep(random.uniform(0.25, 0.4))       # vuruş çıksın
                self._sonraki["toplama"] = time.monotonic() + self._oynat(float(a["toplama_aralik"]))
                self._sonraki["hedef"] = time.monotonic() + self._oynat(float(a["hedef_aralik"]))
                self._hud_zaman = 0.0
                continue

            # 4) hedef seçme (yalnızca boss modunda hedefi program seçer, Tab'a basılmaz)
            if a["hedef_aktif"] and not self._boss_vur and not self._ozel_hedef:
                if a["akilli_hedef"] and self._hud_ok:
                    # hedef yoksa ya da öldüyse hemen yeni hedef (en çok 0,6 sn'de bir)
                    if not self._hedef_var() and simdi >= self._sonraki["hedef_akilli"]:
                        self._bas(tus_adi(a["hedef_tus"]))
                        self._sonraki["hedef_akilli"] = time.monotonic() + 0.6
                        self._hud_zaman = 0.0       # bir sonraki turda ekranı hemen yeniden oku
                        continue
                elif simdi >= self._sonraki["hedef"]:
                    self._bas(tus_adi(a["hedef_tus"]))
                    self._sonraki["hedef"] = time.monotonic() + self._oynat(float(a["hedef_aralik"]))
                    continue

            # 4) güçlendirmeler (buff)
            basildi = False
            for i, g in enumerate(a["guclendirmeler"]):
                k = f"g{i}"
                if g["aktif"] and str(g.get("tus", "")).strip() and simdi >= self._sonraki.get(k, 0):
                    self._bas(tus_adi(g["tus"]))
                    self._sonraki[k] = time.monotonic() + float(g["aralik_dk"]) * 60 + random.uniform(1, 3)
                    basildi = True
                    break
            if basildi:
                continue

            # oyuncuya saldırma: hedef canavar değilse saldırı/beceri tuşuna basma (Tab ile canavar seç)
            if a.get("oyuncuya_saldirma", True) and self.arka is not None:
                ht = self._hedef_turu()
                if ht in ("oyuncu", "bos"):
                    if a["hedef_aktif"] and not self._boss_vur and not self._ozel_hedef and simdi >= self._sonraki["hedef_akilli"]:
                        self._bas(tus_adi(a["hedef_tus"]))
                        self._sonraki["hedef_akilli"] = time.monotonic() + 0.6
                        self._ht_zaman = 0.0
                    time.sleep(0.05)
                    continue

            # akıllı hedefte hedef yokken boşuna saldırma
            if a["hedef_aktif"] and a["akilli_hedef"] and self._hud_ok and not self._hedef_var():
                time.sleep(0.05)
                continue

            # yakın dövüşçü: hedef uzaktaysa ona yürüt (oyun saldırı tuşuyla kendisi yürümüyor)
            if self.arka is not None and not self._boss_vur and not self._ozel_hedef and simdi >= self._sonraki.get("yaklas", 0):
                self._sonraki["yaklas"] = simdi + 0.4
                try:
                    self.arka.istek("Runtime.evaluate", {"expression": YAKLAS_JS, "returnByValue": True})
                except Exception:
                    pass

            # 5a) beceri tekrarları: oyun ilk basışı (karakter başka hareketteyken) kaçırmış olabilir
            for k, (tus, zamanlar) in list(self._tekrar.items()):
                if zamanlar and simdi >= zamanlar[0]:
                    zamanlar.pop(0)
                    if not zamanlar:
                        del self._tekrar[k]
                    self._bas(tus)
                    basildi = True
                    break
            if basildi:
                continue

            # 5b) beceriler. Oyunun beceri çubuğu okunabiliyorsa: hazır olduğu an bas (süre tahmini yok).
            #     Okunamıyorsa: bekleme süresi ilk basıştan sayılır (tekrarlar süreyi uzatmaz).
            cd = (self._hud.get("cd") or {}) if self.arka is not None else {}
            for i, b in enumerate(a["beceriler"]):
                k = f"b{i}"
                tus_b = tus_adi(b["tus"])
                if tus_b == "2" and self.sinif == "hunter":      # Geri Sıçrayış: karakteri sürekli geri atıyor
                    continue
                if b["aktif"] and tus_b.upper() in cd:
                    if cd[tus_b.upper()] == 0 and simdi >= self._sonraki.get(k + "_cd", 0):
                        self._bas(tus_b)
                        self._son_beceri = tus_b
                        ibreli = tus_b == tus_adi(a.get("ibre_beceri", "4"))
                        if ibreli and a.get("ibre_aktif", True):
                            self._ibre_ara, self._ibre_an = time.monotonic() + 0.6, 0.0
                        # çubuk güncellensin; ibreli beceride çubuk açıkken ikinci kez basma (erken vurur)
                        self._sonraki[k + "_cd"] = time.monotonic() + (1.3 if ibreli else 0.45)
                        self._tekrar.pop(k, None)
                        self._hud_zaman = 0.0
                        basildi = True
                        break
                    continue
                if b["aktif"] and simdi >= self._sonraki.get(k, 0):
                    tus = tus_adi(b["tus"])
                    self._bas(tus)
                    self._son_beceri = tus
                    ibreli = tus == tus_adi(a.get("ibre_beceri", "4"))
                    if ibreli and a.get("ibre_aktif", True) and self.arka is not None:
                        self._ibre_ara, self._ibre_an = time.monotonic() + 0.6, 0.0
                    self._sonraki[k] = simdi + float(b["bekleme"]) + random.uniform(0.02, 0.08)
                    n = min(1, int(a.get("beceri_tekrar", 1)))   # çok tekrar döngüyü yavaşlatıyordu
                    if n > 0 and not ibreli:
                        t0 = time.monotonic()
                        self._tekrar[k] = (tus, [t0 + 0.4 * (j + 1) for j in range(n)])
                    basildi = True
                    break
            if basildi or not self.calisiyor:
                continue

            # 6) normal saldırı
            if a["atak_aktif"] and simdi >= self._sonraki["atak"]:
                self._bas("1")
                self._sonraki["atak"] = time.monotonic() + self._oynat(float(a["atak_aralik"]))
                continue
            time.sleep(0.02)


DUNYA_BOSS = "Dünya Boss'u"


def sure_yazi(sn) -> str:
    sn = int(max(0, sn))
    return "%d:%02d:%02d" % (sn // 3600, sn % 3600 // 60, sn % 60) if sn >= 3600 else "%d:%02d" % (sn // 60, sn % 60)


class BossTakip:
    """Oyundaki Bosslar penceresini arka planda okur; her bossun doğacağı saati kaydeder,
    öldüğünü görünce yeniden doğma süresini öğrenir, doğmadan önce uyarır. Saldırı açık olmasa da çalışır."""

    def __init__(self, bot, sessiz: bool = False):
        self.bot = bot
        self.sessiz = sessiz          # 2-4. kopya: yalnızca zindan sürelerini okur, boss uyarısı vermez
        self.g = None
        self.son_okuma = 0.0          # en son Bosslar penceresinin okunduğu an
        self.durum = "Tarayıcı bekleniyor…"
        self._sonraki_baglanti = 0.0
        try:
            with open(BOSS_DOSYA, encoding="utf-8") as f:
                self.bosslar = json.load(f)
        except (OSError, ValueError):
            self.bosslar = {}
        for ad in [k for k, v in self.bosslar.items() if "Kadim Sunak" in str(v.get("yer", "")) + str(v.get("harita", "")) and k != DUNYA_BOSS]:
            self.bosslar.setdefault(DUNYA_BOSS, {}).update({k: v for k, v in self.bosslar.pop(ad).items() if k not in ("sureler",)})
        self._uyarilan = {}
        self.zindan = {}               # "cave"/"tower"/"forge" -> girilebilir olacağı an (unix)
        self._zindan_iste_t = 0.0
        self.zindan_kapali = set()
        self.harita = ""               # karakterin bulunduğu harita (pencerede gösterilir)
        self._zindan_uyarildi = None   # mağara için en son uyarılan açılış anı
        self.bildirimler = []          # (başlık, metin): pencere ayrı bir uyarı kutusu olarak gösterir
        self._yer = {}                 # pencereden okunan yer adları (bağlantı verisinde yalnızca harita kimliği var)
        self._ag_zaman = 0.0           # bağlantıdan en son boss listesi alındığı an
        self._ag_son = None
        self._sonraki_istek = 0.0
        threading.Thread(target=self._dongu, daemon=True).start()

    def kaydet(self) -> None:
        try:
            with open(BOSS_DOSYA, "w", encoding="utf-8") as f:
                json.dump(self.bosslar, f, ensure_ascii=False, indent=1)
        except OSError:
            pass

    def _dongu(self) -> None:
        while not self.bot.kapat:
            if self.sessiz:
                try:
                    self._oku()
                except Exception:
                    if self.g is not None:
                        self.g.kapat()
                    self.g, self.bot.karakter = None, ""
                time.sleep(4.0)
                continue
            try:
                self._oku()
            except Exception:
                if self.g is not None:
                    try:
                        self.g.kapat()
                    except Exception:
                        pass
                self.g, self.bot.karakter = None, ""
                self.durum = "Oyun sekmesine bağlanılamadı (OtoAtak_Tarayici.bat ile açık mı?)"
            for _ in range(4):               # okuma 4 sn'de bir; uyarı kontrolü saniyede bir (20 sn uyarısı geç kalmasın)
                try:
                    self._uyar()
                    self._zindan_uyar()
                except Exception:
                    pass
                time.sleep(1.0)

    def _oku(self) -> None:
        if self.g is None:
            if time.monotonic() < self._sonraki_baglanti:
                return
            self._sonraki_baglanti = time.monotonic() + 10
            g = ArkaPlanGonderici()
            g.baglan(str(self.bot.ayar.get("sekme_ara", "")).strip(), odak=False)
            self.g = g
            self.durum = "Bağlandı. Oyunda Bosslar penceresini aç."
        u = self.g.istek("Runtime.evaluate", {"expression": KARAKTER_JS % KOPYA, "returnByValue": True})
        ad, _, sinif = str((u.get("result") or {}).get("value") or "").partition("|")
        ad = ad.strip()[:24]
        self.bot.karakter = ad
        if sinif:
            self.bot.sinif = sinif
        if ad:
            self.bot.ayar["oto_kar"] = ad         # kendi kendine giriş ve birlikte gezme bunu kullanır
        if self.sessiz:
            self.g.istek("Runtime.evaluate", {"expression": BOSS_WS_JS, "returnByValue": True})
            self._zindan_oku()
            return
        self._ag_oku()
        try:
            self._zindan_oku()
        except Exception:
            pass
        taze = time.time() - self._ag_zaman < 120
        u = self.g.istek("Runtime.evaluate", {"expression": "window.__oaDunyaYok = %s;" % ("true" if taze else "false") + BOSS_JS,
                                               "returnByValue": True})
        liste = json.loads((u.get("result") or {}).get("value") or "[]")
        if not liste:
            return
        if time.time() - self._ag_zaman < 120:
            # bağlantı verisi varken pencereden yalnızca yer adlarını ve Dünya Boss'u sayacını al
            for x in liste:
                if not x.get("dunya") and x.get("yer"):
                    self._yer[x["ad"]] = x["yer"]
                    if x["ad"] in self.bosslar:
                        self.bosslar[x["ad"]]["yer"] = x["yer"]
            return
        simdi = time.time()
        pencere = any(not x.get("dunya") for x in liste)
        degisti = False
        for x in liste:
            if "Kadim Sunak" in x.get("yer", ""):
                x["ad"], x["dunya"] = DUNYA_BOSS, False
            elif x.get("dunya") and DUNYA_BOSS in self.bosslar and self.bosslar[DUNYA_BOSS].get("harita"):
                continue                           # pencereden zaten okundu; sağ üst sayaç fazlalık
            b = self.bosslar.setdefault(x["ad"], {"sureler": []})
            b["sv"], b["yer"] = x.get("sv", 0), x.get("yer", "")
            if x.get("yer") and not b.get("harita"):
                b["harita"] = x["yer"].split("·")[0].strip()
            onceki_canli, onceki_okuma = b.get("canli"), b.get("okuma", 0)
            if x["kalan"] is not None:
                dogus = simdi + x["kalan"]
                if onceki_canli and simdi - onceki_okuma < 600:
                    # az önce canlıydı, şimdi geri sayım var: öldü → yeniden doğma süresini öğren
                    olum = (onceki_okuma + simdi) / 2
                    b["sureler"] = (b.get("sureler", []) + [round(dogus - olum)])[-10:]
                    b["olum"] = olum
                    self.bot.log("%s öldü · %s sonra yeniden doğacak." % (x["ad"], sure_yazi(x["kalan"])), rutin=True)
                if abs(dogus - (b.get("dogus") or 0)) > 3:
                    degisti = True
                b["dogus"], b["canli"] = dogus, False
            elif not x.get("dunya"):
                if onceki_canli is False:
                    b["dogdu"] = simdi
                    self.bot.log("%s doğdu (%s)." % (x["ad"], b["yer"]), rutin=True)
                    degisti = True
                b["canli"] = True
            b["okuma"] = simdi
        if pencere:
            self.son_okuma = simdi
            self.durum = "Bosslar penceresi okundu: " + time.strftime("%H:%M:%S")
        if degisti:
            self.kaydet()

    def _zindan_oku(self) -> None:
        """Zindan bekleme sürelerini dakikada bir sor; gelen cevaplardan girilebilir olacağı anı kaydet."""
        u = self.g.istek("Runtime.evaluate", {"expression": ZINDAN_JS, "returnByValue": True})
        v = json.loads((u.get("result") or {}).get("value") or "{}")
        if not v.get("hazir"):
            return
        self.harita = v.get("harita") or ""
        if time.monotonic() >= self._zindan_iste_t:
            self._zindan_iste_t = time.monotonic() + 60
            self.g.istek("Runtime.evaluate", {"expression": ZINDAN_ISTE_JS, "returnByValue": True})
        simdi = time.time()
        for k, z in (v.get("zindan") or {}).items():
            # cevabın geldiği andan bu yana geçen süreyi düş
            gecen = max(0.0, (v["simdi"] - z.get("at", v["simdi"])) / 1000)
            self.zindan[k] = simdi + max(0.0, z.get("left", 0) / 1000 - gecen)
            if z.get("acik") is False:
                self.zindan_kapali.add(k)        # Ejder Kulesi bu hesaba henüz açılmamış
            else:
                self.zindan_kapali.discard(k)

    def _ag_oku(self) -> None:
        """Oyunun sunucu bağlantısından gelen boss listesini oku; 60 sn'de bir yenisini iste (oyunun pencereyi açınca yaptığı gibi)."""
        u = self.g.istek("Runtime.evaluate", {"expression": BOSS_WS_JS, "returnByValue": True})
        v = json.loads((u.get("result") or {}).get("value") or "{}")
        if v.get("hazir") and time.monotonic() >= self._sonraki_istek:
            self._sonraki_istek = time.monotonic() + 60
            self.g.istek("Runtime.evaluate", {"expression": BOSS_ISTE_JS, "returnByValue": True})
        liste = v.get("list")
        if not liste or v.get("at") == self._ag_son:
            if not v.get("hazir") and not self._ag_zaman:
                self.durum = "Bağlandı. Oyun verisi bekleniyor (oyunda biraz hareket et ya da Bosslar penceresini aç)."
            return
        self._ag_son = v.get("at")
        simdi = time.time()
        sunucu_simdi = v["simdi"] + (v.get("skew") or 0)      # ms, oyunun saatine göre
        degisti = False
        for x in liste:
            ad = str(x.get("name") or x.get("id") or "?")
            if x.get("off"):
                continue
            if x.get("map") == "worldboss":       # Kadim Sunak'taki boss = Dünya Boss'u (tek satır)
                ad = DUNYA_BOSS
            b = self.bosslar.setdefault(ad, {"sureler": []})
            b["sv"] = x.get("level", 0)
            b["harita"] = HARITA_ADI.get(str(x.get("map", "")), str(x.get("map", "")))
            b["yer"] = self._yer.get(ad) or b.get("yer") or b["harita"]
            if x.get("cycleMs"):
                b["dongu"] = round(x["cycleMs"] / 1000)
            onceki = b.get("canli")
            if x.get("alive"):
                if onceki is False:
                    self.bot.log("%s doğdu (%s)." % (ad, b["yer"]), rutin=True)
                    degisti = True
                b["canli"], b["can"] = True, x.get("hp")
            elif x.get("nextAt"):
                kalan = (x["nextAt"] - sunucu_simdi) / 1000
                dogus = simdi + kalan
                if onceki:
                    b["olum"] = simdi
                    self.bot.log("%s öldü · %s sonra yeniden doğacak." % (ad, sure_yazi(kalan)), rutin=True)
                if abs(dogus - (b.get("dogus") or 0)) > 3:
                    degisti = True
                b["dogus"], b["canli"] = dogus, False
            b["okuma"] = simdi
        gecerli = {DUNYA_BOSS if x.get("map") == "worldboss" else str(x.get("name") or x.get("id") or "?") for x in liste}
        for ad in [k for k in self.bosslar if k not in gecerli]:
            del self.bosslar[ad]
            degisti = True
        self._ag_zaman = simdi
        self.durum = "Oyun verisinden okunuyor (pencere açmana gerek yok) · " + time.strftime("%H:%M:%S")
        if degisti:
            self.kaydet()

    def _zindan_uyar(self) -> None:
        bekleyen = self.__dict__.setdefault("_zindan_bekleyen", set())
        for k, ayar, baslik, metin in (
                ("cave", "zindan_uyari", "Yakamoz Mağarası açık",
                 "Yakamoz Mağarası'na yeniden girebilirsin!\nRün Sahili · Rüstem (Mağara Bekçisi)"),
                ("dragon", "ejder_uyari", "Ejder Kulesi açık",
                 "Ejder Kulesi'ne yeniden girebilirsin!\nPazar Köyü · Ejderha Tapınak Bekçisi (anahtarın yanında olsun)")):
            if not self.bot.ayar.get(ayar, True) or k not in self.zindan or k in self.zindan_kapali:
                continue
            if self.zindan[k] - time.time() > 0:
                bekleyen.add(k)               # bekleme süresi işliyor: açılınca uyar
            elif k in bekleyen:
                bekleyen.discard(k)
                self.bildirimler.append((baslik, metin))
                bip(3)

    def _uyar(self) -> None:
        """Her boss doğuşu için üç uyarı: X dakika kala, Y saniye kala ve doğduğu an (her biri bir kez)."""
        a = self.bot.ayar
        if not a.get("boss_uyari", True):
            return
        esik_dk = float(a.get("boss_uyari_dk", 5.0)) * 60
        esik_sn = float(a.get("boss_uyari_sn", 20.0))
        simdi = time.time()
        for ad, b in self.bosslar.items():
            d = b.get("dogus")
            if not d or b.get("canli"):
                continue
            kalan = d - simdi
            u = self._uyarilan.get(ad)
            if not isinstance(u, dict) or abs(u["d"] - d) > 90:      # yeni doğuş: uyarılar sıfırlanır
                u = self._uyarilan[ad] = {"d": d, "asama": set()}
            yer = b.get("yer", "")
            if -60 < kalan <= 0:
                if "dogdu" not in u["asama"]:
                    u["asama"].update({"dogdu", "sn", "dk"})
                    self.bildirimler.append(("%s doğdu" % ad, "%s şimdi doğuyor!\n%s" % (ad, yer)))
                    bip(3)
            elif esik_sn > 0 and 0 < kalan <= esik_sn:
                if "sn" not in u["asama"]:
                    u["asama"].update({"sn", "dk"})
                    self.bildirimler.append(("%s %d sn sonra" % (ad, kalan), "%s %d saniye sonra doğuyor!\n%s" % (ad, round(kalan), yer)))
                    bip(3)
            elif esik_dk > 0 and 0 < kalan <= esik_dk:
                if "dk" not in u["asama"]:
                    u["asama"].add("dk")
                    self.bildirimler.append(("%s yakında doğuyor" % ad, "%s %s sonra doğuyor.\n%s" % (ad, sure_yazi(kalan), yer)))
                    bip(2)

    def satirlar(self):
        """Pencere için: (ad, harita, sv, doğuş saati, kalan, doğma süresi) — en yakın doğan üstte."""
        simdi = time.time()
        out = []
        for ad, b in self.bosslar.items():
            sr = sorted(b.get("sureler", []))
            ogr = sure_yazi(b["dongu"]) if b.get("dongu") else sure_yazi(sr[len(sr) // 2]) if sr else "—"
            if b.get("canli"):
                out.append((0, ad, b.get("harita", ""), b.get("sv") or "", "—", "CANLI" + (" %%%s" % b["can"] if b.get("can") is not None else ""), ogr))
                continue
            d = b.get("dogus")
            if not d:
                continue
            kalan = d - simdi
            if kalan > 0:
                saat = time.strftime("%H:%M" if kalan < 20 * 3600 else "%d.%m %H:%M", time.localtime(d))
                out.append((kalan, ad, b.get("harita", ""), b.get("sv") or "", saat, sure_yazi(kalan), ogr))
            else:
                out.append((1e9 + kalan, ad, b.get("harita", ""), b.get("sv") or "", time.strftime("%H:%M", time.localtime(d)), "doğmuş olmalı", ogr))
        out.sort(key=lambda x: x[0])
        for k, ad, harita in ZINDANLAR:
            if k not in self.zindan:
                continue
            kalan = self.zindan[k] - simdi
            if k in self.zindan_kapali:
                out.append((2e9, "⌂ " + ad, harita, "", "—", "henüz açılmadı", "zindan"))
            elif kalan > 0:
                out.append((2e9, "⌂ " + ad, harita, "", time.strftime("%H:%M", time.localtime(self.zindan[k])), sure_yazi(kalan), "zindan"))
            else:
                out.append((2e9, "⌂ " + ad, harita, "", "—", "GİRİLEBİLİR", "zindan"))
        return [x[1:] for x in out]


def ustte_tut(kok, ust: bool) -> None:
    """Pencereyi diğer programların üstünde tutar. Yalnızca gerekince dokunur: eskiden her pencere 2 saniyede bir
    kendini öne alıyordu, üst üste duran iki Oto Atak penceresi sürekli yer değiştiriyordu."""
    try:
        if ust != getattr(kok, "_oa_ust", None):
            kok._oa_ust = ust
            kok.attributes("-topmost", ust)
        elif ust and sys.platform == "win32":
            import ctypes
            oku = ctypes.windll.user32.GetWindowLongW
            if not oku(int(kok.frame(), 16), -20) & 0x8:        # Windows "en üstte" özelliğini kaldırmış: geri ver
                kok.attributes("-topmost", False)
                kok.attributes("-topmost", True)
    except Exception:
        pass


class Pencere:
    def __init__(self, bot: OtoAtak):
        self.bot = bot
        self.kok = tk.Tk()
        self.kok.title({1: "Oto Atak  v", 2: "Oto Atak 2 (ikinci oyun)  v", 3: "Oto Atak 3 (üçüncü oyun)  v", 4: "Oto Atak 4 (dördüncü oyun)  v"}[KOPYA] + SURUM)
        self.kok.attributes("-topmost", bool(bot.ayar.get("hep_ustte", True)))
        self.kok.resizable(True, True)        # kenarından tutup büyütüp küçültülebilir; boyut kaydedilir
        self.alanlar = []          # (sözlük, anahtar, değişken, tür)
        a = bot.ayar
        dis = ttk.Frame(self.kok, padding=10)
        dis.grid(row=0, column=0, sticky="nsew")
        self.kok.rowconfigure(0, weight=1)
        self.kok.columnconfigure(0, weight=1)
        dis.rowconfigure(1, weight=1)
        dis.columnconfigure(0, weight=1)

        self.durum = tk.Label(dis, text="DURDU  (%s: başlat)" % K_BASLA[0], fg="white", bg="#a33", font=("Segoe UI", 12, "bold"), width=30)
        self.durum.grid(row=0, column=0, pady=(0, 8))

        defter = ttk.Notebook(dis)
        defter.grid(row=1, column=0, sticky="nsew")
        s1 = self._kaydirmali(defter, "Saldırı")
        s2 = self._kaydirmali(defter, "Ek özellikler")
        s3 = self._kaydirmali(defter, "Bosslar")
        s4 = self._kaydirmali(defter, "Balık · Bahçe · Kule")

        # ---- Saldırı sekmesi
        ttk.Label(s1, text="Tuş").grid(row=0, column=0, sticky="w")
        ttk.Label(s1, text="Açık").grid(row=0, column=1)
        ttk.Label(s1, text="Süre (sn)").grid(row=0, column=2)
        r = 1
        self._satir(s1, r, "Hedef seç (aralık)", a, "hedef_aktif", "hedef_aralik"); r += 1
        self._satir(s1, r, "1 — saldırı", a, "atak_aktif", "atak_aralik"); r += 1
        for b in a["beceriler"]:
            self._satir(s1, r, f"{b['tus']} — " + ("Ejder Nefesi (bekleme)" if b["tus"] == "8" else "beceri (bekleme)"), b, "aktif", "bekleme"); r += 1
        self._alan(s1, r, "Hedef seçme tuşu", a, "hedef_tus", "tus"); r += 1
        self._alan(s1, r, "Tuşlar arası gecikme (sn)", a, "tus_arasi", "sayi"); r += 1
        self._alan(s1, r, "Beceriye fazladan basma sayısı", a, "beceri_tekrar", "sayi"); r += 1
        ttk.Label(s1, text="Mesajlar").grid(row=r, column=0, sticky="w", pady=(10, 2)); r += 1
        kutu = ttk.Frame(s1)
        kutu.grid(row=r, column=0, columnspan=3, sticky="nsew")
        s1.columnconfigure(0, weight=1)
        s1.rowconfigure(r, weight=1)
        self.mesaj_kutu = tk.Text(kutu, height=9, width=44, wrap="word", font=("Segoe UI", 9),
                                  state="disabled", relief="solid", borderwidth=1)
        kay = ttk.Scrollbar(kutu, command=self.mesaj_kutu.yview)
        self.mesaj_kutu.configure(yscrollcommand=kay.set)
        self.mesaj_kutu.pack(side="left", fill="both", expand=True)
        kay.pack(side="right", fill="y")
        self._mesaj_sayi = 0
        r += 1

        # ---- Ek özellikler sekmesi
        r = 0
        ttk.Label(s2, text="Bunlar arka plan modunda çalışır (ekrandaki can yazısını okur).", foreground="#666").grid(row=r, column=0, columnspan=3, sticky="w"); r += 1
        self._onay(s2, r, "Bu pencere her zaman en üstte kalsın", a, "hep_ustte"); r += 1
        self._onay(s2, r, "Arka planda çalış (tarayıcı)", a, "arka_plan"); r += 1
        self._alan(s2, r, "Oyun sekmesi (adresten bir kelime)", a, "sekme_ara", "yazi"); r += 1
        ttk.Separator(s2).grid(row=r, column=0, columnspan=3, sticky="ew", pady=6); r += 1
        self._onay(s2, r, "Otomatik iksir", a, "iksir_aktif"); r += 1
        self._alan(s2, r, "  İksir tuşu", a, "iksir_tus", "tus"); r += 1
        self._alan(s2, r, "  Can şu yüzdenin altına inince", a, "iksir_yuzde", "sayi"); r += 1
        self._alan(s2, r, "  İki iksir arası en az (sn)", a, "iksir_bekleme", "sayi"); r += 1
        self._onay(s2, r, "Akıllı hedef (hedef ölünce hemen yenisi)", a, "akilli_hedef"); r += 1
        self._onay(s2, r, "İbreli hasar çubuğu: yeşilde bas", a, "ibre_aktif"); r += 1
        self._alan(s2, r, "  Çubuğu açan beceri", a, "ibre_beceri", "tus"); r += 1
        self._alan(s2, r, "  İkinci basış tuşu (boş = çubuğu açan beceri)", a, "ibre_tus", "yazi"); r += 1
        self._onay(s2, r, "Ölünce diril · kontrol penceresinde bekle ve ses çal", a, "uyari_aktif"); r += 1
        self._onay(s2, r, "  Kontrol gelince oyun penceresini öne getir", a, "kontrolde_one_getir"); r += 1
        self._onay(s2, r, "Ölünce yeniden doğ ve devam et", a, "olunce_diril"); r += 1
        self._onay(s2, r, "Kule/mağara bitince kendiliğinden çık (Azrail, Karademir, Deryahan)", a, "zindan_cik"); r += 1
        self._onay(s2, r, "Oyunculara saldırma (yalnızca canavar hedef al)", a, "oyuncuya_saldirma"); r += 1
        self._onay(s2, r, "Zindanda yerdeki uyarı işaretlerinden kaç (boss saldırıları)", a, "kacis"); r += 1
        self._onay(s2, r, "Zindan dışında da kaç (harita bossları, Dünya Boss'u)", a, "kacis_dis"); r += 1
        self._onay(s2, r, "Kadim Kule bulmaca katlarında önce canavarları kes", a, "kule_once_kes"); r += 1
        self._alan(s2, r, "  En çok kaç dakika (kat süresi 5 dk)", a, "kule_kes_dk", "sayi"); r += 1
        self._onay(s2, r, "  Yalnızca boss açıkken grup liderinin peşinden git (isteğe bağlı)", a, "lider_takip"); r += 1
        self._onay(s2, r, "Yalnızca boss'a vur: zindan dışında hiç saldırma (yan hesaplar)", a, "sadece_boss"); r += 1
        v_yer = tk.StringVar(value=a.get("dirilis_yer", "burada"))
        ttk.Radiobutton(s2, text="Burada doğ (öldüğün yerde, geri sayımı bekler)", value="burada", variable=v_yer,
                        command=self.uygula).grid(row=r, column=0, columnspan=3, sticky="w", padx=(14, 0)); r += 1
        ttk.Radiobutton(s2, text="Şehirde doğ (Pazar Köyü)", value="sehir", variable=v_yer,
                        command=self.uygula).grid(row=r, column=0, columnspan=3, sticky="w", padx=(14, 0)); r += 1
        self.alanlar.append((a, "dirilis_yer", v_yer, "yazi"))
        ttk.Separator(s2).grid(row=r, column=0, columnspan=3, sticky="ew", pady=6); r += 1
        ttk.Label(s2, text="Telefona bildirim (ntfy uygulaması)", font=("Segoe UI", 9, "bold")).grid(
            row=r, column=0, columnspan=3, sticky="w"); r += 1
        f_t = ttk.Frame(s2)
        f_t.grid(row=r, column=0, columnspan=3, sticky="w", pady=2); r += 1
        ttk.Label(f_t, text="Kanal adı").pack(side="left")
        self._v_konu = tk.StringVar(value=str(a.get("telefon_konu", "")))
        e_k = ttk.Entry(f_t, textvariable=self._v_konu, width=24)
        e_k.pack(side="left", padx=4)
        self._bagla(e_k)
        self.alanlar.append((a, "telefon_konu", self._v_konu, "yazi"))
        ttk.Button(f_t, text="Yeni", width=5, command=self._konu_yeni).pack(side="left")
        ttk.Button(f_t, text="Dene", width=5, command=self._konu_dene).pack(side="left", padx=(4, 0))
        self._onay(s2, r, "  Bot kontrolü çıkınca bildir", a, "telefon_kontrol"); r += 1
        self._onay(s2, r, "  Bot kontrolü yaklaşınca bildir (~52. dakika)", a, "telefon_yakin"); r += 1
        self._onay(s2, r, "  Program durunca bildir (ölüm, bağlantı kopması)", a, "telefon_dur"); r += 1
        self.konu_durum = ttk.Label(s2, text="", foreground="#264", wraplength=400, justify="left")
        self.konu_durum.grid(row=r, column=0, columnspan=3, sticky="w"); r += 1
        ttk.Label(s2, text="Kurulum: telefona \"ntfy\" uygulamasını yükle (Play Store / App Store, ücretsiz, hesap gerekmez). "
                           "Burada \"Yeni\"ye bas, çıkan kanal adını uygulamada \"+\" ile abone ol kısmına aynen yaz, "
                           "sonra \"Dene\"ye bas. Kanal adı gizli kalsın: adı bilen herkes bildirimleri görebilir. "
                           "Bütün Oto Atak pencerelerine aynı adı yazabilirsin.", foreground="#555", wraplength=400,
                  justify="left").grid(row=r, column=0, columnspan=3, sticky="w", pady=(2, 0)); r += 1
        ttk.Separator(s2).grid(row=r, column=0, columnspan=3, sticky="ew", pady=6); r += 1
        ttk.Label(s2, text="Güçlendirme (buff)").grid(row=r, column=0, sticky="w")
        ttk.Label(s2, text="Açık").grid(row=r, column=1)
        ttk.Label(s2, text="Dakika").grid(row=r, column=2); r += 1
        for g in a["guclendirmeler"]:
            v_t = tk.StringVar(value=g["tus"])
            f = ttk.Frame(s2)
            f.grid(row=r, column=0, sticky="w")
            ttk.Label(f, text="Tuş").pack(side="left")
            e = ttk.Entry(f, textvariable=v_t, width=4)
            e.pack(side="left", padx=4)
            e.bind("<FocusOut>", lambda _e: self.uygula())
            self.alanlar.append((g, "tus", v_t, "tus"))
            v_a = tk.BooleanVar(value=bool(g["aktif"]))
            ttk.Checkbutton(s2, variable=v_a, command=self.uygula).grid(row=r, column=1)
            self.alanlar.append((g, "aktif", v_a, "onay"))
            v_d = tk.StringVar(value=str(g["aralik_dk"]))
            e = ttk.Entry(s2, textvariable=v_d, width=7)
            e.grid(row=r, column=2)
            e.bind("<FocusOut>", lambda _e: self.uygula())
            self.alanlar.append((g, "aralik_dk", v_d, "sayi"))
            r += 1
        ttk.Separator(s2).grid(row=r, column=0, columnspan=3, sticky="ew", pady=6); r += 1
        self._alan(s2, r, "Şu kadar dakika sonra dur (0 = kapalı)", a, "dur_dk", "sayi"); r += 1
        ttk.Separator(s2).grid(row=r, column=0, columnspan=3, sticky="ew", pady=6); r += 1
        ttk.Separator(s2).grid(row=r, column=0, columnspan=3, sticky="ew", pady=6); r += 1
        self._onay(s2, r, "Hızlı sat (çantayı oyunun Hızlı sat'ıyla boşalt)", a, "hizli_sat"); r += 1
        f_sat = ttk.Frame(s2)
        f_sat.grid(row=r, column=0, columnspan=3, sticky="w", padx=(18, 0)); r += 1
        self._sat_v = {}
        for k_, ad_ in (("white", "Beyaz"), ("blue", "Mavi"), ("orange", "Turuncu"), ("crimson", "Kızıl")):
            v_ = tk.BooleanVar(value=k_ in a.get("hizli_sat_r", []))
            self._sat_v[k_] = v_
            ttk.Checkbutton(f_sat, text=ad_, variable=v_, command=self._sat_degisti).pack(side="left", padx=(0, 6))
        self._alan(s2, r, "Hızlı sat aralığı (dk)", a, "hizli_sat_dk", "sayi"); r += 1
        ttk.Label(s2, text="Kilitli, artılı, taşlı, evrimli ve 4+ efsunlu eşyalar hiç satılmaz.",
                  foreground="#666").grid(row=r, column=0, columnspan=3, sticky="w", padx=(18, 0)); r += 1
        ttk.Separator(s2).grid(row=r, column=0, columnspan=3, sticky="ew", pady=6); r += 1
        self._onay(s2, r, "Gezin: WASD ile yürü", a, "hareket_aktif"); r += 1
        self._v_tur = tk.StringVar(value=a.get("hareket_tur", "cember"))
        ttk.Radiobutton(s2, text="Çember içinde rastgele", value="cember", variable=self._v_tur, command=self.uygula).grid(row=r, column=0, columnspan=3, sticky="w", padx=(14, 0)); r += 1
        self._alan(s2, r, "    Çember büyüklüğü (sn yürüme)", a, "hareket_sure", "sayi"); r += 1
        ttk.Radiobutton(s2, text="Kayıtlı rotayı tekrarla", value="rota", variable=self._v_tur, command=self.uygula).grid(row=r, column=0, columnspan=3, sticky="w", padx=(14, 0)); r += 1
        f = ttk.Frame(s2)
        f.grid(row=r, column=0, columnspan=3, sticky="w", padx=(28, 0)); r += 1
        ttk.Button(f, text="Rota kaydet / bitir (%s)" % K_ROTA[0], command=self.rota_degistir).pack(side="left")
        self.rota_etiket = ttk.Label(f, text=bot.rota_ozet(), foreground="#264")
        self.rota_etiket.pack(side="left", padx=6)
        v = tk.BooleanVar(value=bool(a.get("rota_ileri_geri", True)))
        ttk.Checkbutton(s2, text="İleri-geri: sonunda aynı yoldan başa dön", variable=v, command=self.uygula).grid(row=r, column=0, columnspan=3, sticky="w", padx=(28, 0)); r += 1
        self.alanlar.append((a, "rota_ileri_geri", v, "onay"))
        self._alan(s2, r, "  Turlar arası bekleme (sn)", a, "hareket_bekle", "sayi"); r += 1
        ttk.Separator(s2).grid(row=r, column=0, columnspan=3, sticky="ew", pady=6); r += 1
        self._onay(s2, r, "Toplama: etraftaki canavarları üstüne çek", a, "toplama_aktif"); r += 1
        self._alan(s2, r, "  Kaç canavar", a, "toplama_sayi", "sayi"); r += 1
        self._alan(s2, r, "  Çekme tuşu", a, "toplama_tus", "tus"); r += 1
        self._alan(s2, r, "  Kaç saniyede bir (sn)", a, "toplama_aralik", "sayi"); r += 1

        # ---- Balık sekmesi
        ttk.Label(s4, text="Başlat'a (F7) basınca ne yapılsın?").grid(row=0, column=0, columnspan=3, sticky="w")
        self._v_mod = tk.StringVar(value=a.get("mod", "saldiri"))
        ttk.Radiobutton(s4, text="Saldırı (oto atak)", value="saldiri", variable=self._v_mod,
                        command=self.uygula).grid(row=1, column=0, columnspan=3, sticky="w", padx=(14, 0))
        ttk.Radiobutton(s4, text="Balık tutma (Şelale Gölü)", value="balik", variable=self._v_mod,
                        command=self.uygula).grid(row=2, column=0, columnspan=3, sticky="w", padx=(14, 0))
        f_b = ttk.Frame(s4)
        f_b.grid(row=7, column=0, columnspan=3, sticky="w", padx=(14, 0))
        ttk.Radiobutton(f_b, text="Bahçe toplama (Şifa Bahçesi) · sıralar:", value="bahce", variable=self._v_mod,
                        command=self.uygula).pack(side="left")
        sir = a.setdefault("bahce_siralar", [True, True, True, True])
        for k in range(4):
            v_s = tk.BooleanVar(value=bool(sir[k]))
            ttk.Checkbutton(f_b, text=str(k + 1), variable=v_s, command=self.uygula).pack(side="left")
            self.alanlar.append((sir, k, v_s, "onay"))
        ttk.Label(s4, text="Bahçe: Pazar Köyü'ndeki Şifa Bahçesi'nde dur, orağın olsun. Program olgun bitkileri en yakından başlayarak "
                           "seçer, karakter yürüyüp toplar (her biri 1,8 sn). Bitkiler 10 dakikada yeniden olgunlaşır; "
                           "olgun bitki kalmayınca bekler.", foreground="#555", justify="left", wraplength=380).grid(
            row=8, column=0, columnspan=3, sticky="w", pady=(6, 0))
        self.bahce_etiket = ttk.Label(s4, text="", foreground="#264", wraplength=380, justify="left")
        self.bahce_etiket.grid(row=9, column=0, columnspan=3, sticky="w", pady=(4, 0))
        ttk.Separator(s4).grid(row=10, column=0, columnspan=3, sticky="ew", pady=8)
        ttk.Radiobutton(s4, text="Zindanlar (Azrail, Karademir, Deryahan, Yalazhan, Ayazhan)", value="kule", variable=self._v_mod,
                        command=self.uygula).grid(row=11, column=0, columnspan=3, sticky="w", padx=(14, 0))
        f_k = ttk.Frame(s4)
        f_k.grid(row=12, column=0, columnspan=3, sticky="w", padx=(28, 0))
        for i, (ad, anahtar) in enumerate((("Kadim Kule", "kule_kadim"), ("Kor Kulesi", "kule_kor"), ("Yakamoz Mağarası", "kule_magara"),
                                           ("Ejder Kulesi", "kule_ejder"), ("Buzul Kulesi", "kule_buz"), ("Kadim Mahzen", "kule_mahzen"))):
            v_t = tk.BooleanVar(value=bool(a.get(anahtar, anahtar not in ("kule_ejder", "kule_buz", "kule_mahzen"))))
            ttk.Checkbutton(f_k, text=ad, variable=v_t, command=self.uygula).grid(row=i // 3, column=i % 3, sticky="w", padx=(0, 10))
            self.alanlar.append((a, anahtar, v_t, "onay"))
        v_k = tk.BooleanVar(value=bool(a.get("kule_yeniden", True)))
        ttk.Checkbutton(s4, text="Bitince köyde bekle, sırayla yeniden gir", variable=v_k,
                        command=self.uygula).grid(row=13, column=0, columnspan=3, sticky="w", padx=(28, 0))
        self.alanlar.append((a, "kule_yeniden", v_k, "onay"))
        v_c = tk.BooleanVar(value=bool(a.get("kor_bulmaca", KOPYA == 1)))
        ttk.Checkbutton(s4, text="Kor bulmacasını bu hesap çözsün (grupta tek hesap)",
                        variable=v_c, command=self.uygula).grid(row=14, column=0, columnspan=3, sticky="w", padx=(28, 0))
        self.alanlar.append((a, "kor_bulmaca", v_c, "onay"))
        ttk.Label(s4, text="Kuleler: Pazar Köyü'nde Zindan Bekçisi'nin yanında dur. Seçili kulelerden bekleme süresi dolana "
                           "sırayla girer. Kadim Kule: Mühür Sırası, Bilmece ve Sunak katlarını çözer; Muhafız, Anahtar ve "
                           "Azrail katlarında savaşır. Kor Kulesi: dalgalarda ve Karademir'de savaşır, Döküm Kalıpları ve "
                           "Kor Taşıma bulmacalarını çözer. Yakamoz Mağarası: Rün Sahili'nde Mağara Bekçisi Rüstem'in yanında dur; "
                           "yol boyu canavarları kesip Deryahan'a gider, sandığı açar ve çıkar. Ejder Kulesi (her girişte 1 anahtar): "
                           "Ejderha Tapınak Bekçisi'nden girer, 8 sınavı çözer, Pul Serdarı ve Yalazhan'da yerdeki "
                           "işaretlerden kaçarak savaşır. Buzul Kulesi (Sv.50, aynı bekçi ve anahtar): kristal toplama, suretler, simge "
                           "taşları, gezen ışık, kar topu, buz sarkıtları ve gömülü rünleri çözer, Buzul Serdarı ve Ayazhan'la savaşır. "
                           "Grupla girersen herkes birlikte girer; bulmacayı tek hesap çözer, "
                           "diğerleri girişte bekler. İksir ayarını açık tut.", foreground="#555", justify="left",
                  wraplength=380).grid(row=15, column=0, columnspan=3, sticky="w", pady=(4, 0))
        self.kule_etiket = ttk.Label(s4, text="", foreground="#264", wraplength=380, justify="left")
        self.kule_etiket.grid(row=16, column=0, columnspan=3, sticky="w", pady=(4, 0))
        ttk.Separator(s4).grid(row=17, column=0, columnspan=3, sticky="ew", pady=8)
        ttk.Label(s4, text="Yılbaşı Okeyi", font=("Segoe UI", 9, "bold")).grid(row=18, column=0, columnspan=3, sticky="w")
        self.okey_dugme = ttk.Button(s4, text="Okey oyna (setler bitene kadar)", command=self.okey_degistir)
        self.okey_dugme.grid(row=19, column=0, columnspan=3, sticky="w", pady=(4, 0))
        ttk.Label(s4, text="Her oyun 1 Okey Kartı Seti harcar. Program her hamlede kalan kartların olasılığını hesaplayıp "
                           "en iyi hamleyi oynar (denemelerde oyunların ~%98'inde 180+ puan). Saldırı botundan bağımsızdır; "
                           "bot çalışırken de dururken de oynar.", foreground="#555", wraplength=380, justify="left").grid(
            row=20, column=0, columnspan=3, sticky="w", pady=(4, 0))
        self.okey_etiket = ttk.Label(s4, text="", foreground="#264", wraplength=380, justify="left")
        self.okey_etiket.grid(row=21, column=0, columnspan=3, sticky="w", pady=(4, 0))
        self.alanlar.append((a, "mod", self._v_mod, "yazi"))
        self._alan(s4, 3, "Olta atışları arası bekleme (sn)", a, "balik_ara", "sayi")
        ttk.Label(s4, text="Balık için:\n"
                           "1. Şelale Gölü'nde suya yakın dur (oltan olsun, binekten in).\n"
                           "2. Yukarıda \"Balık tutma\"yı seç, F7'ye bas.\n"
                           "3. Program \"Olta At\"a basar; balık vurunca Boşluk tuşuyla yeşil alanı balığın "
                           "üstünde tutar, sonra yeniden atar.\n"
                           "Oyun penceresi arkada olsa da çalışır (arka plan modu).",
                  foreground="#555", justify="left", wraplength=380).grid(row=4, column=0, columnspan=3, sticky="w", pady=(8, 4))
        self.balik_etiket = ttk.Label(s4, text="", foreground="#264", wraplength=380, justify="left")
        self.balik_etiket.grid(row=5, column=0, columnspan=3, sticky="w", pady=(6, 0))

        # ---- Bosslar sekmesi
        ttk.Label(s3, text="Süreler oyunun verisinden okunur; Bosslar penceresini\naçman gerekmez (oyun OtoAtak_Tarayici.bat ile açık olmalı).",
                  foreground="#666").grid(row=0, column=0, columnspan=3, sticky="w")
        tk_kutu = ttk.Frame(s3)
        tk_kutu.grid(row=1, column=0, columnspan=3, sticky="nsew", pady=6)
        tk_kutu.rowconfigure(0, weight=1)
        tk_kutu.columnconfigure(0, weight=1)
        self.boss_tablo = ttk.Treeview(tk_kutu, columns=("harita", "sv", "saat", "kalan", "sure"), height=11)
        yk = ttk.Scrollbar(tk_kutu, orient="horizontal", command=self.boss_tablo.xview)
        dk = ttk.Scrollbar(tk_kutu, orient="vertical", command=self.boss_tablo.yview)
        self.boss_tablo.configure(xscrollcommand=yk.set, yscrollcommand=dk.set)
        self.boss_tablo.grid(row=0, column=0, sticky="nsew")
        dk.grid(row=0, column=1, sticky="ns")
        yk.grid(row=1, column=0, sticky="ew")
        # fare tekerleği: aşağı/yukarı kaydırılacak satır yoksa sağa/sola kaydırır; Shift+teker her zaman yatay;
        # orta tuşa basılı tutup sürükleyince tablo kayar
        tb = self.boss_tablo

        def tb_teker(e, yatay=False):
            adim = -1 if (e.num == 4 or getattr(e, "delta", 0) > 0) else 1
            if not yatay and tb.yview() != (0.0, 1.0):
                tb.yview_scroll(adim * 2, "units")
            else:
                tb.xview_scroll(adim * 40, "units")
            return "break"
        tb.bind("<MouseWheel>", tb_teker)
        tb.bind("<Shift-MouseWheel>", lambda e: tb_teker(e, True))
        tb.bind("<Button-4>", tb_teker)
        tb.bind("<Button-5>", tb_teker)
        surukle = {}
        tb.bind("<ButtonPress-2>", lambda e: surukle.update(x=e.x, y=e.y, xv=tb.xview()[0], yv=tb.yview()[0]))

        def tb_surukle(e):
            if not surukle:
                return
            gen = max(1, tb.winfo_width())
            x0, x1 = tb.xview()
            tb.xview_moveto(surukle["xv"] - (e.x - surukle["x"]) / gen * (x1 - x0))
            y0, y1 = tb.yview()
            tb.yview_moveto(surukle["yv"] - (e.y - surukle["y"]) / max(1, tb.winfo_height()) * (y1 - y0))
        tb.bind("<B2-Motion>", tb_surukle)
        for k, baslik, gen in (("#0", "Boss", 122), ("harita", "Harita", 128), ("sv", "Sv", 30), ("saat", "Doğuş", 52),
                               ("kalan", "Kalan", 84), ("sure", "Doğma süresi", 96)):
            self.boss_tablo.heading(k, text=baslik)
            self.boss_tablo.column(k, width=gen, anchor="w" if k == "#0" else "center", stretch=False)
        s3.rowconfigure(1, weight=1)
        s3.columnconfigure(0, weight=1)
        self._onay(s3, 2, "Doğmadan önce ses çal ve uyarı penceresi aç", a, "boss_uyari")
        self._alan(s3, 3, "  İlk uyarı: kaç dakika önce", a, "boss_uyari_dk", "sayi")
        self._alan(s3, 4, "  Son uyarı: kaç saniye önce (0 = kapalı)", a, "boss_uyari_sn", "sayi")
        self._onay(s3, 5, "Yakamoz Mağarası'na girilebilir olunca uyar", a, "zindan_uyari")
        self.boss_durum = ttk.Label(s3, text="", foreground="#264", wraplength=440)
        self._onay(s3, 6, "Ejder Kulesi'ne girilebilir olunca uyar", a, "ejder_uyari")
        self.boss_durum.grid(row=7, column=0, columnspan=3, sticky="w", pady=(6, 0))
        ttk.Label(s3, text="Doğma süresi: boss öldükten kaç saat sonra yeniden doğar. ⌂ satırları zindanların "
                           "yeniden girilebileceği zaman (dakikada bir güncellenir).",
                  foreground="#888", wraplength=440).grid(row=8, column=0, columnspan=3, sticky="w", pady=(4, 0))
        self._acik_bildirim = []
        if IKINCI:
            for w in s3.winfo_children():
                w.destroy()
            ttk.Label(s3, text="Boss takibi birinci Oto Atak penceresinde yapılır\n(iki kez uyarı gelmesin diye).",
                      foreground="#666").grid(row=0, column=0, sticky="w")
        else:
            self.takip = BossTakip(bot)
            self._boss_yenile()

        ttk.Button(dis, text="Başlat / Durdur (%s)" % K_BASLA[0], command=self.degistir).grid(row=2, column=0, pady=(10, 2), sticky="ew")
        ttk.Label(dis, text="%s: rota kaydı · %s: kapat · %s: başlat / durdur" % (K_ROTA[0], K_KAPAT[0], K_BASLA[0]), foreground="#666").grid(row=3, column=0)
        self.bilgi = ttk.Label(dis, text="", foreground="#264", wraplength=300)
        self.bilgi.grid(row=4, column=0, pady=(6, 0))
        self.gunluk = ttk.Label(dis, text="Basılan: —", foreground="#246", wraplength=300)
        self.gunluk.grid(row=5, column=0)
        self.ozet_etiket = ttk.Label(dis, text="", foreground="#642", wraplength=420)
        self.ozet_etiket.grid(row=6, column=0, pady=(2, 0))
        self.kontrol_etiket = ttk.Label(dis, text="", foreground="#a33")
        self.kontrol_etiket.grid(row=7, column=0, pady=(2, 0))
        self._gunluk_yenile()
        self.kok.protocol("WM_DELETE_WINDOW", self.cikis)
        self.kok.update_idletasks()
        self.kok.minsize(360, 380)
        boyut = str(a.get("pencere_boyut", "") or "")
        if re.fullmatch(r"\d+x\d+", boyut):
            self.kok.geometry(boyut)
        else:
            self.kok.geometry("470x780")          # ilk açılış: bütün ayarlar sığsın

    # --- alan yardımcıları
    YUKSEKLIK = 470        # sekmelerin en fazla yüksekliği (piksel); uzun sekme kaydırılır

    def _kaydirmali(self, defter, baslik):
        """Kaydırma çubuklu sekme: içeriği bu yükseklikten uzunsa fare tekerleği / çubukla kaydırılır."""
        dis = ttk.Frame(defter)
        defter.add(dis, text=baslik)
        tuval = tk.Canvas(dis, highlightthickness=0, height=self.YUKSEKLIK, borderwidth=0)
        kay = ttk.Scrollbar(dis, orient="vertical", command=tuval.yview)
        tuval.configure(yscrollcommand=kay.set)
        tuval.pack(side="left", fill="both", expand=True)
        kay.pack(side="right", fill="y")
        ic = ttk.Frame(tuval, padding=8)
        pid = tuval.create_window((0, 0), window=ic, anchor="nw")

        def boyutla(_e=None):
            # içerik en az görünen alan kadar büyük olsun (pencere büyüyünce mesaj kutusu/tablo da büyür);
            # görünen alandan büyükse kaydırılır
            gw, gh = tuval.winfo_width(), tuval.winfo_height()
            iw, ih = ic.winfo_reqwidth(), ic.winfo_reqheight()
            tuval.itemconfigure(pid, width=max(gw, iw), height=max(gh, ih))
            tuval.configure(scrollregion=(0, 0, max(gw, iw), max(gh, ih)))
        ic.bind("<Configure>", lambda _e: boyutla())
        tuval.bind("<Configure>", boyutla)
        self.kok.after_idle(lambda: tuval.configure(width=ic.winfo_reqwidth(), height=min(self.YUKSEKLIK, ic.winfo_reqheight())))

        def teker(e):
            if not tuval.winfo_ismapped() or not str(e.widget).startswith(str(dis)):
                return
            try:
                if e.widget.winfo_class() in ("Text", "Treeview"):     # mesaj kutusu ve boss tablosu kendi kayar
                    return
            except Exception:
                pass
            if e.num == 4 or getattr(e, "delta", 0) > 0:
                tuval.yview_scroll(-2, "units")
            else:
                tuval.yview_scroll(2, "units")
        dis.bind("<Enter>", lambda _e: (self.kok.bind_all("<MouseWheel>", teker), self.kok.bind_all("<Button-4>", teker),
                                        self.kok.bind_all("<Button-5>", teker)))
        dis.bind("<Leave>", lambda _e: (self.kok.unbind_all("<MouseWheel>"), self.kok.unbind_all("<Button-4>"),
                                        self.kok.unbind_all("<Button-5>")))
        return ic

    def okey_degistir(self) -> None:
        if self.bot._okey_calisiyor:
            self.bot.okey_durdur()
        else:
            self.bot.okey_baslat()

    def _konu_yeni(self) -> None:
        import secrets
        self._v_konu.set("otoatak-" + secrets.token_hex(6))
        self.uygula()
        self.konu_durum.config(text="Yeni kanal: %s — telefonda ntfy'de bu ada abone ol, sonra \"Dene\"ye bas." % self._v_konu.get())

    def _konu_dene(self) -> None:
        self.uygula()
        konu = self._v_konu.get().strip()
        if not konu:
            self.konu_durum.config(text="Önce kanal adı yaz ya da \"Yeni\"ye bas.")
            return
        self.konu_durum.config(text="Gönderiliyor…")
        telefon_bildir(konu, KOPYA_AD + " · Deneme", "Bildirimler çalışıyor!", 3,
                       lambda ok, h: self.kok.after(0, lambda: self.konu_durum.config(
                           text="Gönderildi. Telefona geldiyse hazırsın." if ok else "Gönderilemedi: " + h)))

    def _bagla(self, e) -> None:
        e.bind("<FocusOut>", lambda _e: self.uygula())
        e.bind("<Return>", lambda _e: self.uygula())

    def _satir(self, ust, r, ad, kaynak, ak, sk) -> None:
        ttk.Label(ust, text=ad).grid(row=r, column=0, sticky="w", pady=2)
        v_a = tk.BooleanVar(value=bool(kaynak[ak]))
        ttk.Checkbutton(ust, variable=v_a, command=self.uygula).grid(row=r, column=1)
        v_s = tk.StringVar(value=str(kaynak[sk]))
        e = ttk.Entry(ust, textvariable=v_s, width=7)
        e.grid(row=r, column=2)
        self._bagla(e)
        self.alanlar += [(kaynak, ak, v_a, "onay"), (kaynak, sk, v_s, "sayi")]

    def _alan(self, ust, r, ad, kaynak, k, tur) -> None:
        # yazı ve kutu aynı satırda yan yana: uzun onay kutuları 3. sütunu pencerenin dışına itiyordu (kutu görünmüyordu)
        f = ttk.Frame(ust)
        f.grid(row=r, column=0, columnspan=3, sticky="w", pady=2)
        ttk.Label(f, text=ad).pack(side="left")
        v = tk.StringVar(value=str(kaynak[k]))
        e = ttk.Entry(f, textvariable=v, width=7)
        e.pack(side="left", padx=(6, 0))
        self._bagla(e)
        self.alanlar.append((kaynak, k, v, tur))

    def _sat_degisti(self) -> None:
        self.bot.ayar["hizli_sat_r"] = [k for k, v in self._sat_v.items() if v.get()]
        self.uygula()

    def _onay(self, ust, r, ad, kaynak, k) -> None:
        v = tk.BooleanVar(value=bool(kaynak[k]))
        ttk.Checkbutton(ust, text=ad, variable=v, command=self.uygula).grid(row=r, column=0, columnspan=3, sticky="w", pady=2)
        self.alanlar.append((kaynak, k, v, "onay"))

    def tani(self) -> None:
        """F5: oyun sayfasından tanı bilgisi kaydet (tani klasörü)."""
        b = self.bot
        g = b.arka
        yeni = g is None
        try:
            if yeni:
                g = ArkaPlanGonderici()
                g.baglan(str(b.ayar.get("sekme_ara", "")).strip())
            klasor = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tani")
            ad = g.tani_kaydet(klasor)
            b.hata = ""
            b.son_tuslar = ["[tanı kaydedildi: tani/" + ad + "]"]
        except Exception as e:
            b.hata = "Tanı kaydedilemedi (%s). Tarayıcı OtoAtak_Tarayici.bat ile açık mı?" % e.__class__.__name__
        finally:
            if yeni and g is not None:
                g.kapat()

    def rota_degistir(self) -> None:
        self.bot.kayit_degistir()
        if not self.bot.kaydediyor:
            self._v_tur.set(self.bot.ayar.get("hareket_tur", "cember"))
        self.rota_etiket.config(text=self.bot.rota_ozet())

    def uygula(self) -> None:
        if hasattr(self, "_v_tur"):
            self.bot.ayar["hareket_tur"] = self._v_tur.get()
        for kaynak, k, v, tur in self.alanlar:
            if tur == "onay":
                kaynak[k] = v.get()
            elif tur == "sayi":
                try:
                    alt = 0.03 if k == "tus_arasi" else 0.0 if k in ("dur_dk", "iksir_yuzde", "beceri_tekrar", "boss_uyari_sn", "boss_uyari_dk") else 0.1
                    kaynak[k] = max(alt, float(v.get().replace(",", ".")))
                except ValueError:
                    v.set(str(kaynak[k]))
            elif tur == "saat":
                m = saat_dk(v.get().strip(), -1)
                if m >= 0:
                    kaynak[k] = "%02d:%02d" % (m // 60, m % 60)
                v.set(kaynak[k])
            elif tur == "tus":
                kaynak[k] = v.get().strip() or kaynak[k]
            else:
                kaynak[k] = v.get().strip()
        ayar_kaydet(self.bot.ayar)

    def _gunluk_yenile(self) -> None:
        b = self.bot
        if b.mesaj_no != self._mesaj_sayi:
            n = min(b.mesaj_no - self._mesaj_sayi, len(b.mesajlar))
            self._mesaj_sayi = b.mesaj_no
            self.mesaj_kutu.configure(state="normal")
            for t in b.mesajlar[-n:]:
                self.mesaj_kutu.insert("end", t + "\n")
            self.mesaj_kutu.delete("1.0", "end-200l")      # en çok 200 satır
            self.mesaj_kutu.see("end")
            self.mesaj_kutu.configure(state="disabled")
        if b.kaydediyor:
            self.durum.config(text="ROTA KAYDI  %.0f sn (%s: bitir)" % (sum(x[1] for x in b._kayit), K_ROTA[0]), bg="#36c")
        elif b.calisiyor:
            if b.arka is not None:
                self.durum.config(text="ÇALIŞIYOR · ARKA PLAN (%s: durdur)" % K_BASLA[0], bg="#2a7")
            else:
                self.durum.config(text="ÇALIŞIYOR · ÖN PLAN (%s: durdur)" % K_BASLA[0], bg="#b80")
            if getattr(b, "molada", False):
                kl = max(0, int(getattr(b, "mola_kalan", 0)))
                self.durum.config(text="SAVAŞ MOLASI  %d:%02d kaldı" % (kl // 60, kl % 60), bg="#36c")
            elif b._bitis:
                kalan = max(0, int(b._bitis - time.monotonic()))
                self.durum.config(text="ÇALIŞIYOR  %d:%02d kaldı" % (kalan // 60, kalan % 60))
        else:
            self.durum.config(text="DURDU  (%s: başlat)" % K_BASLA[0], bg="#a33")
        if b.calisiyor and b.arka is None:
            self.bilgi.config(text="Ön plan modu: tuşlar öndeki pencereye gider. Oyunu OtoAtak_Tarayici.bat ile aç.")
        else:
            mod_durum = {"balik": lambda: "Balık: " + {"hazir": "olta atılıyor", "bekle": "şamandıra suda", "vurdu": "vurdu!",
                                                     "tut": "balık çekiliyor", "sonuc": "sonuç", "yok": "\"Olta At\" düğmesi yok"}.get(b._balik_faz, "—"),
                         "bahce": lambda: "Bahçe: " + (b._bahce_durum or "—"),
                         "kule": lambda: "Kule: " + (b._kule_durum or "—")}.get(b.ayar.get("mod"))
            ek = ("\n" + mod_durum()) if (mod_durum and b.calisiyor) else ""
            self.bilgi.config(text=(b.bilgi if b.arka is not None else "") + ek)
        if b.hata:
            self.gunluk.config(text=b.hata, foreground="#a33")
        else:
            self.gunluk.config(text="Basılan (%d): %s" % (b.basis_sayisi, " ".join(b.son_tuslar) or "—"), foreground="#246")
        self.ozet_etiket.config(text=b.ozet_yazi())
        kk = b.kontrol_kalan()
        if kk is None:
            yazi = "Sonraki bot kontrolü: ilk kontrolden sonra sayılır"
        elif kk[1] <= 0:
            yazi = "Sonraki bot kontrolü: her an gelebilir"
        elif kk[0] <= 0:
            yazi = "Sonraki bot kontrolü: her an gelebilir (en geç %d dk)" % (kk[1] // 60 + 1)
        else:
            yazi = "Sonraki bot kontrolü: yaklaşık %d–%d dk sonra" % (kk[0] // 60, kk[1] // 60 + 1)
        self.kontrol_etiket.config(text=yazi)
        self._ustte_t = getattr(self, "_ustte_t", 0) + 1
        if self._ustte_t >= 10:                      # 2 saniyede bir
            self._ustte_t = 0
            ustte_tut(self.kok, bool(b.ayar.get("hep_ustte", True)))
        self.balik_etiket.config(text=b.balik_ozet() + ("\nŞu an: " + {"hazir": "olta atılıyor", "bekle": "şamandıra suda, bekleniyor",
                                 "vurdu": "vurdu!", "tut": "balık çekiliyor", "sonuc": "sonuç", "yok": "\"Olta At\" düğmesi yok"}.get(b._balik_faz, "—")
                                 if b.calisiyor and b.ayar.get("mod") == "balik" else ""))
        self.bahce_etiket.config(text=b.bahce_ozet() + (("\nŞu an: " + (b._bahce_durum or "—"))
                                 if b.calisiyor and b.ayar.get("mod") == "bahce" else ""))
        self.okey_etiket.config(text=b.okey_durum or "")
        self.okey_dugme.config(text="Okey'i durdur" if b._okey_calisiyor else "Okey oyna (setler bitene kadar)")
        self.kule_etiket.config(text=b.kule_ozet() + (("\nŞu an: " + (b._kule_durum or "—"))
                                if b.calisiyor and b.ayar.get("mod") == "kule" else ""))
        self.kok.after(200, self._gunluk_yenile)

    def _bildirim(self, baslik: str, metin: str) -> None:
        """Ekranın üstünde ayrı küçük uyarı penceresi; Tamam'a basınca kapanır."""
        w = tk.Toplevel(self.kok)
        w.title(baslik)
        w.attributes("-topmost", True)
        w.resizable(False, False)
        f = ttk.Frame(w, padding=14)
        f.pack(fill="both", expand=True)
        tk.Label(f, text="👑  " + metin, font=("Segoe UI", 11), justify="left", wraplength=320).pack(anchor="w")
        ttk.Button(f, text="Tamam", command=w.destroy).pack(pady=(12, 0))
        w.bind("<Return>", lambda _e: w.destroy())
        w.bind("<Escape>", lambda _e: w.destroy())
        w.update_idletasks()
        n = len(self._acik_bildirim)
        x = (w.winfo_screenwidth() - w.winfo_reqwidth()) // 2
        y = w.winfo_screenheight() // 4 + 30 * n
        w.geometry("+%d+%d" % (x, y))
        self._acik_bildirim.append(w)
        w.bind("<Destroy>", lambda e: e.widget is w and w in self._acik_bildirim and self._acik_bildirim.remove(w))

    def _boss_yenile(self) -> None:
        try:
            while self.takip.bildirimler:
                self._bildirim(*self.takip.bildirimler.pop(0))
        except Exception:
            pass
        try:
            t = self.boss_tablo
            satirlar = self.takip.satirlar()
            mevcut = t.get_children()
            for i, (ad, harita, sv, saat, kalan, sure) in enumerate(satirlar):
                if i < len(mevcut):
                    t.item(mevcut[i], text=ad, values=(harita, sv, saat, kalan, sure))
                else:
                    t.insert("", "end", text=ad, values=(harita, sv, saat, kalan, sure))
            for k in mevcut[len(satirlar):]:
                t.delete(k)
            self.boss_durum.config(text=self.takip.durum)
        except Exception:
            pass
        self.kok.after(1000, self._boss_yenile)

    def degistir(self) -> None:
        if self.bot.kaydediyor:
            self.rota_degistir()      # kayıt sürerken F7: önce kaydı bitir
        if self.bot.calisiyor:
            self.bot.durdur()
        else:
            self.uygula()
            if not self.bot.baslat():
                self.durum.config(text="BAĞLANAMADI", bg="#a63")
                return
            for kaynak, k, v, tur in self.alanlar:      # kendiliğinden açılan arka plan kutusunu göster
                if k == "arka_plan":
                    v.set(bool(self.bot.ayar.get("arka_plan")))

    def cikis(self) -> None:
        try:
            self.bot.ayar["pencere_boyut"] = "%dx%d" % (self.kok.winfo_width(), self.kok.winfo_height())
        except Exception:
            pass
        self.uygula()
        self.bot.kapat = True
        self.kok.destroy()


_KILIT = None


def tek_kopya() -> bool:
    """Aynı Oto Atak'ın ikinci kez açılmasını engeller (iki kopya aynı ayar dosyasına yazıp birbirinin
    ayarlarını değiştiriyor, ikisi birden tuşa basıyordu). Bilgisayarın içinde küçük bir kapı tutar."""
    global _KILIT
    import socket
    k = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        k.bind(("127.0.0.1", 47221 + KOPYA))
        k.listen(1)
    except OSError:
        k.close()
        return False
    _KILIT = k
    return True


# ---- izin (e-pin) ----
# İzin listesi açık depodaki lisans.json'da: {"zorunlu": bool, "cihazlar": {"KOD": "ad"},
#   "pinler": {"<sha256(oapin:PIN)>": {"ad": "...", "bitis": "YYYY-MM-DD", "cihaz": "KOD"}}}. Pinlerin kendisi değil
#   özeti durur. Her pin tek bilgisayarda çalışır: "cihaz" boşsa pin o bilgisayara bağlanana kadar çalışmaz.
# zorunlu açıkken: listede cihazı olan ya da süresi geçmemiş bir e-pin girmiş bilgisayar açar. Tarih, saat
# oynamasın diye GitHub'ın yanıtındaki saatten alınır. İnternet yoksa son başarılı kontrol 3 gün geçerli.
LISANS_ONBELLEK = os.path.join(_KLASOR, "oto_atak_izin.json")


def cihaz_kodu() -> str:
    kimlik = ""
    if sys.platform == "win32":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography", 0,
                                winreg.KEY_READ | getattr(winreg, "KEY_WOW64_64KEY", 0)) as k:
                kimlik = str(winreg.QueryValueEx(k, "MachineGuid")[0])
        except OSError:
            pass
    if not kimlik:
        import uuid
        kimlik = "%012x" % uuid.getnode()
    import hashlib
    h = hashlib.sha256(("otoatak:" + kimlik.lower()).encode()).hexdigest()[:10].upper()
    return h[:5] + "-" + h[5:]


def pin_ozet(pin: str) -> str:
    import hashlib
    temiz = "".join(c for c in pin.upper() if c.isalnum())
    return hashlib.sha256(("oapin:" + temiz).encode()).hexdigest()


def _izin_oku() -> dict:
    try:
        with open(LISANS_ONBELLEK, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _izin_yaz(o: dict) -> None:
    try:
        with open(LISANS_ONBELLEK, "w", encoding="utf-8") as f:
            json.dump(o, f)
    except OSError:
        pass


def _lisans_indir():
    """(lisans sözlüğü ya da None, sunucu saati unix)."""
    import urllib.request
    from email.utils import parsedate_to_datetime
    for adres in (GUNCELLEME_API + "lisans.json?ref=main", GUNCELLEME_ADRES + "lisans.json?t=%d" % time.time()):
        try:
            iste = urllib.request.Request(adres, headers={"Accept": "application/vnd.github.raw", "User-Agent": "OtoAtak"})
            with urllib.request.urlopen(iste, timeout=8) as y:
                veri = json.loads(y.read().decode("utf-8"))
                try:
                    saat = parsedate_to_datetime(y.headers.get("Date")).timestamp()
                except Exception:
                    saat = time.time()
            return veri, saat
        except Exception:
            continue
    return None, time.time()


def _pin_bitis(bilgi: dict, pin: str):
    """Pin listede varsa bitiş anı (unix, gün sonu), yoksa None."""
    import datetime
    k = (bilgi.get("pinler") or {}).get(pin_ozet(pin)) if pin else None
    if not k:
        return None
    try:
        g = datetime.datetime.strptime(str(k.get("bitis", "2099-12-31")), "%Y-%m-%d")
        return (g + datetime.timedelta(days=1)).timestamp()
    except ValueError:
        return None


def izin_kontrol(yeni_pin: str = "") -> tuple:
    """(izinli_mi, mesaj, kalan_gun ya da None)."""
    kod, o = cihaz_kodu(), _izin_oku()
    pin = yeni_pin or o.get("pin", "")
    bilgi, saat = _lisans_indir()
    if bilgi is None:                       # internet yok: son kontrol
        if yeni_pin:
            return False, "İnternete bağlanılamadı, e-pin kontrol edilemedi.", None
        # listeye ulaşılamıyorsa son başarılı kontrol en çok 3 gün geçerli (kontrolü engelleyen süresiz kullanamasın)
        try:
            gecen = time.time() - float(o.get("at", 0))
        except (TypeError, ValueError):
            gecen = 1e12
        if o.get("kod") == kod and -86400 < gecen < 3 * 86400:
            return bool(o.get("izin")), ("" if o.get("izin") else "Oto Atak'ı kullanmak için e-pin gir."), None
        return False, "E-pin kontrol edilemedi. İnternete bağlanıp yeniden dene.", None
    kalan = None
    bitis = _pin_bitis(bilgi, pin)
    if bitis is not None:
        kalan = (bitis - saat) / 86400
    kayit = (bilgi.get("pinler") or {}).get(pin_ozet(pin)) if pin else None
    pin_cihaz = str((kayit or {}).get("cihaz") or "").strip().upper()
    cihaz_izinli = kod in (bilgi.get("cihazlar") or {})
    askida = bool((kayit or {}).get("askida"))
    pin_izinli = kalan is not None and kalan > 0 and pin_cihaz in (kod, "*") and not askida
    if askida and not cihaz_izinli and bilgi.get("zorunlu"):
        o.update({"kod": kod, "izin": False, "at": time.time()})
        _izin_yaz(o)
        return False, "Bu e-pin askıya alındı.", None
    if yeni_pin and not pin_izinli:
        if kalan is None:
            return False, "E-pin geçersiz.", None
        if kalan <= 0:
            return False, "Bu e-pin'in süresi dolmuş.", None
        if not pin_cihaz:
            o["bekleyen_pin"] = yeni_pin.strip().upper()
            _izin_yaz(o)
            return False, ("E-pin doğru, bu bilgisayara bağlanmayı bekliyor.\nCihaz kodunu (%s) Oto Atak'ı veren kişiye "
                           "gönder; bağlandıktan sonra tekrar Etkinleştir'e bas." % kod), None
        return False, "Bu e-pin başka bir bilgisayara bağlı.", None
    izin = (not bilgi.get("zorunlu")) or cihaz_izinli or pin_izinli
    if pin_izinli and yeni_pin:
        o["pin"] = yeni_pin.strip().upper()
    o.update({"kod": kod, "izin": izin, "at": time.time()})
    _izin_yaz(o)
    if izin:
        return True, "", (kalan if pin_izinli and not cihaz_izinli else None)
    if kalan is not None and kalan > 0 and pin_cihaz and pin_cihaz != kod:
        return False, "Bu e-pin başka bir bilgisayara bağlı.", None
    if kalan is not None and kalan > 0:
        return False, "E-pin bu bilgisayara henüz bağlanmadı. Cihaz kodu: %s" % kod, None
    return False, ("E-pin'inin süresi doldu." if kalan is not None else "Oto Atak'ı kullanmak için e-pin gir."), None


def izin_penceresi(mesaj: str) -> bool:
    """E-pin girme penceresi. True: geçerli e-pin girildi."""
    sonuc = {"ok": False}
    k = tk.Tk()
    k.title("Oto Atak")
    k.attributes("-topmost", True)
    ttk.Label(k, text=mesaj, font=("Segoe UI", 11, "bold"), padding=(16, 14, 16, 6)).pack()
    ttk.Label(k, text="E-pin kodunu gir:", padding=(16, 0)).pack()
    v = tk.StringVar(value=_izin_oku().get("bekleyen_pin", "") or _izin_oku().get("pin", ""))
    e = ttk.Entry(k, textvariable=v, font=("Consolas", 15), justify="center", width=20)
    e.pack(padx=16, pady=8)
    e.focus_set()
    durum = ttk.Label(k, text="", foreground="#a33", padding=(16, 0), wraplength=360, justify="center")
    durum.pack()

    def dene(_e=None):
        durum.configure(text="Kontrol ediliyor…", foreground="#555")
        k.update_idletasks()
        ok, m, kalan = izin_kontrol(v.get().strip())
        if ok:
            sonuc["ok"] = True
            k.destroy()
        else:
            durum.configure(text=m, foreground="#a33")
    e.bind("<Return>", dene)
    f = ttk.Frame(k, padding=(16, 8, 16, 14))
    f.pack()
    ttk.Button(f, text="Etkinleştir", command=dene).pack(side="left", padx=4)
    ttk.Button(f, text="Kapat", command=k.destroy).pack(side="left", padx=4)
    ttk.Label(k, text="Cihaz kodu: " + cihaz_kodu(), foreground="#888", padding=(16, 0, 16, 10)).pack()
    k.mainloop()
    return sonuc["ok"]


def _arayuz_hazirla() -> bool:
    """Yeni pencerenin parçaları (customtkinter, pillow) kurulu değilse bir kez indirir. Olmazsa eski pencere açılır."""
    import importlib

    def var():
        try:
            importlib.invalidate_caches()
            importlib.import_module("customtkinter")
            importlib.import_module("PIL.ImageTk")
            return True
        except Exception:
            return False
    if var():
        return True
    import subprocess
    k = tk.Tk()
    k.title("Oto Atak")
    k.attributes("-topmost", True)
    ttk.Label(k, text="Yeni görünüm hazırlanıyor…\nBu yalnızca ilk açılışta olur.", font=("Segoe UI", 11),
              padding=24, justify="center").pack()
    bitti = []

    def kur():
        try:
            py = sys.executable
            if py.lower().endswith("pythonw.exe") and os.path.exists(py[:-5] + ".exe"):
                py = py[:-5] + ".exe"
            r = subprocess.run([py, "-m", "pip", "install", "--quiet", "--disable-pip-version-check",
                                "customtkinter==6.0.0", "pillow"], timeout=180, capture_output=True,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            bitti.append(r.stderr.decode("utf-8", "replace")[-300:] if r.returncode else "")
        except Exception as e:
            bitti.append(repr(e))
    threading.Thread(target=kur, daemon=True).start()

    def bak():
        if bitti:
            k.destroy()
        else:
            k.after(200, bak)
    bak()
    k.mainloop()
    return var()


def pencere_ac(bot, kalan):
    """Yeni pencereyi açar; bu bilgisayarda çalışmazsa eski pencereye döner."""
    try:
        if "--eski" not in sys.argv and _arayuz_hazirla():
            import oto_atak_pencere
            return oto_atak_pencere.ac(sys.modules[__name__], bot, kalan)
        neden = "gerekli parçalar kurulamadı"
    except Exception as e:
        neden = repr(e)
        try:
            import traceback
            with open(os.path.join(_KLASOR, "oto_atak_pencere_hata.txt"), "w", encoding="utf-8") as f:
                f.write("v%s\n%s" % (SURUM, traceback.format_exc()))
        except OSError:
            pass
        k = getattr(tk, "_default_root", None)      # yarım kalan pencere ekranda durmasın
        if k is not None:
            try:
                k.destroy()
            except Exception:
                pass
            tk._default_root = None
    if "--eski" not in sys.argv:
        bot.log("Yeni görünüm açılamadı (%s), eski pencere kullanılıyor." % neden)
    return Pencere(bot)


# iki hesap tek uygulama gibi. Her hesabın kendi programı var; yalnızca biri görünür, öbürü arkada çalışır.
# Aralarında bilgisayarın içinden (127.0.0.1) küçük mesajlarla konuşurlar.
def hesaplar() -> list:
    """Tek pencereden yönetilen botlar: bu bilgisayarda en az bir kez açılmış olanlar."""
    return [n for n in range(1, 5) if n == KOPYA or os.path.exists(os.path.join(_KLASOR, "oto_atak_ayar%s.json" % ("" if n == 1 else "_%d" % n)))]


def hesap_adi(n: int) -> str:
    """Oyunda karakter açık değilken görünen ad (görev çubuğundaki sıra)."""
    return "Bot %d" % n


def hesap_soyle(n: int, mesaj: dict) -> None:
    import socket
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.sendto(json.dumps(mesaj).encode("utf-8"), ("127.0.0.1", 47321 + n))
    except OSError:
        pass


def kapi_acik(kapi: int) -> bool:
    import socket
    try:
        socket.create_connection(("127.0.0.1", kapi), 0.3).close()
        return True
    except OSError:
        return False


def hesap_acik(n: int) -> bool:
    # Kapıya bağlanarak bakma: kilit bağlantı kabul etmediği için birkaç bakıştan sonra "kapalı" görünür.
    import socket
    with socket.socket() as s:
        try:
            s.bind(("127.0.0.1", 47221 + n))
            return False
        except OSError:
            return True


def hesap_ac(n: int, *ek) -> None:
    import subprocess
    subprocess.Popen([sys.executable, os.path.abspath(__file__)] + ([] if n == 1 else ["--kopya=%d" % n]) + ["--guncelleme-yok"] + list(ek), cwd=_KLASOR)


def oyun_ac(n: int) -> None:
    """Hesabın oyun penceresi açık değilse açar."""
    import subprocess
    if sys.platform == "win32" and not kapi_acik(9221 + n):
        subprocess.Popen(["cmd", "/c", os.path.join(_KLASOR, "OtoAtak_Uygulama%s.bat" % ("" if n == 1 else n))], cwd=_KLASOR,
                         creationflags=subprocess.CREATE_NO_WINDOW)


def hepsini_ac() -> None:
    """Oyunları sırayla açar (görev çubuğunda soldan sağa Bot 1, 2, 3, 4), sonra botlarını arkada başlatır."""
    for n in hesaplar():
        if not kapi_acik(9221 + n):
            oyun_ac(n)
            bas = time.monotonic()
            while not kapi_acik(9221 + n) and time.monotonic() - bas < 20:
                time.sleep(0.4)
            time.sleep(1.5)                # penceresi görev çubuğuna yerleşsin
    for n in hesaplar():
        if hesap_acik(n):
            if n != KOPYA:
                hesap_soyle(n, {"is": "basla"})
        else:
            hesap_ac(n, "--gizli", "--basla")


def hesap_dinle(pencere) -> None:
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.bind(("127.0.0.1", 47321 + KOPYA))
    except OSError:
        return
    while True:
        try:
            m = json.loads(s.recv(2000).decode("utf-8"))
            if isinstance(m, dict):
                pencere.kok.after(0, pencere.hesap_mesaj, m)
        except RuntimeError:
            return
        except (OSError, ValueError):
            continue


def oto_basla(bot, pencere) -> None:
    """Kısayolla açılınca: karakteri ve kanalı seçip oyuna girer, oyun yüklenince botu başlatır (en çok 30 dk bekler).
    Giriş ekranına ve doğrulama kodlarına dokunmaz, onları oyuncu geçer."""
    if bot.calisiyor or getattr(bot, "_oto_bekle", False) or not bot.ayar.get("oto_basla"):
        return
    bot._oto_bekle = True
    kar, dosya = str(bot.ayar.get("oto_kar") or ""), os.path.join(_KLASOR, "oto_atak_kanal_%d.txt" % KOPYA)
    try:
        with open(dosya, encoding="utf-8") as f:
            kanal = f.read().strip()
    except OSError:
        kanal = ""
    g, bas, soylendi, hazir, kanal_t = None, time.monotonic(), "", 0, 0.0

    def soyle(t):
        nonlocal soylendi
        if t != soylendi:
            soylendi = t
            bot.log(t)
    try:
        while not bot.kapat and not bot.calisiyor and time.monotonic() - bas < 1800:
            try:
                if g is None:
                    g = ArkaPlanGonderici()
                    g.baglan(str(bot.ayar.get("sekme_ara", "")).strip(), odak=False)
                js = lambda x: json.loads((g.istek("Runtime.evaluate", {"expression": x, "returnByValue": True}).get("result") or {}).get("value") or "{}")
                d = js(GIRIS_JS % ", ".join(json.dumps(x) for x in ("gir", kar, kanal)))
                e = d.get("ekran")
                if e == "oyun":
                    if str(d.get("kanal") or "") not in ("", kanal):
                        kanal = str(d["kanal"])
                        with open(dosya, "w", encoding="utf-8") as f:
                            f.write(kanal)
                    hazir = hazir + 1 if js(IKSIR_OKU_JS).get("ok") else 0
                    if hazir >= 2:                       # iki bakışta da yüklü: başlat
                        soyle("Oyun hazır, bot kendiliğinden başlatılıyor.")
                        pencere.kok.after(0, lambda: None if bot.calisiyor else pencere.degistir())
                        for _ in range(15):
                            time.sleep(1)
                            if bot.calisiyor or bot.kapat:
                                return
                        hazir = 0                        # bağlanamadı (oyun ağır yükleniyor): yeniden dene
                else:
                    hazir = 0
                    if e == "karakter":
                        soyle("Karakter seçiliyor: %s." % kar if d.get("var") else "%s bu hesapta bulunamadı: karakteri sen seç, bot sonra başlar." % (kar or "Karakter"))
                    elif e == "kanal":
                        kanal_t = kanal_t or time.monotonic()
                        if not d.get("acik") and not d.get("sira") and time.monotonic() - kanal_t > 40:
                            kanal = ""                   # eski kanal kapalı ya da dolu: açık olan ilk kanala gir
                    elif e == "giris":
                        soyle("Oyun giriş istiyor: sen giriş yapınca bot kendiliğinden devam edecek.")
            except Exception:
                if g is not None:                        # pencere daha açılmadı ya da yenilendi
                    g.kapat()
                g, hazir = None, 0
            time.sleep(3)
    finally:
        bot._oto_bekle = False
        if g is not None:
            g.kapat()


_COKME_F = None


def cokme_izle() -> str:
    """Program çökerse nedeni oto_atak_cokme_N.txt dosyasına yazılsın. Önceki sefer düzgün kapanmadıysa bunu anlatan yazıyı döndürür."""
    global _COKME_F
    import faulthandler
    import traceback
    yol, isaret = (os.path.join(_KLASOR, "oto_atak_%s_%d.txt" % (x, KOPYA)) for x in ("cokme", "acik"))
    onceki = ""
    try:
        if os.path.exists(isaret):
            with open(isaret, encoding="utf-8") as f:
                acilis = f.read().strip()
            son = ""
            try:
                with open(yol, encoding="utf-8", errors="replace") as f:
                    son = f.read().rsplit("=== ", 1)[-1].partition("\n")[2].strip()
            except OSError:
                pass
            onceki = "Geçen sefer (%s açılışı) program beklenmedik kapanmış. %s" % (
                acilis, "Nedeni: " + " | ".join(x.strip() for x in son.splitlines()[:6])[:400] if son else
                "Hata kaydı yok: bilgisayar kapandıysa ya da program görev yöneticisinden kapatıldıysa normaldir.")
        if os.path.exists(yol) and os.path.getsize(yol) > 200000:
            os.remove(yol)
        simdi = time.strftime("%d.%m %H:%M:%S")
        with open(isaret, "w", encoding="utf-8") as f:
            f.write(simdi)
        _COKME_F = open(yol, "a", encoding="utf-8", buffering=1)
        _COKME_F.write("=== %s v%s\n" % (simdi, SURUM))
        faulthandler.enable(_COKME_F)
    except (OSError, RuntimeError, ValueError):
        return onceki
    gorulen = set()

    def yaz(tur, deger, iz, nerede):
        try:
            t = "".join(traceback.format_exception(tur, deger, iz))
            if hash(t) not in gorulen and len(gorulen) < 50:       # aynı hata dosyayı doldurmasın
                gorulen.add(hash(t))
                _COKME_F.write("%s %s\n%s" % (time.strftime("%H:%M:%S"), nerede, t))
        except Exception:
            pass
    sys.excepthook = lambda a, b, c: yaz(a, b, c, "program")
    threading.excepthook = lambda x: yaz(x.exc_type, x.exc_value, x.exc_traceback, "arka iş")
    tk.Tk.report_callback_exception = lambda _k, a, b, c: yaz(a, b, c, "pencere")
    return onceki


def main() -> None:
    if "--guncelleme-yok" not in sys.argv and kendini_guncelle():
        import subprocess
        subprocess.Popen([sys.executable, os.path.abspath(__file__), "--guncelleme-yok"] + KOPYA_ARG + [x for x in ("--tek", "--gizli", "--basla") if x in sys.argv])
        return
    izin, mesaj, kalan = izin_kontrol()
    if not izin:
        if not izin_penceresi(mesaj):
            return
        izin, mesaj, kalan = izin_kontrol()
    if "--gizli" in sys.argv and hesap_acik(KOPYA):       # zaten arkada açık
        return
    if "--tek" in sys.argv and hesap_acik(KOPYA):         # uygulama zaten açık: öne getir
        hesap_soyle(KOPYA, {"is": "goster"})
        hepsini_ac()                       # durmuş ya da kapanmış olanı da çalıştır
        return
    for _ in range(20):                    # güncelleme sonrası yeniden açılışta eski kopyanın kapanmasını bekle
        if tek_kopya():
            break
        time.sleep(0.25)
    else:
        k = tk.Tk()
        k.withdraw()
        from tkinter import messagebox
        messagebox.showwarning("Oto Atak", ("Oto Atak %d" % KOPYA if KOPYA > 1 else "Oto Atak") + " zaten açık.\n\n"
                               "Aynı programdan iki tane açık olursa ayarlar birbirine karışır ve tuşlar iki kez basılır. "
                               "Açık olan pencereyi kullan (görev çubuğuna bak).")
        k.destroy()
        return
    onceki = cokme_izle()
    bot = OtoAtak()
    if onceki:
        bot.log(onceki)
    else:
        try:                               # son kapanış nasıl oldu (kısayol tuşuna yanlışlıkla basılmış olabilir)
            with open(os.path.join(_KLASOR, "oto_atak_kapanis.txt"), encoding="utf-8") as f:
                son = [x.strip() for x in f.read().splitlines()[-40:] if " hesap %d " % KOPYA in x][-1]
            bot.log("Son kapanış %s: %s." % (son[:14], "%s tuşuna basıldı" % K_KAPAT[0] if "tusla_kapat" in son else
                                            "öndeki pencere kapatıldığı için" if "hesap_mesaj" in son else "pencere çarpıdan kapatıldı"))
        except (OSError, IndexError, ValueError):
            pass
    bot.log("Oto Atak v%s açıldı. Cihaz kodu: %s" % (SURUM, cihaz_kodu()))
    if kalan is not None:
        bot.log("E-pin süresi: %s kaldı." % ("%d gün" % int(kalan) if kalan >= 1 else "%d saat" % max(1, int(kalan * 24))))
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "oto_atak_guncelleme.txt"), encoding="utf-8") as f:
            son = f.read().strip().splitlines()[-1]
        bot.log("Güncelleme: " + son[20:])
    except (OSError, IndexError):
        pass
    pencere = pencere_ac(bot, kalan)
    if getattr(pencere, "yeni", False):
        threading.Thread(target=hesap_dinle, args=(pencere,), daemon=True).start()
        if "--gizli" in sys.argv:
            pencere.gizle()
        elif "--tek" in sys.argv:          # OtoAtak.bat: iki oyunu ve öbür hesabı da aç
            threading.Thread(target=hepsini_ac, daemon=True).start()
    threading.Thread(target=bot.tus_bekcisi, daemon=True).start()
    threading.Thread(target=bot.dongu, daemon=True).start()
    threading.Thread(target=bot.hareket_dongu, daemon=True).start()
    if getattr(pencere, "yeni", False) and ("--basla" in sys.argv or "--tek" in sys.argv):
        threading.Thread(target=oto_basla, args=(bot, pencere), daemon=True).start()

    def izin_izle():                       # açıkken izin kaldırılırsa saatte bir kontrolde durur
        while True:
            time.sleep(3600)
            try:
                if not izin_kontrol()[0]:
                    bot.durdur("Oto Atak izni bitti (e-pin süresi doldu ya da izin kaldırıldı).", ses=True)
                    bot.izinsiz = True
            except Exception:
                pass
    threading.Thread(target=izin_izle, daemon=True).start()

    KISA = {K_ROTA[1]: lambda: pencere.rota_degistir(), K_BASLA[1]: lambda: pencere.degistir(), K_KAPAT[1]: lambda: getattr(pencere, "tusla_kapat", pencere.cikis)()}
    if getattr(pencere, "yeni", False):
        KISA.pop(K_ROTA[1], None)          # yeni pencerede rota kaydı yok
    if K_TANI[1]:
        KISA[K_TANI[1]] = lambda: pencere.tani()
    WM_KEYDOWN, WM_SYSKEYDOWN, WM_KEYUP, WM_SYSKEYUP = 0x0100, 0x0104, 0x0101, 0x0105
    WASD = {0x57: "w", 0x41: "a", 0x53: "s", 0x44: "d"}
    LLKHF_INJECTED = 0x10
    dinleyici = None
    SISTEM_KISA = set()        # Windows kısayolu (RegisterHotKey) olarak kaydedilen tuşlar

    if sys.platform == "win32":
        # Kısayollar Windows'un kendi kısayol sistemiyle: düşük seviye klavye kancası program meşgulken geç cevap
        # verirse Windows onu sessizce kaldırıyordu (pencere arkadayken F7/F8/F11 çalışmıyordu). RegisterHotKey
        # pencere arkada / simge durumundayken de çalışır ve tuşu tarayıcıya iletmez.
        def kisayol_dongu():
            try:
                import ctypes
                import ctypes.wintypes
                u32 = ctypes.windll.user32
                kayitli = {}
                for no, vk in enumerate(list(KISA), start=1):
                    if u32.RegisterHotKey(None, no, 0x4000, vk):      # MOD_NOREPEAT
                        kayitli[no] = vk
                SISTEM_KISA.update(kayitli.values())
                eksik = [k for k in KISA if k not in SISTEM_KISA]
                if eksik:
                    bot.log("Bazı kısayollar Windows'a kaydedilemedi (başka bir program kullanıyor olabilir); "
                            "onlar eski yöntemle dinleniyor.", rutin=True)
                msg = ctypes.wintypes.MSG()
                while u32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                    if msg.message == 0x0312 and msg.wParam in kayitli:          # WM_HOTKEY
                        fn = KISA.get(kayitli[msg.wParam])
                        if fn:
                            pencere.kok.after(0, fn)
            except Exception as e:
                bot.log("Windows kısayolları kurulamadı: %r (eski yöntem kullanılıyor)" % e)
        threading.Thread(target=kisayol_dongu, daemon=True).start()
        time.sleep(0.2)

    def windows_suzgec(msg, data):
        # F7 / F9 tarayıcıya gitmesin (Chrome/Edge'de F7 "imleç ile gezinme" penceresini açar)
        if data.vkCode in KISA and data.vkCode not in SISTEM_KISA:
            if msg in (WM_KEYDOWN, WM_SYSKEYDOWN):
                pencere.kok.after(0, KISA[data.vkCode])
            dinleyici.suppress_event()
        # rota kaydı: yalnızca oyuncunun gerçek basışları (programın kendi bastıkları değil)
        if data.vkCode in WASD and not (data.flags & LLKHF_INJECTED):
            if msg in (WM_KEYDOWN, WM_SYSKEYDOWN):
                bot.kayit_tus(WASD[data.vkCode], True)
            elif msg in (WM_KEYUP, WM_SYSKEYUP):
                bot.kayit_tus(WASD[data.vkCode], False)
        return True

    def tus_birakildi(tus):
        c = getattr(tus, "char", None)
        if c and c.lower() in "wasd":
            bot.kayit_tus(c.lower(), False)

    def tus_basildi(tus):   # Windows dışı sistemler için
        c = getattr(tus, "char", None)
        if c and c.lower() in "wasd":
            bot.kayit_tus(c.lower(), True)
        ad = str(getattr(tus, "name", "") or "").upper()
        if ad == K_ROTA[0] and not getattr(pencere, "yeni", False):
            pencere.kok.after(0, pencere.rota_degistir)
        elif K_TANI[0] and ad == K_TANI[0]:
            pencere.kok.after(0, pencere.tani)
        elif ad == K_BASLA[0]:
            pencere.kok.after(0, pencere.degistir)
        elif ad == K_KAPAT[0]:
            pencere.kok.after(0, pencere.cikis)
            return False

    if sys.platform == "win32":
        dinleyici = keyboard.Listener(win32_event_filter=windows_suzgec)
    else:
        dinleyici = keyboard.Listener(on_press=tus_basildi, on_release=tus_birakildi)
    dinleyici.daemon = True
    dinleyici.start()
    pencere.kok.mainloop()
    try:                                   # buraya gelindiyse pencere düzgün kapatıldı
        os.remove(os.path.join(_KLASOR, "oto_atak_acik_%d.txt" % KOPYA))
    except OSError:
        pass


if __name__ == "__main__":
    main()
