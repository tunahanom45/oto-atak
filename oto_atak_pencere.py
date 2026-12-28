# -*- coding: utf-8 -*-
"""Oto Atak'ın yeni penceresi (v3): yan menü, özellik arama, ana panel ve küçük pencere.
oto_atak.py tarafından açılır; ayarların kaydı ve kısayollar oradaki Pencere sınıfından gelir."""
import json
import os
import re
import time
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

import customtkinter as C
from PIL import Image, ImageDraw, ImageTk

F = "Segoe UI"
BG, YAN, KART, IC, CIZ = "#12141a", "#0c0e13", "#1a1d26", "#11131a", "#282c39"
YAZ, SOL, KOR, YES, MAV, KIR, SAR = "#eef0f5", "#8f96a8", "#ff8a3d", "#3ecf8e", "#5aa9ff", "#ff5d5d", "#ffc857"
KOYU = "#1b0e04"
SAYFALAR = [("Ana panel", "ev"), ("Saldırı", "kilic"), ("Zindanlar", "kule"), ("Ek özellikler", "ayar"),
            ("Bosslar", "boss"), ("Balık ve bahçe", "balik"), ("Mesajlar", "mesaj")]
MODLAR = [("saldiri", "Saldırı"), ("kule", "Zindanlar"), ("balik", "Balık"), ("bahce", "Bahçe")]
# (takip anahtarı, ad, ayar anahtarı, harita kimliği)
KULELER = [("tower", "Kadim Kule", "kule_kadim", "tower"), ("forge", "Kor Kulesi", "kule_kor", "forge"),
           ("cave", "Yakamoz", "kule_magara", "cave"), ("dragon", "Ejder Kulesi", "kule_ejder", "dragon"),
           ("ice", "Buzul Kulesi", "kule_buz", "icetower")]
KUCUK_BOY, BUYUK_BOY = (330, 176), (1040, 600)
_ESLE = str.maketrans("çğıöşüâîûÇĞİIÖŞÜ", "cgiosuaiucgiiosu")


def sade(t: str) -> str:
    """Arama için: büyük/küçük harf ve Türkçe harf farkını kaldırır (harf sayısı değişmez)."""
    return "".join(c if len(c) == 1 else c[0] for c in (x.lower() for x in t.translate(_ESLE)))


def kisa(n) -> str:
    n = float(n)
    for b, ad in ((1e9, "Mr"), (1e6, "M"), (1e3, "B")):
        if n >= b:
            v = n / b
            return (("%.0f" if v >= 100 else "%.1f") % v).replace(".", ",") + " " + ad
    return "%d" % n


_ikonlar = {}


def ikon(ad, renk, b=18):
    if (ad, renk, b) in _ikonlar:
        return _ikonlar[ad, renk, b]
    n, w = 96, 8
    im = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    def L(*p, ww=w):
        d.line(p, fill=renk, width=ww, joint="curve")
    if ad == "ev":
        L(12, 48, 48, 16, 84, 48); L(24, 42, 24, 82, 72, 82, 72, 42)
    elif ad == "kilic":
        L(78, 18, 36, 60); L(26, 50, 46, 70); L(36, 60, 18, 78)
    elif ad == "kule":
        L(24, 84, 24, 20); L(72, 84, 72, 20); L(24, 34, 72, 34); L(48, 20, 48, 34); L(16, 84, 80, 84)
        d.rectangle((40, 58, 56, 84), outline=renk, width=w)
    elif ad == "ayar":
        for yy, x in ((24, 62), (48, 32), (72, 58)):
            L(14, yy, 82, yy); d.ellipse((x - 9, yy - 9, x + 9, yy + 9), fill=renk)
    elif ad == "boss":
        d.ellipse((16, 12, 80, 70), outline=renk, width=w); d.ellipse((32, 36, 42, 46), fill=renk)
        d.ellipse((54, 36, 64, 46), fill=renk); L(36, 68, 36, 84); L(48, 68, 48, 84); L(60, 68, 60, 84)
    elif ad == "balik":
        d.ellipse((12, 28, 66, 68), outline=renk, width=w); L(64, 48, 84, 28, 84, 68, 64, 48)
        d.ellipse((26, 42, 34, 50), fill=renk)
    elif ad == "mesaj":
        d.rounded_rectangle((12, 18, 84, 66), 14, outline=renk, width=w); L(30, 66, 30, 84, 50, 66)
    elif ad == "ara":
        d.ellipse((14, 14, 62, 62), outline=renk, width=w + 1); L(57, 57, 82, 82, ww=w + 3)
    _ikonlar[ad, renk, b] = r = C.CTkImage(im, size=(b, b))
    return r


class _Hafif:
    """Tek parçalı hızlı öğe. customtkinter'ın yazı ve kutuları 2-3 pencere parçasından oluşuyor; yüzlerce satırda
    sayfa geçişi yavaşlıyordu. Ekran ölçeğini (%125 vb.) ve ölçek değişmesini kendisi izler."""
    def _hazirla(self, uygula):
        self._oa_uygula = uygula
        C.ScalingTracker.add_widget(self._oa_olcek, self)
        self._oa_o = C.ScalingTracker.get_widget_scaling(self)
        uygula(self._oa_o)

    def _oa_olcek(self, o, _pencere=None):
        self._oa_o = o
        self._oa_uygula(o)

    def destroy(self):
        try:
            C.ScalingTracker.remove_widget(self._oa_olcek, self)
        except Exception:
            pass
        super().destroy()

    def _bosluk(self, a):
        for k in ("padx", "pady"):
            if k in a:
                v = a[k]
                a[k] = tuple(round(x * self._oa_o) for x in v) if isinstance(v, tuple) else round(v * self._oa_o)
        return a

    def pack(self, **a):
        super().pack(**self._bosluk(a))

    def grid(self, **a):
        super().grid(**self._bosluk(a))

    grid_configure = grid


def zemin(u):
    """Bir öğenin arka plan rengi (içine konan hafif öğeler aynı renkte olsun)."""
    try:
        r = u.cget("fg_color")
        if isinstance(r, str) and r != "transparent":
            return r
        return zemin(u.master)
    except Exception:
        return u.cget("bg")


class Satir(_Hafif, tk.Frame):
    def __init__(self, u, renk=None, height=0, width=0):
        tk.Frame.__init__(self, u, bg=renk or zemin(u), bd=0, highlightthickness=0)
        self._hazirla(lambda o: self.configure(height=round(height * o), width=round(width * o)) if height or width else None)


_koseler = {}


def _kose(r, ic, kenar, dis):
    """Yuvarlak köşe resimleri: sol üst, sağ üst, sol alt, sağ alt."""
    k = (r, ic, kenar, dis)
    if k not in _koseler:
        n = 8
        b = Image.new("RGB", (r * 2 * n, r * 2 * n), dis)
        ImageDraw.Draw(b).ellipse((0, 0, r * 2 * n - 1, r * 2 * n - 1), fill=ic, outline=kenar, width=n)
        b = b.resize((r * 2, r * 2), Image.LANCZOS)
        _koseler[k] = [ImageTk.PhotoImage(b.crop(x)) for x in
                       ((0, 0, r, r), (r, 0, r * 2, r), (0, r, r, r * 2), (r, r, r * 2, r * 2))]
    return _koseler[k]


