"""PC Fish Yardımcısı — PC FISH: Taskbar Aquarium için oto çiftleştirme.

Ekranı okuyup (oyunun düğmelerini görüntüden tanıyarak) fareyle tıklar; ayar gerekmez.
Oyunun dosyalarına dokunmaz. Yalnızca sen bilgisayarın başındayken çalışır: belirlenen süre
boyunca fare/klavyeye dokunmazsan kendiliğinden durur. Kısayol: Ctrl+F8 = başlat/durdur.
"""
import base64
import hashlib
import json
import os
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk

SURUM = "1.7.3"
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

try:
    import cv2                      # noqa: E402
    import numpy as np              # noqa: E402
except ImportError:                 # eski sürümden güncellendiyse ekran okuma paketlerini kendisi kurar
    import subprocess
    py = sys.executable
    if py.lower().endswith("pythonw.exe"):
        py = py[:-5] + ".exe"
    subprocess.call([py, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "numpy", "opencv-python"],
                    creationflags=0x08000000 if WIN else 0)
    import cv2                      # noqa: E402
    import numpy as np              # noqa: E402
from PIL import ImageGrab           # noqa: E402
from pynput import keyboard, mouse  # noqa: E402


# ---------------------------------------------------------------- güncelleme
GUNCELLEME_LOG = os.path.join(KLASOR, "pcfish_guncelleme.txt")


def _glog(m):
    try:
        with open(GUNCELLEME_LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + m + "\n")
    except OSError:
        pass


def kendini_guncelle() -> bool:
    """pcfish/surum.json'daki dosyalardan değişenleri indirir (SHA-256 doğrulamalı). True → yeniden başlat."""
    import urllib.request

    def indir(ad, sure):
        try:
            iste = urllib.request.Request(GUNCELLEME_API + ad + "?ref=main",
                                          headers={"Accept": "application/vnd.github.raw", "User-Agent": "PcFish"})
            with urllib.request.urlopen(iste, timeout=sure) as y:
                return y.read()
        except Exception as e:
            _glog("API'den alınamadı (%s): %r" % (ad, e))
            iste = urllib.request.Request(GUNCELLEME_ADRES + ad + "?t=%d" % time.time(), headers={"User-Agent": "PcFish"})
            with urllib.request.urlopen(iste, timeout=sure) as y:
                return y.read()
    try:
        bilgi = json.loads(indir("surum.json", 8).decode("utf-8"))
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
            veri = indir(ad, 30)
            if hashlib.sha256(veri).hexdigest() != ozet:
                _glog("bozuk indirme: %s" % ad)
                return False                  # bozuk indirme: hiçbir şeyi değiştirme
            yeni[ad] = veri
        for ad, veri in yeni.items():
            yol = os.path.join(KLASOR, ad)
            with open(yol + ".yeni", "wb") as f:
                f.write(veri)
            os.replace(yol + ".yeni", yol)
        _glog("sunucu %s, bu %s, değişen: %s" % (bilgi.get("surum"), SURUM, ", ".join(yeni) or "yok"))
        return DOSYA_ADI in yeni
    except Exception as e:
        _glog("güncelleme yapılamadı: %r" % e)
        return False


# ---------------------------------------------------------------- ayarlar
MODLAR = ["Sıradaki ilk iki balık", "Aynı tür (yıldız yükselt)", "Farklı tür (yeni balık dene)"]
SONUC = ["Kapat, seçime dön (balık listede kalır)", "Yerleştir'e bas (akvaryuma koy)"]
BIRLESTIR = ["Kapalı", "Açık"]
VARSAYILAN = {"mod": 0, "sonuc": 0, "bosta_dk": 5, "olcek": None, "birlestir": 0,
              "arka_istek": False}


def ayar_yukle():
    a = dict(VARSAYILAN)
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


