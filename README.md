# Oto Atak

Tarayıcı oyunları için tuş otomasyonu (Windows, Python).

- `OtoAtak_Baslat.bat` — gerekli eklentileri kurar ve programı açar.
- `OtoAtak_4Bot.bat` — kullandığın bütün oyunları sırayla açar, hepsini tek pencereden yönetir.
- `OtoAtak_Uygulama.bat` — oyunu sekmesiz uygulama penceresinde açar (arka plan modu için).
- `OtoAtak_Tarayici.bat` — oyunu arka planda da tuş alabilen ayrı bir Chrome/Edge penceresinde açar.
- Program her açılışta bu depodaki `surum.json`'a bakar; yeni sürüm varsa dosyaları indirir, SHA-256 ile doğrular ve kendini günceller.

Kısayollar: **F7** başlat/durdur · **F6** rota kaydı · **F5** tanı kaydı · **F9** kapat.

## PC Fish Yardımcısı (ayrı uygulama)
`pcfish/` klasöründe, Oto Atak'tan bağımsız. İndir: `pcfish/PcFish.zip` → bir klasöre çıkar → `PcFish_Baslat.bat`.
İlk açılışta masaüstüne "PC Fish" kısayolu koyar, kendini `pcfish/surum.json` ile günceller. Ayar gerekmez: oyunun düğmelerini ekrandan tanır.

## Kullanım şartı
Bütün hakları saklıdır. Programı yalnızca izin verilen kişiler kişisel olarak kullanabilir; izinsiz değiştirilemez, e-pin kontrolü kaldırılamaz ve başkasına verilemez. Ayrıntı: [LICENSE](LICENSE).
