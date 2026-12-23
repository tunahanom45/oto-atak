# Oto Atak

Tarayıcı oyunları için tuş otomasyonu (Windows, Python).

- `OtoAtak_Baslat.bat` — gerekli eklentileri kurar ve programı açar.
- `OtoAtak_Uygulama.bat` — oyunu sekmesiz uygulama penceresinde açar (arka plan modu için).
- `OtoAtak_Tarayici.bat` — oyunu arka planda da tuş alabilen ayrı bir Chrome/Edge penceresinde açar.
- Program her açılışta bu depodaki `surum.json`'a bakar; yeni sürüm varsa dosyaları indirir, SHA-256 ile doğrular ve kendini günceller.

Kısayollar: **F7** başlat/durdur · **F6** rota kaydı · **F5** tanı kaydı · **F9** kapat.

## PC Fish Yardımcısı
`PcFish_Baslat.bat` — PC FISH: Taskbar Aquarium için oto çiftleştirme. Ekrandaki renklere bakıp tıklar,
sadece sen başındayken çalışır (dokunmazsan birkaç dakikada durur). Ctrl+F6 = ayar noktası, Ctrl+F8 = başlat/durdur.
