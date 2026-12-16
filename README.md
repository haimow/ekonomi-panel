# Türkiye Ekonomi Paneli

Resmî verilerle (TCMB EVDS 3) her gün kendiliğinden güncellenen, ücretsiz bir makroekonomik gösterge paneli.

- **Veri:** TCMB EVDS 3 web servisi. TÜİK, HMB ve BIS serileri de EVDS üzerinden alınır.
- **Güncelleme:** GitHub Actions, iş günlerinde günde iki kez ve cuma akşamı bir kez daha.
- **Yayın:** GitHub Pages (`docs/` klasörü).
- **Maliyet:** 0 TL. Ek Python paketi gerekmez.

## Klasör yapısı

```
config/indicators.json   Veri sözlüğü: göstergeler, EVDS kodları, formüller, birimler
config/manual.json       Elle girilen değerler (PPK sonrası politika faizi)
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

- **PPK kararı:** EVDS'deki politika faizi serisi aylıktır. Karar günü `config/manual.json` dosyasına şunu ekle:
  `"politika": [{"tarih": "2027-01-22", "oran": 37.0}]`
- **Yeni gösterge:** `config/indicators.json` dosyasına bir satır ekle. Seri kodunu bulmak için EVDS 3'te seriyi aç; kod, sayfa adresinde ve seri bilgisinde yer alır.
- **Hata takibi:** Panelin üst köşesi güncellenemeyen serileri gösterir. Ayrıntılar `docs/data/runs.json` dosyasında ve Actions günlüklerinde bulunur. Bir seri çekilemezse paneldeki son değeri korunur ve kartta "eski veri" etiketi görünür.

## İlk çalıştırmada kontrol edilecekler

- `butce_12a`, `faizdisi_12a`, `ic_borc`: ham birimin **milyon TL** olduğu varsayıldı. Değerler 1.000 kat büyük ya da küçük görünürse ilgili satırdaki `scale` değerini düzelt.
- Formüllü isteklerde EVDS'nin sütun adını nasıl döndürdüğü kodda esnek biçimde ele alınıyor. Yine de bir seri "boş döndü" hatası verirse Actions günlüğüne bak.

## Bilinen sınırlar ve sonraki adımlar

- Atıl işgücü oranı EVDS'de yok; TÜİK SDMX servisinden eklenecek (ayrı API anahtarı gerekir).
- Net ve swap hariç net rezerv TCMB tarafından doğrudan yayımlanmaz; analitik bilançodan hesaplanması ikinci aşamada eklenecek.
- DİBS gösterge faizi ve CDS için ücretsiz resmî günlük kaynak yok.
