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

SURUM = "3.2.3"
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
    "savas_mola": False,           # Krallık Savaşı molası: liyakat düşmesin diye savaştan önce oyundan çık, sonra gir
    "mola_cik": "21:25", "mola_gir": "22:35",     # Türkiye saati
    "hizli_sat": False,            # çantadaki seçili nadirlikteki eşyaları birkaç dakikada bir oyunun "Hızlı sat"ıyla sat
    "hizli_sat_r": ["white", "blue", "orange"],
    "hizli_sat_dk": 3.0,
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
                a["son_kontrol"] = 0.0             # başka karakterin kontrol saati bu karaktere geçmesin
            break
        except (OSError, ValueError):
            pass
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
              "worldboss": "Kadim Sunak"}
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
  return JSON.stringify({oyun: true, harita: G.layout && G.layout.def ? G.layout.def.id : '', px: G.px, py: G.py,
    kule: S.kule || null, yas: S.kuleAt ? performance.now() - S.kuleAt : 0, bag: !!(S.ws && S.ws.readyState === 1),
    canavar: (() => { let n = 0; if (G.ents) for (const e of G.ents.values()) if (e.kind === 2 && e.hp > 0 && Math.hypot(e.x - G.px, e.y - G.py) < 1300) n++; return n; })()});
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
# arayüzünün React durumundan okunur (self.bag). Kilitli, artılı, taşlı, evrimli, eşsiz/elit, 4+ efsunlu eşyalar satılmaz.
HIZLI_SAT_JS = r"""
((rar) => {
  const S = window.__oaB;
  if (!S || !S.ws || S.ws.readyState !== 1) return JSON.stringify({ok: false, neden: 'baglanti'});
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
  const sat = self.bag.filter(it => it && rar.includes(it.rarity) && !it.locked && !it.elite && !it.ms && !it.ms2 &&
      !((it.plus || 0) > 0) && !((it.evo || 0) > 0) &&
      !(it.stones && Object.values(it.stones).some(x => (x || 0) > 0)) && !((it.ench || []).length >= 4));
  const ids = sat.map(it => it.id);
  for (let i = 0; i < ids.length; i += 80)
    S.ws.send(JSON.stringify({t: 'sell', items: ids.slice(i, i + 80), req: 'oa' + Date.now().toString(36) + i}));
  return JSON.stringify({ok: true, n: ids.length, canta: self.bag.length});
})(%s)
"""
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
  for (const m of G.ents.values()) {
    if (m.kind !== 2 || (m.hp !== undefined && m.hp <= 0) || m.dead) continue;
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
  for (const e of G.ents.values()) {
    if (e.kind !== 2 || !(e.hp > 0)) continue;
    if (Math.hypot(e.x - G.px, e.y - G.py) > 1600) continue;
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
  if (!sek.length) { geriAl(); return JSON.stringify({ok: true, tehlike: false}); }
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
      if (hedef && hedefMenzil > 0) { const d = Math.hypot(x - hedef.x, y - hedef.y); if (d > hedefMenzil) puan += (d - hedefMenzil) * 0.5; }
      if (puan < enPuan) { enPuan = puan; en = [x, y]; }
    }
    if (en && rad >= 250) break;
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
            self.ozet["bas"] = simdi
            self.calisiyor = True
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
        self.mesaj_no += 1
        if len(self.mesajlar) > 300:
            del self.mesajlar[:100]

    def _hareket_acik(self) -> bool:
        """Gezinme açık mı (balık tutarken yürünmez: sudan uzaklaşır)."""
        return not getattr(self, "molada", False) and time.monotonic() - self._kacis_son > 1.5 and bool(self.ayar.get("hareket_aktif")) and self.ayar.get("mod") not in ("balik", "bahce", "kule")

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
        return int(v.get("kalan", -1))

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
        secili = [z for z, k in (("tower", "kule_kadim"), ("forge", "kule_kor"), ("cave", "kule_magara"), ("dragon", "kule_ejder"),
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
        if not self.ayar.get("kule_yeniden", True):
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
            telefon_bildir(konu, "%s · %s" % (KOPYA_AD, baslik), metin, oncelik,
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

    def _hizli_sat(self) -> None:
        r = [x for x in self.ayar.get("hizli_sat_r", []) if x in ("white", "blue", "orange", "crimson")]
        if not r:
            return
        try:
            self.arka.istek("Runtime.evaluate", {"expression": BOSS_WS_JS, "returnByValue": True})   # bağlantı kancası
            u = self.arka.istek("Runtime.evaluate", {"expression": HIZLI_SAT_JS % json.dumps(r), "returnByValue": True})
            d = json.loads((u.get("result") or {}).get("value") or "{}")
        except Exception:
            return
        if d.get("ok") and d.get("n"):
            ad = {"white": "beyaz", "blue": "mavi", "orange": "turuncu", "crimson": "kızıl"}
            self.log("Hızlı sat: %d eşya satıldı (%s)." % (d["n"], ", ".join(ad[x] for x in r)))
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
            simdi = time.monotonic()
            if self._bitis and simdi >= self._bitis:
                self.durdur("Süre doldu, durduruldu.", ses=True)
                continue
            if a.get("savas_mola") and self.arka is not None and self._mola_vakti():
                self._savas_molasi()
                continue
            if a.get("hizli_sat") and self.arka is not None and simdi >= self._sonraki.get("hizli_sat", 0):
                self._sonraki["hizli_sat"] = simdi + max(0.5, float(a.get("hizli_sat_dk", 3) or 3)) * 60
                self._hizli_sat()
            self._hud_guncelle()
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
                if self._kule_adim():
                    continue

            # yalnızca boss'a vur (yan karakterler): zindan dışında hiç saldırma; zindanda yalnızca boss aşamasında
            # boss'u hedef al. (Kuleler modunda zindan dışı işleri yukarıdaki kule adımı yapıyor.)
            self._boss_vur = False
            if a.get("mod") in ("saldiri", "kule") and a.get("sadece_boss") and self.arka is not None:
                bm = self._boss_modu()
                if bm in ("bekle", "yaklas", "yok", "disari"):
                    time.sleep(0.2)
                    continue
                self._boss_vur = bm == "vur"

            # 2-piksel) ibreli beceriye az önce basıldı: saldırıyı durdurmadan her turda çubuğa kısa bir bakış at.
            #           Çubuk görününce yalnızca ibre yeşile gelene kadar bekle ve bas.
            if self._ibre_izle and self.arka is not None:
                if not a.get("ibre_aktif", True) or time.monotonic() >= self._ibre_izle:
                    if time.monotonic() >= self._ibre_izle:
                        self._gorulmedi_ust_uste += 1
                        if self._gorulmedi_ust_uste <= 3:
                            i = self.arka.cubuk_istat()
                            if i.get("yok"):
                                ozet = "okuma kodu sayfada yok"
                            elif "hata" in i:
                                ozet = "hata: " + i["hata"]
                            else:
                                ozet = "çizim döngüsü: %s kare · en çok yeşil piksel: %s · ibre: %s · ortalama renk: (%s,%s,%s)" % (
                                    i.get("kare"), i.get("yesil"), i.get("ibre"), i.get("r"), i.get("g"), i.get("b"))
                            so = getattr(self.arka, "_sayfa_ozet", None) or {}
                            ozet += " · sayfada yazı: %s · yeşil öğe: %s · ibre öğesi: %s" % (
                                ('"%s"' % so["yazi"]) if so.get("yazi") else "yok", "var" if so.get("yesil") else "yok",
                                "var" if so.get("ibre") else "yok")
                            if so.get("yapi") and not so.get("ibre"):
                                ozet += " · çubuk yapısı: " + so["yapi"]
                            self.arka._sayfa_ozet = None
                            self.log("Çubuk görülmedi · " + ozet)
                        if self._gorulmedi_ust_uste >= 3 and not self._ibre_kapali:
                            self._ibre_kapali = True
                            self.log("Çubuk üst üste 3 kez görülemedi: bu oturumda çubuk izlenmeyecek, "
                                     "4 diğer beceriler gibi kullanılacak.")
                        if self._gorulmedi_tani < 2:          # ilk 2 sefer: programın neye baktığını kaydet
                            self._gorulmedi_tani += 1
                            try:
                                ad = self.arka.cubuk_tani(os.path.join(os.path.dirname(os.path.abspath(__file__)), "tani"))
                                self.log("Tanı kaydedildi: tani/gorulmedi_%s (bana gönderebilirsin)." % ad, rutin=True)
                            except Exception as e:
                                self.log("Tanı kaydedilemedi: %r" % e)
                    self._ibre_izle = 0.0
                    try:
                        self.arka.cubuk_yokla_bitir()
                    except Exception:
                        pass
                else:
                    try:
                        gorundu = self.arka.cubuk_yokla()
                    except Exception:
                        gorundu = False
                    if gorundu:
                        tus = tus_adi(a.get("ibre_tus") or self._son_beceri or "4")
                        cikis = 1.6 - (self._ibre_izle - time.monotonic())
                        self._ibre_izle = 0.0
                        try:
                            tk = ""
                            if self._ibre_tani_sayi < 2:      # ilk 2 çubuk: görüntüleri kaydet
                                self._ibre_tani_sayi += 1
                                tk = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tani",
                                                  "cubuk_" + time.strftime("%H%M%S"))
                            o = self.arka.ibre_piksel_bas(tus, 0.4, tk)
                            kanal = {"tuval": "katman", "gl": "çizim döngüsü", "dom": "sayfa öğesi"}.get(o.get("kanal"), "ekran yayını")
                            self._gorulmedi_ust_uste = 0
                            if o.get("ok"):
                                self.son_tuslar = (self.son_tuslar + [tus + "!"])[-8:]
                                self.basis_sayisi += 1
                                self._ibre_isabet += 1
                                self.log("İbreli çubuk: %s yeşilde basıldı (çubuk %.1f sn'de çıktı, %s)." % (tus, cikis, kanal), rutin=True)
                            else:
                                self.son_tuslar = (self.son_tuslar + ["(ibre kaçtı)"])[-8:]
                                self._kacan = getattr(self, "_kacan", 0) + 1
                                ay = ""
                                if o.get("kanal") == "dom":
                                    ay = " · neden: %s · ibre kaynağı: %s · yeşil %s–%s · ibre %s–%s · %s kare" % (
                                        o.get("neden"), o.get("kaynak") or "?", o.get("yl"), o.get("yr"), o.get("xmin"), o.get("xmax"), o.get("kare"))
                                    if o.get("yapi"):
                                        ay += " · " + o["yapi"]
                                self.log("İbreli çubuk görüldü ama yeşil yakalanamadı (%s)%s." % (kanal, ay), rutin=self._kacan > 3)
                        except Exception as e:
                            self.log("İbreli çubuk hatası: %r" % e)
                        finally:
                            try:
                                self.arka.cubuk_yokla_bitir()     # açık yayın zamanlamaya devredildi, şimdi kapat
                            except Exception:
                                pass
                        self._hud_zaman = 0.0
                        continue

            # 2a) çubuk yazısı var ama yeşil/ibre bulunamıyor: tanı kaydı al (oturum başına en çok 2)
            if (self.arka is not None and self._hud.get("ibre_yazi") and not self._hud.get("ibre")
                    and self._ibre_tani_sayi < 2):
                self._ibre_tani_sayi += 1
                try:
                    ad = self.arka.ibre_tani_kaydet(os.path.join(os.path.dirname(os.path.abspath(__file__)), "tani"))
                    self.son_tuslar = (self.son_tuslar + ["[çubuk tanısı: tani/ibre_" + ad + "]"])[-8:]
                except Exception:
                    pass
                self._hud = {}
                self._hud_zaman = 0.0

            # 2b) ibreli hasar çubuğu açıksa: ibre yeşile girince bas
            if a.get("ibre_aktif", True) and self.arka is not None and self._hud.get("ibre"):
                try:
                    # ikinci basış: çubuğu açan beceri (son basılan beceri), ayarda tuş yazılıysa o
                    tus = tus_adi(a.get("ibre_tus") or self._son_beceri or "4")
                    sonuc = self.arka.ibre_bas(tus, 30.0)
                    if sonuc.get("ok"):
                        self.son_tuslar = (self.son_tuslar + [tus + "!"])[-8:]
                        self.basis_sayisi += 1
                except Exception:
                    pass
                self._hud = {}
                self._hud_zaman = 0.0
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
                if b["aktif"] and tus_b.upper() in cd:
                    if cd[tus_b.upper()] == 0 and simdi >= self._sonraki.get(k + "_cd", 0):
                        self._bas(tus_b)
                        self._son_beceri = tus_b
                        if tus_b == tus_adi(a.get("ibre_beceri", "4")) and not self._ibre_kapali:
                            self._ibre_izle = time.monotonic() + 1.6
                        self._sonraki[k + "_cd"] = time.monotonic() + 0.45   # çubuk güncellensin
                        self._tekrar.pop(k, None)
                        self._hud_zaman = 0.0
                        basildi = True
                        break
                    continue
                if b["aktif"] and simdi >= self._sonraki.get(k, 0):
                    tus = tus_adi(b["tus"])
                    self._bas(tus)
                    self._son_beceri = tus
                    if tus == tus_adi(a.get("ibre_beceri", "4")) and not self._ibre_kapali:
                        self._ibre_izle = time.monotonic() + 1.6
                    self._sonraki[k] = simdi + float(b["bekleme"]) + random.uniform(0.02, 0.08)
                    n = min(1, int(a.get("beceri_tekrar", 1)))   # çok tekrar döngüyü yavaşlatıyordu
                    if n > 0:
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
                    self.g = None
                time.sleep(8.0)
                continue
            try:
                self._oku()
            except Exception:
                if self.g is not None:
                    try:
                        self.g.kapat()
                    except Exception:
                        pass
                self.g = None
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
        self._onay(s2, r, "Krallık Savaşı molası (liyakat düşmesin)", a, "savas_mola"); r += 1
        self._alan(s2, r, "    Oyundan çıkış saati", a, "mola_cik", "saat"); r += 1
        self._alan(s2, r, "    Geri giriş saati", a, "mola_gir", "saat"); r += 1
        ttk.Label(s2, text="Türkiye saati. Çıkış 21:30'dan önce olmalı. Bot çalışır durumda olmalı.",
                  foreground="#666").grid(row=r, column=0, columnspan=3, sticky="w", padx=(18, 0)); r += 1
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


def main() -> None:
    if "--guncelleme-yok" not in sys.argv and kendini_guncelle():
        import subprocess
        subprocess.Popen([sys.executable, os.path.abspath(__file__), "--guncelleme-yok"] + KOPYA_ARG)
        return
    izin, mesaj, kalan = izin_kontrol()
    if not izin:
        if not izin_penceresi(mesaj):
            return
        izin, mesaj, kalan = izin_kontrol()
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
    bot = OtoAtak()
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
    threading.Thread(target=bot.tus_bekcisi, daemon=True).start()
    threading.Thread(target=bot.dongu, daemon=True).start()
    threading.Thread(target=bot.hareket_dongu, daemon=True).start()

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

    KISA = {K_ROTA[1]: lambda: pencere.rota_degistir(), K_BASLA[1]: lambda: pencere.degistir(), K_KAPAT[1]: lambda: pencere.cikis()}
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


if __name__ == "__main__":
    main()
