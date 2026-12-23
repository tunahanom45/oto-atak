"""PC Fish Yardımcısı — PC FISH: Taskbar Aquarium için oto çiftleştirme.

Ekrandaki renklere bakıp fareyle tıklar (oyunun dosyalarına dokunmaz).
Yalnızca sen bilgisayarın başındayken çalışır: belirlenen süre boyunca fare/klavyeye
dokunmazsan kendiliğinden durur.
Kısayollar: Ctrl+F6 = ayar noktası kaydet, Ctrl+F8 = başlat/durdur.
"""
import hashlib
import json
import os
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk

SURUM = "1.1.0"
DOSYA_ADI = "pc_fish.py"
GUNCELLEME_ADRES = "https://raw.githubusercontent.com/tunahanom45/oto-atak/main/pcfish/"
GUNCELLEME_API = "https://api.github.com/repos/tunahanom45/oto-atak/contents/pcfish/"
KLASOR = os.path.dirname(os.path.abspath(__file__))
AYAR_DOSYA = os.path.join(KLASOR, "pc_fish_ayar.json")
WIN = sys.platform == "win32"

if WIN:
    import ctypes
    try:            # ekran ölçekleme (%125, %150) varken koordinatlar kaymasın
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass

from PIL import ImageGrab          # noqa: E402
from pynput import keyboard, mouse  # noqa: E402


# ---------------------------------------------------------------- güncelleme
def kendini_guncelle() -> bool:
    """pcfish/surum.json'daki dosyalardan değişenleri indirir (SHA-256 doğrulamalı). True → yeniden başlat."""
    import urllib.request

    def indir(ad, sure):
        try:
            iste = urllib.request.Request(GUNCELLEME_API + ad + "?ref=main",
                                          headers={"Accept": "application/vnd.github.raw", "User-Agent": "PcFish"})
            with urllib.request.urlopen(iste, timeout=sure) as y:
                return y.read()
        except Exception:
            with urllib.request.urlopen(GUNCELLEME_ADRES + ad + "?t=%d" % time.time(), timeout=sure) as y:
                return y.read()
    try:
        bilgi = json.loads(indir("surum.json", 6).decode("utf-8"))
        yeni = {}
        for ad, ozet in bilgi.get("dosyalar", {}).items():
            if "/" in ad or "\\" in ad or ad.startswith("."):
                continue
            try:
                with open(os.path.join(KLASOR, ad), "rb") as f:
                    if hashlib.sha256(f.read()).hexdigest() == ozet:
                        continue
            except OSError:
                pass
            veri = indir(ad, 20)
            if hashlib.sha256(veri).hexdigest() != ozet:
                return False                  # bozuk indirme: hiçbir şeyi değiştirme
            yeni[ad] = veri
        for ad, veri in yeni.items():
            yol = os.path.join(KLASOR, ad)
            with open(yol + ".yeni", "wb") as f:
                f.write(veri)
            os.replace(yol + ".yeni", yol)
        return DOSYA_ADI in yeni
    except Exception:
        return False


# ---------------------------------------------------------------- ayarlar
ADIMLAR = [
    ("sol", "Çiftleştirme penceresinde SOL + kutusunun ortası"),
    ("sag", "SAĞ + kutusunun ortası"),
    ("cift", "Çiftleştir düğmesi"),
    ("kalp", "Kalp çubuğundaki EN SOLDAKİ kalbin ortası"),
    ("k1", "Şimdi SOL + kutusuna kendin tıkla, liste açılsın. 1. balık kartının SOL ÜST köşesi"),
    ("k5", "2. satır 2. sütundaki kartın SOL ÜST köşesi"),
    ("ok", "Herhangi bir YEŞİL OKUN tam ortası (rengi alınır)"),
    ("kapat", "Balık listesinin kırmızı X düğmesi"),
]
MODLAR = ["Sıradaki ilk iki balık", "Aynı tür (yıldız yükselt)", "Farklı tür (yeni balık dene)"]
VARSAYILAN = {"noktalar": {}, "mod": 0, "bosta_dk": 5, "sutun": 3, "satir": 4, "tolerans": 35}


def ayar_yukle():
    a = json.loads(json.dumps(VARSAYILAN))
    try:
        with open(AYAR_DOSYA, encoding="utf-8") as f:
            a.update(json.load(f))
    except (OSError, ValueError):
        pass
    return a


def ayar_kaydet(a):
    try:
        with open(AYAR_DOSYA + ".yeni", "w", encoding="utf-8") as f:
            json.dump(a, f, ensure_ascii=False, indent=1)
        os.replace(AYAR_DOSYA + ".yeni", AYAR_DOSYA)
    except OSError:
        pass


