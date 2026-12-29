# Türkiye Ekonomi Paneli

Resmî verilerle (TCMB EVDS 3) her gün kendiliğinden güncellenen, ücretsiz bir makroekonomik gösterge paneli.

- **Veri:** TCMB EVDS 3 web servisi. TÜİK, HMB ve BIS serileri de EVDS üzerinden alınır. Politika faizi kararları ve bir sonraki PPK tarihi TCMB'nin resmî sitesinden okunur.
- **Güncelleme:** GitHub Actions, iş günlerinde günde iki kez ve cuma akşamı bir kez daha.
- **Yayın:** GitHub Pages (`docs/` klasörü).
- **Maliyet:** 0 TL. Ek Python paketi gerekmez.

## Klasör yapısı

```
config/indicators.json   Veri sözlüğü: göstergeler, EVDS kodları, formüller, birimler
config/manual.json       İsteğe bağlı elle düzeltmeler (normalde boş kalır)
scripts/fetch_evds.py    Veri çekici
scripts/make_sample.py   Tasarım denemesi için sentetik veri üretici
docs/index.html          Panel
docs/data/               Çekilen veriler (iş akışı yazar; git geçmişi revizyon kaydı olarak da işler)
.github/workflows/       Zamanlanmış güncelleme
```

## Kurulum (bir kez)

1. Bu dosyaları yeni bir **public** GitHub deposuna yükle. Ücretsiz planda Pages yalnızca public depolarda çalışır. Depoda gizli bilgi bulunmaz; API anahtarı ayrı olarak saklanır.
2. **Settings → Secrets and variables → Actions → New repository secret**: adı `EVDS_API_KEY`, değeri EVDS 3 profilindeki API anahtarın. Anahtarı koda veya bir dosyaya yazma.
3. **Settings → Pages**: Source = *Deploy from a branch*, Branch = `main`, klasör = `/docs`.
4. **Actions** sekmesinde "Verileri güncelle" iş akışını seç ve **Run workflow** ile ilk kez çalıştır.
5. Birkaç dakika sonra panel `https://<kullanıcı>.github.io/<depo>/` adresinde açılır.

## Bakım

Elle yapılması gereken düzenli bir iş yok.

- **Politika faizi:** Her çalıştırmada TCMB'nin "1 Hafta Repo" tablosundan okunur. Sonraki PPK tarihi TCMB ana sayfasından alınır ve takvim şeridine eklenir. TCMB sayfasına ulaşılamazsa EVDS'deki aylık seri (BIS derlemesi) yedek olarak kullanılır.
- **2027 takvimi:** Üst köşedeki "2027 Takvimi" düğmesi `docs/takvim-2027.json` dosyasını okur; robot bu dosyaya dokunmaz. Bir tarih değişirse ilgili satırı elle düzelt. Günü belli olmayan kayıtlar `belirsiz` listesindedir; gün açıklanınca `olaylar` listesine taşı.
- **Yeni gösterge:** `config/indicators.json` dosyasına bir satır ekle. Seri kodunu bulmak için EVDS 3'te seriyi aç; kod, seri bilgisinde yer alır.
- **Hata takibi:** Panelin üst köşesi güncellenemeyen serileri gösterir. Ayrıntılar `docs/data/runs.json` dosyasında ve Actions günlüklerinde bulunur. Bir seri çekilemezse paneldeki son değeri korunur ve kartta "eski veri" etiketi görünür.
- **Birimler:** HMB serileri (bütçe, iç borç) EVDS'de bin TL olarak gelir; panelde milyar TL gösterilir.

## Bilinen sınırlar ve sonraki adımlar

- Atıl işgücü oranı EVDS'de yok; TÜİK SDMX servisinden eklenecek (ayrı API anahtarı gerekir).
- Net ve swap hariç net rezerv TCMB tarafından doğrudan yayımlanmaz; analitik bilançodan hesaplanması ikinci aşamada eklenecek.
- DİBS gösterge faizi ve CDS için ücretsiz resmî günlük kaynak yok.
- **TBB Risk Merkezi:** Karşılıksız çeki çıkan kişi sayısı, aylık çek bülteninin ekindeki Excel'den (Tablo 1.1) okunur. Dosya adı her ay değiştiği için bağlantı liste sayfasından (`istatistiki-raporlar-liste/2565`) dosya adındaki "Kesidecilerin-Gecmis-Donemlere" ifadesiyle bulunur. Tablo son 13 ayı verir; geçmiş `docs/data/series/rm_*.json` dosyalarında birikir. Bu Excel ilk kez Ekim 2026 bülteniyle yayımlandı; yayımlanmadığı ay kart "eski veri" olarak kalır.
- **Konkordato:** Resmî aylık istatistik yok. Aylık ilan sayıları TMA Türkiye Konkordato Takip Platformu'nun herkese açık grafik servisinden (`wp-json/dkg/v1/data`) okunur; robots.txt bu yolu engellemez. Bir meslek derneğinin derlemesidir, kartlarda böyle belirtilir.
- Ödeme güçlüğü bölümünde düzenli kaynağı olmayan metrikler eklenmedi: protestolu senet (TCMB yayımı durdu), iflas sayıları, icra dosyaları (Adalet Bakanlığı yıllık), Risk Merkezi'nin PDF grafik raporları.
- Vergi tahsilatının tahakkuka oranı: Muhasebat bu veriyi yalnızca il bazında 82 ayrı eski biçim .xls dosyası olarak yayımlıyor; Türkiye toplamı tek dosyada yok. SGK prim tahsilat oranı (tahakkuka göre) yayımlanmıyor.
- **SGK:** Prim gelirlerinin ödemeleri karşılama oranı ve gelir-gider dengesi, SGK aylık istatistik bülteninin "Mali İstatistikler" Excel'inden (`download/downloadfilestatistic?k=3&y=YIL&m=AY`) okunur. Son yayımlanan ay geriye doğru denenerek bulunur (yayımlanmamış ay yönlendirme döndürür); geçmiş için önceki 4 yılın aralık bültenleri indirilir.
- Takipteki kredi kartları TCMB'nin haftalık "Seçilmiş Kredi Büyüklükleri" tablosundan (bie_hpbitablo6) hesaplanır; bu tablo Haziran 2024'te başlar.