# ---------------------------------------------------------------- ekran okuma
# Oyunun düğmelerinden kesilmiş küçük resimler (100% ölçekte). Ölçek ilk bulmada otomatik ayarlanır.
SABLON_B64 = {
    "cift": "iVBORw0KGgoAAAANSUhEUgAAAFoAAAAZCAIAAAA+Bq6XAAAEvUlEQVR4nO2YW2wUVRjHv3PmPrvddm+UUtoCLZeyNoSoKb0A2wiEYqzRKEZJ1Dd45MGYGJ988NUHNSQGEx8gRhTUtAEM0JZbQbBuIaVyaepaLt3ubruX2dndmZ05c3xYWNmECGGaYMz+nk7OfOd/zvfPOeebGTT7zm6o8AD8rBfw36JiRxkVO8qo2FFGxY4yKnaUwdocn7esYoOp9WJ3tZVWzEgcAQjBDlPNktFxABA3t6M1KymA/scNcSRUGkt3vUYR4IM/Pd28wo6ewqWQmMzYTOFh7NoBANxzq4StQbGxAfM8Kej5SDT1xf6abT3ZZIqMjjP1tc6+Hal4PJ9OK7F4fW/QSCvk/CgAyF6PIQpPuD/zloU91czG9kL/CUSBXx/w73w9zLHiwKD9FErYtQN7qx1v9FmSeOf0GRSfZ3we5PVyeX3u2Aktl3MCMCsaRa9H+f4I/nVMZrCw6y3lt98FgaO6URLJW0QjRHTIWJasRBoADItImAEAYLBpmBghg1rO59uEjhczR09JDFO4MhH+7gdt5LILIG8RnRAAkPxeK5GW8NPfAHbt4INdjqamyQPfykMXABAAUKAIUM3mbi2tMG630NnOcFxd38uZ7g6BYV3LmrAgQHfnzKEj8j8yyP3em2JgLRYELRZXfzkFoWtsb5B/YT1XU1NQVe32HS4Wl7s6uGpX3acfa4mEcbi/urszZhgwfMn1yYfzoyHvujbW7b6zb78UnnlmduD6OiU6S4fvewEA6EHDpJTMxpWLl1zNK6KDw5l8XkC4allT9PwFK5E0w7dhU1cxUnxlizu4aar/KI5Ea7b2iNtfyoSuyZu7I7cmjaHTvN+vGwY3+WfG55VWr4wPHAcAJ4Dk99H7UyJXYG1iNkonrkMkbicdu3YgnjP1AkssKO7tcujEZJXXDQA0kxUuhhytLcV+cSQkPhTGtCxP3ptxAaC6WjI55drYNVe/yNB1d8NSLRpDQyNcSjEBmO4NAEDPXZYwC80ND0+kmwb56oDAsBwA2DgsdgstyWuCQ4aaqsdG8swj/HrwTAAAFGiFQCu0rEhHIpRhkj8OaMmUp3eb86O90Nvz7+JWRhWYBSgLdiXI3Znqjg3zGzfA0aGnF8lmGVeV8vl+rOaKPRwxxbsxc2zi7urlrr5eubN9duCk0+ZanwC7dpgnz8YDa2p7t2Ya6mlaYZwOSxD0L795ZDCJzxNNc65qwbtc6o1bpX796rhvzWqy533r3gwWRaZ20dxn+7i9u1F4mtcLkiipuRyxLEvNOjyeqnd3crJkDJ61ufJHYvew0Jymfn1wbnQM/D6+LUD8PjWVAgBqklJM9MbNYsNKKvPDZyjDGksWa6YJCCghAEDPjc4e/tkwDGheZvg8iakprBW0tIJbVzm3BJNKeq7/mJPnzeNDsdAYblya41gASIb/Ksqa+bzNLEogm79/Sm+lzg/2UFnOnBzGF0MAyE7xBwDDsixK+bdf5da1qVeu4kMDCBBnT/NJWJgJ+PVr9es3MbGMxYtKFdcmGCGLUhKepvVLNNNcEM3HsgC3MQBQljUaG3LT04UTp4UFUQQAAE3gjayaGxz2sQuzzsdi97D8z6h84JdRsaOMih1lVOwo429k5/Wxva6IYgAAAABJRU5ErkJggg==",
    "ok": "iVBORw0KGgoAAAANSUhEUgAAABMAAAATCAIAAAD9MqGbAAAAiElEQVR4nGPk0oxhQAWMjIwMRAAmYhRhBSzInG9l1whq4O7WRreTGG0MDAxfS6+i6CRSG7JmKvkTGfxPOAtnMy4wxlRAvp0DoRPdn8jewxRE9jC6nVgDA6sUFtdi1YwpiN2faOpIixW4alzux5kS8OhBsZOrSwuPIjQAyS4I1xKpGZ7LGMkuEwBDkB/0tiaWDwAAAABJRU5ErkJggg==",
    "x": "iVBORw0KGgoAAAANSUhEUgAAABkAAAAZCAIAAABLixI0AAABZElEQVR4nKWVsU7DMBCGzwkeyBaaASmCKjwCE0isZUCMSAiJR+jEs/QRsvAGlbIiNa8AS5RKqB1SecviFDE4tY19Ngn8ymD5cl8ud79scnz5BAeFIW0372CKWDtKR5NMreWKN1VHAk8aqm5XSWIgQWMpCNER9f2XSwH8uyihblfhdc1YLRZFPB0eQpo9Y+s8jZYPF3kayUwJytNo+XJrh3CWULPaJteneo4AJY83zesbmuLqvYZbbZ8/awDQQSXjQ1kl41cx1XEA4AfhrCI+B7YGAImzQYuW273H6yriKbBa4oaAwNF7InCLlusgIRcIZfWOR6d2f3eGusFTl3P8tlF+YRmgknHx6Lh5RG2c019Gs8WmPllbPn+ZUztMdoS/JA5+Tk0axSXUqyrHGL8nBABEnPfiCCMk2O+/PF/2FTXJRh/wHvUsmmT+9/wSd4fqF02yMKTt5uMPlH5txMITFSMjL5BvcWvSBWx7noYAAAAASUVORK5CYII=",
    "yerlestir": "iVBORw0KGgoAAAANSUhEUgAAAGQAAAAZCAIAAABIPBwcAAAEhklEQVR4nO2Ya0xTZxjHn9N7T+EA0nJpKXILci1hMGasXBwyMBMyvESQDLO4T7tkm1swi5mZ2SYbm2xOjZHgggjidHP7oMZsK8IkZIIEhsC4FAmXMmAIlJ6enta27z4c0tAPxpacSkj6Sz/0ffP8n/d9/nmf95wWEzYEgBfX4Kz3BjYSXrPcwGuWG3jNcgOvWW7gNcsN2DcrFSVkgIqw4I5PBqiS7DGuaOtizl+JrV3buoQFr5KfOCgsXpvcFdg367Dyjca8y8fkFczwA+U7jXmX3w97zxUtISCSgpNcXIiw4Aqr7Fz4N+m2JMKCZ0u2HcooL5IXrnHfLsC+WZ+PVS6Si1lRmVzEAYAdyhzSSJ4e+Z6w4AQpTrFvUWNpzIkDAMKCE5SYIMVZkBHyZJMjCROsMMuysZccJxSsCKwo0EaABYEFISsqke0rSi5UYmHBXGmrsf1SW/3P2hsrcqOYMIoZOVul8dhK5IBC9N1HLW+qDx8LO2rimhKViU33msb5OgCoffG8Sq7icXlTj6fq+urqzNeuptcjG/CF/Chp5K3u26vzfJ1cqY7Yhgvxef38zaFb382cO66oKIjMD/YLJk3kxMJk52Tn/pR9EpGkMu8kbaFLW8p2JRUECAOu627e3v7r+Ny4MihcESC/0FpTRZ9hpTSPXPAnJ6sGJgYyo7bnhGdrJ7WfPDoBAN/GV6mj1Xd67tS2XyRERHl8ORMc5CsT2Piah5oJ/YQjwxHlu8Uprz0Y7jrTcpakyT0JxUoUujv6VYqkLrb+0DLQurS01L/Q/9fofaPJeKWj6UbPLwAgEUkArWSIkEUYDeQfvRqdScdWXeyfLABAAJqx5rcz3wIMajQ1SIQBQJx0y9j0GBfnKXDF8H/DqWGpTLC/j39Fy9EuTi8AqEHNTKoCVYvLiwYwRMmiBub/KYk4kOeXa35iDg0MVeqV13TXm03thA0v4BUAQO9Sb7PtnoIbvHoPOB/f23GAEtIAAAJ26vKIWQBQ/e+ZXN3LfOB/NV0NAgwAxHyxHbOnh6QxAQvLC8wXA2Xosv8NHGy1HOeLEULp8pXgkckRPia40F1TGluyK7FgZ1xu8+Ddj4Y+dlrS7jTSU/oVp9jDU2YBAGBOKxhoA87Di/7cY8YsK1Oip0r1tF4oEJ56UP2bqdmRbZlLNfT8tL+/sDzh9R2xOTF9EU4az78yetIsZzqmOg9tLW/cWq8z6HyFvv4i/53dT33Mt023pYWnfZhxJH82XyLAIzdF5mt2t2X+PjQ3RFqNEonEZDYN06Pz1Lyfj19pXEkZ7+Dxvk89XYIHzUIIWe1Wx/CziS+RDaXL0xKk8ZSZGpweZOZpi1OzkCYSAC49bpLc98lWZr0gT6VoSqsbBYDZpbnkoOQQaYh2Snu190cOzqmeOh3bExsji2GaemZhhkliR849yRLYRvrzz4pObf7ilei84dmRvQ/LgAPAw56tYo8N9ttQKg7sm+3fHBCOaPTsaLZ5fncWK/DtfMwKDZ2NmOi5nimGDdWG680Ga8P1xWuWG3jNcgOvWW7wP1ZnsDCnSUDrAAAAAElFTkSuQmCC",
    "kapat": "iVBORw0KGgoAAAANSUhEUgAAADwAAAAYCAIAAAApowkFAAADZklEQVR4nO2XbWgTdxzHv/eQ5O52Z9amjUkbnLMRC2ZiafdubA4Ktb7ZhFEYTgdFqMqGm3vSd1Vxc9htjLFNO/eg20TbCRPBjqLODTY2IlLpC4U66KSStE22xNzlkrv/w15k9t3GZTYdhX5eHX++d78PP373v/8JvG0dFhvi/y3wX1iSXiiWpBeKRSkte8wV60OCqvJUqsgYgAeamwHwVEpjtIZ2/4DXTpPX95L3P7A1TRNFfctW/vGxXN9OAn4/tYuiVHr2ubt9u4qiVBQl7zd67TQAKggAhMcep08/lZ+clA7ud0Upx0FEQVge5ak74GgAnytPIhGZMczMcEAAOGAzJkSjsG2eywHQAPfRDosjaBgol1Gy518agBBtor29VsHEe+8alNo+n/zmYXnlQ6KqUdN0v7+MwaO8dzvr7MTNm772dkpI+do19dBBAHjtjUAiIQWDzHWd8XHlQD878o7/kXWGbfMvTuZ//kk78nZNpP27X3JU1RkYCP0+CQCUuoyZly5LszPKxm7+xAYMHuWAEY+nMxl69ht55cMNmzZlbt82vjxB0qm74OLEhG9Na7CrK//LRlxNqtGomUrxZJJlM941qtg9/IZOI8v9uq6Fw3OLyvFPQvm80dQkp9OyplYWqeuSH3+oO3li2WfHS7OzvLUVgO/rrxpv/RaMRFS7KAcCpK5OP3O6kn9w6HT9pYveTarotFMwrQ8/0nfswObN/OKo4LryMz28p6dULjuZDCdEu5ekriuZJgA+Pc1tG0oAzTHW388aw4WpKTiO9i9lPFDdPq0kf2Wjo3o8bu15FQDt6HDAy6+8bOx+US+V5mKSogj1IQBCS1zSdWpa6OpS1yb+PHXKeGFn8Gry/pyrnGkAgc8/tVpa9Cc3FCcmYFmqsYxvfZ4pAb5q1VxGAPydnSTcKK5Y4dM0Nj7OXIc6jrp+PY/FeFsbI6SSZJalxmJk7z7iuNqA1xexik47uVzlQhk85qSnhe5uOjxUGBujiUQhFDKHh+ypO5UAsW1644bb3lFqaJw+fz44fEY8921+5AIPh4urV2evXMlfH/tbeuSC80fWbolbjHk3Eeb9J8Dc3uffti17+C3tuxEO+AEA8/vhrHo8vOOr2ZNrcGCiNJtM4t7U1oL5H48FYFEeTZekF4q/AOmKcY7oo8VVAAAAAElFTkSuQmCC",
    "tab_akv": "iVBORw0KGgoAAAANSUhEUgAAAB4AAAAUCAIAAAAVyRqTAAAB20lEQVR4nK2Uz0sbQRTHv292NhovpdAgERG17aU3oRWPniPUQ07+A0EIrPGYQgkhkB6EGtJDg/9DBMVDLoXe9dKDOQpiyIKR9iCysr+mh7dNJjQGyebLsvN2eO/zvrxhh1aX32N66s6/ISIQiIiUUrzbaPcmJu6+S3HweuVDd/4tEUAYoKeiRrt3sJVhusQ/v9X6iZFIomcnFlc5L/QeR9YLc5YDt3OFVDpwnU/Wtu7dv+vIV4uy0e5V62dAEMdstX4CANZ2f8e/6wgAMbn/SylAQXz5dvaMZBp+RqtaP+VAKEJIUpgJjSAGb8CYmXvSlFZiJJIjvBBk6LlKRQOJklTIn4HbP8Yhp8Kc0fqEgeuMTJN6p6G+wnjSNQjh2OMxTASejlaB6xhEzv1vAMkXqTG1nGMQaZYBRJNSvgcoqQ2OsvYhADwAAOxxtgZ6QDNd6BOiRZrKdyW3yto1AIVy/nm8YZVqgN4A/IdL5jL0T/diAnJkqFRrpvf1fZm1vxbK+cmgLK4tlPMoHQIfB2heXi5M82qN0MdyZ/P8x1RYx3KnCAAgggJEsZKzWmvxuVZrrVjJcax8DzyQYiVnfT6Kie5zASzBuaE5+n55GxOq62Ars76xZ9u/bq5//gUh4qiqkKGSHQAAAABJRU5ErkJggg==",
    "tab_kalp": "iVBORw0KGgoAAAANSUhEUgAAABoAAAAUCAIAAAAcIrrpAAABDElEQVR4nLWSTwuCQBDFn4spJJmEl6BDdOzcsYNfsO/ksb5Ax+ggeIkogsAS7LA27k7rv6h3Wmff/OaNam1Wa5gUp8l+GNLj8n6KprNap1c6bQCB46rXl0cGIJrO8CYSq8nphQBs6Rgs5gCehyP1XB6Z9JUNQOC4qk1WJBHA7XoejSc2sZiklRYkVq0tTXbXs6ALmqla2cFoU2W3OjqCpESro5cEvUujAsdlX5OJtf863eeE7qLGOE12ucBf0uGrgGq0bS4KiYvT5AsiY1Xp9sOwL7GOVchlexE11lOg0G5LNiMaoWq9ZOny/UlVUomsmQ3QWFbFAvtRGNGYtC6XtmwDsTvLgGsgtrIAvABG6cx1VWaI0wAAAABJRU5ErkJggg==",
    "lv": "iVBORw0KGgoAAAANSUhEUgAAACgAAAAaCAIAAABKLomcAAABm0lEQVR4nMWVMUvDQBTHX0PArjq2OpSDyyKCu2NxyyAEFEq/gCD4ATKVfIOCX6B2ELoVBB10cRdCKE3gVLTpKO1WobYOT2IScrlrPZpHILx3L+/3/tzLXenk8ew2vIPN2qzxqW0YiVbu7pS2rrcLYatUXLVJ1SaSybpCaturA8DFPoQOE+arUYzU0XQ4mg7bXl1GtwJwREVXks0FpzaM56ao8uzsqa7ahAVNACC0EzoM3YHbMq1ayj3tLPCTo8NjxL+9vEd1bpoab7/zhms+6wLAYjyPB9HFJSz9C/b+cqIg5muVDIrsVM9nXUpJv8dMy2BBMwJ/nPsAsHdlpPIxnmNSwxU6zDhYAAClBJsIAmZaNayeKQjj+GSuihVHaoKAUUp8N9Err67QBIp9V/Ndrd97BQDTqunlBnYQyV3buP0O3JYwuLZcLjh0mGkl/kLUZ1pG3P2PcVsOHZb6kbSKHg+m5D49368EVnYtxs+p/GlXDIbkUSPcfmXXogwskawQvJIVBJ4siwBPlgCg42vzpn8/fBUD3tUvCwH/AK2XunpFUf2MAAAAAElFTkSuQmCC",
    "tab_bir": "iVBORw0KGgoAAAANSUhEUgAAAB4AAAAYCAIAAABiC9roAAADXklEQVR4nIVVzW7bRhD+ZkVF6qUQZSkU1RhQqHurygZaC8gz9Al6KhIfcvHB1+YJctA7+Fi/hYGeKsV5ALoCJJhcyCKZUxyb1uQw5GqVyPBiRfFn99uZ+Wa+IXd0DIAAAFz8ykHFPzM3o2k47lnf0D+ZJZ1fm/EHAElnWAKQ2aUIJE9s4AgkAzJR4P7xj56cY3EhMxz3mvGH8HRegjLLDTMYYChjIW2s3GG8npwTked55q2enAPQWm87aUwFSUAeiQmbL240+ffP/+yAjM4OI6fh5xmAxB9+Wf4PcK0dmE3kHr0x5rrRxN6cdg/AYDAzM69b+qP9Naq6Yghb7tZagTHTKc3bSdTkxvtFEFfeYNUZ3N3MSl8YzASSSJaBttwH1JrXeJyolv4oRJFSRKrWDkosYi75AtfaQRFjiy5FoDU/4CmiqDSo3n7p51k3z356+NTNMz/Pau0AQK390s/TZjTdWO8eHa/5AYw9fbmDqKrr36cAUv/g9uZK7r9P8NQfutE0HPf6J7NVZyDcOACIFGO96gxGZ/YWRE6joAvAzZV/nxagiwt7WTh+1T+ZhuMeFhfAPhiKKqQcB2ATu5U3uFvNtugokpH8PA1P51jM8TbW78jzPJPRHi7CU2AhtYNKxbldXgFQQoTUH4BnLeMslxN2qsuyAtTzhButtTlJcGEKnUBEak9f7sWXfp7JNBC1VpB0hv33+1rr+G8InCFcaz06O8R2ZTLYKTQFcKPJDgHyh81oinia+MOkMxQydrI9OjuU9wwubJVCd68nRV6/s/Lvxav+ySw8nfff76f+gfHXz1MbuuAZkPy5dhoibUaenhIgKmb9eRBVXXvaZ8ijVBP9+NtfYCal9uIdeX3tNLp5hjKvAdTbgc3VN6PeCj4vQzCDQI3fX1MpqN/I07XTECakgsVfM8xhxWB+1uqt1w9gvkvmBJB79GYjnaCt1QCz5B918+xRkoHl85+JQKSkiwjYJtaiZ3VRxXLIugL3+y4TTUW8nIpTqVSVqhAp0xKUYahExy70p8TLLqTSUnKPjktYsm+I5FCWUt/ZZeJqs3OfAMi6h5+XIYAf2oHpUwZ6e9DWRVqNawkmgLjaLO3byEABDVDRZWi7zW58si+U+MPb5RXAJL1V3oIIZNBtmK+W/OLqVI/htgAAAABJRU5ErkJggg==",
    "birlestir": "iVBORw0KGgoAAAANSUhEUgAAAEEAAAAYCAIAAAAqFActAAAEIElEQVR4nO2XXUwcVRTHz8zszOzMsLuwfOzCAltaJYtraRsKptTF2qqR+gUPYlJ9sembxjRRY2xSkyaaqDExNvENX1oT7QfqS6XiWjCtKzECfsEWlG+WtfsB7DKzOx935vpA1S0GFwpFavi93XvPOXP+5957coc4VtwNtznkf53AGrCpYWOwqWFjsKlhY7CkBrJUZTyI8SDag3RBQayishIAeI9yW49Q/7Tf84b1wPs2w5m6iSQQq1S/zJe0EDfhCwCmpRZ8LxZsr3cAAMZYSaPQaOKLE78b41Df7EwmxJHW6CJ7hoeq2sIOZnKZSQPA3uP5g11zscs66dQeeNo9+Eto+mxyLTUAAGOmOs4ECYIocPENB6sSM1LgJbXr3IgsKwBmxCoG1gzQbR5eieDM/BCWCaByvdz8AFqYJGQKAEgOUFoHAAMj90HL3kfLxgditJ2U40b76WB0XAIQEKvoWMNg5Hp5aUinJHZVGgBgojc102mybder60TOSgFA3cOlKUmebI03vufMczKphLH1rry+wBgYf3v5jrmqGwpyrGxyLt3jD/e+K1Yezqltsuc7BFVBkdD8dxdCjYfL8/Jzmp/34ufg5DPd9Y+4R4eil86nWk6Vp9MyL3CuLTZ/28DAm1klZNPg3VdI3E/anZyu6yM/zgGwBEEYoAMAALbZWROtfOv/LRGVi8vMCy7bWnJ8TWW9geHg5bndjSX3PlE2HOiveSwPKO2z1r78EsG5RYgE0z2d445S65cfDQKAFsOUiQS4vpl2B5cS5e6vorPTCgC/Kg2smancnQsAFisfC4tYXrytOVb+7FsDcT8NAMV/Fqx8JweAxRjhriqMjmm76q2lNayqIpfLWuFx9LeLPSdmDZYmG80AIMbRVBtBMkxmWIuNO330qjHGAVBZapxVgyKrn77za/SSUeijn3rNU/d40dgHkUyDdEqJdhuLWhtvNWGMK2tsC8ORwWmSho6TU74j+TsbinfdR/xwJeR/5YY4BqDMoTQvozF6+V0/u06KYGYDoMoGa15WWGlOoxlT54ehiU+0vyZJmbnwzYx137U9h4pq97u/bwjd+InllHtJ/s2ZIIi6JhfRBJY81n1nQdfnPy8nYtCfrLpHfOjZitG6pIkmHW7hzKtXn3y9PDw6n04YgiCkU0psKJWs0CiK3HHAcbePvPj28K3SMD0RLyxlAEBTtYvn+r4+PstBLkI6Nq5fvsSMlGkfjyQB4FqX2l40uuPB3PIqXlP18GRMjhjRcLLMI9gLLOGpGf/5fgjzg6ekK9VDrjssKVFBhiYm5YUgGGNNQ7ASiPX5j9Ox5n2Br292RqeltkMhiqBXeX4yWbf3EuHcxg//lCx2WxRDym6+EtasGFnBJKJY1PFxkCWzt/wVsU5n6Zbyv35730b8Afz/teQ6vtXNAAAAAElFTkSuQmCC",
    "tamam": "iVBORw0KGgoAAAANSUhEUgAAADIAAAAWCAIAAAANYFjGAAAC2klEQVR4nO2WX0hTURzHv3c67506zZX/0Zy6Ev/M+SfNKYb9xTJSyx6TUtxDImUPPgQR9FCQ0Uv0oogP9lIExUDKyqdEqB4kdbNpbma4zanZNr3e7d57ehBG+Yc2CPNhn6dzzu98Dx/OOXAORffFYPch+d8CWxPUCoSgViAEtQIhdEP/aVZvyp6UDYOdww+eU/07pQRs1lr1sNZFKwB1mnrUMkpAADg4B5idtNqk1TZxA4Cazu5V9nA81/KlFQAjhN1NvFUQr4lmojkv9/H7pzuz907Jj+pydEPmoSMZlXQoPb0wPeX6WplSKZMy5gWLbrwVgC7xSnmCNi4yDoDBZmyf7HCGrb4t1JvspvRYZYwsZt7l0Jv1dapahUzhcDm6jN0vhQH4f7di6Vie5T/PjIqCWJ9fVyWtCKVCs5IONhRcsC7YFn8u1hTUXMxtsC/Y5n/M1xScuZ18E0CIGCKXyMdnDXNL1vriumv7rgJQhMeUZ2jZFXZmfqY0s6RZ3cStcBa7pUhZ1JjRuPVubUe7qaOMKT4gVznmHPnp+emydBtsAMYsYzpTa1VkhVqpNswYWkytxYwmd39uQkQ8gMf2rneOwWJFIcPKStdKkiOS4QQA94q7caQZUmow4RURyKWRJkip13H6vRGKALQY0L2HurOTst2rbi/v/b20zC4DIISIRHSuOQF4iEck4nr1Uc7DMuVhgRdYjqWltC/lWnNBSgEgIL62LwU/D/F6ZptWpe17/6S6v2Zg+s0fNWrbVIOi9njWsWHj8Fn9ufsfOr2Cd9upm/DvEAkoioqKiLqsbKzYX+7/6gAYmjmfWleWpJWFyf6BFi/wvnaXuScvPu90XjUv8EMTQ5HSyPVxlmN9czgPtyH7bOnFSeMJTapGk6YxfjNOzk36r0X58w2M8oQDUBHllMdMaFBeEAlxylh/UhIvJREpXipQoIhInOF/SQWgtfPs0jcxqBUIvwDeThy4rApCTAAAAABJRU5ErkJggg==",
    "sifir": "iVBORw0KGgoAAAANSUhEUgAAAAoAAAALCAIAAADJDItPAAABDklEQVR4nH2QP0sCcQBA3/040Tg1C0klq7OyPE8pM6ulwZbA9ramom/Q0Pdo6kM0lUQQYg4ShC06WP4ZojhJMDBPLLxaWvOtb3pPUqIH/I8Y4QAZyKz5tHBQi4Te251CsTzt97waH8DuzroMxDX1+Gi/Wq0lE/rcrD+XfwCcimMvkxZAKhmt15tn5xfZ6/zqig4/QHo7YRgtAXi9k+12B3huvLldLo9bAeKxpXLlSQCSJA2tITAYfFuWZbfbFlR/IODL3ZUEYJr9MYcDmPA4ge5nf2sjVqs1ur0vATSaL6o6M+Ud30zphtEy+wMtslh6rPyFXd3cz4eCpyeHvZ55mb1dDqs2WS4UK0hCGn3tF5kCWRDi0FpVAAAAAElFTkSuQmCC",
}
SABLON = {k: cv2.imdecode(np.frombuffer(base64.b64decode(v), np.uint8), cv2.IMREAD_COLOR) for k, v in SABLON_B64.items()}
# 100% ölçekte "Çiftleştir" yazısının ortasına göre konumlar
SOL_KUTU = (-95, -311)
SAG_KUTU = (95, -311)
KALP_ALAN = (-48, -76, 47, -60)       # x1, y1, x2, y2
OK_KART = (40, 39)                   # yeşil okun sol üstünden kartın ortasına
# birleştirme ekranındaki 10 yuvanın ortası, "Birleştir" düğmesinin ortasına göre
BIR_YUVA = [(-138, -328), (-47, -328), (44, -328), (135, -328),
            (-138, -235), (-47, -235), (44, -235), (135, -235),
            (-47, -142), (44, -142)]