# ---------------------------------------------------------------- ekran
def ekran():
    """Bütün ekranların görüntüsü ve sol üst köşesinin koordinatı."""
    ox = oy = 0
    if WIN:
        ox = ctypes.windll.user32.GetSystemMetrics(76)
        oy = ctypes.windll.user32.GetSystemMetrics(77)
        return ImageGrab.grab(all_screens=True).convert("RGB"), ox, oy
    return ImageGrab.grab().convert("RGB"), ox, oy


def piksel(goruntu, x, y):
    img, ox, oy = goruntu
    x, y = x - ox, y - oy
    if 0 <= x < img.width and 0 <= y < img.height:
        return img.getpixel((x, y))
    return (0, 0, 0)


def renk_yakin(a, b, tol):
    return all(abs(int(p) - int(q)) <= tol for p, q in zip(a, b))


# ---------------------------------------------------------------- bot
class Bot:
    def __init__(self):
        self.ayar = ayar_yukle()
        self.fare = mouse.Controller()
        self.calisiyor = False
        self.sayac = 0
        self.son_hareket = time.monotonic()   # kullanıcının son fare/klavye hareketi
        self._biz_bitis = 0.0                 # bizim tıklamalarımızı "kullanıcı" sanmamak için
        self.ayar_adim = len(ADIMLAR) if self.ayar_tamam() else 0
        self.durum_metin = ""
        self.log_cb = lambda m: None
        self.durum_cb = lambda: None

    def ayar_tamam(self):
        return all(k in self.ayar["noktalar"] for k, _ in ADIMLAR)

    def log(self, m):
        self.log_cb(time.strftime("%H:%M:%S ") + m)

    def kullanici_hareketi(self, *_):
        if time.monotonic() > self._biz_bitis:
            self.son_hareket = time.monotonic()

    # --- ayar
    def nokta_kaydet(self):
        if self.ayar_adim >= len(ADIMLAR):
            self.log("Ayar zaten tamam. Baştan yapmak için 'Ayarı sıfırla'.")
            return
        x, y = (int(v) for v in self.fare.position)
        anahtar, _ = ADIMLAR[self.ayar_adim]
        r, g, b = piksel(ekran(), x, y)
        self.ayar["noktalar"][anahtar] = [x, y, [r, g, b]]
        self.ayar_adim += 1
        ayar_kaydet(self.ayar)
        self.log("Kaydedildi: %s (%d, %d)" % (anahtar, x, y))
        self.durum_cb()

    def ayar_sifirla(self):
        self.durdur("ayar sıfırlandı")
        self.ayar["noktalar"] = {}
        self.ayar_adim = 0
        ayar_kaydet(self.ayar)
        self.durum_cb()

    # --- yardımcılar
    def N(self, k):
        return self.ayar["noktalar"][k]

    def tikla(self, x, y, bekle=0.45):
        self._biz_bitis = time.monotonic() + bekle + 0.6
        self.fare.position = (x, y)
        time.sleep(0.05)
        self.fare.click(mouse.Button.left)
        time.sleep(bekle)

    def kalp_var(self, g):
        r, gr, _ = piksel(g, *self.N("kalp")[:2])
        return r > 170 and gr < 140          # dolu kalp kırmızı, boş kalp mor

    def kartlar(self, g):
        """Listede yeşil oklu (hazır) kartlar: [(orta_x, orta_y, küçük_resim)]."""
        k1x, k1y = self.N("k1")[:2]
        k5x, k5y = self.N("k5")[:2]
        dx, dy = k5x - k1x, k5y - k1y
        if dx < 10 or dy < 10:
            return []
        ok_renk = self.N("ok")[2]
        tol = int(self.ayar.get("tolerans", 35))
        img, ox, oy = g
        sonuc = []
        for r in range(int(self.ayar.get("satir", 4))):
            for c in range(int(self.ayar.get("sutun", 3))):
                x, y = k1x + c * dx, k1y + r * dy
                bulundu = False
                for yy in range(y, y + int(dy * 0.4), 2):
                    for xx in range(x, x + int(dx * 0.4), 2):
                        if renk_yakin(piksel(g, xx, yy), ok_renk, tol):
                            bulundu = True
                            break
                    if bulundu:
                        break
                if bulundu:
                    kutu = (x + int(dx * .25) - ox, y + int(dy * .25) - oy, x + int(dx * .7) - ox, y + int(dy * .6) - oy)
                    kucuk = img.crop(kutu).resize((12, 8)).convert("L")
                    sonuc.append((x + int(dx * 0.45), y + int(dy * 0.5), list(kucuk.getdata())))
        return sonuc

    @staticmethod
    def fark(a, b):
        return sum(abs(p - q) for p, q in zip(a, b)) / max(1, len(a))

    def cift_sec(self, kartlar):
        mod = int(self.ayar.get("mod", 0))
        if mod == 0 or len(kartlar) == 2:
            return kartlar[0], kartlar[1]
        ciftler = [(self.fark(a[2], b[2]), a, b) for i, a in enumerate(kartlar) for b in kartlar[i + 1:]]
        ciftler.sort(key=lambda t: t[0], reverse=(mod == 2))
        return ciftler[0][1], ciftler[0][2]

    # --- ana döngü
    def baslat(self):
        if not self.ayar_tamam():
            self.log("Önce ayarı bitir (Ctrl+F6 ile noktaları kaydet).")
            return
        self.son_hareket = time.monotonic()
        self.calisiyor = True
        self.log("Oto çiftleştirme AÇIK.")
        self.durum_cb()

    def durdur(self, neden="durduruldu"):
        if self.calisiyor:
            self.log("Durdu: %s · bu oturumda %d çiftleştirme" % (neden, self.sayac))
        self.calisiyor = False
        self.durum_cb()

    def degistir(self):
        self.durdur() if self.calisiyor else self.baslat()

    def dongu(self):
        while True:
            time.sleep(1)
            if not self.calisiyor:
                continue
            try:
                self.adim()
            except Exception as e:
                self.log("Hata: %r" % e)
                time.sleep(5)

    def adim(self):
        bosta = time.monotonic() - self.son_hareket
        if bosta > float(self.ayar.get("bosta_dk", 5)) * 60:
            self.durdur("başında değilsin")
            return
        g = ekran()
        if not self.kalp_var(g):
            self.durum_metin = "Kalp bekleniyor…"
            self.durum_cb()
            time.sleep(3)
            return
        eski = tuple(self.fare.position)
        try:
            self.tikla(*self.N("sol")[:2], bekle=0.7)
            k = self.kartlar(ekran())
            if len(k) < 2:
                self.tikla(*self.N("kapat")[:2])
                self.durum_metin = "Hazır balık yok, bekleniyor…"
                self.durum_cb()
                time.sleep(10)
                return
            a, b = self.cift_sec(k)
            self.tikla(a[0], a[1])
            self.tikla(*self.N("sag")[:2], bekle=0.7)
            k2 = self.kartlar(ekran())
            # ikinci seçimde aynı kartı değil, eşini seç (yeri değiştiyse en benzer/uygun olanı)
            aday = [c for c in k2 if (c[0], c[1]) == (b[0], b[1])] or \
                   [c for c in k2 if (c[0], c[1]) != (a[0], a[1])]
            if not aday:
                self.tikla(*self.N("kapat")[:2])
                self.durum_metin = "İkinci balık bulunamadı"
                self.durum_cb()
                time.sleep(10)
                return
            self.tikla(aday[0][0], aday[0][1])
            self.tikla(*self.N("cift")[:2], bekle=1.2)
            self.sayac += 1
            self.durum_metin = "Çiftleştirildi: %d" % self.sayac
            self.log("Çiftleştirildi (%d)" % self.sayac)
            self.durum_cb()
        finally:
            self._biz_bitis = time.monotonic() + 0.4
            self.fare.position = eski


