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
            ("Bosslar", "boss"), ("Boss ganimeti", "sandik"), ("Balık ve bahçe", "balik"), ("Mesajlar", "mesaj")]
MODLAR = [("saldiri", "Saldırı"), ("kule", "Zindanlar"), ("balik", "Balık"), ("bahce", "Bahçe")]
# (takip anahtarı, ad, ayar anahtarı, harita kimliği)
KULELER = [("tower", "Kadim Kule", "kule_kadim", "tower"), ("forge", "Kor Kulesi", "kule_kor", "forge"),
           ("cave", "Yakamoz", "kule_magara", "cave"), ("dragon", "Ejder Kulesi", "kule_ejder", "dragon"),
           ("ice", "Buzul Kulesi", "kule_buz", "icetower"),
           ("crypt", "Kadim Mahzen", "kule_mahzen", "crypt")]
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


_resimler, _yazitip = {}, {}


def ikon(ad, renk, b, zem):
    """b piksellik simge, zem renginin üstüne çizilmiş."""
    if ("i", ad, renk, b, zem) in _resimler:
        return _resimler["i", ad, renk, b, zem]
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
    elif ad == "sandik":
        d.rounded_rectangle((12, 24, 84, 80), 10, outline=renk, width=w); L(12, 48, 84, 48); d.rectangle((41, 40, 55, 60), fill=renk)
    elif ad == "balik":
        d.ellipse((12, 28, 66, 68), outline=renk, width=w); L(64, 48, 84, 28, 84, 68, 64, 48)
        d.ellipse((26, 42, 34, 50), fill=renk)
    elif ad == "mesaj":
        d.rounded_rectangle((12, 18, 84, 66), 14, outline=renk, width=w); L(30, 66, 30, 84, 50, 66)
    elif ad == "ara":
        d.ellipse((14, 14, 62, 62), outline=renk, width=w + 1); L(57, 57, 82, 82, ww=w + 3)
    a = Image.new("RGB", (b, b), zem)
    k = im.resize((b, b), Image.LANCZOS)
    a.paste(k, (0, 0), k)
    _resimler["i", ad, renk, b, zem] = r = ImageTk.PhotoImage(a)
    return r