IPTAL_TAMAM = 95                    # tür seçme penceresinde Tamam'dan İptal'e
YERLESTIR_CIFT = 125                 # sonuç ekranında Yerleştir'in ortasından Çiftleştir'e


YONTEMLER = [("nokta", "post"), ("kok", "post"), ("unity", "post"),
             ("nokta", "send"), ("kok", "send"), ("unity", "send"), ("unity", "odak")]


def _u32():
    from ctypes import wintypes
    u32 = ctypes.windll.user32
    u32.WindowFromPoint.restype = wintypes.HWND
    u32.WindowFromPoint.argtypes = [wintypes.POINT]
    u32.GetAncestor.restype = wintypes.HWND
    u32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
    u32.ScreenToClient.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
    u32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    u32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    u32.SendMessageW.restype = ctypes.c_ssize_t
    u32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    u32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    u32.IsWindowVisible.argtypes = [wintypes.HWND]
    return u32, wintypes


def _hedef(x, y, tur):
    """Tıklamanın gönderileceği pencere: noktadaki, onun en üst penceresi ya da noktayı kapsayan Unity penceresi."""
    u32, wt = _u32()
    h = u32.WindowFromPoint(wt.POINT(int(x), int(y)))
    if tur == "nokta":
        return h
    if tur == "kok":
        return u32.GetAncestor(h, 2) if h else None          # GA_ROOT
    bulunan = []
    CB = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)

    def bak(hwnd, _):
        if u32.IsWindowVisible(hwnd):
            ad = ctypes.create_unicode_buffer(64)
            u32.GetClassNameW(hwnd, ad, 64)
            r = wt.RECT()
            u32.GetWindowRect(hwnd, ctypes.byref(r))
            if ad.value == "UnityWndClass" and r.left <= x < r.right and r.top <= y < r.bottom:
                bulunan.append(hwnd)
        return True
    u32.EnumWindows(CB(bak), 0)          # en üstteki ilk gelir (şeffaf, tıklama geçiren pencereler dahil)
    return bulunan[0] if bulunan else None