# ---------------------------------------------------------------- pencere
class Pencere:
    def __init__(self, bot: Bot):
        self.bot = bot
        k = self.kok = tk.Tk()
        k.title("PC Fish Yardımcısı  v" + SURUM)
        k.attributes("-topmost", True)
        d = ttk.Frame(k, padding=10)
        d.pack(fill="both", expand=True)
        self.durum = tk.Label(d, font=("Segoe UI", 12, "bold"), fg="white", width=34)
        self.durum.pack(fill="x", pady=(0, 8))
        ust = ttk.Frame(d)
        ust.pack(fill="x")
        self.btn = ttk.Button(ust, text="Başlat (Ctrl+F8)", command=bot.degistir)
        self.btn.pack(side="left")
        ttk.Button(ust, text="Ayarı sıfırla", command=bot.ayar_sifirla).pack(side="left", padx=6)

        ttk.Label(d, text="Eşleştirme", font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(10, 2))
        self.mod = tk.IntVar(value=int(bot.ayar.get("mod", 0)))
        for i, m in enumerate(MODLAR):
            ttk.Radiobutton(d, text=m, variable=self.mod, value=i, command=self._kaydet).pack(anchor="w")
        s = ttk.Frame(d)
        s.pack(fill="x", pady=(8, 0))
        ttk.Label(s, text="Dokunmazsam dur (dakika)").pack(side="left")
        self.bosta = tk.StringVar(value=str(bot.ayar.get("bosta_dk", 5)))
        e = ttk.Entry(s, textvariable=self.bosta, width=5)
        e.pack(side="left", padx=6)
        e.bind("<FocusOut>", lambda _e: self._kaydet())

        ttk.Label(d, text="Ayar adımı", font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(10, 2))
        self.adim = tk.Label(d, wraplength=330, justify="left", font=("Segoe UI", 10), fg="#1d4e89")
        self.adim.pack(anchor="w")
        self.kutu = tk.Text(d, height=9, width=46, wrap="word", font=("Segoe UI", 9), state="disabled")
        self.kutu.pack(fill="both", expand=True, pady=(10, 0))
        bot.log_cb = lambda m: k.after(0, self._yaz, m)
        bot.durum_cb = lambda: k.after(0, self.guncelle)
        k.protocol("WM_DELETE_WINDOW", self.cikis)
        self.guncelle()

    def _kaydet(self):
        self.bot.ayar["mod"] = self.mod.get()
        try:
            self.bot.ayar["bosta_dk"] = max(1.0, float(self.bosta.get().replace(",", ".")))
        except ValueError:
            pass
        ayar_kaydet(self.bot.ayar)

    def _yaz(self, m):
        self.kutu.configure(state="normal")
        self.kutu.insert("end", m + "\n")
        if int(self.kutu.index("end").split(".")[0]) > 300:
            self.kutu.delete("1.0", "50.0")
        self.kutu.see("end")
        self.kutu.configure(state="disabled")

    def guncelle(self):
        b = self.bot
        if b.calisiyor:
            self.durum.configure(text="ÇALIŞIYOR  " + b.durum_metin, bg="#2a7d3b")
            self.btn.configure(text="Durdur (Ctrl+F8)")
        else:
            self.durum.configure(text="DURDU  (Ctrl+F8: başlat)", bg="#a33")
            self.btn.configure(text="Başlat (Ctrl+F8)")
        if b.ayar_adim < len(ADIMLAR):
            self.adim.configure(text="%d/%d  Fareyi buraya götür ve Ctrl+F6'ya bas:\n%s" % (
                b.ayar_adim + 1, len(ADIMLAR), ADIMLAR[b.ayar_adim][1]))
        else:
            self.adim.configure(text="Ayar tamam. Oyun pencerelerini taşırsan 'Ayarı sıfırla'.")

    def cikis(self):
        self._kaydet()
        self.bot.calisiyor = False
        self.kok.destroy()
        os._exit(0)