def kutu_resmi(w, h, r, ic, kenar, dis):
    """Yuvarlak köşeli küçük kutu (düğme, yazı kutusu, çubuk ucu) resmi."""
    w, h, r = max(1, w), max(1, h), max(0, r)          # pencere açılırken bir an çok küçük olabiliyor: eksi ölçü hata veriyordu
    k = ("k", w, h, r, ic, kenar, dis)
    if k not in _resimler:
        n = 4
        im = Image.new("RGB", (w * n, h * n), dis)
        ImageDraw.Draw(im).rounded_rectangle((0, 0, w * n - 1, h * n - 1), min(r * n, h * n // 2), fill=ic,
                                             outline=kenar or ic, width=n)
        _resimler[k] = ImageTk.PhotoImage(im.resize((w, h), Image.LANCZOS))
    return _resimler[k]


def koseler(r, ic, kenar, dis):
    k = ("c", r, ic, kenar, dis)
    if k not in _resimler:
        n = 8
        b = Image.new("RGB", (r * 2 * n, r * 2 * n), dis)
        ImageDraw.Draw(b).ellipse((0, 0, r * 2 * n - 1, r * 2 * n - 1), fill=ic, outline=kenar, width=n)
        b = b.resize((r * 2, r * 2), Image.LANCZOS)
        _resimler[k] = [ImageTk.PhotoImage(b.crop(x)) for x in
                        ((0, 0, r, r), (r, 0, r * 2, r), (0, r, r, r * 2), (r, r, r * 2, r * 2))]
    return _resimler[k]


def anahtar_resmi(acik, o, dis):
    k = ("a", acik, o, dis)
    if k not in _resimler:
        n, w, h = 4, round(38 * o), round(20 * o)
        im = Image.new("RGB", (w * n, h * n), dis)
        d, H = ImageDraw.Draw(im), h * n
        d.rounded_rectangle((n, H * .14, w * n - n, H * .86), H * .36, fill=KOR if acik else "#3a3f4d")
        x = w * n - H if acik else 0
        d.ellipse((x, 0, x + H - 1, H - 1), fill="#ffffff")
        _resimler[k] = ImageTk.PhotoImage(im.resize((w, h), Image.LANCZOS))
    return _resimler[k]


class Kay(tk.Frame):
    """İnce kaydırma çubuğu (yscrollcommand / yview ile)."""
    def __init__(self, u, hedef, zem=BG):
        super().__init__(u, bg=zem)
        self.hedef, self._ab = hedef, None
        self.cubuk = tk.Frame(self, bg="#343948", cursor="arrow")
        self.cubuk.bind("<Button-1>", lambda e: setattr(self, "_tut", e.y))
        self.cubuk.bind("<B1-Motion>", lambda e: self.hedef.yview_moveto(
            (self.cubuk.winfo_y() + e.y - self._tut) / max(1, self.winfo_height())))
        self.bind("<Button-1>", lambda e: self.hedef.yview_scroll(-1 if e.y < self.cubuk.winfo_y() else 1, "pages"))

    def set(self, a, b):
        a, b = float(a), float(b)
        if (a, b) != self._ab:
            self._ab = (a, b)
            if a <= 0 and b >= 1:
                self.cubuk.place_forget()
            else:
                self.cubuk.place(x=0, relwidth=1, rely=a, relheight=max(0.05, b - a))


class Yuzey(tk.Frame):
    """Her şeyin tek yüzeye çizildiği alan. Ölçüler ekran ölçeğinden (%100, %125 ...) bağımsız verilir.

    Windows her yazıyı, düğmeyi, kutuyu ayrı pencere sayar; yüzlercesini taşımak boyutlandırırken takılma yapıyordu.
    Burada boy değişince `ciz(yuzey, en, boy)` her şeyi yeniden çizer: birkaç milisaniye sürer."""
    def __init__(self, u, ciz, zem=BG, kay=False):
        super().__init__(u, bg=zem)
        self.ciz, self.zem, self.kay_var = ciz, zem, kay
        self.c = tk.Canvas(self, bg=zem, highlightthickness=0, bd=0, yscrollincrement=1)
        self.kay = Kay(self, self.c, zem) if kay else None
        if kay:
            self.c.configure(yscrollcommand=self.kay.set)
        self.o, self.boy, self.imza = 1.0, (0, 0), None
        self.bolge, self.uz, self.gomulu = [], None, {}
        self.c.bind("<Button-1>", self._tik)
        self.c.bind("<Motion>", self._gez)
        self.c.bind("<Leave>", lambda _e: self._uzeri(None))
        self.tik_once, self.alan_l = None, []

    # --- yerleşim
    def yer(self, x, y, w, h):
        """Yüzeyi (piksel) yerine koyar ve boyu değiştiyse yeniden çizer."""
        self.place(x=x, y=y, width=w, height=h)
        if (w, h) != self.boy:
            self.boy = (w, h)
            k = round(8 * self.o) if self.kay_var else 0
            self.c.place(x=0, y=0, width=max(1, w - k), height=h)
            if self.kay_var:
                self.kay.place(x=w - k, y=0, width=k, height=h)
            self.yenile()

    def yenile(self):
        w, h = self.boy
        if w < 20:
            return
        self.o = o = C.ScalingTracker.get_widget_scaling(self)
        c = self.c
        c.delete("!kal")
        self.bolge, self.goren, self.alan_l = [], set(), []
        en = (w - (round(14 * o) if self.kay_var else 0)) / o
        son = self.ciz(self, en, h / o) or h / o
        for ad, (no, _w) in self.gomulu.items():
            if ad not in self.goren:
                c.itemconfigure(no, state="hidden")
        c.configure(scrollregion=(0, 0, w, max(h, round(son * o)) if self.kay_var else h))

    def guncelle(self, imza):
        """Gösterilen bilgi değiştiyse yeniden çizer."""
        if imza != self.imza:
            self.imza = imza
            self.yenile()

    # --- fare
    def _bul(self, e):
        x, y = self.c.canvasx(e.x) / self.o, self.c.canvasy(e.y) / self.o
        for b in reversed(self.bolge):
            if b[0] <= x < b[0] + b[2] and b[1] <= y < b[1] + b[3]:
                return b
        return None

    def _tik(self, e):
        b = self._bul(e)
        if self.tik_once:
            self.tik_once()
        if b and b[4]:
            b[4]()
        return "break"        # customtkinter her tıklamada odağı bu yüzeye veriyor; açılan yazı kutusu odakta kalsın

    def _gez(self, e):
        self._uzeri(self._bul(e))

    def _uzeri(self, b):
        ad = b[5] if b else None
        self.c.configure(cursor=("hand2" if b and b[4] else ""))
        if ad != self.uz:
            self.uz = ad
            self.yenile()

    def tikla(self, x, y, w, h, is_, ad=None):
        """ad verilirse fare üstüne gelince yeniden çizilir (self.uz == ad)."""
        self.bolge.append((x, y, w, h, is_, ad))

    # --- çizim
    def p(self, v):
        return round(v * self.o)

    def _tip(self, b, w):
        k = (b, w, self.o)
        if k not in _yazitip:
            f = tkfont.Font(family=F, size=-round(b * self.o), weight=w)
            _yazitip[k] = (f, f.metrics("linespace"), {})
        return _yazitip[k]

    def olc(self, t, b=13, w="normal"):
        f, _s, o = self._tip(b, w)
        if t not in o:
            if len(o) > 3000:
                o.clear()
            o[t] = f.measure(t)
        return o[t] / self.o

    def satir_boy(self, b=13, w="normal"):
        return self._tip(b, w)[1] / self.o

    def sigdir(self, t, en, b=13, w="normal"):
        """Sığmayan yazıyı … ile kısaltır."""
        if self.olc(t, b, w) <= en:
            return t
        while t and self.olc(t + "…", b, w) > en:
            t = t[:-1]
        return t.rstrip() + "…"

    def yz(self, x, y, t, b=13, w="normal", r=YAZ, yon="nw", en=None):
        if en is not None:
            t = self.sigdir(t, en, b, w)
        self.c.create_text(self.p(x), self.p(y), text=t, font=self._tip(b, w)[0], fill=r, anchor=yon)

    def bol(self, t, en, b=12):
        """Yazıyı verilen ene göre satırlara böler."""
        cik = []
        for par in t.split("\n"):
            sat = ""
            for k in par.split(" "):
                y = (sat + " " + k) if sat else k
                if sat and self.olc(y, b) > en:
                    cik.append(sat)
                    sat = k
                else:
                    sat = y
            cik.append(sat)
        return cik

    def paragraf(self, x, y, t, en, b=12, r=SOL):
        """Çok satırlı yazı; boyunu döndürür."""
        s = self.bol(t, en, b)
        self.c.create_text(self.p(x), self.p(y), text="\n".join(s), font=self._tip(b, "normal")[0], fill=r, anchor="nw")
        return len(s) * self.satir_boy(b)

    def kutu(self, x, y, w, h, r=12, ic=KART, kenar=CIZ, dis=None):
        """Boyu değişen büyük kutu: dikdörtgen + 4 köşe resmi."""
        c = self.c
        no = [c.create_rectangle(0, 0, 0, 0, fill=ic, outline=kenar)]
        for i, im in enumerate(koseler(max(3, self.p(r)), ic, kenar, dis or self.zem)):
            no.append(c.create_image(0, 0, image=im, anchor=("nw", "ne", "sw", "se")[i]))
        self.kutu_boy(no, x, y, w, h)
        return no

    def kutu_boy(self, no, x, y, w, h):
        c, x0, y0, x1, y1 = self.c, self.p(x), self.p(y), self.p(x + w), self.p(y + h)
        c.coords(no[0], x0, y0, x1 - 1, y1 - 1)
        for i in range(4):
            c.coords(no[1 + i], x1 if i % 2 else x0, y1 if i // 2 else y0)

    def resim(self, x, y, im, yon="nw"):
        self.c.create_image(self.p(x), self.p(y), image=im, anchor=yon)

    def kart(self, x, y, w, baslik=None, sag=None, h=10):
        no = self.kutu(x, y, w, h)
        if baslik:
            self.yz(x + 14, y + 12, baslik, 14, "bold")
            if sag:
                self.yz(x + w - 14, y + 14, sag, 12, r=SOL, yon="ne", en=w - 40 - self.olc(baslik, 14, "bold"))
        return no

    def dugme(self, x, y, w, h, t, is_, ic=CIZ, r=YAZ, b=12, kalin="normal", dis=None, kose=8, ustu="#363b4b", ad=None):
        ad = ad or t
        self.resim(x, y, kutu_resmi(self.p(w), self.p(h), self.p(kose), ustu if self.uz == ad and is_ else ic, None, dis or self.zem))
        self.yz(x + w / 2, y + h / 2, t, b, kalin, r, "center")
        self.tikla(x, y, w, h, is_, ad)

    def cubuk(self, x, y, w, h, v, renk, zem=IC, dis=KART):
        """Yuvarlak uçlu doluluk çubuğu."""
        c, H = self.c, max(3, self.p(h))
        x0, y0, W = self.p(x), self.p(y), self.p(w)
        im = kutu_resmi(H, H, H, zem, None, dis)
        for ic_, W_, uc in ((zem, W, im), (renk, max(H, round(W * min(1, v))) if v > 0.004 else 0, None)):
            if not W_:
                continue
            uc = uc or kutu_resmi(H, H, H, ic_, None, dis if v > 0.996 else zem)
            c.create_image(x0 + W_ - H, y0, image=uc, anchor="nw")
            c.create_image(x0, y0, image=kutu_resmi(H, H, H, ic_, None, dis), anchor="nw")
            if W_ > H:
                c.create_rectangle(x0 + H // 2, y0, x0 + W_ - (H + 1) // 2, y0 + H, fill=ic_, width=0)

    def anahtar(self, x, y, acik, is_, dis=KART):
        self.resim(x, y, anahtar_resmi(bool(acik), self.o, dis))
        self.tikla(x - 6, y - 5, 50, 30, is_)

    def secim_en(self, sec, b=12):
        return sum(self.olc(ad, b) + 22 for _k, ad in sec) + 4

    def secim(self, x, y, sec, secili, is_, h=30, dis=KART, b=12):
        w = self.secim_en(sec, b)
        self.resim(x, y, kutu_resmi(self.p(w), self.p(h), self.p(8), IC, None, dis))
        x += 2
        for k, ad in sec:
            e = self.olc(ad, b) + 22
            if k == secili:
                self.resim(x, y + 2, kutu_resmi(self.p(e), self.p(h - 4), self.p(6), KOR, None, IC))
            self.yz(x + e / 2, y + h / 2, ad, b, "bold" if k == secili else "normal", KOYU if k == secili else YAZ, "center")
            self.tikla(x, y, e, h, lambda k=k: is_(k))
            x += e

    def pencere(self, ad, w_, x, y, w, h):
        """Gerçek bir öğe (yazı kutusu, tablo) yerleştirir."""
        self.goren.add(ad)
        a = dict(width=max(1, self.p(w)), height=max(1, self.p(h)), state="normal")
        if ad in self.gomulu and self.gomulu[ad][1] is w_:
            no = self.gomulu[ad][0]
            self.c.coords(no, self.p(x), self.p(y))
            self.c.itemconfigure(no, **a)
        else:
            if ad in self.gomulu:
                self.c.delete(self.gomulu[ad][0])
            self.gomulu[ad] = (self.c.create_window(self.p(x), self.p(y), window=w_, anchor="nw", tags="kal", **a), w_)

    def pencere_sil(self, ad):
        if ad in self.gomulu:
            self.c.delete(self.gomulu.pop(ad)[0])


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
            self.alanlar, self.ogeler, self.sayfa_kutu = [], [], {}
            self.duz = None                 # açık yazı kutusu: (yüzey, değişken, tk.Entry)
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
            g = "Seviyene uygun yere git"
            E(S, g, "Kendisi gidip kassın", "onay", a, "yer_aktif", "Haritaya ışınlanır (15 mücevher civarı), canavarların yanına yürür. Aşağıdakiler bu açıkken çalışır",
              "harita ışınlan level seviye kasılma otomatik")
            E(S, g, "En verimli yeri bulsun", "onay", a, "yer_olc", "Canavar türlerini sırayla dener. Önce TP'ye, sonra öze, en son iksire bakar", "tp exp öz verim ölç")
            if ana.KOPYA == 2:
                E(S, g, "Yetişince Bot 3 ve Bot 4'e katılsın", "onay", a, "es_kat", "Seviyeler yaklaşınca onların peşinden gider, aynı grupta kasar", "üçlü grup eş birlikte")
            if ana.KOPYA in (3, 4):
                E(S, g, "Bot 3 ve Bot 4 birlikte gezsin", "onay", a, "es_gez", "İkisinde de aç. Bot 3 yeri seçer, Bot 4 peşinden gider", "ikili eş birlikte")
            E(S, g, "Her türü kaç dakika denesin", "sayi", a, "yer_olc_dk")
            E(S, g, "Bosslara kendisi gitsin", "onay", a, "boss_git", "Seviyesinin yettiği harita bosslarına ve Dünya Boss'una gider, bitince kasmaya döner", "boss dünya git")
            E(S, g, "Bitmeyecek boss'u bıraksın", "onay", a, "boss_zor", "Canı çok yavaş iniyorsa kasmaya döner, yardım gelince geri gider", "boss zor yavaş bırak yardım")
            E(S, g, "Boss bitince kaç saniye beklesin", "sayi", a, "boss_bekle", ara="boss bekle ışınlan")
            E(S, g, "Kara Bölge bossuna da gitsin", "onay", a, "boss_kara", "Açık PvP: oyuncu öldürürse mücevherinin %5'i gider", "boss kara pvp")
            E(S, g, "Rün parçalarını kendisi bassın", "onay", a, "run_bas", "Düşen parçayı hemen takılı rüne basar (50+)", "rün rune parça bas")
            E(S, g, "Her gün Mühür Parçası teslim etsin", "onay", a, "muhur_ver", "Elçi Aybike'ye verir, Sancak Sandıklarını açar (40+)", "mühür sancak elçi sandık")
            E(S, g, "Görev için kuleye çıkıp Azrail'i kessin", "onay", a, "gorev_kule", "Uzun sürüyor. Kapalıyken kule isteyen görevler bekler", "azrail kule görev")
            E(S, g, "Atı yoksa at alsın", "onay", a, "at_al", "Seyis Arda'nın görevini yapar: 100 canavar, 100 mücevher", "at binek seyis")
            E(S, g, "Uzak yola atla gitsin", "onay", a, "at_kullan", "Yürüyeceği yol uzunsa ata biner, varmaya yakın iner", "at binek bin in")
            E(S, g, "Görevleri kendisi yapsın", "onay", a, "gorev_yap", "Köydeki görevleri alır, canavarını keser, teslim eder, Azrail Sandıklarını açar. Ödülde kalıcı Saldırı seçer", "görev quest")
            E(S, g, "Öz azalınca tasarruf et", "onay", a, "oz_koru", "Az iksir isteyen yere geçer, öz toplanınca en verimli yere döner", "öz iksir pot koru tasarruf")
            E(S, g, "Kaç saatlik iksir kalınca", "sayi", a, "oz_koru_saat", ara="öz iksir pot tasarruf")
            E(S, g, "50 ve üstü seviyede", "secim", a, "yer_ust", "", "harita", sec=[("coast", "Rün Sahili"), ("autumn", "Hazan Vadisi")])
            E(S, g, "Yanımda en çok kaç oyuncu olsun", "sayi", a, "yer_oyuncu", "Fazlaysa daha boş yere geçer. Grup arkadaşların sayılmaz", "ks kalabalık harita")
            E(S, g, "Canavar en çok kaç seviye üstün olsun", "sayi", a, "yer_fark", ara="harita level")
            g = "Hedef ve saldırı"
            self._ikili(S, g, "Hedef seç", a, "hedef_aktif", "hedef_aralik", "Kaç saniyede bir")
            self._ikili(S, g, "1 tuşu: saldırı", a, "atak_aktif", "atak_aralik", "Kaç saniyede bir")
            E(S, g, "Akıllı hedef", "onay", a, "akilli_hedef", "Hedef ölünce hemen yenisini seçer")
            E(S, g, "Oyunculara saldırma", "onay", a, "oyuncuya_saldirma", "Yalnızca canavarları hedef alır", "pvp")
            E(S, g, "Yalnızca boss'a vur", "onay", a, "sadece_boss", "Yan hesaplar için, zindan dışında hiç saldırmaz")
            E(S, g, "Küreleri topla", "onay", a, "kure_topla", "Yere düşen güç, hız, saldırı hızı, fırtına ve şifa kürelerinin üstüne yürür", "küre orb topla güç hız")
            E(S, g, "Can azalınca geri çekil", "onay", a, "cekil", "Canavarlardan uzaklaşır, iksirle toparlanınca döner", "kaç ölme can geri çekil")
            E(S, g, "Can yüzde kaçın altındayken çekilsin", "sayi", a, "cekil_yuzde", ara="kaç ölme can")
            g = "Beceriler"
            for b in a["beceriler"]:
                ej = b["tus"] == "8"
                self._ikili(S, g, "%s tuşu: %s" % (b["tus"], "Ejder Nefesi" if ej else "beceri"), b, "aktif", "bekleme",
                            "Okçuda hep kapalı: karakteri geri atıyor" if b["tus"] == "2" else "Bekleme süresi (sn)", "skill")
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
                    "Pazar Köyü, Yalazhan. Her giriş 1 anahtar", "Pazar Köyü, Ayazhan. Sv. 50, her giriş 1 anahtar",
                    "Pazar Köyü, Kumhan. En az 5. rütbe, anahtar istemez")):
                a.setdefault(k, False)
                E(S, g, ad + (" Mağarası" if k == "kule_magara" else ""), "onay", a, k, acik, "kule azrail zindan")
            g = "Zindan ayarları"
            E(S, g, "Bitince köyde bekle, sırayla yeniden gir", "onay", a, "kule_yeniden")
            E(S, g, "Bitince kendiliğinden çık", "onay", a, "zindan_cik", "Saldırı modunda da çalışır")
            E(S, g, "Kor bulmacasını bu hesap çözsün", "onay", a, "kor_bulmaca", "Grupta tek hesapta açık olsun")
            E(S, g, "Bulmacadan önce canavarları kes", "onay", a, "kule_once_kes", "Kadim Kule bulmaca katlarında")
            E(S, g, "En çok kaç dakika kessin", "sayi", a, "kule_kes_dk", "Kat süresi 5 dakika")
            E(S, g, "Azrail'i kesmeden çık", "onay", a, "azrail_atla", "10. kata gelince çıkar, yeni tura girer. Kat Mührü kasarken aç", "azrail atla mühür kule 10. kat")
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
            E(S, g, "Çantayı kendiliğinden boşalt", "onay", a, "hizli_sat", "Kilitli, artılı, taşlı, evrimli ve 4+ efsunlu (beyaz hariç) satılmaz", "satış eşya item")
            self._sat_v = {}
            for k, ad in (("white", "Beyaz"), ("blue", "Mavi"), ("orange", "Turuncu"), ("crimson", "Kızıl")):
                self._sat_v[k] = v = tk.BooleanVar(value=k in a.get("hizli_sat_r", []))
                self.ogeler.append(Oge(S, g, ad + " eşyaları sat", "satis", v, ara="hızlı satış item"))
            E(S, g, "4 efsunlu beyazları da sat", "onay", a, "beyaz4_sat", "Giydiğin, kilitli ve kuşanılacak olan satılmaz", "beyaz 4 efsun satış")
            E(S, g, "Kaç dakikada bir", "sayi", a, "hizli_sat_dk")
            g = "Kendiliğinden kuşan"
            E(S, g, "Daha güçlü eşyayı kuşan", "onay", a, "esya_kusan", "Canavara karşı hangisi daha güçlüyse onu takar. Artılı, taşlı, elit eşyana karışmaz",
              "otomatik giy tak ekipman")
            E(S, g, "Üstünden çıkanı kilitle", "onay", a, "cikan_kilitle", "Bir kez giydiğin eşyayı bot zaten satmaz", "çıkardığım eski eşya kilit")
            g = "Satılmayacak efsunlar"
            E(S, g, "Güzel efsunluyu satma", "onay", a, "efsun_koru", "Seçtiğin renkte, seçtiğin efsunlardan biri varsa saklar",
              "hızlı satış efsun koru")
            E(S, g, "Güzel efsunluyu kilitle", "onay", a, "esya_kilitle", "Oyunda kilitler, elle de satılamaz", "kilit efsun")
            for k, ad in (("white", "Beyaz"), ("blue", "Mavi"), ("orange", "Turuncu"), ("crimson", "Kızıl")):
                E(S, g, ad + " eşyada geçerli", "onay", a, "koru_r_" + k, ara="efsun koru satma renk")
            for k, ad, birim, deger in ana.EFSUNLAR:
                E(S, g, ad, "secim", a, "koru_" + k, ara="efsun koru satma",
                  sec=[("0", "Kapalı"), ("3", birim + str(deger[2]) + "+"), ("4", birim + str(deger[3]))])
            g = "Can iksiri"
            E(S, g, "Otomatik iksir", "onay", a, "iksir_aktif", ara="pot can")
            E(S, g, "İksir tuşu", "tus", a, "iksir_tus")
            E(S, g, "Can yüzde kaçın altına inince", "sayi", a, "iksir_yuzde")
            E(S, g, "İki iksir arası en az (sn)", "sayi", a, "iksir_bekleme")
            E(S, g, "Bitince özle iksir al", "onay", a, "iksir_al", "Oyunun Market'inden alır, mücevher harcamaz", ara="pot market öz")
            E(S, g, "Kaç iksir kalınca alsın", "sayi", a, "iksir_al_alt")
            E(S, g, "Her seferinde kaç tane alsın", "sayi", a, "iksir_al_adet")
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
            E(S, g, "Kısayolla açılınca kendisi başlasın", "onay", a, "oto_basla", "OtoAtak_4Bot.bat ile açılınca karakteri seçip oyuna girer ve başlar", "otomatik başlat karakter")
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

        # ---------------------------------------------------------------- çerçeve
        def _cerceve(self):
            self.buyuk = tk.Frame(self.kok, bg=BG)
            self.yan = Yuzey(self.buyuk, self._ciz_yan, YAN)
            self.ust = Yuzey(self.buyuk, self._ciz_ust)
            self.mini = Yuzey(self.kok, self._ciz_mini)
            for y in (self.yan, self.ust, self.mini):
                y.tik_once = self._tik_once
            self.ara = tk.Entry(self.ust.c, bd=0, highlightthickness=0, relief="flat", bg=KART, fg=YAZ, insertbackground=YAZ,
                                selectbackground="#4a3322", selectforeground=YAZ)
            self.ara_acik = False
            self.ara.bind("<KeyRelease>", self._ara_yazildi)
            self.ara.bind("<FocusIn>", lambda _e: self._ara_durum(True))
            self.ara.bind("<FocusOut>", lambda _e: self._ara_durum(False))
            self.boss_tablo = self.mesaj_kutu = self._sonuc_y = None
            self._boss_durum = self._ozet_yazi = ""
            self._d = {"cal": False, "renk": KIR, "yer": "Durdu"}
            self._ana = self._mini = self._baslik = None
            self._boy_is, self._cekiliyor, self._pb, self._boy_t = None, False, (0, 0), 0.0
            self._boy_sira, self._son_diz = 0.0, None
            self._olcum = {"ara": [], "diz": [], "bas": 0.0, "is": 0.0}
            tk.Misc.bind(self.kok, "<Configure>", self._pencere_boyu, add="+")

        def _ciz_yan(self, c, w, h):
            c.yz(18, 18, "Oto Atak", 21, "bold")
            c.yz(w - 14, 34, "v" + ana.SURUM, 10, r=SOL, yon="e")
            hs, y = self._hesap_renk(), 54
            for n, renk in hs if len(hs) > 1 else ():        # görev çubuğundaki sırayla alt alta
                s, ad = n == ana.KOPYA, "hesap%d" % n
                ic = "#2a1c12" if s else "#232733" if c.uz == ad else KART
                c.resim(12, y, kutu_resmi(c.p(w - 24), c.p(28), c.p(8), ic, KOR if s else CIZ, YAN))
                c.resim(21, y + 10, kutu_resmi(c.p(8), c.p(8), c.p(4), renk, None, ic))
                c.yz(37, y + 14, self._ad(n), 12, "bold" if s else "normal", KOR if s else YAZ, "w", en=w - 24 - 52)
                c.yz(w - 20, y + 14, str(n), 11, r=SOL, yon="e")
                c.tikla(12, y, w - 24, 28, lambda n=n: self.hesap_gec(n), ad)
                y += 31
            y += 6
            ad_boy = max(12, min(40, (h - 100 - y) / len(SAYFALAR)))
            for ad, i in SAYFALAR:
                s, u = ad == self.sayfa, c.uz == ad
                ic = "#2a1c12" if s else "#1a1d26" if u else YAN
                if s or u:
                    c.resim(10, y, kutu_resmi(c.p(w - 20), c.p(ad_boy - 2), c.p(9), ic, None, YAN))
                c.resim(22, y + ad_boy / 2 - 10, ikon(i, KOR if s else SOL, c.p(18), ic))
                c.yz(54, y + ad_boy / 2 - 1, ad, 13, "bold" if s else "normal", KOR if s else "#b9bfcd", "w")
                c.tikla(10, y, w - 20, ad_boy - 2, lambda ad=ad: self.git(ad), ad)
                y += ad_boy
            if kalan is not None:
                c.yz(w / 2, h - (94 if len(hs) > 1 else 58), "E-pin: %d gün kaldı" % int(kalan) if kalan >= 1 else "E-pin: bugün bitiyor", 11, r=SOL, yon="center")
            cal = bot.calisiyor
            if len(hs) > 1:
                c.dugme(12, h - 84, w - 24, 32, "Hepsini" + (" durdur" if cal else " başlat"), lambda: self.ikisi(not bot.calisiyor), KART, ustu=CIZ)
            c.dugme(12, h - 46, w - 24, 32, "Küçük pencere", lambda: self._boyutla(True), KART, ustu=CIZ)

        def _ciz_ust(self, c, w, h):
            d = self._d
            cal = d["cal"]
            c.dugme(w - 130, 0, 130, 42, ("Durdur   " if cal else "Başlat   ") + ana.K_BASLA[0].capitalize(), self.degistir,
                    KOR if cal else YES, KOYU if cal else "#06281a", 14, "bold", kose=10, ustu="#ff9d5c" if cal else "#52e0a0", ad="basla")
            x = w - 130 - 10 - 236
            c.kutu(x, 0, 236, 42, 10)
            c.resim(x + 14, 16, kutu_resmi(c.p(10), c.p(10), c.p(5), d["renk"], None, KART))
            c.yz(x + 32, 21, d["yer"], 12, "bold", yon="w", en=192)
            w = x - 10
            dolu = bool(self.ara.get())
            c.kutu(0, 0, w, 42, 10, kenar=KOR if self.ara_acik else CIZ)
            c.resim(13, 12, ikon("ara", KOR if self.ara_acik else SOL, c.p(17), KART))
            ip = "Esc: temizle" if dolu else "Ctrl+K"
            c.yz(w - 12, 21, ip, 11, r=SOL, yon="e")
            en = w - 38 - 20 - c.olc(ip, 11)
            c.tikla(0, 0, w, 42, self._ara_odak)
            if dolu or self.ara_acik:
                self.ara.configure(font=(F, -c.p(14)))
                c.pencere("ara", self.ara, 38, 8, en, 26)
            else:
                c.yz(39, 21, "Özellik ara: mola, iksir, boss…", 14, r=SOL, yon="w", en=en)
            if self._hata_son:
                c.yz(4, 48, self._hata_son, 12, r=KIR, en=c.boy[0] / c.o - 8)

        # --- boyutlandırma
        def _on(self):
            return self.mini if self.kucuk else self.sonuc or self.sayfa_kutu.get(self.sayfa)

        def _yerles(self):
            """Bütün yüzeyleri pencerenin şimdiki boyuna göre yerine koyar."""
            w, h = self._pb
            if w < 50 or h < 50:
                return
            if self.kucuk:
                self.mini.yer(0, 0, w, h)
                return
            o = C.ScalingTracker.get_widget_scaling(self.kok)
            p = lambda v: round(v * o)
            self.buyuk.place(x=0, y=0, width=w, height=h)
            ust_h = 42 + (22 if self._hata_son else 0)
            self.yan.yer(0, 0, p(176), h)
            self.ust.yer(p(192), p(14), w - p(208), p(ust_h))
            f = self._on()
            if f is not None:
                y = p(14 + ust_h + 10)
                f.yer(p(192), y, w - p(194), h - y)

        def _pencere_boyu(self, e):
            """İçerik pencereyi canlı izler; çizim yetişemezse aradaki adımlar atlanır, son boy hep uygulanır."""
            if e.widget is not self.kok or (e.width, e.height) == self._pb:
                return
            onceki = self._boy_t
            self._pb, self._boy_t = (e.width, e.height), time.monotonic()
            if self._cekiliyor:
                self._olcum["ara"].append(self._boy_t - onceki)
            else:
                self._cekiliyor = True
                self._olcum = {"ara": [], "diz": [], "bas": self._boy_t, "is": time.thread_time()}
            if self._boy_t >= self._boy_sira:
                self._boy_diz()
            if self._boy_is is None:
                self._boy_is = self.kok.after(15, self._boy_uygula)

        def _boy_diz(self):
            if self._son_diz == self._pb:
                return
            t = time.monotonic()
            self._son_diz = self._pb
            self._yerles()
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

        def _teker(self, e):
            f = self._on()
            if not isinstance(f, Yuzey) or not str(e.widget).startswith(str(f)):
                return
            try:
                if e.widget.winfo_class() in ("Text", "Treeview"):     # tablo ve mesaj kutusu kendi kayar
                    return
            except Exception:
                pass
            if f.c.yview() != (0.0, 1.0):
                f.c.yview_scroll((-1 if e.num == 4 or getattr(e, "delta", 0) > 0 else 1) * f.p(70), "units")

        def _sayfa(self, ad):
            f = self.sayfa_kutu.get(ad)
            if f is None:
                k = {"Ana panel": self._ciz_ana, "Bosslar": self._ciz_boss, "Boss ganimeti": self._ciz_ganimet, "Mesajlar": self._ciz_mesaj}.get(ad) or (
                    lambda c, w, h: self._ciz_ayar(c, w, h, [o for o in self.ogeler if o.sayfa == ad]))
                f = self.sayfa_kutu[ad] = Yuzey(self.buyuk, k, kay=True)
                f.tik_once = self._tik_once
            return f

        def git(self, ad):
            self._duz_bitir()
            self.uygula()
            if self.ara.get():
                self.ara.delete(0, "end")
            self._sonuc_kapat()
            f = self._sayfa(ad)
            self.sayfa = ad
            self.kok.focus_set()                     # arama kutusundan çık
            f.imza = None                            # güncel bilgiyle yeniden çizilsin
            self.yan.yenile()
            f.lift()
            self._yerles()
            if not self.kucuk and self._pb[0]:
                if ad == "Bosslar":
                    self._boss_doldur()
                self._tazele_buyuk(self._durum(), self._hata_son)

        def _ciz_ayar(self, c, w, h, ogeler, aranan="", tek=False, y0=0.0):
            """Ayar kartları: geniş pencerede iki sütun, dar pencerede alt alta."""
            gr = {}
            for o in ogeler:
                gr.setdefault(o.grup, []).append(o)
            iki = w >= 690 and not tek
            en = (w - 10) / 2 if iki else w
            y = [y0, y0]
            tah = [0, 0]                             # sütun seçimi boydan bağımsız olsun (kartlar yer değiştirmesin)
            sira = [[], []]
            for g, og in gr.items():
                i = 0 if tah[0] <= tah[1] else 1
                sira[i].append((g, og))
                tah[i] += 60 + sum(44 if o.acik else 34 for o in og)
            for i in (0, 1):
                k = i if iki else 0
                for g, og in sira[i]:
                    x = k * (en + 10)
                    no = c.kart(x, y[k], en, g)
                    yy = y[k] + 38
                    for o in og:
                        yy += self._satir(c, o, x + 14, yy, en - 28, aranan, tek)
                    c.kutu_boy(no, x, y[k], en, yy + 8 - y[k])
                    y[k] = yy + 18
            return max(y) + 4

        # ---------------------------------------------------------------- arama
        def _ara_durum(self, acik):
            if acik != self.ara_acik:
                self.ara_acik = acik
                self.ust.yenile()

        def _ara_odak(self):
            if self.kucuk:
                self._boyutla(False)
            self._ara_durum(True)
            self.ust.c.update_idletasks()
            self.ara.focus_set()
            return "break"

        def _ara_temizle(self):
            if self.duz:
                self.duz[1].set(self.duz[3])         # yazılanı geri al
                self._duz_bitir()
                return
            if self.ara.get():
                self.ara.delete(0, "end")
                self._sonuc_goster()
            self.kok.focus_set()

        def _ara_yazildi(self, _e=None):
            if self._ara_is:
                self.kok.after_cancel(self._ara_is)
            self._ara_is = self.kok.after(120, self._sonuc_goster)

        def _sonuc_kapat(self):
            if self.sonuc is not None:
                self.sonuc.place_forget()
                self.sonuc = None
            self._son_ara = ""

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
            if metin == getattr(self, "_son_ara", "") and bool(metin) == (self.sonuc is not None):
                self.ust.yenile()
                return
            self._duz_bitir()
            self.uygula()
            if not metin:
                self._sonuc_kapat()
                self.sayfa_kutu[self.sayfa].imza = None
                self.ust.yenile()
                self._yerles()
                self._tazele_buyuk(self._durum(), self._hata_son)
                return
            self._son_ara = metin
            self._bulunan = self.bul(metin)
            if self._sonuc_y is None:
                self._sonuc_y = Yuzey(self.buyuk, self._ciz_sonuc, kay=True)
                self._sonuc_y.tik_once = self._tik_once
            self.sonuc = f = self._sonuc_y
            f.boy = (0, 0)
            f.c.yview_moveto(0)
            tk.Misc.lift(f)
            self.ust.yenile()
            self._yerles()

        def _ciz_sonuc(self, c, w, h):
            r = self._bulunan
            if not r:
                c.yz(4, 8, "\"%s\" için bir özellik bulunamadı. Başka bir kelime dene." % self._son_ara, 13, r=SOL, en=w)
                return h
            t = "%d sonuç. Buradan değiştirebilirsin." % len(r)
            if len(r) > 14:
                t = "%d sonuçtan ilk 14'ü. Daha çok yazarsan liste daralır." % len(r)
            c.yz(4, 2, t, 12, r=SOL)
            return self._ciz_ayar(c, w, h, r[:14], sade(self._son_ara), True, 26)

        # ---------------------------------------------------------------- ayar satırları
        def _mod_sec(self, k, ac_):
            """Balık / bahçe / zindan düğmesi: aynı anda yalnızca biri açık olur, kapatınca saldırıya döner."""
            self._v_mod.set(k if ac_ else "saldiri")
            self.uygula()

        def _tekrar(self):
            f = self._on()
            if f is not None:
                f.yenile()

        def _cevir(self, o):
            """Aç/kapat düğmesine tıklandı."""
            yeni = not o.v.get()
            if o.tur == "mod":
                self._mod_sec(o.sec, yeni)
            else:
                o.v.set(yeni)
                if o.tur == "satis":
                    self._sat_degisti()
                else:
                    self.uygula()
            self._tekrar()

        def _sec(self, v, k):
            v.set(k)
            self.uygula()
            self._tekrar()

        def _satir(self, c, o, x, y, w, aranan="", yer=False):
            """Bir ayar satırını çizer, boyunu döndürür."""
            t = o.tur
            if t == "metin":
                m = o.v.get()
                return c.paragraf(x, y + 1, m, w) + 7 if m else 0
            en = {"onay": 38, "mod": 38, "satis": 38, "ikili": 110, "okey": 80, "kanal": 0, "yazi": 130}.get(t, 70)
            if t == "secim":
                en = c.secim_en(o.sec)
            alt = (o.sayfa + ((" · " + o.acik) if o.acik else "")) if yer else o.acik
            tw = w - en - 12
            sat = c.bol(alt, tw, 11) if alt else []
            b1, b2 = c.satir_boy(13), c.satir_boy(11)
            th = b1 + len(sat) * b2
            boy = max(th, 20 if en == 38 else 28 if en else 0)
            ty, my = y + (boy - th) / 2, y + boy / 2
            i = o.ad_s.find(aranan) if aranan else -1
            if i >= 0:
                xx, n = x, i + len(aranan)
                for par, vur in ((o.ad[:i], 0), (o.ad[i:n], 1), (o.ad[n:], 0)):
                    if par:
                        c.yz(xx, ty, par, 13, "bold" if vur else "normal", KOR if vur else YAZ)
                        xx += c.olc(par, 13, "bold" if vur else "normal")
            else:
                c.yz(x, ty, o.ad, 13, en=tw)
            if sat:
                c.paragraf(x, ty + b1, "\n".join(sat), 9999, 11)
            sx = x + w - en
            if en == 38:
                c.anahtar(sx, my - 10, o.v.get(), lambda: self._cevir(o))
                c.tikla(x, y, tw, boy, lambda: self._cevir(o))
            elif t == "ikili":
                self._alan(c, sx, my - 14, 62, o.v2)
                c.anahtar(sx + 72, my - 10, o.v.get(), lambda: self._cevir(o))
            elif t == "secim":
                c.secim(sx, my - 15, o.sec, o.v.get(), lambda k: self._sec(o.v, k))
            elif t == "okey":
                c.dugme(sx, my - 14, 80, 28, o.v.get(), self.okey_degistir, dis=KART, ad="okey")
            elif t == "kanal":
                self._alan(c, x, y + boy + 5, w - 112, o.v, "left")
                c.dugme(x + w - 106, y + boy + 5, 50, 28, "Yeni", lambda: (self._konu_yeni(), self._tekrar()), dis=KART)
                c.dugme(x + w - 50, y + boy + 5, 50, 28, "Dene", lambda: (self._konu_dene(), self._tekrar()), dis=KART)
                boy += 35
            else:
                self._alan(c, sx, my - 14, en, o.v)
            return boy + 8

        def _alan(self, c, x, y, w, v, hiza="center"):
            """Yazı kutusu: çizilmiş durur, tıklanınca gerçek kutuya dönüşür."""
            acik = self.duz is not None and self.duz[0] is c and self.duz[1] is v
            c.kutu(x, y, w, 28, 6, IC, KOR if acik else "#343948", KART)
            c.alan_l.append((v, hiza))
            if acik:
                self.duz[2].configure(font=(F, -c.p(13)))
                c.pencere("duz", self.duz[2], x + 6, y + 4, w - 12, 20)
            else:
                t = v.get()
                if hiza == "center":
                    c.yz(x + w / 2, y + 14, t, 13, yon="center", en=w - 10)
                else:
                    c.yz(x + 8, y + 14, t, 13, yon="w", en=w - 16)
                c.tikla(x, y, w, 28, lambda: self._duzenle(c, v, hiza))

        def _duzenle(self, c, v, hiza="center"):
            self._duz_bitir()
            e = tk.Entry(c.c, textvariable=v, justify=hiza, bd=0, highlightthickness=0, relief="flat", bg=IC, fg=YAZ,
                         insertbackground=YAZ, selectbackground="#4a3322", selectforeground=YAZ)
            self.duz = (c, v, e, v.get())
            c.yenile()
            c.c.update_idletasks()                   # odak verilebilsin diye kutu önce ekrana gelsin
            e.focus_set()
            e.select_range(0, "end")
            e.icursor("end")
            e.bind("<Return>", lambda _e: self._duz_bitir())
            e.bind("<FocusOut>", lambda _e: self.duz and self.duz[2] is e and self._duz_bitir())

            def sonraki(ev):
                sira = [x[0] for x in c.alan_l]
                i = sira.index(v) if v in sira else 0
                y = c.alan_l[(i + (-1 if ev.state & 1 else 1)) % len(c.alan_l)]
                self._duzenle(c, *y)
                return "break"
            e.bind("<Tab>", sonraki)

        def _tik_once(self):
            """Boş bir yere ya da düğmeye tıklandı: açık yazı kutusundan / aramadan çık."""
            self._duz_bitir()
            if self.ara_acik:
                self.kok.focus_set()

        def _duz_bitir(self):
            """Açık yazı kutusunu kapatır ve ayarı kaydeder."""
            if self.duz is None:
                return
            c, _v, e, _eski = self.duz
            self.duz = None
            c.pencere_sil("duz")
            e.destroy()
            self.uygula()
            c.yenile()

        # ---------------------------------------------------------------- ana panel, bosslar, mesajlar
        def _ana_veri(self, d):
            """Ana panelde görünen her şey (değişmediyse yeniden çizilmez)."""
            b, o, simdi = bot, bot.ozet, time.time()
            v = {"mod": self._v_mod.get(), "kontrol": self._kontrol_yazi(), "can": d["can"], "hedef": d["hedef"], "xp": d["xp"],
                 "cal": d["cal"], "lv": "Sv. %d" % d["lv"] if d["lv"] else "", "tp_n": len(self._tp)}
            eks = getattr(b, "_xp_eksik", None)
            if d["hiz"] and eks and eks[0] > 0:
                dk = int(eks[0] / d["hiz"] * 60)
                v["sv"] = "Seviyeye yaklaşık " + ("%d sa %d dk" % (dk // 60, dk % 60) if dk >= 60 else "%d dk" % max(1, dk))
            else:
                v["sv"] = "Seviye süresi bot çalışınca hesaplanır"
            s = int(d["sure"])
            v["sure"] = "%d sa %d dk çalıştı" % (s // 3600, s % 3600 // 60) if s >= 3600 else "%d dk çalıştı" % (s // 60) if s else ""
            v["kazanc"] = (kisa(d["hiz"]), "+" + ana.sayi_yaz(o.get("oz", 0)), "+" + ana.sayi_yaz(o.get("muc", 0)), str(o["olum"]))
            tk_, sirada, z = self.takip, None, []
            for k, ad, ayar, har in KULELER:
                kl = tk_.zindan[k] - simdi if k in tk_.zindan else None
                if kl is not None and kl > 0:
                    self._zmax[k] = max(self._zmax.get(k, 1), kl)
                cer = IC
                if har == d["harita"]:
                    t, r, x, cer = "İçeride", YES, 1, YES
                elif k in tk_.zindan_kapali:
                    t, r, x = "Açılmadı", "#5d6373", 0
                elif not b.ayar.get(ayar):
                    t, r, x = "Seçili değil", "#5d6373", 0
                elif kl is None:
                    t, r, x = "—", SOL, 0
                elif kl <= 0:
                    t, r, x = "Hazır", KOR, 1
                else:
                    t, r, x = ("%d sa %d dk" % (kl // 3600, kl % 3600 // 60) if kl >= 3600 else "%d dk" % (kl // 60 + 1)), SOL, round(1 - kl / self._zmax[k], 2)
                if r in (KOR, SOL) and kl is not None and (sirada is None or max(0, kl) < sirada[0]):
                    sirada = (max(0, kl), ad)
                z.append((ad, t, r, x, cer))
            v["zin"], v["sirada"] = z, "sıradaki: " + sirada[1] if sirada else ""
            hs = []
            for n in range(1, 5):
                x = self._hesaplar.get(n)
                acik = bool(x) and simdi - x.get("t", 0) < 12
                hs.append((x["renk"], x["yer"], x.get("can") or 0, self._ad(n)) if acik else ("#3a3f4d", "Kapalı", -1, self._ad(n)))
            v["hes"] = hs
            v["mes"] = list(reversed(bot.mesajlar[-6:]))
            return v

        def _cubuk_satiri(self, c, x, y, w, ad, v, renk, yok, dis):
            c.yz(x, y + 9, ad, 12, r=SOL, yon="w")
            c.yz(x + w, y + 9, yok if v is None else "%%%d" % v, 12, "bold", yon="e")
            c.cubuk(x + 56, y + 5, w - 56 - 48, 9, (v or 0) / 100, renk, IC, dis)

        def _ciz_ana(self, c, w, h):
            v = self._ana or self._ana_veri(self._durum())
            c.yz(4, 15, "Başlat'a basınca", 12, r=SOL, yon="w")
            x = 4 + c.olc("Başlat'a basınca", 12) + 10
            c.secim(x, 0, MODLAR, v["mod"], lambda k: (self._sec(self._v_mod, k), self._ana_simdi()), dis=BG)
            x += c.secim_en(MODLAR) + 12
            c.yz(w - 4, 15, v["kontrol"], 12, r=SOL, yon="e", en=max(0, w - x - 4))
            y, yok = 40, "yok" if v["cal"] else "—"
            en1 = (w - 10) * 5 / 11
            x2, en2 = en1 + 10, w - en1 - 10
            c.kart(0, y, en1, "Karakter", v["lv"], h=142)
            for i, (ad, k, r) in enumerate((("Can", "can", YES), ("Hedef", "hedef", KIR), ("Seviye", "xp", MAV))):
                self._cubuk_satiri(c, 14, y + 38 + i * 24, en1 - 28, ad, v[k], r, yok if k == "hedef" else "—", KART)
            c.yz(14, y + 115, v["sv"], 12, r=SOL, en=en1 - 28)
            c.kart(x2, y, en2, "Saatlik TP", v["sure"], h=142)
            for i, (t, ad) in enumerate(zip(v["kazanc"], ("TP / saat", "Öz", "Mücevher", "Ölüm"))):
                xx = x2 + 14 + i * (en2 - 28) / 4
                c.yz(xx, y + 34, t, 16, "bold", KOR if i == 0 else YAZ, en=(en2 - 28) / 4 - 6)
                c.yz(xx, y + 55, ad, 11, r=SOL)
            self._grafik(c, x2 + 16, y + 80, en2 - 32, 48)
            y += 152
            c.kart(0, y, w, "Zindanlar", v["sirada"], h=112)
            n = len(v["zin"])
            g = (w - 28 - 8 * (n - 1)) / n
            cu = min(80, g - 16)
            for i, (ad, t, r, x, cer) in enumerate(v["zin"]):
                xx = 14 + i * (g + 8)
                c.kutu(xx, y + 38, g, 62, 9, IC, cer, KART)
                c.yz(xx + g / 2, y + 56, ad, 12, "bold", yon="center", en=g - 8)
                c.yz(xx + g / 2, y + 73, t, 12, r=r, yon="center", en=g - 8)
                c.cubuk(xx + g / 2 - cu / 2, y + 87, cu, 4, x, r, CIZ, IC)
                c.tikla(xx, y + 38, g, 62, lambda: self.git("Zindanlar"))
            y += 122
            en = (w - 10) / 2
            boy = max(164, h - y - 14)
            c.kart(0, y, en, "Bütün hesaplar", "%d açık" % sum(x[2] >= 0 for x in v["hes"]), h=boy)
            for i, (r, t, can, ad) in enumerate(v["hes"]):
                yy = y + 38 + i * 30
                c.kutu(12, yy, en - 24, 26, 8, IC, IC, KART)
                c.resim(23, yy + 8, kutu_resmi(c.p(10), c.p(10), c.p(5), r, None, IC))
                c.yz(41, yy + 13, ad, 12, "bold", yon="w", en=86)
                c.yz(133, yy + 13, t, 12, r=SOL, yon="w", en=en - 133 - 88)
                c.cubuk(en - 24 - 54, yy + 10, 54, 6, max(0, can) / 100, YES if can >= 50 else SAR if can >= 25 else KIR, CIZ, IC)
            c.kart(en + 10, y, en, "Son mesajlar", h=boy)
            for i, m in enumerate(v["mes"][:max(1, int((boy - 44) // 24))]):
                c.yz(en + 24, y + 40 + i * 24, m[:5], 12, r=SOL)
                c.yz(en + 66, y + 40 + i * 24, m[9:], 12, en=en - 70)
            return y + boy + 14

        def _ana_simdi(self):
            self._ana = self._ana_veri(self._durum())
            self._tekrar()

        def _grafik(self, c, x, y, w, h):
            cc, p = c.c, c.p
            for j in range(1, 4):
                cc.create_line(p(x), p(y + h * j / 4), p(x + w), p(y + h * j / 4), fill=CIZ)
            v = []                                   # her nokta: önceki 10 dakikanın saatlik hızı
            for i in range(1, len(self._tp)):
                j = max(0, i - 10)
                dt = self._tp[i][0] - self._tp[j][0]
                v.append((self._tp[i][1] - self._tp[j][1]) * 3600 / dt if dt > 0 else 0)
            v = v[-120:]
            if len(v) < 2:
                t = "Bot çalıştıkça grafik burada oluşur"
                e = c.olc(t, 12) / 2 + 8
                cc.create_rectangle(p(x + w / 2 - e), p(y + h / 2 - 8), p(x + w / 2 + e), p(y + h / 2 + 8), fill=KART, width=0)
                c.yz(x + w / 2, y + h / 2, t, 12, r=SOL, yon="center")
                return
            mx = max(max(v), 1) * 1.1
            n = [(p(x + i / (len(v) - 1) * (w - 6)), p(y + h - 2 - a / mx * (h - 6))) for i, a in enumerate(v)]
            cc.create_polygon([(n[0][0], p(y + h))] + n + [(n[-1][0], p(y + h))], fill="#33241a", outline="")
            cc.create_line(n, fill=KOR, width=max(1, p(2)))
            X, Y = n[-1]
            cc.create_image(X, Y, image=kutu_resmi(p(8), p(8), p(4), KOR, None, KART))

        def _tablo_kur(self, c):
            st = ttk.Style(self.kok)
            st.theme_use("clam")
            st.configure("Oa.Treeview", background=KART, fieldbackground=KART, foreground=YAZ, borderwidth=0)
            st.configure("Oa.Treeview.Heading", background=IC, foreground=SOL, borderwidth=0, relief="flat")
            st.map("Oa.Treeview", background=[("selected", "#2a1c12")], foreground=[("selected", KOR)])
            st.map("Oa.Treeview.Heading", background=[("active", IC)])
            st.layout("Oa.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
            t = self.boss_tablo = ttk.Treeview(c.c, columns=("harita", "sv", "saat", "kalan", "sure"), style="Oa.Treeview", height=2)
            self.boss_kay = Kay(c.c, t, KART)
            t.configure(yscrollcommand=self.boss_kay.set)
            for kk, ad, gen in (("#0", "Boss", 170), ("harita", "Harita", 140), ("sv", "Sv", 40), ("saat", "Doğuş", 85),
                                ("kalan", "Kalan", 110), ("sure", "Doğma süresi", 110)):
                t.heading(kk, text=ad, anchor="w")
                t.column(kk, width=c.p(gen), minwidth=c.p(30), anchor="w", stretch=True)

        def _ciz_boss(self, c, w, h):
            if ana.IKINCI:
                no = c.kart(0, 0, w, "Boss takibi")
                b = c.paragraf(14, 38, "Boss süreleri ve uyarıları 1. hesabın penceresinde. İki kez uyarı gelmesin diye burada kapalı.", w - 28, 13)
                c.kutu_boy(no, 0, 0, w, 52 + b)
                return h
            if self.boss_tablo is None:
                self._tablo_kur(c)
            og = [o for o in self.ogeler if o.sayfa == "Bosslar"]
            alt = 172
            boy = max(200, h - alt - 24)
            st = ttk.Style(self.kok)
            st.configure("Oa.Treeview", rowheight=c.p(27), font=(F, -c.p(13)))
            st.configure("Oa.Treeview.Heading", font=(F, -c.p(13)))
            c.kart(0, 0, w, "Boss süreleri", self._boss_durum, h=boy)
            c.pencere("tablo", self.boss_tablo, 12, 38, w - 34, boy - 50)
            c.pencere("tkay", self.boss_kay, w - 18, 64, 8, boy - 78)
            y = boy + 10
            no = c.kart(0, y, w, "Boss uyarıları")
            en, son = (w - 28 - 30) / 2, 0
            for i, par in enumerate((og[:3], og[3:])):
                yy = y + 38
                for o in par:
                    yy += self._satir(c, o, 14 + i * (en + 30), yy, en)
                son = max(son, yy)
            c.kutu_boy(no, 0, y, w, son + 8 - y)
            return son + 22

        def _ciz_ganimet(self, c, w, h):
            l, y, gun = bot.boss_defteri(), 0, None
            if not l:
                no = c.kart(0, 0, w, "Boss ganimeti")
                y = 38 + c.paragraf(14, 38, "Henüz kayıt yok. Bot bir boss kesince ne düştüğü burada yazacak.", w - 28, 13) + 14
                c.kutu_boy(no, 0, 0, w, y)
                return y + 14
            for g in dict.fromkeys(x[0] for x in l):         # her güne bir kutu, en yenisi üstte
                no, yy = c.kart(0, y, w, g), y + 42
                for _g, saat, ad, ne in (x for x in l if x[0] == g):
                    c.yz(14, yy + 9, saat, 12, r=SOL, yon="w")
                    c.yz(62, yy + 9, ad, 14, "bold", KOR, "w", en=w - 76)
                    yy += 22
                    yy += c.paragraf(62, yy, ne, w - 76, 13, YAZ if ne != "ganimeti kaydedilmemiş" else SOL) + 12
                c.kutu_boy(no, 0, y, w, yy - y)
                y = yy + 10
            return y + 4

        def _ciz_mesaj(self, c, w, h):
            if self.mesaj_kutu is None:
                m = self.mesaj_kutu = tk.Text(c.c, bg=IC, fg=YAZ, wrap="word", state="disabled", bd=0, highlightthickness=0, padx=10, pady=8,
                                              selectbackground="#4a3322", selectforeground=YAZ, insertbackground=YAZ, cursor="arrow")
                self.mesaj_kay = Kay(c.c, m, KART)
                m.configure(yscrollcommand=self.mesaj_kay.set)
                self._mesaj_sayi = max(0, bot.mesaj_no - len(bot.mesajlar))
            self.mesaj_kutu.configure(font=(F, -c.p(12)))
            no = c.kart(0, 0, w, "Durum")
            y = 38 + c.paragraf(14, 38, self._ozet_yazi or self._ozet(), w - 28) + 12
            c.kutu_boy(no, 0, 0, w, y)
            y += 10
            boy = max(160, h - y - 14)
            c.kart(0, y, w, "Mesajlar", h=boy)
            c.pencere("mesaj", self.mesaj_kutu, 12, y + 38, w - 36, boy - 50)
            c.pencere("mkay", self.mesaj_kay, w - 18, y + 38, 8, boy - 50)
            return y + boy + 14

        def _ozet(self):
            return bot.ozet_yazi() + "\n" + (bot.rapor_yazi() + "\n" if bot.rapor_yazi() else "") + self._kontrol_yazi() + "\nBasılan (%d): %s" % (bot.basis_sayisi, " ".join(bot.son_tuslar) or "—")

        def _mesaj_doldur(self):
            if bot.mesaj_no != self._mesaj_sayi:
                n = min(bot.mesaj_no - self._mesaj_sayi, len(bot.mesajlar))
                self._mesaj_sayi = bot.mesaj_no
                m = self.mesaj_kutu
                m.configure(state="normal")
                for t in bot.mesajlar[-n:]:
                    m.insert("end", t + "\n")
                m.delete("1.0", "end-300l")
                m.see("end")
                m.configure(state="disabled")

        # ---------------------------------------------------------------- küçük pencere
        def _ciz_mini(self, c, w, h):
            v = self._mini or (False, KIR, "", "Durdu", False, None, None, self._kontrol_kisa(), "")
            cal, renk, tp, yer, hata, can, hedef, (kon, yakin), _kar = v
            c.resim(16, 18, kutu_resmi(c.p(11), c.p(11), c.p(6), renk, None, BG))
            ad = self._ad(ana.KOPYA) + (" ⇄" if len(ana.hesaplar()) > 1 else "")
            c.yz(35, 23, ad, 14, "bold", KOR if c.uz == "gec" else YAZ, yon="w")
            c.tikla(10, 8, 30 + c.olc(ad, 14, "bold"), 30, lambda: self.hesap_gec(self._sonraki_hesap()), "gec")
            x = 35 + c.olc(ad, 14, "bold") + 10
            c.yz(x, 23, kon, 12, r=SAR if yakin else SOL, yon="w", en=max(0, w - 14 - c.olc(tp, 12, "bold") - 8 - x))
            c.yz(w - 14, 23, tp, 12, "bold", KOR, "e")
            c.yz(14, 48, yer, 12, r=KIR if hata else SOL, yon="w", en=w - 28)
            self._cubuk_satiri(c, 14, 62, w - 28, "Can", can, YES, "—", BG)
            self._cubuk_satiri(c, 14, 86, w - 28, "Hedef", hedef, KIR, "yok" if cal else "—", BG)
            tus, y = "  " + ana.K_BASLA[0].capitalize(), h - 46
            e = (w - 24 - 62 - 16) / 2
            c.dugme(12, y, e, 34, "Başlat" + tus, None if cal else self.degistir, "#1d2029" if cal else YES, "#5d6373" if cal else "#06281a",
                    13, "bold", ustu="#52e0a0")
            c.dugme(20 + e, y, e, 34, "Durdur" + tus, self.degistir if cal else None, KOR if cal else "#1d2029", KOYU if cal else "#5d6373",
                    13, "bold", ustu="#ff9d5c")
            c.dugme(w - 74, y, 62, 34, "Büyüt", lambda: self._boyutla(False))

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
                self.buyuk.place_forget()
            else:
                self.mini.place_forget()
            self._pb, self._son_diz = (0, 0), None
            en, boy = KUCUK_BOY if kucuk else BUYUK_BOY
            self.kok.minsize(*(KUCUK_BOY if kucuk else (780, 545)))
            g = str(a.get("boy_kucuk" if kucuk else "boy_buyuk") or "")
            if not re.fullmatch(r"\d+x\d+", g):
                g = "%dx%d" % (en, boy)
            m = KUCUK_BOY if kucuk else (780, 545)     # kayıtlı boy bozuksa (simge durumundayken kaydedilmiş gibi) en küçük boya çek
            g = "%dx%d" % tuple(max(x, int(n)) for x, n in zip(m, g.split("x")))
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
            self.kok.update_idletasks()
            if kucuk or self.kok.winfo_width() > 400:                         # boy olayını bekleme
                if self._pb == (0, 0):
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
            yer = ana.HARITA_ADI.get(har) or {"dragon": "Ejder Kulesi", "icetower": "Buzul Kulesi", "crypt": "Kadim Mahzen", "village": "Köy"}.get(har, "")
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
            if time.monotonic() - self._boy_t > 0.6:
                # güvence: boy olayı ya da zamanlayıcı kaçtıysa, ya da ekran ölçeği değiştiyse yeniden yerleştir
                boy = (self.kok.winfo_width(), self.kok.winfo_height())
                o = C.ScalingTracker.get_widget_scaling(self.kok)
                if boy[0] > 50 and (boy != self._son_diz or o != getattr(self, "_son_olcek", o)):
                    if o != getattr(self, "_son_olcek", o):
                        for y in [self.yan, self.ust, self.mini, self._sonuc_y] + list(self.sayfa_kutu.values()):
                            if y is not None:
                                y.boy = (0, 0)
                    self._pb = boy
                    self._son_diz, self._cekiliyor = None, False
                    self._boy_diz()
                self._son_olcek = o
            if self._cekiliyor:                      # pencere boyutlandırılıyor
                return
            self._tur += 1
            d = self._durum()
            simdi = time.time()
            if d["cal"] and simdi - self._tp_t >= 60:
                self._tp_t = simdi
                self._tp.append((d["sure"], b.ozet["tp"]))
                del self._tp[:-140]
            self._paylas(d)
            hata = b.hata or ("Ön plan modu: tuşlar öndeki pencereye gider. Oyunu OtoAtak_Tarayici.bat ile aç."
                              if d["cal"] and b.arka is None else "")
            if self.kucuk:
                self._mini = (d["cal"], d["renk"], (kisa(d["hiz"]) + " TP/sa") if d["hiz"] else "", hata or d["yer"], bool(hata), d["can"], d["hedef"], self._kontrol_kisa(), self._ad(ana.KOPYA))
                self.mini.guncelle(self._mini)
            else:
                self._tazele_buyuk(d, hata)
            g, self._son_yer = getattr(self, "_son_yer", ""), self.kok.geometry()
            if self._tur % 5 == 0 and g == self._son_yer:   # pencere taşınırken karışma; 2 saniyede bir: en üstte tut
                ana.ustte_tut(self.kok, bool(b.ayar.get("hep_ustte", True)))

        def _tazele_buyuk(self, d, hata):
            b, c = bot, d["cal"]
            self._d = d
            if hata != self._hata_son:
                self._hata_son = hata
                self._yerles()
            self.ust.guncelle((c, d["renk"], d["yer"], hata))
            if self._baslik != self._ad(ana.KOPYA):
                self._baslik = self._ad(ana.KOPYA)
                self.kok.title("Oto Atak · %s  v%s" % (self._baslik, ana.SURUM))
            self.yan.guncelle((c, self.sayfa, [(n, x, self._ad(n)) for n, x in self._hesap_renk()]))
            mod = b.ayar.get("mod")
            sm = lambda t: ("\nŞu an: " + (t or "—"))
            self.balik_etiket.config(text=b.balik_ozet() + (sm({"hazir": "olta atılıyor", "bekle": "şamandıra suda, bekleniyor", "vurdu": "vurdu!",
                                     "tut": "balık çekiliyor", "sonuc": "sonuç", "yok": "\"Olta At\" düğmesi yok"}.get(b._balik_faz)) if c and mod == "balik" else ""))
            self.bahce_etiket.config(text=b.bahce_ozet() + (sm(b._bahce_durum) if c and mod == "bahce" else ""))
            self.kule_etiket.config(text=b.kule_ozet() + (sm(b._kule_durum) if c and mod == "kule" else ""))
            self.okey_etiket.config(text=b.okey_durum or "")
            self.okey_yazi.config(text="Durdur" if b._okey_calisiyor else "Oyna")
            f = self._on()
            if f is None:
                return
            if self.sonuc is None and self.sayfa == "Ana panel":
                self._ana = self._ana_veri(d)
                f.guncelle(self._ana)
            elif self.sonuc is None and self.sayfa == "Mesajlar":
                self._ozet_yazi = self._ozet()
                f.guncelle(self._ozet_yazi)
                if self.mesaj_kutu is not None:
                    self._mesaj_doldur()
            elif self.sonuc is None and self.sayfa == "Boss ganimeti":
                f.guncelle(tuple(bot.boss_defteri()))
            else:
                og = self._bulunan if self.sonuc is not None else [o for o in self.ogeler if o.sayfa == self.sayfa]
                f.guncelle((self._boss_durum if self.sayfa == "Bosslar" else "",
                            [(o.ad, o.v.get(), o.v2.get() if o.v2 is not None else 0) for o in og]))

        def _kontrol_kisa(self):
            """Küçük pencere için: (yazı, yaklaştı mı)."""
            kk = bot.kontrol_kalan()
            if kk is None:
                return "Kontrol: —", False
            if kk[0] <= 0:
                return "Kontrol: her an", True
            return "Kontrol: %d-%d dk" % (kk[0] // 60, kk[1] // 60 + 1), kk[0] <= 180

        def _kontrol_yazi(self):
            kk = bot.kontrol_kalan()
            if kk is None:
                return "Bot kontrolü: ilk kontrolden sonra sayılır"
            if kk[0] <= 0:
                return "Bot kontrolü: her an gelebilir"
            return "Bot kontrolü: %d-%d dk sonra" % (kk[0] // 60, kk[1] // 60 + 1)

        # ---------------------------------------------------------------- hesaplar arası paylaşım
        def _dosya(self, n):
            return os.path.join(ana._KLASOR, "oto_atak_durum_%d.json" % n)

        def _paylas(self, d):
            """Her hesap durumunu küçük bir dosyaya yazar; ana panel hepsini okur (2 saniyede bir)."""
            ben = {"t": time.time(), "yer": d["yer"], "renk": d["renk"], "can": d["can"], "ad": bot.karakter}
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
            if self.sayfa == "Bosslar" and not ana.IKINCI and not self.kucuk and self.boss_tablo is not None:
                t, st = self.boss_tablo, self.takip.satirlar()
                var = t.get_children()
                for i, x in enumerate(st):
                    if i < len(var):
                        t.item(var[i], text=x[0], values=x[1:])
                    else:
                        t.insert("", "end", text=x[0], values=x[1:])
                for k in var[len(st):]:
                    t.delete(k)
                self._boss_durum = self.takip.durum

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

        # ---------------------------------------------------------------- iki hesap tek uygulama
        def _hesap_renk(self):
            r, simdi = [], time.time()
            for n in sorted({*ana.hesaplar(), ana.KOPYA}):
                x = self._hesaplar.get(n) or {}
                try:
                    taze = simdi - float(x.get("t") or 0) < 10
                except (TypeError, ValueError):
                    taze = False
                r.append((n, x.get("renk") if taze else "#4a5060"))
            return r

        def _ad(self, n):
            """O oyunda şu an açık olan karakterin adı; okunamadıysa Bot 1-4."""
            if n == ana.KOPYA:
                return bot.karakter or ana.hesap_adi(n)
            x = self._hesaplar.get(n) or {}
            try:
                taze = time.time() - float(x.get("t") or 0) < 30
            except (TypeError, ValueError):
                taze = False
            return (str(x.get("ad") or "")[:24] if taze else "") or ana.hesap_adi(n)

        def _sonraki_hesap(self):
            l = sorted({*ana.hesaplar(), ana.KOPYA})
            return l[(l.index(ana.KOPYA) + 1) % len(l)]

        def gizle(self):
            self.kok.withdraw()

        def hesap_gec(self, n):
            """Öbür hesabın penceresini aynı yerde göster; o açılınca bu gizlenir."""
            if n == ana.KOPYA:
                return
            self.uygula()
            self._boy_sakla()
            m = {"is": "goster", "yer": self.kok.geometry(), "kucuk": self.kucuk, "kimden": ana.KOPYA}
            if ana.hesap_acik(n):
                basildi = time.time()
                try:                                  # öbür pencere öne gelebilsin (Windows izin ister)
                    import ctypes
                    ctypes.windll.user32.AllowSetForegroundWindow(-1)
                except (AttributeError, OSError):
                    pass
                ana.hesap_soyle(n, m)

                def bak(tekrar=True):
                    if self.kok.state() == "withdrawn" or getattr(self, "_gizlendi", 0) >= basildi:
                        return                        # geçildi (belki hemen geri dönüldü)
                    try:
                        taze = time.time() - float((self._hesaplar.get(n) or {}).get("t") or 0) < 15
                    except (TypeError, ValueError):
                        taze = False
                    if taze:                          # aynı uygulamanın botu, yalnızca geç cevap verdi: bir kez daha iste
                        if tekrar:
                            ana.hesap_soyle(n, m)
                            self.kok.after(2500, bak, False)
                    else:                             # eski klasörden açılmış program cevap vermez
                        self._bildirim(self._ad(n), "%s için eski Oto Atak açık. Onu kapat, sonra yeniden bas." % self._ad(n))
                self.kok.after(2500, bak)
                return
            ana.oyun_ac(n)
            ana.hesap_ac(n, "--gizli")

            def bekle(kalan=60):                      # açılınca geç (en çok 30 sn)
                if ana.hesap_acik(n):
                    self.kok.after(2500, lambda: ana.hesap_soyle(n, m))
                elif kalan:
                    self.kok.after(500, bekle, kalan - 1)
                else:
                    bot.log("%s açılamadı." % self._ad(n))
            self.kok.after(500, bekle)

        def ikisi(self, cal):
            for n in ana.hesaplar():
                if n != ana.KOPYA:
                    ana.hesap_soyle(n, {"is": "calis", "cal": cal})
            if bot.calisiyor != cal:
                self.degistir()

        def hesap_mesaj(self, m):
            i = m.get("is")
            if i == "goster":
                yer = str(m.get("yer") or "")
                if not re.fullmatch(r"\d+x\d+\+-?\d+\+-?\d+", yer):
                    yer = ""
                if yer:
                    if bool(m.get("kucuk")) != self.kucuk:
                        self._boyutla(bool(m.get("kucuk")))
                    self.kok.geometry(yer)
                gizli = self.kok.state() == "withdrawn"
                if gizli:                              # içi çizilmeden görünürse ekran bir an beyazlıyor: saydamken çiz
                    self.kok.attributes("-alpha", 0.0)
                self.kok.deiconify()
                if yer:
                    self.kok.geometry(yer)             # gizliyken verilen yer her zaman tutmuyor
                self._tazele_simdi()
                self.kok.update_idletasks()
                self.kok.after(120 if gizli else 1, self._gorun, m.get("kimden"))
            elif i == "gizlen":
                self._gizlendi = time.time()
                self.gizle()
            elif i == "calis" and bot.calisiyor != bool(m.get("cal")):
                self.degistir()
            elif i == "basla":
                import threading
                threading.Thread(target=ana.oto_basla, args=(bot, self), daemon=True).start()
            elif i == "kapat" and self.kok.state() == "withdrawn":      # yalnızca arkada duran kapanır
                self.cikis()

        def _gorun(self, kimden):
            """Çizilmiş pencereyi göster, öbürünü ancak ondan sonra gizlet."""
            try:
                self.kok.update_idletasks()
            finally:
                self.kok.attributes("-alpha", 1.0)     # ne olursa olsun görünmez kalmasın
            self.kok.attributes("-topmost", True)      # yoksa öbürü kapanınca başka programların arkasında kalıyor
            self.kok.lift()
            self.kok.focus_force()
            self.kok.after(3000, lambda: self.kok.attributes("-topmost", bool(bot.ayar.get("hep_ustte", True))))
            if kimden in (1, 2, 3, 4) and kimden != ana.KOPYA:
                self.kok.after(80, ana.hesap_soyle, kimden, {"is": "gizlen"})

        def _tazele_simdi(self):
            self._tur -= self._tur % 5
            try:
                self._tazele()
            except tk.TclError:
                pass

        def tusla_kapat(self):
            if self.kok.state() != "withdrawn":        # arkada gizli duran hesap kısayolla yanlışlıkla kapanmasın
                self.cikis()

        def cikis(self):
            try:                                       # neden kapandığı belli olsun
                import traceback
                with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "oto_atak_kapanis.txt"), "a", encoding="utf-8") as f:
                    f.write("%s hesap %d %s: %s\n" % (time.strftime("%d.%m %H:%M:%S"), ana.KOPYA, self.kok.state(),
                                                      " < ".join(x.name for x in reversed(traceback.extract_stack()[-6:-1]))))
            except (OSError, tk.TclError):
                pass
            self._boy_sakla()
            self.uygula()
            bot.kapat = True
            try:
                acikti = self.kok.state() != "withdrawn"
            except tk.TclError:
                acikti = True
            for n in range(1, 5):                      # görünen pencere kapatılınca arkadaki hesaplar da kapansın
                if n != ana.KOPYA and acikti:
                    ana.hesap_soyle(n, {"is": "kapat"})
            try:
                os.remove(self._dosya(ana.KOPYA))
            except OSError:
                pass
            self.kok.destroy()

    return YeniPencere()