def arka_tikla(x, y, yontem):
    """Fareyi oynatmadan tıklamayı pencereye mesaj olarak gönderir (yalnız Windows)."""
    tur, nasil = yontem
    u32, wt = _u32()
    hwnd = _hedef(x, y, tur)
    if not hwnd:
        return False
    pt = wt.POINT(int(x), int(y))
    u32.ScreenToClient(hwnd, ctypes.byref(pt))
    lp = ((pt.y & 0xFFFF) << 16) | (pt.x & 0xFFFF)
    gonder = u32.SendMessageW if nasil == "send" else u32.PostMessageW
    if nasil == "odak":
        gonder(hwnd, 0x0006, 1, 0)                 # WM_ACTIVATE
        gonder(hwnd, 0x0007, 0, 0)                 # WM_SETFOCUS
    gonder(hwnd, 0x0200, 0, lp)                    # WM_MOUSEMOVE
    time.sleep(0.05)
    gonder(hwnd, 0x0201, 1, lp)                    # WM_LBUTTONDOWN
    time.sleep(0.08)
    gonder(hwnd, 0x0202, 0, lp)                    # WM_LBUTTONUP
    return True


def ekran():
    """Bütün ekranların görüntüsü (BGR) ve sol üst köşesinin koordinatı."""
    ox = oy = 0
    if WIN:
        ox = ctypes.windll.user32.GetSystemMetrics(76)
        oy = ctypes.windll.user32.GetSystemMetrics(77)
        img = ImageGrab.grab(all_screens=True)
    else:
        img = ImageGrab.grab()
    return cv2.cvtColor(np.asarray(img.convert("RGB")), cv2.COLOR_RGB2BGR), ox, oy