# ---------------------------------------------------------------- kısayollar
def kisayollar(pencere: Pencere, bot: Bot):
    islem = {1: lambda: bot.nokta_kaydet(), 2: lambda: bot.degistir()}
    if WIN:
        def calis():
            u32 = ctypes.windll.user32
            MOD_CONTROL, MOD_NOREPEAT = 0x2, 0x4000
            for no, vk in ((1, 0x75), (2, 0x77)):        # Ctrl+F6, Ctrl+F8
                if not u32.RegisterHotKey(None, no, MOD_CONTROL | MOD_NOREPEAT, vk):
                    bot.log("Kısayol alınamadı (başka program kullanıyor olabilir): Ctrl+F%d" % (6 if no == 1 else 8))
            from ctypes import wintypes
            msg = wintypes.MSG()
            while u32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == 0x0312 and msg.wParam in islem:      # WM_HOTKEY
                    threading.Thread(target=islem[msg.wParam], daemon=True).start()
        threading.Thread(target=calis, daemon=True).start()
    else:
        keyboard.GlobalHotKeys({"<ctrl>+<f6>": islem[1], "<ctrl>+<f8>": islem[2]}).start()
    # "başında mısın" takibi
    mouse.Listener(on_move=bot.kullanici_hareketi, on_click=bot.kullanici_hareketi,
                   on_scroll=bot.kullanici_hareketi).start()
    keyboard.Listener(on_press=bot.kullanici_hareketi).start()


def main():
    if "--guncelleme-yok" not in sys.argv and kendini_guncelle():
        import subprocess
        subprocess.Popen([sys.executable, os.path.abspath(__file__), "--guncelleme-yok"])
        return
    bot = Bot()
    p = Pencere(bot)
    bot.log("PC Fish Yardımcısı v%s açıldı." % SURUM)
    if not bot.ayar_tamam():
        bot.log("İlk kullanım: oyunda Çiftleştirme penceresini aç, mavi yazıdaki yere fareyi götürüp Ctrl+F6'ya bas.")
    kisayollar(p, bot)
    threading.Thread(target=bot.dongu, daemon=True).start()
    p.kok.mainloop()


if __name__ == "__main__":
    main()
