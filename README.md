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
- **Yeni gösterge:** `config/indicators.json` dosyasına bir satır ekle. Seri kodunu bulmak için EVDS 3'te seriyi aç; kod, seri bilgisinde yer alır.
- **Hata takibi:** Panelin üst köşesi güncellenemeyen serileri gösterir. Ayrıntılar `docs/data/runs.json` dosyasında ve Actions günlüklerinde bulunur. Bir seri çekilemezse paneldeki son değeri korunur ve kartta "eski veri" etiketi görünür.
- **Birimler:** HMB serileri (bütçe, iç borç) EVDS'de bin TL olarak gelir; panelde milyar TL gösterilir.

## Bilinen sınırlar ve sonraki adımlar

- Atıl işgücü oranı EVDS'de yok; TÜİK SDMX servisinden eklenecek (ayrı API anahtarı gerekir).
- Net ve swap hariç net rezerv TCMB tarafından doğrudan yayımlanmaz; analitik bilançodan hesaplanması ikinci aşamada eklenecek.
- DİBS gösterge faizi ve CDS için ücretsiz resmî günlük kaynak yok.
- Ödeme güçlüğü bölümünde EVDS'de bulunmayan metrikler eklenmedi: protestolu senet (TCMB yayımı durdu), konkordato ve iflas sayıları, icra dosyaları (Adalet Bakanlığı yıllık), TBB Risk Merkezi negatif kayıtlı kişi sayıları (PDF/Excel rapor), vergi tahsilatının tahakkuka oranı ve SGK prim tahsilat oranı (HMB, GİB ve SGK'nın Excel tabloları; düzenli makine erişimi yok).
- Takipteki kredi kartları TCMB'nin haftalık "Seçilmiş Kredi Büyüklükleri" tablosundan (bie_hpbitablo6) hesaplanır; bu tablo Haziran 2024'te başlar.