class Goz:
    def __init__(self, olcek=None):
        self.olcek = olcek
        self._cache = {}

    def sablon(self, ad):
        k = (ad, self.olcek)
        if k not in self._cache:
            s = SABLON[ad]
            if abs(self.olcek - 1) > 0.01:
                s = cv2.resize(s, None, fx=self.olcek, fy=self.olcek,
                               interpolation=cv2.INTER_AREA if self.olcek < 1 else cv2.INTER_NEAREST)
            self._cache[k] = s
        return self._cache[k]

    def olcek_bul(self, g):
        """Çiftleştir ya da Yerleştir düğmesini farklı boyutlarda arayıp oyunun ölçeğini bulur."""
        img = g[0]
        en_iyi = (0, None)
        for ad in ("cift", "yerlestir", "kapat", "lv", "tamam"):
            for o in np.arange(0.5, 2.51, 0.05):
                s = SABLON[ad]
                s = cv2.resize(s, None, fx=o, fy=o, interpolation=cv2.INTER_AREA if o < 1 else cv2.INTER_NEAREST)
                if s.shape[0] >= img.shape[0] or s.shape[1] >= img.shape[1]:
                    continue
                v = cv2.minMaxLoc(cv2.matchTemplate(img, s, cv2.TM_CCOEFF_NORMED))[1]
                if v > en_iyi[0]:
                    en_iyi = (v, round(float(o), 2))
        if en_iyi[0] >= 0.75:
            self.olcek = en_iyi[1]
            self._cache = {}
            return True
        return False

    def bul(self, g, ad, esik=0.8, en_fazla=20):
        """Şablonun ekrandaki yerleri: [(orta_x, orta_y, sol_ust_x, sol_ust_y, benzerlik)], ekran koordinatıyla."""
        img, ox, oy = g
        s = self.sablon(ad)
        h, w = s.shape[:2]
        sonuc = cv2.matchTemplate(img, s, cv2.TM_CCOEFF_NORMED)
        ys, xs = np.where(sonuc >= esik)
        adaylar = sorted(zip(sonuc[ys, xs], xs, ys), reverse=True)
        secilen = []
        for v, x, y in adaylar:
            if all(abs(x - a[2] + ox) > w // 2 or abs(y - a[3] + oy) > h // 2 for a in secilen):
                secilen.append((int(x + w // 2 + ox), int(y + h // 2 + oy), int(x + ox), int(y + oy), float(v)))
                if len(secilen) >= en_fazla:
                    break
        return secilen

    def o(self, d):
        return int(round(d * self.olcek))


# ---------------------------------------------------------------- bot
class Bot:
    def __init__(self):
        self.ayar = ayar_yukle()
        self.goz = Goz(self.ayar.get("olcek"))
        self.fare = mouse.Controller()
        self.calisiyor = False
        self.sayac = 0
        self.nadir_sayac = 0
        self.son_hareket = time.monotonic()
        self._biz_bitis = 0.0
        self.durum_metin = ""
        self.log_cb = lambda m: None
        self.durum_cb = lambda: None
        self._son_durum = ""
        self._son_akv = 0.0               # en son akvaryum seviyesine bakılan an
        self._son_bir = 0.0               # en son birleştirmeye bakılan an
        y = self.ayar.get("arka_yontem")
        self.arka = tuple(y) if (self.ayar.get("arka_istek") and y) else None

    def log(self, m):
        self.log_cb(time.strftime("%H:%M:%S ") + m)

    def durum(self, m):
        self.durum_metin = m
        if m != self._son_durum:
            self._son_durum = m
            self.durum_cb()

    def kullanici_hareketi(self, *_):
        if time.monotonic() > self._biz_bitis:
            self.son_hareket = time.monotonic()

    def tikla(self, x, y, bekle=0.45):
        if self.arka and WIN:
            arka_tikla(x, y, self.arka)
            time.sleep(bekle)
            return
        # fareyi sen kullanırken tıklama: 1,5 sn hareketsiz kalmanı bekle (en fazla 20 sn)
        if self.calisiyor:
            son = time.monotonic() + 20
            while time.monotonic() - self.son_hareket < 1.5 and time.monotonic() < son:
                time.sleep(0.15)
        eski = tuple(self.fare.position)
        self._biz_bitis = time.monotonic() + 2.0
        # oyun düşük kare hızında çalışabiliyor: imleci kademeli götür, oyun yeni yeri görsün, sonra bas
        x0, y0 = eski
        for i in range(1, 5):
            self.fare.position = (int(x0 + (x - x0) * i / 4), int(y0 + (y - y0) * i / 4))
            time.sleep(0.02)
        self.fare.position = (x, y)
        time.sleep(0.15)
        self.fare.move(1, 0)
        time.sleep(0.03)
        self.fare.move(-1, 0)
        time.sleep(0.12)
        self.fare.press(mouse.Button.left)
        time.sleep(0.12)
        self.fare.release(mouse.Button.left)
        time.sleep(0.15)
        self.fare.position = eski                    # imleç yerine döner
        self._biz_bitis = time.monotonic() + 0.3
        time.sleep(bekle)

    # --- ekran
    def hazirla(self, g):
        if self.goz.olcek is None or not any(self.goz.bul(g, a, 0.75, 1) for a in ("cift", "yerlestir", "kapat", "lv", "tamam")):
            if not self.goz.olcek_bul(g):
                return False
            if self.ayar.get("olcek") != self.goz.olcek:
                self.ayar["olcek"] = self.goz.olcek
                ayar_kaydet(self.ayar)
                self.log("Oyun bulundu (ölçek %%%d)." % round(self.goz.olcek * 100))
        return True

    def kalp_var(self, g, cift):
        img, ox, oy = g
        x1, y1, x2, y2 = (cift[0] + self.goz.o(KALP_ALAN[0]) - ox, cift[1] + self.goz.o(KALP_ALAN[1]) - oy,
                          cift[0] + self.goz.o(KALP_ALAN[2]) - ox, cift[1] + self.goz.o(KALP_ALAN[3]) - oy)
        bolge = img[max(0, y1):max(0, y2), max(0, x1):max(0, x2)].astype(int)
        if bolge.size == 0:
            return True
        b, gr, r = bolge[..., 0], bolge[..., 1], bolge[..., 2]
        kirmizi = int(((r > 170) & (gr < 130) & (b < 140)).sum())
        return kirmizi >= max(4, self.goz.o(10) ** 2 // 4)

    @staticmethod
    def renkli(p):
        """Yazıdaki renkli (yeşil/sarı/turuncu/kırmızı/mor) piksel sayısı: Az Bulunur ve üstü nadirlikler renkli yazılır,
        Yaygın gri/açık mavi."""
        if p.size == 0:
            return 0
        h = cv2.cvtColor(p, cv2.COLOR_BGR2HSV)
        return int(((h[..., 2] > 140) & (h[..., 1] > 110) & ((h[..., 0] < 85) | (h[..., 0] > 135))).sum())

    def kartlar(self, g, ref_x, sifirli=False):
        """Açık balık listesindeki kullanılabilir kartlar: [(orta_x, orta_y, küçük_resim)].
        Liste, sağ üstündeki kırmızı X'ten bulunur (paneldeki X'in solunda olan). Soluk kart (dinleniyor /
        kullanımda) ve kilitli yuva atlanır. sifirli=False: çiftleştirme hakkı "0/" olanlar atlanır;
        sifirli=True: yalnızca hakkı bitmiş ("0/") olanlar alınır (birleştirme için)."""
        img, ox, oy = g
        X = self.liste_x(g, ref_x)
        if not X:
            return []
        o = self.goz.o
        sonuc = []
        for r in range(4):
            for c in range(3):
                cx, cy = X[0] + o(-218 + c * 92) - ox, X[1] + o(113 + r * 92) - oy
                y1, y2, x1, x2 = cy - o(35), cy + o(35), cx - o(35), cx + o(35)
                if y1 < 0 or x1 < 0 or y2 > img.shape[0] or x2 > img.shape[1]:
                    continue
                p = img[y1:y2, x1:x2]
                v = cv2.cvtColor(p, cv2.COLOR_BGR2HSV)[..., 2].mean()
                if v < 85 or p.std() < 42:
                    continue                           # soluk (dinleniyor/kullanımda) ya da kilitli
                etiket = img[max(0, cy - o(48)):cy - o(26), x1:x2]
                s0 = SABLON["sifir"]
                if etiket.size and abs(self.goz.olcek - 1) > 0.01:      # yazıyı %100 boyuta getirip karşılaştır
                    etiket = cv2.resize(etiket, None, fx=1 / self.goz.olcek, fy=1 / self.goz.olcek,
                                        interpolation=cv2.INTER_AREA)
                esik = 0.94 if abs(self.goz.olcek - 1) <= 0.01 else 0.85
                sifir = (etiket.shape[0] >= s0.shape[0] and etiket.shape[1] >= s0.shape[1] and
                         cv2.minMaxLoc(cv2.matchTemplate(etiket, s0, cv2.TM_CCOEFF_NORMED))[1] > esik)
                if sifir != sifirli:
                    continue
                nadir = self.renkli(img[cy + o(10):cy + o(30), cx - o(38):cx + o(38)]) > self.goz.o(9) ** 2
                if sifirli and nadir:
                    continue                           # Az Bulunur ve üstü asla birleştirilmez
                kucuk = cv2.resize(cv2.cvtColor(p, cv2.COLOR_BGR2GRAY), (12, 12)).astype(int).ravel()
                sonuc.append((cx + ox, cy + oy, kucuk))
        return sonuc

    def ok_parlak(self, g, b):
        img, ox, oy = g
        w = self.goz.o(19)
        p = img[b[3] - oy:b[3] - oy + w, b[2] - ox:b[2] - ox + w].astype(int)
        if p.size == 0:
            return False
        yesil = (p[..., 1] > 130) & (p[..., 2] < 110) & (p[..., 0] < 130)
        return yesil.mean() > 0.25

    def lv_parlak(self, g, b):
        img, ox, oy = g
        w, h = self.goz.o(40), self.goz.o(26)
        p = img[b[3] - oy:b[3] - oy + h, b[2] - ox:b[2] - ox + w].astype(int)
        if p.size == 0:
            return False
        yesil = (p[..., 1] > 140) & (p[..., 0] < 90) & (p[..., 2] < 90)
        return yesil.mean() > 0.35        # sönük (EXP yetmiyor) düğme mavimsi yeşil

    def akvaryum_seviye(self, g):
        """Akvaryum sekmesine geçer, LV↑ parlıyorsa basar, Çiftleştirme sekmesine döner."""
        self._son_akv = time.monotonic()
        akv = self.goz.bul(g, "tab_akv", 0.78, 3)
        kalpler = self.goz.bul(g, "tab_kalp", 0.75, 6)
        # alt sekme çubuğu: akvaryum simgesinin sağında aynı hizada kalp sekmesi olmalı
        akv = [a for a in akv if any(abs(k[1] - a[1]) <= self.goz.o(12) and 0 < k[0] - a[0] <= self.goz.o(200)
                                     for k in kalpler)]
        if not akv:
            return
        a = max(akv, key=lambda b: b[4])
        self.tikla(a[0], a[1], bekle=1.0)
        g2 = ekran()
        for b in self.goz.bul(g2, "lv", 0.75, 3):
            if self.lv_parlak(g2, b):
                self.tikla(b[0], b[1], bekle=1.5)
                self.log("Akvaryum seviye atladı!")
                g3 = ekran()
                kp = self.goz.bul(g3, "kapat", 0.82, 1)
                if kp:
                    self.tikla(kp[0][0], kp[0][1], bekle=0.8)
                break
        g4 = ekran()
        kalp = [b for b in self.goz.bul(g4, "tab_kalp", 0.75, 6) if abs(b[1] - a[1]) <= self.goz.o(12) and b[0] > a[0]]
        if kalp:
            k = min(kalp, key=lambda b: b[0])
            self.tikla(k[0], k[1], bekle=1.0)
        else:
            self.log("Çiftleştirme sekmesine dönülemedi; kalp sekmesine elle bas.")

    def arka_test(self, g, cift):
        """Fareyi oynatmadan tıklamanın 7 yolunu sırayla dener: akvaryum sekmesine öyle tıklayıp ekran değişti mi bakar."""
        self.arka = None
        akv = self.sekme(g, "tab_akv")
        if not WIN or not akv:
            self.log("Arka plan testi yapılamadı (alt sekmeler görünmüyor).")
            return
        bulunan = None
        for i, y in enumerate(YONTEMLER, 1):
            self.durum("Arka plan testi %d/%d" % (i, len(YONTEMLER)))
            try:
                arka_tikla(akv[0], akv[1], y)
            except Exception as e:
                self.log("Yöntem %d hata: %r" % (i, e))
                continue
            time.sleep(1.2)
            if not self.goz.bul(ekran(), "cift", 0.8, 1):
                bulunan = y
                break
        if bulunan:
            k = self._kalp_sekmesi(ekran())
            if k:
                arka_tikla(k[0], k[1], bulunan)
                time.sleep(1.0)
            if not self.goz.bul(ekran(), "cift", 0.8, 1):
                self.kalp_sekmesine_don()
        self.ayar["arka_yontem"] = list(bulunan) if bulunan else None
        ayar_kaydet(self.ayar)
        self.arka = bulunan
        self.log("Arka plan testi: " + ("ÇALIŞTI (yöntem %s/%s) — fare artık oynamayacak." % bulunan if bulunan else
                 "7 yolun hiçbirini oyun kabul etmedi. Normal fareyle devam: sen fareyi kullanırken "
                 "tıklamaz, imleç sadece bir an gidip hemen geri döner."))

    def _kalp_sekmesi(self, g):
        kalpler = self.goz.bul(g, "tab_kalp", 0.75, 6)
        akv = self.goz.bul(g, "tab_akv", 0.75, 4)
        kalpler = [k for k in kalpler if any(abs(k[1] - a[1]) <= self.goz.o(12) and 0 < k[0] - a[0] <= self.goz.o(200)
                                             for a in akv)]
        if kalpler:
            k = min(kalpler, key=lambda b: b[0])
            return k[0], k[1]
        return None

    def sekme(self, g, ad):
        """Alt sekme çubuğundaki simgeyi bulur (kalp sekmesiyle aynı hizada olanı)."""
        kalpler = self.goz.bul(g, "tab_kalp", 0.75, 6)
        adaylar = [a for a in self.goz.bul(g, ad, 0.75, 4)
                   if any(abs(k[1] - a[1]) <= self.goz.o(12) and 0 < abs(k[0] - a[0]) <= self.goz.o(260) for k in kalpler)]
        return max(adaylar, key=lambda b: b[4]) if adaylar else None

    def kalp_sekmesine_don(self):
        g = ekran()
        kalpler = self.goz.bul(g, "tab_kalp", 0.75, 6)
        akv = self.goz.bul(g, "tab_akv", 0.75, 4)
        kalpler = [k for k in kalpler if any(abs(k[1] - a[1]) <= self.goz.o(12) and 0 < k[0] - a[0] <= self.goz.o(200)
                                             for a in akv)]
        if kalpler:
            k = min(kalpler, key=lambda b: b[0])
            self.tikla(k[0], k[1], bekle=1.0)
        else:
            self.log("Çiftleştirme sekmesine dönülemedi; kalp sekmesine elle bas.")

    def birlestir_dene(self, g):
        """Hakkı biten (birleştirme listesinde yeşil oklu) 10 balık varsa birleştirir."""
        self._son_bir = time.monotonic()
        t = self.sekme(g, "tab_bir")
        if not t:
            return
        self.tikla(t[0], t[1], bekle=1.0)
        try:
            g = ekran()
            btn = self.goz.bul(g, "birlestir", 0.8, 1)
            if not btn:
                return
            bx, by = btn[0][0], btn[0][1]
            secilen = 0
            for i, (dx, dy) in enumerate(BIR_YUVA):
                self.tikla(bx + self.goz.o(dx), by + self.goz.o(dy), bekle=0.8)
                tm = self.goz.bul(ekran(), "tamam", 0.8, 1)
                if tm:                                      # "Birleştirilecek balık türünü seçin" → oyundaki seçimle Tamam
                    self.tikla(tm[0][0], tm[0][1], bekle=1.0)
                k = self.liste_bekle(bx, 10 if i == 0 else 1, sifirli=True)[1]
                if i == 0 and len(k) < 10:                  # 10 uygun balık yoksa hiç başlama
                    self.listeyi_kapat(ekran(), btn[0])
                    self.durum("Birleştirmek için 10 balık lazım, %d var" % len(k))
                    return
                if not k:
                    self.listeyi_kapat(ekran(), btn[0])
                    self.log("Birleştirme yarım kaldı (%d/10): uygun balık bitti." % secilen)
                    return
                self.tikla(k[0][0], k[0][1])
                secilen += 1
            self.tikla(btn[0][0], btn[0][1], bekle=1.2)
            g = ekran()
            tm = self.goz.bul(g, "tamam", 0.8, 1)
            if tm:
                self.tikla(tm[0][0], tm[0][1], bekle=2.0)
            self.log("Birleştirildi: 10 balık → 1 balık")
            for _ in range(3):                              # sonuç / bilgi pencereleri
                g = ekran()
                yer = self.goz.bul(g, "yerlestir", 0.8, 1)
                kp = self.goz.bul(g, "kapat", 0.82, 1)
                tm = self.goz.bul(g, "tamam", 0.8, 1)
                if yer:
                    self.sonuc_gec(g, yer[0])
                elif kp:
                    self.tikla(kp[0][0], kp[0][1], bekle=0.8)
                elif tm:
                    self.tikla(tm[0][0], tm[0][1], bekle=0.8)
                else:
                    break
        finally:
            self.kalp_sekmesine_don()

    def liste_bekle(self, ref_x, en_az=2, sure=4.0, sifirli=False):
        """Balık listesi açılınca hazır kartları okur; oyun yavaş çiziyorsa birkaç kez daha bakar."""
        son = time.monotonic() + sure
        while True:
            g = ekran()
            k = self.kartlar(g, ref_x, sifirli)
            if len(k) >= en_az or time.monotonic() > son:
                return g, k
            time.sleep(0.4)

    def hata_kaydet(self, g, neden):
        """Takıldığı anın ekran görüntüsünü klasöre kaydeder (bana gönderilsin diye)."""
        try:
            yol = os.path.join(KLASOR, "pcfish_hata.png")
            cv2.imwrite(yol, g[0])
            self.log("%s — ekran görüntüsü kaydedildi: pcfish_hata.png" % neden)
        except Exception:
            pass

    def sonuc_gec(self, g, y):
        """Sonuç ekranı ("Yeni bir balık keşfettiniz"). Oradaki Çiftleştir aynı çifti tekrar çiftleştirdiği için
        basılmaz: ya Yerleştir'e basılır ya da kalp sekmesiyle seçim ekranına dönülür."""
        img, ox, oy = g
        cx, cy = y[0] + self.goz.o(72) - ox, y[1] - self.goz.o(293) - oy
        if self.renkli(img[max(0, cy - self.goz.o(10)):cy + self.goz.o(10), max(0, cx - self.goz.o(60)):cx + self.goz.o(60)]) \
                > self.goz.o(8) ** 2:
            self.nadir_sayac += 1
            self.log("★ NADİR BALIK ÇIKTI! (bu oturumda %d) — listede duruyor." % self.nadir_sayac)
            self.hata_kaydet(g, "Nadir balık")
            if WIN:
                try:
                    import winsound
                    winsound.MessageBeep(0x40)
                except Exception:
                    pass
        if int(self.ayar.get("sonuc", 0)) == 1:
            self.tikla(y[0], y[1], bekle=1.0)
            return
        k = self._kalp_sekmesi(g)
        if k:
            self.tikla(k[0], k[1], bekle=1.0)
            if not self.goz.bul(ekran(), "yerlestir", 0.8, 1):
                return
        # olmadıysa paneli X ile kapatıp kalp sekmesinden yeniden aç
        xs = [b for b in self.goz.bul(g, "x", 0.8, 6) if b[1] < y[1] and b[0] > y[0]]
        if xs:
            x = min(xs, key=lambda b: abs(b[0] - y[0]))
            self.tikla(x[0], x[1], bekle=1.0)
            self.kalp_sekmesine_don()

    def liste_x(self, g, ref_x):
        """Balık listesinin kırmızı X'i. Panelin kendi X'i (düğmenin ~170 px sağında) hariç; liste panelin
        solunda ya da (panel ekranın solundaysa) sağında açılabilir."""
        xs = [b for b in self.goz.bul(g, "x", 0.8, 6) if abs(b[0] - (ref_x + self.goz.o(170))) > self.goz.o(35)]
        return min(xs, key=lambda b: abs(b[0] - ref_x)) if xs else None

    def listeyi_kapat(self, g, cift):
        x = self.liste_x(g, cift[0])
        if x:
            self.tikla(x[0], x[1])

    def cift_sec(self, k):
        mod = int(self.ayar.get("mod", 0))
        if mod == 0 or len(k) == 2:
            return k[0], k[1]
        ciftler = [(float(np.abs(a[2] - b[2]).mean()), i, a, b) for i, a in enumerate(k) for b in k[i + 1:]]
        ciftler.sort(key=lambda t: (t[0] if mod == 1 else -t[0], t[1]))
        return ciftler[0][2], ciftler[0][3]

    # --- ana döngü
    def baslat(self):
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

    def tara(self):
        """'Ekranı tara' düğmesi: neyi gördüğünü yazar."""
        g = ekran()
        if not self.hazirla(g):
            self.log("Oyunun Çiftleştirme penceresi bulunamadı. Pencere açık ve üstte mi?")
            return
        c = self.goz.bul(g, "cift", 0.8, 3)
        self.log("Ölçek %%%d · Çiftleştir: %d · Yerleştir: %d · Kapat: %d · yeşil ok: %d · X: %d" % (
            round(self.goz.olcek * 100), len(c), len(self.goz.bul(g, "yerlestir", 0.8, 3)), len(self.goz.bul(g, "kapat", 0.82, 3)),
            len(self.goz.bul(g, "ok", 0.82, 40)), len(self.goz.bul(g, "x", 0.8, 5))))
        if c:
            self.log("Kalp: " + ("var" if self.kalp_var(g, c[0]) else "yok"))

    def adim(self):
        if time.monotonic() - self.son_hareket > float(self.ayar.get("bosta_dk", 5)) * 60:
            self.durdur("başında değilsin")
            return
        g = ekran()
        if not self.hazirla(g):
            self.durum("Oyun penceresi bulunamadı")
            time.sleep(4)
            return
        try:
            # "Arkadaş Davet Et, Ücretsiz Kalp Kazan" gibi açılır pencereler → Kapat
            kp = self.goz.bul(g, "kapat", 0.82, 1)
            if kp:
                self.tikla(kp[0][0], kp[0][1], bekle=0.8)
                self.log("Açılır pencere kapatıldı.")
                return
            # yarıda kalmış "tür seçin" penceresi → İptal
            tm = self.goz.bul(g, "tamam", 0.8, 1)
            if tm and not self.goz.bul(g, "yerlestir", 0.8, 1):
                self.tikla(tm[0][0] + self.goz.o(IPTAL_TAMAM), tm[0][1], bekle=0.8)
                self.log("Açık kalan seçim penceresi kapatıldı.")
                self.kalp_sekmesine_don()
                return
            # sonuç ekranı ("Yeni bir balık keşfettiniz" / Yerleştir + Çiftleştir)
            yer = self.goz.bul(g, "yerlestir", 0.8, 1)
            if yer:
                self.sonuc_gec(g, yer[0])
                return
            c = self.goz.bul(g, "cift", 0.8, 3)
            if not c:
                if self.goz.bul(g, "tab_kalp", 0.75, 1) and time.monotonic() - self._son_akv > 15:
                    self.akvaryum_seviye(g)    # başka sekmede kalmışsa seviyeye bakıp Çiftleştirme'ye döner
                    return
                self.durum("Çiftleştirme penceresi bulunamadı")
                time.sleep(3)
                return
            cift = max(c, key=lambda b: b[4])
            if self.ayar.get("arka_istek") and "arka_yontem" not in self.ayar:
                self.arka_test(g, cift)
                return
            if self.liste_x(g, cift[0]):                       # liste açık kalmış
                self.listeyi_kapat(g, cift)
                return
            if time.monotonic() - self._son_akv > 300:         # 5 dakikada bir seviye kontrolü
                self.akvaryum_seviye(g)
                return
            if int(self.ayar.get("birlestir", 0)) and time.monotonic() - self._son_bir > 600:
                self.birlestir_dene(g)                          # 10 dakikada bir
                return
            if not self.kalp_var(g, cift):
                self.durum("Kalp bekleniyor…")
                time.sleep(3)
                return
            sol = (cift[0] + self.goz.o(SOL_KUTU[0]), cift[1] + self.goz.o(SOL_KUTU[1]))
            sag = (cift[0] + self.goz.o(SAG_KUTU[0]), cift[1] + self.goz.o(SAG_KUTU[1]))
            self.tikla(*sol, bekle=0.8)
            g, k = self.liste_bekle(cift[0], 2)
            if len(k) < 2:
                self.hata_kaydet(g, "Listede %d hazır balık görüldü" % len(k))
                self.listeyi_kapat(g, cift)
                self.durum("Hazır balık yok, bekleniyor…")
                time.sleep(10)
                return
            a, b = self.cift_sec(k)
            self.tikla(a[0], a[1])
            self.tikla(*sag, bekle=0.8)
            g2, k2 = self.liste_bekle(cift[0], 1)
            yakin = self.goz.o(15)
            aday = [x for x in k2 if abs(x[0] - b[0]) <= yakin and abs(x[1] - b[1]) <= yakin] or \
                   [x for x in k2 if abs(x[0] - a[0]) > yakin or abs(x[1] - a[1]) > yakin]
            if not aday:
                self.listeyi_kapat(ekran(), cift)
                self.durum("İkinci balık bulunamadı")
                time.sleep(10)
                return
            self.tikla(aday[0][0], aday[0][1])
            self.tikla(cift[0], cift[1], bekle=1.5)
            self.sayac += 1
            self.log("Çiftleştirildi (%d)" % self.sayac)
            self.durum("Çiftleştirildi: %d" % self.sayac)
        finally:
            pass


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
        ttk.Button(ust, text="Ekranı tara", command=lambda: threading.Thread(target=bot.tara, daemon=True).start()
                   ).pack(side="left", padx=6)

        ttk.Label(d, text="Eşleştirme", font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(10, 2))
        self.mod = tk.IntVar(value=int(bot.ayar.get("mod", 0)))
        for i, m in enumerate(MODLAR):
            ttk.Radiobutton(d, text=m, variable=self.mod, value=i, command=self._kaydet).pack(anchor="w")
        ttk.Label(d, text="Yeni balık çıkınca", font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(10, 2))
        self.sonuc = tk.IntVar(value=int(bot.ayar.get("sonuc", 0)))
        for i, m in enumerate(SONUC):
            ttk.Radiobutton(d, text=m, variable=self.sonuc, value=i, command=self._kaydet).pack(anchor="w")
        ttk.Label(d, text="Hakkı biten 10 balığı birleştir", font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(10, 2))
        self.bir = tk.IntVar(value=min(1, int(bot.ayar.get("birlestir", 0))))
        for i, m in enumerate(BIRLESTIR):
            ttk.Radiobutton(d, text=m, variable=self.bir, value=i, command=self._kaydet).pack(anchor="w")
        self.arka = tk.BooleanVar(value=bool(bot.ayar.get("arka_istek")))
        ttk.Checkbutton(d, text="Fareyi oynatmadan tıkla (deneysel, ilk başlatmada kendini dener)",
                        variable=self.arka, command=self._arka_degisti).pack(anchor="w", pady=(10, 0))
        s = ttk.Frame(d)
        s.pack(fill="x", pady=(8, 0))
        ttk.Label(s, text="Dokunmazsam dur (dakika)").pack(side="left")
        self.bosta = tk.StringVar(value=str(bot.ayar.get("bosta_dk", 5)))
        e = ttk.Entry(s, textvariable=self.bosta, width=6)
        e.pack(side="left", padx=6)
        e.bind("<FocusOut>", lambda _e: self._kaydet())
        e.bind("<Return>", lambda _e: self._kaydet())
        ttk.Label(d, text="Oyunda Çiftleştirme penceresini açık bırak, başka pencere üstüne gelmesin.",
                  wraplength=330, foreground="#1d4e89").pack(anchor="w", pady=(8, 0))
        self.kutu = tk.Text(d, height=9, width=46, wrap="word", font=("Segoe UI", 9), state="disabled")
        self.kutu.pack(fill="both", expand=True, pady=(10, 0))
        bot.log_cb = lambda m: k.after(0, self._yaz, m)
        bot.durum_cb = lambda: k.after(0, self.guncelle)
        k.protocol("WM_DELETE_WINDOW", self.cikis)
        self.guncelle()

    def _kaydet(self):
        a = self.bot.ayar
        a["mod"] = self.mod.get()
        a["sonuc"] = self.sonuc.get()
        a["birlestir"] = self.bir.get()
        try:
            a["bosta_dk"] = max(1.0, float(self.bosta.get().replace(",", ".")))
        except ValueError:
            pass
        ayar_kaydet(a)

    def _arka_degisti(self):
        a = self.bot.ayar
        a["arka_istek"] = bool(self.arka.get())
        a.pop("arka_yontem", None)          # açılınca yeniden denensin
        self.bot.arka = None
        ayar_kaydet(a)
        if a["arka_istek"]:
            self.bot.log("Arka plan tıklama: başlatınca önce denenecek.")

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

    def cikis(self):
        self._kaydet()
        self.bot.calisiyor = False
        self.kok.destroy()
        os._exit(0)


# ---------------------------------------------------------------- kısayollar
def kisayollar(bot: Bot):
    if WIN:
        def calis():
            u32 = ctypes.windll.user32
            if not u32.RegisterHotKey(None, 2, 0x2 | 0x4000, 0x77):        # Ctrl+F8
                bot.log("Ctrl+F8 kısayolu alınamadı (başka program kullanıyor olabilir); düğmeyi kullan.")
            from ctypes import wintypes
            msg = wintypes.MSG()
            while u32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == 0x0312 and msg.wParam == 2:              # WM_HOTKEY
                    threading.Thread(target=bot.degistir, daemon=True).start()
        threading.Thread(target=calis, daemon=True).start()
    else:
        keyboard.GlobalHotKeys({"<ctrl>+<f8>": bot.degistir}).start()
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
    try:
        with open(GUNCELLEME_LOG, encoding="utf-8") as f:
            bot.log("Güncelleme: " + f.read().strip().splitlines()[-1][20:])
    except (OSError, IndexError):
        pass
    bot.log("PC Fish Yardımcısı v%s açıldı. Ayar gerekmez; Çiftleştirme penceresini açıp Ctrl+F8'e bas." % SURUM)
    kisayollar(bot)
    threading.Thread(target=bot.dongu, daemon=True).start()
    p.kok.mainloop()


if __name__ == "__main__":
    main()