class Kart(_Hafif, tk.Frame):
    """Yuvarlak köşeli kutu: düz çerçeve + 4 küçük köşe resmi. Boyu değişince yeniden çizilmesi gerekmez."""
    def __init__(self, u, renk=KART, kenar=CIZ, r=12, width=0, height=0):
        tk.Frame.__init__(self, u, bg=renk, bd=0, highlightthickness=1)
        self._oa_k = [tk.Label(self, bd=0, padx=0, pady=0, highlightthickness=0, bg=renk) for _ in range(4)]
        for i, e in enumerate(self._oa_k):
            e.place(relx=i % 2, rely=i // 2, anchor=("nw", "ne", "sw", "se")[i], bordermode="outside")
        self._oa_dis, self._oa_ic, self._oa_r = zemin(u), renk, r

        def uygula(o):
            if width or height:
                self.configure(width=round(width * o), height=round(height * o))
            self.kenar(kenar)
        self._hazirla(uygula)

    def kenar(self, renk):
        if renk != getattr(self, "_oa_kenar", None) or getattr(self, "_oa_ko", 0) != self._oa_o:
            self._oa_kenar, self._oa_ko = renk, self._oa_o
            self.configure(highlightbackground=renk, highlightcolor=renk)
            for e, im in zip(self._oa_k, _kose(max(3, round(self._oa_r * self._oa_o)), self._oa_ic, renk, self._oa_dis)):
                e.configure(image=im)


def bos(u, height=0):
    return Satir(u, height=height)


class Etiket(_Hafif, tk.Label):
    """Yazı. width / height verilirse piksel cinsindendir (boş resim sayesinde)."""
    def __init__(self, u, t="", b=13, w="normal", r=YAZ, sar=0, renk=None, width=0, height=0, anchor="w", justify="left", **a):
        if width or height:
            if u.tk not in _bos_resim:
                _bos_resim[u.tk] = tk.PhotoImage(master=u, width=1, height=1)
            a.update(image=_bos_resim[u.tk], compound="center")
        tk.Label.__init__(self, u, text=t, fg=r, bg=renk or zemin(u), bd=0, padx=0, pady=0, highlightthickness=0,
                          anchor=anchor, justify=justify, **a)

        def uygula(o):
            self.configure(font=(F, -round(b * o), w), wraplength=round(sar * o))
            if width or height:
                self.configure(width=round(width * o), height=round(height * o))
        self._hazirla(uygula)

    def configure(self, cnf=None, **a):
        if "text_color" in a:
            a["fg"] = a.pop("text_color")
        return super().configure(cnf, **a)


_bos_resim = {}


def yazi(u, t="", b=13, w="normal", r=YAZ, wraplength=0, **a):
    return Etiket(u, t, b, w, r, sar=wraplength, **a)


class Cubuk(_Hafif, tk.Frame):
    """Yuvarlak uçlu doluluk çubuğu; boyu değişince yeniden çizilmesi gerekmez."""
    def __init__(self, u, height=9, zemin_r=IC, width=0):
        self._oa_dis, self._oa_zemin, self._oa_h = zemin(u), zemin_r, height
        tk.Frame.__init__(self, u, bg=zemin_r, bd=0, highlightthickness=0)
        self.dolu = tk.Frame(self, bd=0, highlightthickness=0)
        self._oa_uc = [tk.Label(x, bd=0, padx=0, pady=0, highlightthickness=0) for x in (self, self, self.dolu, self.dolu)]
        self._oa_v, self._oa_renk = 0.0, KIR
        for i, e in enumerate(self._oa_uc):
            e.place(relx=i % 2, y=0, anchor="ne" if i % 2 else "nw")
        self.dolu.lift()

        def uygula(o):
            self.configure(height=round(height * o), width=round(width * o))
            self._ciz()
        self._hazirla(uygula)

    def _ciz(self):
        r = max(3, round(self._oa_h * self._oa_o))
        self.dolu.configure(bg=self._oa_renk)
        ust = _uclar(r, self._oa_zemin, self._oa_dis), _uclar(r, self._oa_renk, self._oa_dis)[:1] + _uclar(r, self._oa_renk, self._oa_zemin)[1:]
        for e, im in zip(self._oa_uc, ust[0] + ust[1]):
            e.configure(image=im)

    def ayarla(self, v, renk):
        if renk != self._oa_renk:
            self._oa_renk = renk
            self._ciz()
        if abs(v - self._oa_v) > 0.004 or (v > 0.004) != (self._oa_v > 0.004):
            self._oa_v = v
            if v > 0.004:
                self.dolu.place(x=0, y=0, relheight=1, relwidth=max(v, 0.03))
            else:
                self.dolu.place_forget()


def _uclar(r, ic, dis):
    """Çubuğun yuvarlak sol ve sağ ucu."""
    k = ("uc", r, ic, dis)
    if k not in _koseler:
        n = 8
        b = Image.new("RGB", (r * n, r * n), dis)          # r: çubuğun yüksekliği (tam piksel)
        ImageDraw.Draw(b).ellipse((0, 0, r * n - 1, r * n - 1), fill=ic)
        b = b.resize((r, r), Image.LANCZOS)
        _koseler[k] = [ImageTk.PhotoImage(b.crop(x)) for x in ((0, 0, r // 2, r), (r - r // 2, 0, r, r))]
    return _koseler[k]


class Kaydir(tk.Frame):
    """Kaydırılabilir sayfa: içerik `ic` çerçevesinde, sağda ince çubuk."""
    def __init__(self, u):
        super().__init__(u, bg=BG)
        o = C.ScalingTracker.get_widget_scaling(self)
        self.tuval = tk.Canvas(self, bg=BG, highlightthickness=0, bd=0, yscrollincrement=1)
        self.yol = tk.Frame(self, bg=BG, width=round(8 * o))
        self.cubuk = tk.Frame(self.yol, bg=CIZ, cursor="arrow")
        self.yol.pack(side="right", fill="y", padx=(round(4 * o), 0), pady=round(4 * o))
        self.tuval.pack(side="left", fill="both", expand=True)
        self.ic = Satir(self.tuval, BG)
        self.no = self.tuval.create_window(0, 0, window=self.ic, anchor="nw")
        self.tuval.configure(yscrollcommand=self._yer)
        self.tuval.bind("<Configure>", lambda e: self.tuval.itemconfigure(self.no, width=e.width))
        self.ic.bind("<Configure>", lambda e: self.tuval.configure(scrollregion=(0, 0, e.width, e.height)))
        self.cubuk.bind("<Button-1>", lambda e: setattr(self, "_tut", e.y))
        self.cubuk.bind("<B1-Motion>", self._surukle)
        self.yol.bind("<Button-1>", lambda e: self.kay(-1 if e.y < self.cubuk.winfo_y() else 1, 0.8))

    def _yer(self, a, b):
        a, b = float(a), float(b)
        if (a, b) == getattr(self, "_ab", None):
            return
        self._ab = (a, b)
        if a <= 0 and b >= 1:
            self.cubuk.place_forget()
        else:
            self.cubuk.place(x=0, relwidth=1, rely=a, relheight=max(0.05, b - a))

    def _surukle(self, e):
        self.tuval.yview_moveto((self.cubuk.winfo_y() + e.y - self._tut) / max(1, self.yol.winfo_height()))

    def kay(self, yon, oran_=0.12):
        if self.ic.winfo_reqheight() > self.tuval.winfo_height():
            self.tuval.yview_scroll(int(yon * oran_ * self.tuval.winfo_height()), "units")


def kart(u, baslik=None, sag=None):
    """(kart, sağ üst yazı etiketi)"""
    f = Kart(u)
    e = None
    if baslik:
        h = bos(f)
        h.pack(fill="x", padx=14, pady=(10, 4))
        yazi(h, baslik, 14, "bold", height=22).pack(side="left")
        if sag is not None:
            e = yazi(h, sag, 12, r=SOL, height=22)
            e.pack(side="right")
    return f, e


def koy(w, **a):
    """Yalnızca değişen özelliği uygular (her yenilemede boşuna çizim olmasın)."""
    son = w.__dict__.setdefault("_oa_son", {})
    d = {k: v for k, v in a.items() if son.get(k) != v}
    if d:
        son.update(d)
        w.configure(**d)


def oran(p, v, renk):
    p.ayarla(max(0.0, min(1.0, v)), renk)


class Metin(tk.StringVar):
    """Eski penceredeki etiketler gibi .config(text=...) ile de yazılabilen değişken."""
    def config(self, text=None, **_):
        if text is not None and text != self.get():
            self.set(text)


class Oge:
    """Bir ayar satırı: hem kendi sayfasında hem arama sonuçlarında aynı değişkenle gösterilir."""
    def __init__(self, sayfa, grup, ad, tur, v, acik="", ara="", v2=None, sec=None):
        self.sayfa, self.grup, self.ad, self.tur, self.v, self.acik = sayfa, grup, ad, tur, v, acik
        self.v2, self.sec = v2, sec
        self.ad_s = sade(ad)
        self.hepsi = sade(" ".join((ad, grup, sayfa, acik, ara)))


def ac(ana, bot, kalan):
    """ana: oto_atak modülü. Yeni pencereyi kurar ve döndürür."""

    class YeniPencere(ana.Pencere):
        yeni = True

        def __init__(self):
            C.set_appearance_mode("dark")
            self.bot, self.kalan = bot, kalan
            a = bot.ayar
            # bu iki özellik yeni pencerede yok: eskiden açık kaldıysa görünmeden çalışmasın
            a["hareket_aktif"] = a["toplama_aktif"] = False
            self.kok = C.CTk(fg_color=BG)
            self.kok.title(ana.KOPYA_AD + "  v" + ana.SURUM)
            self.kok.attributes("-topmost", bool(a.get("hep_ustte", True)))
            self.alanlar, self.ogeler, self.sayfa_kutu, self.menu = [], [], {}, {}
            self._mesaj_sayi = 0
            self._acik_bildirim = []
            self._tp, self._tp_t = [], 0.0
            self._zmax = {}
            self._ustte_t = self._tur = 0
            self._hesaplar = {}
            self._ara_is = self.sonuc = None
            self._hata_son = self.sayfa = ""
            self.kucuk = False
            self._ogeleri_kur(a)
            self.takip = ana.BossTakip(bot, sessiz=ana.IKINCI)
            self._cerceve()
            self._kucuk_kur()
            self.git("Ana panel")
            self.kok.protocol("WM_DELETE_WINDOW", self.cikis)
            self._boyutla(bool(a.get("kucuk_pencere")))
            self.kok.bind("<Control-k>", lambda _e: self._ara_odak())
            self.kok.bind("<Control-K>", lambda _e: self._ara_odak())
            self.kok.bind("<Escape>", lambda _e: self._ara_temizle())
            self._gunluk_yenile()
            self._boss_yenile()
            # pencerenin boy olayı, içindeki her parça için de çalışıyordu: yalnızca pencerenin kendisi için çalışsın
            betik = self.kok.tk.call("bind", ".", "<Configure>")
            self.kok.tk.call("bind", ".", "<Configure>", 'if {"%W" eq "."} {\n' + str(betik) + "\n}")
            for t in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
                self.kok.bind_all(t, self._teker)
            self.kok.after(600, self._hazirla_sirada)

        # ---------------------------------------------------------------- ayar listesi
        def _ekle(self, sayfa, grup, ad, tur, kaynak, k, acik="", ara="", sec=None):
            if tur == "onay":
                v = tk.BooleanVar(value=bool(kaynak[k]))
            else:
                x = kaynak[k]
                v = tk.StringVar(value=("%g" % x) if isinstance(x, float) else str(x))
            self.alanlar.append((kaynak, k, v, "yazi" if tur == "secim" else tur))
            self.ogeler.append(Oge(sayfa, grup, ad, tur, v, acik, ara, sec=sec))
            return v

        def _ikili(self, sayfa, grup, ad, kaynak, ak, sk, acik="", ara=""):
            va = tk.BooleanVar(value=bool(kaynak[ak]))
            vs = tk.StringVar(value="%g" % float(kaynak[sk]))
            self.alanlar += [(kaynak, ak, va, "onay"), (kaynak, sk, vs, "sayi")]
            self.ogeler.append(Oge(sayfa, grup, ad, "ikili", va, acik, ara, v2=vs))

        def _ogeleri_kur(self, a):
            E = self._ekle
            self._v_mod = tk.StringVar(value=a.get("mod", "saldiri"))
            self.alanlar.append((a, "mod", self._v_mod, "yazi"))
            self._mod_v = {k: tk.BooleanVar(value=self._v_mod.get() == k) for k, _ad in MODLAR}
            self._v_mod.trace_add("write", lambda *_: [v.set(self._v_mod.get() == k) for k, v in self._mod_v.items()])

            def mod_ekle(sayfa, grup, ad, k, acik, ara=""):
                self.ogeler.append(Oge(sayfa, grup, ad, "mod", self._mod_v[k], acik, "aç başlat mod " + ara, sec=k))
            S = "Saldırı"
            g = "Hedef ve saldırı"
            self._ikili(S, g, "Hedef seç", a, "hedef_aktif", "hedef_aralik", "Kaç saniyede bir")
            self._ikili(S, g, "1 tuşu: saldırı", a, "atak_aktif", "atak_aralik", "Kaç saniyede bir")
            E(S, g, "Akıllı hedef", "onay", a, "akilli_hedef", "Hedef ölünce hemen yenisini seçer")
            E(S, g, "Oyunculara saldırma", "onay", a, "oyuncuya_saldirma", "Yalnızca canavarları hedef alır", "pvp")
            E(S, g, "Yalnızca boss'a vur", "onay", a, "sadece_boss", "Yan hesaplar için, zindan dışında hiç saldırmaz")
            g = "Beceriler"
            for b in a["beceriler"]:
                ej = b["tus"] == "8"
                self._ikili(S, g, "%s tuşu: %s" % (b["tus"], "Ejder Nefesi" if ej else "beceri"), b, "aktif", "bekleme",
                            "Bekleme süresi (sn)", "skill")
            g = "Tuş ayarları"
            E(S, g, "Hedef seçme tuşu", "tus", a, "hedef_tus")
            E(S, g, "Tuşlar arası gecikme (sn)", "sayi", a, "tus_arasi")
            E(S, g, "Beceriye fazladan basma sayısı", "sayi", a, "beceri_tekrar")
            g = "Güçlendirme (buff)"
            for i, gg in enumerate(a["guclendirmeler"], 1):
                self._ikili(S, g, "%d. güçlendirme" % i, gg, "aktif", "aralik_dk", "Kaç dakikada bir")
                E(S, g, "%d. güçlendirmenin tuşu" % i, "tus", gg, "tus", ara="buff")
            g = "İbreli hasar çubuğu"
            E(S, g, "Çubuk yeşildeyken bas", "onay", a, "ibre_aktif")
            E(S, g, "Çubuğu açan beceri", "tus", a, "ibre_beceri")
            E(S, g, "İkinci basış tuşu", "yazi", a, "ibre_tus", "Boş bırakırsan çubuğu açan beceri")

            S = "Zindanlar"
            g = "Girilecek zindanlar"
            mod_ekle(S, g, "Zindanları dön", "kule", "Aç, sonra Başlat'a bas. Seçili zindanlara sırayla girer", "kule")
            for (_z, ad, k, _h), acik in zip(KULELER, (
                    "Pazar Köyü, Azrail", "Pazar Köyü, Karademir", "Rün Sahili, Deryahan",
                    "Pazar Köyü, Yalazhan. Her giriş 1 anahtar", "Pazar Köyü, Ayazhan. Sv. 50, her giriş 1 anahtar")):
                a.setdefault(k, False)
                E(S, g, ad + (" Mağarası" if k == "kule_magara" else ""), "onay", a, k, acik, "kule azrail zindan")
            g = "Zindan ayarları"
            E(S, g, "Bitince köyde bekle, sırayla yeniden gir", "onay", a, "kule_yeniden")
            E(S, g, "Bitince kendiliğinden çık", "onay", a, "zindan_cik", "Saldırı modunda da çalışır")
            E(S, g, "Kor bulmacasını bu hesap çözsün", "onay", a, "kor_bulmaca", "Grupta tek hesapta açık olsun")
            E(S, g, "Bulmacadan önce canavarları kes", "onay", a, "kule_once_kes", "Kadim Kule bulmaca katlarında")
            E(S, g, "En çok kaç dakika kessin", "sayi", a, "kule_kes_dk", "Kat süresi 5 dakika")
            E(S, g, "Grup liderinin peşinden git", "onay", a, "lider_takip", "Yalnızca boss'a vur açıkken çalışır")
            g = "Boss saldırıları"
            E(S, g, "Zindanda boss saldırılarından kaç", "onay", a, "kacis", "Yerdeki uyarı işaretlerinden çıkar", "kırmızı alan dodge")
            E(S, g, "Zindan dışında da bosslardan kaç", "onay", a, "kacis_dis", "Harita bossları ve Dünya Boss'u", "dodge")

            S = "Ek özellikler"
            g = "Krallık Savaşı molası"
            E(S, g, "Mola açık", "onay", a, "savas_mola", "Liyakat düşmesin diye savaştan önce oyundan çıkar", "savaş liyakat hesap çıkış")
            E(S, g, "Oyundan çıkış saati", "saat", a, "mola_cik", "Türkiye saati, 21:30'dan önce olmalı", "savaş")
            E(S, g, "Geri giriş saati", "saat", a, "mola_gir", "Türkiye saati", "savaş")
            g = "Hızlı sat"
            E(S, g, "Çantayı kendiliğinden boşalt", "onay", a, "hizli_sat", "Kilitli, artılı, taşlı, evrimli ve 4+ efsunlu satılmaz", "satış eşya item")
            self._sat_v = {}
            for k, ad in (("white", "Beyaz"), ("blue", "Mavi"), ("orange", "Turuncu"), ("crimson", "Kızıl")):
                self._sat_v[k] = v = tk.BooleanVar(value=k in a.get("hizli_sat_r", []))
                self.ogeler.append(Oge(S, g, ad + " eşyaları sat", "satis", v, ara="hızlı satış item"))
            E(S, g, "Kaç dakikada bir", "sayi", a, "hizli_sat_dk")
            g = "Can iksiri"
            E(S, g, "Otomatik iksir", "onay", a, "iksir_aktif", ara="pot can")
            E(S, g, "İksir tuşu", "tus", a, "iksir_tus")
            E(S, g, "Can yüzde kaçın altına inince", "sayi", a, "iksir_yuzde")
            E(S, g, "İki iksir arası en az (sn)", "sayi", a, "iksir_bekleme")
            g = "Ölüm ve kontrol"
            E(S, g, "Ölünce yeniden doğ ve devam et", "onay", a, "olunce_diril", ara="diril")
            E(S, g, "Nerede doğsun", "secim", a, "dirilis_yer", "Zindanda her zaman burada doğar", "diril şehir köy",
              sec=[("burada", "Burada"), ("sehir", "Şehirde")])
            E(S, g, "Bot kontrolünde bekle ve ses çal", "onay", a, "uyari_aktif", "Ölümü de bununla fark eder", "doğrulama kod")
            E(S, g, "Kontrol gelince oyunu öne getir", "onay", a, "kontrolde_one_getir", ara="bot kontrolü")
            g = "Telefona bildirim"
            self._v_konu = E(S, g, "Kanal adı", "kanal", a, "telefon_konu", "Telefonda ntfy uygulamasında bu ada abone ol. Kimseyle paylaşma.", "ntfy")
            self.konu_durum = Metin(value="")
            self.ogeler.append(Oge(S, g, "Bildirim durumu", "metin", self.konu_durum))
            E(S, g, "Bot kontrolü çıkınca bildir", "onay", a, "telefon_kontrol", ara="ntfy telefon")
            E(S, g, "Bot kontrolü yaklaşınca bildir", "onay", a, "telefon_yakin", "Yaklaşık 52. dakikada", "ntfy telefon")
            E(S, g, "Program durunca bildir", "onay", a, "telefon_dur", "Ölüm ya da bağlantı kopması", "ntfy telefon")
            g = "Genel"
            E(S, g, "Pencere hep en üstte kalsın", "onay", a, "hep_ustte")
            E(S, g, "Şu kadar dakika sonra dur", "sayi", a, "dur_dk", "0 yazarsan kapalı", "süre zamanlayıcı")
            E(S, g, "Arka planda çalış", "onay", a, "arka_plan", "Oyun tarayıcıda açıkken")
            E(S, g, "Oyun sekmesi", "yazi", a, "sekme_ara", "Adresten bir kelime, genelde boş kalır")

            if not ana.IKINCI:
                S, g = "Bosslar", "Boss uyarıları"
                E(S, g, "Boss doğmadan önce uyar", "onay", a, "boss_uyari", "Ses çalar ve uyarı penceresi açar", "haber")
                E(S, g, "İlk uyarı kaç dakika önce", "sayi", a, "boss_uyari_dk", ara="boss")
                E(S, g, "Son uyarı kaç saniye önce", "sayi", a, "boss_uyari_sn", "0 yazarsan kapalı", "boss")
                E(S, g, "Yakamoz Mağarası açılınca uyar", "onay", a, "zindan_uyari")
                E(S, g, "Ejder Kulesi açılınca uyar", "onay", a, "ejder_uyari")

            S = "Balık ve bahçe"
            mod_ekle(S, "Balık tutma", "Balık tut", "balik", "Aç, sonra Başlat'a bas. Şelale Gölü'nde suya yakın dur, oltan olsun, binekten in", "olta")
            E(S, "Balık tutma", "Olta atışları arası (sn)", "sayi", a, "balik_ara")
            self.balik_etiket = Metin(value="")
            self.ogeler.append(Oge(S, "Balık tutma", "Tutulan balıklar", "metin", self.balik_etiket))
            sir = a.setdefault("bahce_siralar", [True] * 4)
            mod_ekle(S, "Şifa Bahçesi", "Bitki topla", "bahce", "Aç, sonra Başlat'a bas. Pazar Köyü'ndeki bahçede dur, orağın olsun", "bahçe ot")
            for i in range(4):
                E(S, "Şifa Bahçesi", "%d. sırayı topla" % (i + 1), "onay", sir, i,
                  ara="bahçe ot bitki")
            self.bahce_etiket = Metin(value="")
            self.ogeler.append(Oge(S, "Şifa Bahçesi", "Toplanan bitkiler", "metin", self.bahce_etiket))
            self.okey_yazi, self.okey_etiket = Metin(value="Oyna"), Metin(value="")
            self.ogeler.append(Oge(S, "Yılbaşı Okeyi", "Okey oyna", "okey", self.okey_yazi, "Her oyun 1 Okey Kartı Seti harcar, setler bitene kadar oynar"))
            self.ogeler.append(Oge(S, "Yılbaşı Okeyi", "Okey durumu", "metin", self.okey_etiket))

            self.kule_etiket = Metin(value="")
            self.ogeler.append(Oge("Zindanlar", "Zindan ayarları", "Bu oturumda", "metin", self.kule_etiket))
            self.ogeler.append(Oge("Ana panel", "Başlayınca", "Başlat'a basınca ne yapsın", "secim", self._v_mod,
                                   ara="mod saldırı zindan balık bahçe kule", sec=MODLAR))

        # ---------------------------------------------------------------- satır çizimi
        def _kutu(self, u, v, gen=70, **a):
            e = C.CTkEntry(u, textvariable=v, width=gen, height=28, font=(F, 13), fg_color=IC, border_color=CIZ,
                           border_width=1, text_color=YAZ, justify="center", **a)
            e.bind("<FocusOut>", lambda _e: self.uygula())
            e.bind("<Return>", lambda _e: self.uygula())
            return e

        def _anahtar(self, u, v, komut=None):
            return C.CTkSwitch(u, text="", width=42, variable=v, command=komut or self.uygula, progress_color=KOR,
                               button_color="#ffffff", button_hover_color="#ffffff", fg_color="#3a3f4d")

        def _dugme(self, u, t, komut, gen=60, **a):
            a.setdefault("fg_color", CIZ)
            a.setdefault("hover_color", "#363b4b")
            a.setdefault("text_color", YAZ)
            a.setdefault("font", (F, 12))
            return C.CTkButton(u, text=t, width=gen, height=28, corner_radius=8, command=komut, **a)

        def _secim(self, u, v, sec):
            """Yan yana düğmeler; aynı değişkeni gösteren bütün kopyalar birlikte değişir."""
            sec = [(k, "  %s  " % b) for k, b in sec]
            ad = dict(sec)
            ters = {b: k for k, b in sec}

            def sectir(x):
                v.set(ters[x])
                self.uygula()
            s = C.CTkSegmentedButton(u, values=[b for _k, b in sec], command=sectir, font=(F, 12), height=30,
                                     fg_color=IC, unselected_color=IC, unselected_hover_color=CIZ,
                                     selected_color=KOR, selected_hover_color=KOR, text_color=YAZ)
            s.set(ad.get(v.get(), sec[0][1]))
            iz = v.trace_add("write", lambda *_: s.set(ad.get(v.get(), sec[0][1])))
            tk.Misc.bind(s, "<Destroy>", lambda _e: self._iz_sil(v, iz))
            return s

        @staticmethod
        def _iz_sil(v, iz):
            try:
                v.trace_remove("write", iz)
            except Exception:
                pass

        def _mod_sec(self, k, ac_):
            """Balık / bahçe / zindan düğmesi: aynı anda yalnızca biri açık olur, kapatınca saldırıya döner."""
            self._v_mod.set(k if ac_ else "saldiri")
            self.uygula()

        def _satir_ciz(self, u, o, aranan="", yer=False):
            f = Satir(u)
            f.pack(fill="x", padx=14, pady=3)
            if o.tur == "metin":
                e = Etiket(f, "", 12, r=SOL, sar=330, textvariable=o.v)
                e.pack(side="left", fill="x")
                return
            if o.tur == "kanal":
                sag = Satir(f)
                sag.pack(side="bottom", fill="x", pady=(4, 0))
                self._dugme(sag, "Dene", self._konu_dene, 50).pack(side="right", padx=(6, 0))
                self._dugme(sag, "Yeni", self._konu_yeni, 50).pack(side="right", padx=(6, 0))
                self._kutu(sag, o.v, 120).pack(side="left", fill="x", expand=True)
            elif o.tur == "onay":
                self._anahtar(f, o.v).pack(side="right")
            elif o.tur == "mod":
                self._anahtar(f, o.v, lambda: self._mod_sec(o.sec, o.v.get())).pack(side="right")
            elif o.tur == "satis":
                self._anahtar(f, o.v, self._sat_degisti).pack(side="right")
            elif o.tur == "ikili":
                self._anahtar(f, o.v).pack(side="right")
                self._kutu(f, o.v2, 62).pack(side="right", padx=(0, 10))
            elif o.tur == "secim":
                self._secim(f, o.v, o.sec).pack(side="right")
            elif o.tur == "okey":
                C.CTkButton(f, textvariable=o.v, width=80, height=28, corner_radius=8, command=self.okey_degistir, font=(F, 12),
                            fg_color=CIZ, hover_color="#363b4b", text_color=YAZ).pack(side="right")
            else:
                self._kutu(f, o.v, 130 if o.tur == "yazi" else 70).pack(side="right")
            sol = Satir(f)
            sol.pack(side="left", fill="x", expand=True)
            i = o.ad_s.find(aranan) if aranan else -1
            if i >= 0:
                h = Satir(sol)
                h.pack(anchor="w")
                n = i + len(aranan)
                for t, vur in ((o.ad[:i], 0), (o.ad[i:n], 1), (o.ad[n:], 0)):
                    if t:
                        Etiket(h, t, 13, "bold" if vur else "normal", KOR if vur else YAZ).pack(side="left")
            else:
                Etiket(sol, o.ad, 13).pack(anchor="w")
            alt = o.acik
            if yer:
                alt = o.sayfa + ((" · " + o.acik) if o.acik else "")
            if alt:
                e = Etiket(sol, alt, 11, r=SOL, sar=480 if yer else 260)
                e.pack(anchor="w")

                def sigdir(ev):                      # açıklama, sağdaki düğmenin altında kalmasın
                    if ev.width > 60:
                        if "_oa_tam" not in e.__dict__:
                            e._oa_tam = tkfont.Font(font=e.cget("font")).measure(alt) + 4
                        w_ = 0 if ev.width >= e._oa_tam else ev.width - 6
                        if e.__dict__.get("_oa_en") != w_:
                            e._oa_en = w_
                            e.configure(wraplength=w_)
                sol.bind("<Configure>", sigdir)

        def _gruplar(self, ogeler):
            g = {}
            for o in ogeler:
                g.setdefault(o.grup, []).append(o)
            return g

        # ---------------------------------------------------------------- çerçeve
        def _cerceve(self):
            self.buyuk = bos(self.kok)
            yan = Satir(self.buyuk, YAN, width=176)
            yan.pack(side="left", fill="y")
            yan.pack_propagate(False)
            yazi(yan, "Oto Atak", 21, "bold").pack(anchor="w", padx=18, pady=(18, 0))
            yazi(yan, "%d. hesap  ·  v%s" % (ana.KOPYA, ana.SURUM), 11, r=SOL, height=16).pack(anchor="w", padx=18, pady=(0, 14))
            for ad, i in SAYFALAR:
                b = C.CTkButton(yan, text="  " + ad, image=ikon(i, SOL), anchor="w", height=38, corner_radius=9, font=(F, 13),
                                fg_color="transparent", hover_color="#1a1d26", text_color="#b9bfcd", command=lambda ad=ad: self.git(ad))
                b.pack(fill="x", padx=10, pady=2)
                self.menu[ad] = (b, i)
            self._dugme(yan, "Küçük pencere", lambda: self._boyutla(True), fg_color=KART).pack(side="bottom", fill="x", padx=12, pady=(8, 14))
            if kalan is not None:
                t = "E-pin: %d gün kaldı" % int(kalan) if kalan >= 1 else "E-pin: bugün bitiyor"
                yazi(yan, t, 11, r=SOL, height=16).pack(side="bottom")
            sag = bos(self.buyuk)
            sag.pack(side="left", fill="both", expand=True, padx=16, pady=14)
            ust = bos(sag)
            ust.pack(fill="x", pady=(0, 10))
            self.basla = C.CTkButton(ust, text="", width=130, height=42, corner_radius=10, font=(F, 14, "bold"), command=self.degistir)
            self.basla.pack(side="right")
            d = Kart(ust, r=10, height=42, width=236)
            d.pack(side="right", padx=10)
            d.pack_propagate(False)
            self.nokta = yazi(d, "●", 15, r=SOL)
            self.nokta.pack(side="left", padx=(12, 6))
            self.hap = yazi(d, "", 12, "bold", anchor="w")
            self.hap.pack(side="left")
            s = Kart(ust, r=10, height=42)
            s.pack(side="left", fill="x", expand=True)
            s.pack_propagate(False)
            C.CTkLabel(s, text="", image=ikon("ara", SOL, 17)).pack(side="left", padx=(13, 4))
            self.ara_ipucu = yazi(s, "Ctrl+K", 11, r=SOL)
            self.ara_ipucu.pack(side="right", padx=12)
            o = C.ScalingTracker.get_widget_scaling(s)
            self.ara_v = tk.StringVar()
            self.ara = tk.Entry(s, textvariable=self.ara_v, bd=0, highlightthickness=0, relief="flat", bg=KART, fg=YAZ, insertbackground=YAZ,
                                selectbackground="#4a3322", selectforeground=YAZ, font=(F, -round(14 * o)), width=5)
            self.ara.pack(side="left", fill="x", expand=True)
            ip = yazi(s, "Özellik ara: mola, iksir, boss…", 14, r=SOL)
            ip.bind("<Button-1>", lambda _e: self.ara.focus_set())

            def ipucu(*_):
                if self.ara_v.get():
                    ip.place_forget()
                else:
                    ip.place(in_=self.ara, x=2, rely=0.5, anchor="w", relwidth=1)
            self.ara_v.trace_add("write", ipucu)
            ipucu()
            self.ara.bind("<KeyRelease>", self._ara_yazildi)
            self.ara.bind("<FocusIn>", lambda _e: s.kenar(KOR), add="+")
            self.ara.bind("<FocusOut>", lambda _e: s.kenar(CIZ), add="+")
            self.hata = yazi(sag, "", 12, r=KIR, anchor="w", justify="left", wraplength=780, height=18)
            self.govde = bos(sag)
            self.govde.pack(fill="both", expand=True)
            self.govde.pack_propagate(False)
            self._boy_is, self._cekiliyor, self._gb, self._pb, self._boy_t = None, False, (0, 0), (0, 0), 0.0
            self._boy_sira, self._son_diz = 0.0, None
            self._olcum = {"ara": [], "diz": [], "bas": 0.0, "is": 0.0}
            tk.Misc.bind(self.govde, "<Configure>", self._govde_boyu, add="+")
            tk.Misc.bind(self.kok, "<Configure>", self._pencere_boyu, add="+")

        def _teker(self, e):
            f = self.sonuc or self.sayfa_kutu.get(self.sayfa)
            if isinstance(f, Kaydir) and str(e.widget).startswith(str(f)):
                f.kay(-1 if e.num == 4 or getattr(e, "delta", 0) > 0 else 1)

        def _kaydir(self):
            return Kaydir(self.govde)

        def _sayfa(self, ad):
            """Sayfayı (yoksa) kurar. Bütün sayfalar üst üste durur; geçişte yalnızca öne alınır."""
            f = self.sayfa_kutu.get(ad)
            if f is None:
                k = {"Ana panel": self._ana_kur, "Bosslar": self._boss_kur, "Mesajlar": self._mesaj_kur}.get(ad)
                f = self.sayfa_kutu[ad] = k() if k else self._ayar_kur(ad)
                self._yerlestir(f)
                if self.sayfa and ad != self.sayfa:
                    self._one_al(self.sonuc or self.sayfa_kutu[self.sayfa])      # arkada hazırlanan öne geçmesin
            return f

        @staticmethod
        def _kab(f):
            return f

        def _yerlestir(self, f):
            """Sayfayı gövdenin şimdiki boyuna getirir (boyu zaten doğruysa dokunmaz)."""
            en, boy = self._gb
            if en < 50 or f.__dict__.get("_oa_boy") == (en, boy):
                return
            f._oa_boy = (en, boy)
            sut = getattr(f, "_oa_sut", None)
            if sut:                                  # dar pencerede iki sütun alt alta gelir
                dar = en < 700 * C.ScalingTracker.get_widget_scaling(f)
                if f.__dict__.get("_oa_dar") != dar:
                    f._oa_dar = dar
                    f.ic.columnconfigure(1, weight=0 if dar else 1, uniform="" if dar else "k")
                    f.ic.columnconfigure(0, uniform="" if dar else "k")
                    sut[1].grid_configure(row=1 if dar else 0, column=0 if dar else 1, padx=(0, 4) if dar else (5, 4))
            tk.Place.place_configure(self._kab(f), x=0, y=0, width=en, height=boy)

        def _one_al(self, f):
            self._yerlestir(f)
            tk.Misc.tkraise(self._kab(f))

        def _govde_boyu(self, e):
            self._gb = (e.width, e.height)
            f = self.sonuc or self.sayfa_kutu.get(self.sayfa)
            if f is not None:
                self._yerlestir(f)                   # arkadaki sayfalar öne gelince dizilir

        def _pencere_boyu(self, e):
            """İçerik pencereyi canlı izler; çizim yetişemezse aradaki adımlar atlanır, son boy hep uygulanır."""
            if e.widget is not self.kok or self.kucuk or (e.width, e.height) == self._pb:
                return
            onceki = self._boy_t
            self._pb, self._boy_t = (e.width, e.height), time.monotonic()
            if self._cekiliyor:
                self._olcum["ara"].append(self._boy_t - onceki)
            else:
                self._cekiliyor = True
                self._olcum = {"ara": [], "diz": [], "bas": self._boy_t, "is": time.thread_time()}
                on = self.sonuc or self.sayfa_kutu.get(self.sayfa)
                for f in self.sayfa_kutu.values():            # arkadaki sayfalar yük olmasın
                    if f is not on:
                        tk.Place.place_forget(self._kab(f))
                        f._oa_boy = None
            if self._boy_t >= self._boy_sira:
                self._boy_diz()
            if self._boy_is is None:
                self._boy_is = self.kok.after(15, self._boy_uygula)

        def _boy_diz(self):
            if self.kucuk or self._son_diz == self._pb:
                return
            t = time.monotonic()
            self._son_diz = self._pb
            tk.Place.place_configure(self.buyuk, x=0, y=0, width=self._pb[0], height=self._pb[1])
            self.kok.update_idletasks()
            b = time.monotonic()
            self._olcum["diz"].append(b - t)
            self._boy_sira = b + min(0.12, (b - t) * 0.7)     # çizim ne kadar sürdüyse o kadar ara ver

        def _boy_uygula(self):
            self._boy_is = None
            simdi = time.monotonic()
            if simdi >= self._boy_sira:
                self._boy_diz()
            if self._son_diz != self._pb or simdi - self._boy_t < 0.3:
                self._boy_is = self.kok.after(15, self._boy_uygula)
            else:
                self._cekiliyor = False
                self._olcum_yaz()

        def _olcum_yaz(self):
            """Kenardan çekme bitince tek satırlık ölçüm: takılmanın sebebi bizim çizimimiz mi, bilgisayarın yükü mü."""
            o, ara = self._olcum, self._olcum["ara"]
            if len(ara) < 8 or not o["diz"]:
                return
            sure = max(0.001, self._boy_t - o["bas"])
            bot.log("Boyut ölçümü (%s): %d adım, %.1f sn · dizme ort %d / en çok %d ms · adım arası ort %d / en çok %d ms · işlemci %%%d · %dx%d" % (
                self.sayfa, len(ara), sure, 1000 * sum(o["diz"]) / len(o["diz"]), 1000 * max(o["diz"]),
                1000 * sum(ara) / len(ara), 1000 * max(ara), min(100, 100 * (time.thread_time() - o["is"]) / sure), *self._pb))

        def _hazirla_sirada(self):
            """Açılıştan sonra sayfaları birer birer arkada hazırlar: ilk tıklamada da beklenmesin."""
            for ad, _i in SAYFALAR:
                if ad not in self.sayfa_kutu:
                    self._sayfa(ad)
                    self.kok.after(250, self._hazirla_sirada)
                    return

        def git(self, ad):
            self.uygula()
            if self.ara.get():
                self.ara.delete(0, "end")
            self._sonuc_kapat()
            f = self._sayfa(ad)
            self.sayfa = ad
            self._one_al(f)
            for x, (b, i) in self.menu.items():
                s = x == ad
                koy(b, fg_color="#2a1c12" if s else "transparent", text_color=KOR if s else "#b9bfcd", image=ikon(i, KOR if s else SOL),
                    font=(F, 13, "bold" if s else "normal"))
            self.kok.focus_set()                     # yazılan kutudan çıkılınca ayar kaydedilir
            if ad in ("Ana panel", "Mesajlar"):
                self._tazele_buyuk(self._durum(), self._hata_son)
            elif ad == "Bosslar":
                self._boss_doldur()

        def _ayar_kur(self, ad):
            """Ayar sayfası: gruplar iki sütunda kartlar halinde (kısa olan sütuna eklenir)."""
            dis = self._kaydir()
            f = dis.ic
            f.columnconfigure((0, 1), weight=1, uniform="k")
            sut = [bos(f), bos(f)]
            for i, s in enumerate(sut):
                s.grid(row=0, column=i, sticky="new", padx=(0, 5) if i == 0 else (5, 4))
            dis._oa_sut = sut
            boy = [0, 0]
            for g, og in self._gruplar(o for o in self.ogeler if o.sayfa == ad).items():
                i = 0 if boy[0] <= boy[1] else 1
                k, _ = kart(sut[i], g)
                k.pack(fill="x", pady=(0, 10))
                for o in og:
                    self._satir_ciz(k, o)
                bos(k, height=8).pack()
                boy[i] += 60 + sum(44 if o.acik else 34 for o in og)
            return dis

        # ---------------------------------------------------------------- arama
        def _ara_odak(self):
            if self.kucuk:
                self._boyutla(False)
            self.ara.focus_set()
            return "break"

        def _ara_temizle(self):
            if self.ara.get():
                self.ara.delete(0, "end")
                self._sonuc_goster()
            self.kok.focus_set()

        def _ara_yazildi(self, _e=None):
            if self._ara_is:
                self.kok.after_cancel(self._ara_is)
            self._ara_is = self.kok.after(180, self._sonuc_goster)

        def _sonuc_kapat(self):
            f = getattr(self, "sonuc", None)
            if f is not None:
                f.destroy()
                self.sonuc = None
            koy(self.ara_ipucu, text="Ctrl+K")

        def bul(self, metin):
            """Bütün kelimeleri geçen ayarlar; adında geçenler önce."""
            kel = sade(metin).split()
            if not kel:
                return []
            r = [o for o in self.ogeler if o.tur != "metin" and all(k in o.hepsi for k in kel)]
            return sorted(r, key=lambda o: 0 if all(k in o.ad_s for k in kel) else 1)

        def _sonuc_goster(self):
            self._ara_is = None
            metin = self.ara.get().strip()
            if metin == getattr(self, "_son_ara", "") and getattr(self, "sonuc", None) is not None:
                return
            self._son_ara = metin
            self.uygula()
            self._sonuc_kapat()
            if not metin:
                return
            koy(self.ara_ipucu, text="Esc: temizle")
            r = self.bul(metin)
            self.sonuc = f = self._kaydir()
            self._yerlestir(f)
            self._one_al(f)
            f = f.ic
            if not r:
                yazi(f, "\"%s\" için bir özellik bulunamadı. Başka bir kelime dene." % metin, 13, r=SOL).pack(anchor="w", padx=4, pady=10)
                return
            t = "%d sonuç. Buradan değiştirebilirsin." % len(r)
            if len(r) > 14:
                t = "%d sonuçtan ilk 14'ü. Daha çok yazarsan liste daralır." % len(r)
            yazi(f, t, 12, r=SOL, height=20).pack(anchor="w", padx=4, pady=(0, 6))
            for g, og in self._gruplar(r[:14]).items():
                k, _ = kart(f, g)
                k.pack(fill="x", pady=(0, 10), padx=(0, 4))
                for o in og:
                    self._satir_ciz(k, o, sade(metin), yer=True)
                bos(k, height=8).pack()

        # ---------------------------------------------------------------- ana panel
        def _cubuk(self, u, ad, renk, py=3):
            f = bos(u)
            f.pack(fill="x", padx=14, pady=py)
            yazi(f, ad, 12, r=SOL, width=50, anchor="w", height=18).pack(side="left")
            e = yazi(f, "—", 12, "bold", width=42, anchor="e", height=18)
            e.pack(side="right")
            p = Cubuk(f)
            p.pack(side="left", fill="x", expand=True, padx=6)
            return p, e, renk

        def _ana_kur(self):
            f = Satir(self.govde, BG)
            m = bos(f)
            m.pack(fill="x", pady=(0, 10))
            yazi(m, "Başlat'a basınca", 12, r=SOL).pack(side="left", padx=(4, 10))
            self._secim(m, self._v_mod, MODLAR).pack(side="left")
            self.kontrol_y = yazi(m, "", 12, r=SOL)
            self.kontrol_y.pack(side="right", padx=4)

            r1 = bos(f)
            r1.pack(fill="x")
            r1.columnconfigure(0, weight=5, uniform="a")
            r1.columnconfigure(1, weight=6, uniform="a")
            a, self.lv_y = kart(r1, "Karakter", "")
            a.grid(row=0, column=0, sticky="nsew", padx=(0, 5))
            self.p_can, self.p_hedef, self.p_sv = (self._cubuk(a, n, r) for n, r in (("Can", YES), ("Hedef", KIR), ("Seviye", MAV)))
            self.sv_y = yazi(a, "", 12, r=SOL, anchor="w", height=18)
            self.sv_y.pack(fill="x", padx=14, pady=(5, 11))
            b, self.sure_y = kart(r1, "Saatlik TP", "")
            b.grid(row=0, column=1, sticky="nsew", padx=(5, 0))
            q = bos(b)
            q.pack(fill="x", padx=14)
            self.kazanc = []
            for i, (t, r) in enumerate((("TP / saat", KOR), ("Öz", YAZ), ("Mücevher", YAZ), ("Ölüm", YAZ))):
                q.columnconfigure(i, weight=1, uniform="q")
                h = bos(q)
                h.grid(row=0, column=i, sticky="w")
                e = yazi(h, "0", 16, "bold", r, height=20)
                e.pack(anchor="w")
                yazi(h, t, 11, r=SOL, height=14).pack(anchor="w")
                self.kazanc.append(e)
            olcek = C.ScalingTracker.get_widget_scaling(b) if hasattr(C, "ScalingTracker") else 1
            self.grafik = tk.Canvas(b, height=int(48 * olcek), bg=KART, highlightthickness=0)
            self.grafik.pack(fill="x", padx=16, pady=(8, 12))
            self.grafik.bind("<Configure>", lambda _e: self._grafik_ciz())

            z, self.zin_y = kart(f, "Zindanlar", "")
            z.pack(fill="x", pady=10)
            w = bos(z)
            w.pack(fill="x", padx=10, pady=(2, 12))
            w.columnconfigure((0, 1, 2, 3, 4), weight=1, uniform="z")
            self.zin = {}
            for i, (k, ad, ayar, _h) in enumerate(KULELER):
                h = Kart(w, IC, IC, 9)
                h.grid(row=0, column=i, sticky="ew", padx=4)
                y1 = yazi(h, ad, 12, "bold", height=18)
                y1.pack(pady=(9, 0))
                y2 = yazi(h, "", 12, r=SOL, height=17)
                y2.pack()
                p = Cubuk(h, 4, CIZ, 80)
                p.pack(pady=(4, 10))
                for x in (h, y1, y2):
                    x.bind("<Button-1>", lambda _e: self.git("Zindanlar"))
                self.zin[k] = (h, y2, p)

            r3 = bos(f)
            r3.pack(fill="both", expand=True)
            r3.columnconfigure((0, 1), weight=1, uniform="b")
            r3.rowconfigure(0, weight=1)
            h4, self.acik_y = kart(r3, "Bütün hesaplar", "")
            h4.grid(row=0, column=0, sticky="nsew", padx=(0, 5))
            self.hes = {}
            for n in range(1, 5):
                x = Kart(h4, IC, IC, 8)
                x.pack(fill="x", padx=12, pady=2)
                nk = yazi(x, "●", 12, r="#3a3f4d", height=24)
                nk.pack(side="left", padx=(10, 6))
                yazi(x, "%d. hesap" % n, 12, "bold", width=62, anchor="w", height=24).pack(side="left")
                p = Cubuk(x, 6, CIZ, 54)
                p.pack(side="right", padx=10)
                t = yazi(x, "Kapalı", 12, r=SOL, height=24, anchor="w")
                t.pack(side="left", padx=4)
                self.hes[n] = (nk, t, p)
            m4, _ = kart(r3, "Son mesajlar")
            m4.grid(row=0, column=1, sticky="nsew", padx=(5, 0))
            self.son_m = []
            for _ in range(5):
                x = bos(m4)
                x.pack(fill="x", padx=14, pady=1)
                s = yazi(x, "", 12, r=SOL, width=42, anchor="w", height=22)
                s.pack(side="left")
                t = yazi(x, "", 12, height=22, anchor="w")
                t.pack(side="left")
                self.son_m.append((s, t))
            return f

        def _grafik_ciz(self):
            c = self.grafik
            c.delete("all")
            W, H = c.winfo_width(), c.winfo_height()
            for j in range(1, 4):
                c.create_line(0, H * j / 4, W, H * j / 4, fill=CIZ)
            # her nokta: önceki 10 dakikanın saatlik hızı
            v = []
            for i in range(1, len(self._tp)):
                j = max(0, i - 10)
                dt = self._tp[i][0] - self._tp[j][0]
                v.append((self._tp[i][1] - self._tp[j][1]) * 3600 / dt if dt > 0 else 0)
            v = v[-120:]
            if len(v) < 2:
                c.create_text(W / 2, H / 2, text="Bot çalıştıkça grafik burada oluşur", fill=SOL, font=(F, 9))
                return
            mx = max(max(v), 1) * 1.1
            p = [(i / (len(v) - 1) * (W - 8), H - 4 - x / mx * (H - 12)) for i, x in enumerate(v)]
            c.create_polygon([(0, H)] + p + [(p[-1][0], H)], fill="#33241a", outline="")
            c.create_line(p, fill=KOR, width=2)
            X, Y = p[-1]
            c.create_oval(X - 4, Y - 4, X + 4, Y + 4, fill=KOR, outline="")

        # ---------------------------------------------------------------- bosslar, mesajlar
        def _boss_kur(self):
            f = Satir(self.govde, BG)
            if ana.IKINCI:
                k, _ = kart(f, "Boss takibi")
                k.pack(fill="x")
                yazi(k, "Boss süreleri ve uyarıları 1. hesabın penceresinde. İki kez uyarı gelmesin diye burada kapalı.",
                     13, r=SOL, wraplength=700, justify="left").pack(anchor="w", padx=14, pady=(0, 14))
                return f
            st = ttk.Style(self.kok)
            st.theme_use("clam")
            o = C.ScalingTracker.get_widget_scaling(f) if hasattr(C, "ScalingTracker") else 1
            st.configure("Oa.Treeview", background=KART, fieldbackground=KART, foreground=YAZ, borderwidth=0, rowheight=int(27 * o), font=(F, 10))
            st.configure("Oa.Treeview.Heading", background=IC, foreground=SOL, borderwidth=0, relief="flat", font=(F, 10))
            st.map("Oa.Treeview", background=[("selected", "#2a1c12")], foreground=[("selected", KOR)])
            st.map("Oa.Treeview.Heading", background=[("active", IC)])
            st.layout("Oa.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
            alt, _ = kart(f, "Boss uyarıları")
            alt.pack(side="bottom", fill="x", pady=(10, 0))
            sut = [bos(alt), bos(alt)]
            for s in sut:
                s.pack(side="left", fill="both", expand=True, pady=(0, 10))
            for i, x in enumerate(o_ for o_ in self.ogeler if o_.sayfa == "Bosslar"):
                self._satir_ciz(sut[0 if i < 3 else 1], x)
            k, self.boss_y = kart(f, "Boss süreleri", "")
            k.pack(fill="both", expand=True)
            t = self.boss_tablo = ttk.Treeview(k, columns=("harita", "sv", "saat", "kalan", "sure"), style="Oa.Treeview", height=5)
            sb = C.CTkScrollbar(k, command=t.yview, button_color=CIZ)
            t.configure(yscrollcommand=sb.set)
            sb.pack(side="right", fill="y", padx=(0, 6), pady=(0, 10))
            t.pack(side="left", fill="both", expand=True, padx=(12, 4), pady=(0, 12))
            for kk, bas, gen in (("#0", "Boss", 190), ("harita", "Harita", 160), ("sv", "Sv", 45), ("saat", "Doğuş", 90),
                                 ("kalan", "Kalan", 110), ("sure", "Doğma süresi", 110)):
                t.heading(kk, text=bas, anchor="w")
                t.column(kk, width=int(gen * o), anchor="w", stretch=True)
            return f

        def _mesaj_kur(self):
            f = Satir(self.govde, BG)
            k, _ = kart(f, "Durum")
            k.pack(fill="x", pady=(0, 10))
            self.ozet_y = yazi(k, "", 12, r=SOL, justify="left", anchor="w", wraplength=760)
            self.ozet_y.pack(fill="x", padx=14, pady=(0, 10))
            k, _ = kart(f, "Mesajlar")
            k.pack(fill="both", expand=True)
            self.mesaj_kutu = C.CTkTextbox(k, fg_color=IC, text_color=YAZ, font=(F, 12), wrap="word", state="disabled")
            self.mesaj_kutu.pack(fill="both", expand=True, padx=12, pady=(0, 12))
            self._mesaj_sayi = max(0, bot.mesaj_no - len(bot.mesajlar))
            return f

        # ---------------------------------------------------------------- küçük pencere
        def _kucuk_kur(self):
            k = self.mini = bos(self.kok)
            f = bos(k)
            f.pack(fill="x", padx=14, pady=(10, 0))
            self.mn = yazi(f, "●", 15, r=SOL)
            self.mn.pack(side="left")
            yazi(f, "  %d. hesap" % ana.KOPYA, 14, "bold").pack(side="left")
            self.mtp = yazi(f, "", 12, "bold", KOR)
            self.mtp.pack(side="right")
            self.md = yazi(k, "", 12, r=SOL, anchor="w", height=18)
            self.md.pack(fill="x", padx=14, pady=(2, 2))
            self.m_can, self.m_hedef = self._cubuk(k, "Can", YES), self._cubuk(k, "Hedef", KIR)
            b = bos(k)
            b.pack(side="bottom", fill="x", padx=12, pady=(6, 12))
            tus = "  " + ana.K_BASLA[0].capitalize()
            self.m_bas = self._dugme(b, "Başlat" + tus, lambda: None if bot.calisiyor else self.degistir(), 96, font=(F, 13, "bold"))
            self.m_dur = self._dugme(b, "Durdur" + tus, lambda: self.degistir() if bot.calisiyor else None, 96, font=(F, 13, "bold"))
            self._dugme(b, "Büyüt", lambda: self._boyutla(False), 62).pack(side="right", padx=(8, 0))
            self.m_bas.pack(side="left", fill="x", expand=True)
            self.m_dur.pack(side="left", fill="x", expand=True, padx=(8, 0))
            for x in (self.m_bas, self.m_dur):
                x.configure(height=34)

        def _boy_sakla(self):
            try:
                boy, _, yer = self.kok.geometry().partition("+")
                bot.ayar["boy_kucuk" if self.kucuk else "boy_buyuk"] = boy
                bot.ayar["yer_kucuk" if self.kucuk else "yer_buyuk"] = "+" + yer
            except Exception:
                pass

        def _boyutla(self, kucuk):
            a = bot.ayar
            if self.kok.winfo_viewable():
                self._boy_sakla()
            self.kucuk = kucuk
            if kucuk:
                tk.Place.place_forget(self.buyuk)
                self.mini.pack(fill="both", expand=True)
            else:
                self.mini.pack_forget()
                self._pb, self._son_diz = (0, 0), None
            en, boy = KUCUK_BOY if kucuk else BUYUK_BOY
            self.kok.minsize(*(KUCUK_BOY if kucuk else (780, 545)))
            g = str(a.get("boy_kucuk" if kucuk else "boy_buyuk") or "")
            if not re.fullmatch(r"\d+x\d+", g):
                g = "%dx%d" % (en, boy)
            yer = re.fullmatch(r"\+(-?\d+)\+(-?\d+)", str(a.get("yer_kucuk" if kucuk else "yer_buyuk") or ""))
            # kayıtlı yer artık ekranda değilse (ikinci ekran çıkarıldıysa) yeri boş bırak
            if yer:
                x, y = int(yer.group(1)), int(yer.group(2))
                x0, y0 = self.kok.winfo_vrootx(), self.kok.winfo_vrooty()
                gw = max(self.kok.winfo_screenwidth(), self.kok.winfo_vrootwidth())
                gh = max(self.kok.winfo_screenheight(), self.kok.winfo_vrootheight())
                if x0 - 20 <= x <= x0 + gw - 100 and y0 - 20 <= y <= y0 + gh - 80:
                    g += "+%d+%d" % (x, y)
            self.kok.geometry(g)
            if not kucuk:
                self.kok.update_idletasks()
                if self._pb == (0, 0) and self.kok.winfo_width() > 400:       # boy olayı gelmezse
                    self._pb = (self.kok.winfo_width(), self.kok.winfo_height())
                    self._boy_diz()
            a["kucuk_pencere"] = kucuk
            ana.ayar_kaydet(a)

        # ---------------------------------------------------------------- canlı bilgiler
        def _durum(self):
            """Pencerelerde gösterilen canlı bilgiler."""
            b, h = bot, bot._hud or {}
            cal = b.calisiyor

            def yz(x):
                return max(0, min(100, round(100 * x[0] / max(1, x[1])))) if x else None
            o = b.ozet
            sure = o["sure"] + ((time.monotonic() - o["bas"]) if cal and o["bas"] else 0)
            hiz = o["tp"] * 3600 / sure if sure >= 60 else 0
            har = getattr(self.takip, "harita", "")
            yer = ana.HARITA_ADI.get(har) or {"dragon": "Ejder Kulesi", "icetower": "Buzul Kulesi", "village": "Köy"}.get(har, "")
            mod, renk = b.ayar.get("mod"), YES
            if getattr(b, "molada", False) and cal:
                kl = max(0, int(getattr(b, "mola_kalan", 0)))
                yer_y, renk = "Savaş molası %d:%02d" % (kl // 60, kl % 60), MAV
            elif not cal:
                yer_y, renk = "Durdu", KIR
            else:
                d = str(b._kule_durum or "") if mod == "kule" else ""
                kat = re.match(r"(\d+)\. kat", d)
                yer_y = (yer + " · " + kat.group(0)) if yer and kat else yer or d or dict(MODLAR).get(mod, "Çalışıyor")
                if b.arka is None:
                    yer_y, renk = "Ön planda çalışıyor", SAR
                elif getattr(b, "_uyari_bekliyor", False):
                    yer_y, renk = "Bot kontrolü bekliyor!", SAR
                elif b._bitis:
                    kl = max(0, int(b._bitis - time.monotonic()))
                    yer_y += " · %d dk" % (kl // 60 + 1)
            return dict(cal=cal, can=yz(h.get("can")) if cal else None, hedef=yz(h.get("hedef")) if cal else None,
                        xp=yz(h.get("xp")), lv=h.get("lv"), hiz=hiz, sure=sure, yer=yer_y, renk=renk, harita=har)

        def _gunluk_yenile(self):
            try:
                self._tazele()
            except tk.TclError:
                pass
            self.kok.after(400, self._gunluk_yenile)

        def _tazele(self):
            b = bot
            if not self.kucuk and time.monotonic() - self._boy_t > 0.6:
                # güvence: boy olayı ya da zamanlayıcı kaçtıysa bile içerik pencereyle aynı boyda olsun
                boy = (self.kok.winfo_width(), self.kok.winfo_height())
                if boy[0] > 400 and boy != (self.buyuk.winfo_width(), self.buyuk.winfo_height()):
                    self._pb = boy
                    self._son_diz, self._cekiliyor = None, False
                    self._boy_diz()
            if self._cekiliyor:                      # pencere boyutlandırılıyor
                return
            self._tur += 1
            d = self._durum()
            simdi = time.time()
            if d["cal"] and simdi - self._tp_t >= 60:
                self._tp_t = simdi
                self._tp.append((d["sure"], b.ozet["tp"]))
                del self._tp[:-140]
                if "Ana panel" in self.sayfa_kutu:
                    self._grafik_ciz()
            self._paylas(d)
            hata = b.hata or ("Ön plan modu: tuşlar öndeki pencereye gider. Oyunu OtoAtak_Tarayici.bat ile aç."
                              if d["cal"] and b.arka is None else "")
            if self.kucuk:
                self._tazele_kucuk(d, hata)
            else:
                self._tazele_buyuk(d, hata)
            g, self._son_yer = getattr(self, "_son_yer", ""), self.kok.geometry()
            if self._tur % 5 == 0 and g == self._son_yer:   # pencere taşınırken karışma; 2 saniyede bir: en üstte tut
                ust = bool(b.ayar.get("hep_ustte", True))
                if ust:
                    self.kok.attributes("-topmost", False)
                    self.kok.attributes("-topmost", True)
                elif self.kok.attributes("-topmost"):
                    self.kok.attributes("-topmost", False)

        def _yuzde(self, cift, v, yok="—"):
            oran(cift[0], (v or 0) / 100, cift[2])
            koy(cift[1], text=yok if v is None else "%%%d" % v)

        def _tazele_kucuk(self, d, hata):
            koy(self.mn, text_color=d["renk"])
            koy(self.mtp, text=(kisa(d["hiz"]) + " TP/sa") if d["hiz"] else "")
            koy(self.md, text=(hata or d["yer"])[:52], text_color=KIR if hata else SOL)
            self._yuzde(self.m_can, d["can"])
            self._yuzde(self.m_hedef, d["hedef"], "yok" if d["cal"] else "—")
            c = d["cal"]
            koy(self.m_bas, fg_color="#1d2029" if c else YES, hover_color="#1d2029" if c else "#35b57c", text_color="#5d6373" if c else "#06281a")
            koy(self.m_dur, fg_color=KOR if c else "#1d2029", hover_color="#e97a30" if c else "#1d2029", text_color=KOYU if c else "#5d6373")

        def _tazele_buyuk(self, d, hata):
            b = bot
            c = d["cal"]
            koy(self.nokta, text_color=d["renk"])
            koy(self.hap, text=d["yer"][:30])
            koy(self.basla, text=("Durdur   " if c else "Başlat   ") + ana.K_BASLA[0].capitalize(), fg_color=KOR if c else YES,
                hover_color="#e97a30" if c else "#35b57c", text_color=KOYU if c else "#06281a")
            if hata != self._hata_son:
                self._hata_son = hata
                self.hata.configure(text=hata)
                if hata:
                    self.hata.pack(fill="x", padx=4, pady=(0, 6), before=self.govde)
                else:
                    self.hata.pack_forget()
            mod = b.ayar.get("mod")
            sm = lambda t: ("\nŞu an: " + (t or "—"))
            self.balik_etiket.config(text=b.balik_ozet() + (sm({"hazir": "olta atılıyor", "bekle": "şamandıra suda, bekleniyor", "vurdu": "vurdu!",
                                     "tut": "balık çekiliyor", "sonuc": "sonuç", "yok": "\"Olta At\" düğmesi yok"}.get(b._balik_faz)) if c and mod == "balik" else ""))
            self.bahce_etiket.config(text=b.bahce_ozet() + (sm(b._bahce_durum) if c and mod == "bahce" else ""))
            self.kule_etiket.config(text=b.kule_ozet() + (sm(b._kule_durum) if c and mod == "kule" else ""))
            self.okey_etiket.config(text=b.okey_durum or "")
            self.okey_yazi.config(text="Durdur" if b._okey_calisiyor else "Oyna")
            if getattr(self, "sonuc", None) is not None:
                return
            if self.sayfa == "Ana panel":
                self._tazele_ana(d)
            elif self.sayfa == "Mesajlar":
                self._tazele_mesaj()

        def _kontrol_yazi(self):
            kk = bot.kontrol_kalan()
            if kk is None:
                return "Bot kontrolü: ilk kontrolden sonra sayılır"
            if kk[0] <= 0:
                return "Bot kontrolü: her an gelebilir"
            return "Bot kontrolü: %d-%d dk sonra" % (kk[0] // 60, kk[1] // 60 + 1)

        def _tazele_ana(self, d):
            b, o = bot, bot.ozet
            koy(self.kontrol_y, text=self._kontrol_yazi())
            koy(self.lv_y, text="Sv. %d" % d["lv"] if d["lv"] else "")
            self._yuzde(self.p_can, d["can"])
            self._yuzde(self.p_hedef, d["hedef"], "yok" if d["cal"] else "—")
            self._yuzde(self.p_sv, d["xp"])
            eks = getattr(b, "_xp_eksik", None)
            if d["hiz"] and eks and eks[0] > 0:
                dk = int(eks[0] / d["hiz"] * 60)
                t = "Seviyeye yaklaşık " + ("%d sa %d dk" % (dk // 60, dk % 60) if dk >= 60 else "%d dk" % max(1, dk))
            else:
                t = "Seviye süresi bot çalışınca hesaplanır"
            koy(self.sv_y, text=t)
            s = int(d["sure"])
            koy(self.sure_y, text="%d sa %d dk çalıştı" % (s // 3600, s % 3600 // 60) if s >= 3600 else "%d dk çalıştı" % (s // 60) if s else "")
            for e, t in zip(self.kazanc, (kisa(d["hiz"]), "+" + ana.sayi_yaz(o.get("oz", 0)), "+" + ana.sayi_yaz(o.get("muc", 0)), str(o["olum"]))):
                koy(e, text=t)
            # zindanlar
            tk_, simdi = self.takip, time.time()
            sirada = None
            for k, ad, ayar, har in KULELER:
                h, y, p = self.zin[k]
                kl = tk_.zindan[k] - simdi if k in tk_.zindan else None
                if kl is not None and kl > 0:
                    self._zmax[k] = max(self._zmax.get(k, 1), kl)
                cer = IC
                if har == d["harita"]:
                    t, r, v, cer = "İçeride", YES, 1, YES
                elif k in tk_.zindan_kapali:
                    t, r, v = "Açılmadı", "#5d6373", 0
                elif not b.ayar.get(ayar):
                    t, r, v = "Seçili değil", "#5d6373", 0
                elif kl is None:
                    t, r, v = "—", SOL, 0
                elif kl <= 0:
                    t, r, v = "Hazır", KOR, 1
                else:
                    t, r, v = ("%d sa %d dk" % (kl // 3600, kl % 3600 // 60) if kl >= 3600 else "%d dk" % (kl // 60 + 1)), SOL, 1 - kl / self._zmax[k]
                if r in (KOR, SOL) and kl is not None and (sirada is None or max(0, kl) < sirada[0]):
                    sirada = (max(0, kl), ad)
                h.kenar(cer)
                koy(y, text=t, text_color=r)
                oran(p, v, r)
            koy(self.zin_y, text="sıradaki: " + sirada[1] if sirada else "")
            # hesaplar
            n_acik = 0
            for n, (nk, t, p) in self.hes.items():
                x = self._hesaplar.get(n)
                acik = bool(x) and simdi - x.get("t", 0) < 12
                n_acik += acik
                koy(nk, text_color=x["renk"] if acik else "#3a3f4d")
                koy(t, text=(x["yer"] if acik else "Kapalı")[:28])
                can = x.get("can") if acik else None
                oran(p, (can or 0) / 100, YES if (can or 0) >= 50 else SAR if (can or 0) >= 25 else KIR)
            koy(self.acik_y, text="%d açık" % n_acik)
            son = bot.mesajlar[-5:]
            for i, (s, t) in enumerate(self.son_m):
                m = son[-1 - i] if i < len(son) else ""
                koy(s, text=m[:5])
                m = m[9:]
                koy(t, text=m if len(m) <= 46 else m[:45] + "…")

        def _tazele_mesaj(self):
            b = bot
            koy(self.ozet_y, text=b.ozet_yazi() + "\n" + self._kontrol_yazi() + "\nBasılan (%d): %s" % (b.basis_sayisi, " ".join(b.son_tuslar) or "—"))
            if b.mesaj_no != self._mesaj_sayi:
                n = min(b.mesaj_no - self._mesaj_sayi, len(b.mesajlar))
                self._mesaj_sayi = b.mesaj_no
                self.mesaj_kutu.configure(state="normal")
                for t in b.mesajlar[-n:]:
                    self.mesaj_kutu.insert("end", t + "\n")
                self.mesaj_kutu.see("end")
                self.mesaj_kutu.configure(state="disabled")

        # ---------------------------------------------------------------- hesaplar arası paylaşım
        def _dosya(self, n):
            return os.path.join(ana._KLASOR, "oto_atak_durum_%d.json" % n)

        def _paylas(self, d):
            """Her hesap durumunu küçük bir dosyaya yazar; ana panel hepsini okur (2 saniyede bir)."""
            ben = {"t": time.time(), "yer": d["yer"], "renk": d["renk"], "can": d["can"]}
            self._hesaplar[ana.KOPYA] = ben
            if self._tur % 5 != 1:
                return
            try:
                with open(self._dosya(ana.KOPYA) + ".g", "w", encoding="utf-8") as f:
                    json.dump(ben, f)
                os.replace(self._dosya(ana.KOPYA) + ".g", self._dosya(ana.KOPYA))
            except OSError:
                pass
            if self.kucuk:
                return
            for n in range(1, 5):
                if n != ana.KOPYA:
                    try:
                        with open(self._dosya(n), encoding="utf-8") as f:
                            x = json.load(f)
                        if re.fullmatch(r"#[0-9a-f]{6}", str(x.get("renk"))) and isinstance(x.get("yer"), str):
                            self._hesaplar[n] = x
                    except (OSError, ValueError, AttributeError):
                        pass

        # ---------------------------------------------------------------- eski penceredeki işlerin yenisi
        def _boss_doldur(self):
            if self.sayfa == "Bosslar" and not ana.IKINCI and not self.kucuk:
                t, st = self.boss_tablo, self.takip.satirlar()
                var = t.get_children()
                for i, x in enumerate(st):
                    if i < len(var):
                        t.item(var[i], text=x[0], values=x[1:])
                    else:
                        t.insert("", "end", text=x[0], values=x[1:])
                for k in var[len(st):]:
                    t.delete(k)
                koy(self.boss_y, text=self.takip.durum)

        def _boss_yenile(self):
            try:
                while self.takip.bildirimler:
                    self._bildirim(*self.takip.bildirimler.pop(0))
                self._boss_doldur()
            except Exception:
                pass
            self.kok.after(1000, self._boss_yenile)

        def _bildirim(self, baslik, metin):
            w = tk.Toplevel(self.kok, bg=KART)
            w.title(baslik)
            w.attributes("-topmost", True)
            w.resizable(False, False)
            tk.Label(w, text=metin, font=(F, 11), justify="left", wraplength=340, bg=KART, fg=YAZ).pack(anchor="w", padx=18, pady=(16, 10))
            tk.Button(w, text="Tamam", command=w.destroy, bg=KOR, fg=KOYU, activebackground=KOR, relief="flat", font=(F, 10, "bold"),
                      padx=18, pady=3).pack(pady=(0, 14))
            w.bind("<Return>", lambda _e: w.destroy())
            w.bind("<Escape>", lambda _e: w.destroy())
            w.update_idletasks()
            w.geometry("+%d+%d" % ((w.winfo_screenwidth() - w.winfo_reqwidth()) // 2,
                                   w.winfo_screenheight() // 4 + 30 * len(self._acik_bildirim)))
            self._acik_bildirim.append(w)
            w.bind("<Destroy>", lambda e: e.widget is w and w in self._acik_bildirim and self._acik_bildirim.remove(w))

        def degistir(self):
            if bot.calisiyor:
                bot.durdur()
            else:
                self.uygula()
                bot.baslat()
                for kaynak, k, v, _tur in self.alanlar:      # kendiliğinden açılan arka plan kutusunu göster
                    if k == "arka_plan":
                        v.set(bool(bot.ayar.get("arka_plan")))
            self._tur -= self._tur % 5                       # diğer pencerelere hemen haber ver
            try:
                self._tazele()
            except tk.TclError:
                pass

        def rota_degistir(self):
            pass

        def cikis(self):
            self._boy_sakla()
            self.uygula()
            bot.kapat = True
            try:
                os.remove(self._dosya(ana.KOPYA))
            except OSError:
                pass
            self.kok.destroy()

    return YeniPencere()
