#!/usr/bin/env python3
"""TCMB EVDS 3'ten panel verilerini çeker ve docs/data/ altına yazar.

Yalnızca Python standart kütüphanesini kullanır (ek kurulum gerekmez).
API anahtarı EVDS_API_KEY ortam değişkeninden okunur ve HTTP başlığında gönderilir.

Kullanım:
    EVDS_API_KEY=... python scripts/fetch_evds.py
    python scripts/fetch_evds.py --check      # yalnızca kodları ve son değerleri yazdırır
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config" / "indicators.json"
MANUAL = ROOT / "config" / "manual.json"
OUT = ROOT / "docs" / "data"
BASE = "https://evds3.tcmb.gov.tr/igmevdsms-dis"
TZ = timezone(timedelta(hours=3))  # Türkiye saati

# EVDS tek istekte en fazla 1000 gözlem döndürür; başlangıç tarihini buna göre seçiyoruz.
START_BY_FREQ = {"D": 365 * 3, "W": 365 * 12, "M": 365 * 16, "Q": 365 * 25}


def log(msg: str) -> None:
    print(msg, flush=True)


def http_get(url: str, key: str | None, retries: int = 3, timeout: int = 25):
    headers = {"User-Agent": "ekonomi-panel/1.0 (github actions)", "Accept": "application/json"}
    if key:
        headers["key"] = key
    last = None
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code}"
            if e.code in (401, 403):
                break  # anahtar sorunu, tekrar denemenin anlamı yok
        except Exception as e:  # ağ hatası, zaman aşımı, bozuk JSON
            last = f"{type(e).__name__}: {e}"
        time.sleep(2 * attempt)
    raise RuntimeError(last or "bilinmeyen hata")


def parse_period(s: str) -> str:
    """EVDS tarih biçimlerini ISO tarihe çevirir (dönem başı)."""
    s = s.strip()
    if m := re.fullmatch(r"(\d{2})-(\d{2})-(\d{4})", s):  # gg-aa-yyyy (günlük/haftalık)
        return f"{m[3]}-{m[2]}-{m[1]}"
    if m := re.fullmatch(r"(\d{4})-(\d{1,2})", s):  # yyyy-a (aylık)
        return f"{m[1]}-{int(m[2]):02d}-01"
    if m := re.fullmatch(r"(\d{4})-Q(\d)", s):  # yyyy-Qn (çeyreklik)
        return f"{m[1]}-{(int(m[2]) - 1) * 3 + 1:02d}-01"
    if m := re.fullmatch(r"(\d{4})-S(\d)", s):  # yarıyıllık
        return f"{m[1]}-{(int(m[2]) - 1) * 6 + 1:02d}-01"
    if re.fullmatch(r"\d{4}", s):
        return f"{s}-01-01"
    return s


def fetch_series(ind: dict, key: str) -> list[list]:
    start = date.today() - timedelta(days=START_BY_FREQ.get(ind["freq"], 365 * 10))
    params = {
        "series": ind["code"],
        "startDate": start.strftime("%d-%m-%Y"),
        "endDate": "01-01-2999",
        "type": "json",
        "formulas": str(ind.get("formula", 0)),
    }
    # EVDS bu servis için klasik sorgu dizgesi değil, "/series=...&..." yolunu kullanır.
    url = BASE + "/" + "&".join(f"{k}={urllib.parse.quote(v, safe='.-')}" for k, v in params.items())
    data = http_get(url, key)
    items = data.get("items", []) if isinstance(data, dict) else []
    col_prefix = ind["code"].replace(".", "_")
    rows = []
    for it in items:
        col = next((k for k in it if k.startswith(col_prefix)), None)
        if col is None or it.get(col) in (None, "", "null"):
            continue
        try:
            v = float(str(it[col]).replace(",", "."))
        except ValueError:
            continue
        v *= ind.get("scale", 1)
        rows.append([parse_period(it["Tarih"]), round(v, 6)])
    rows.sort(key=lambda r: r[0])
    if str(ind.get("formula")) == "8":
        # 12 aylık toplamın ilk 11 değeri eksik pencereyle hesaplanır; atılır.
        rows = rows[11:]
    if not rows:
        raise RuntimeError("seri boş döndü (kod veya formül hatalı olabilir)")
    return rows


TCMB_REPO_URL = ("https://www.tcmb.gov.tr/wps/wcm/connect/tr/tcmb+tr/main+menu/temel+faaliyetler/"
                 "para+politikasi/merkez+bankasi+faiz+oranlari/1+hafta+repo")
TCMB_HOME_URL = "https://www.tcmb.gov.tr/"
TCMB_RATES_JSON = "https://www.tcmb.gov.tr/wps/wcm/connect/tr/tcmb+tr/main+page+site+area/anasayfa_faizorani.json"
AYLAR = {"ocak": 1, "şubat": 2, "mart": 3, "nisan": 4, "mayıs": 5, "haziran": 6, "temmuz": 7,
         "ağustos": 8, "eylül": 9, "ekim": 10, "kasım": 11, "aralık": 12}


def http_text(url: str, timeout: int = 40) -> str:
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36",
        "Accept-Language": "tr-TR,tr;q=0.9"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", errors="replace")


def fetch_policy_decisions() -> list[list]:
    """TCMB'nin resmî '1 Hafta Repo' tablosundan tüm PPK kararlarını okur: [[tarih, oran], ...]."""
    html = http_text(TCMB_REPO_URL)
    rows = re.findall(r"(\d{2})\.(\d{2})\.(\d{4})\s*</td>\s*<td[^>]*>\s*[^<]*?\s*</td>\s*<td[^>]*>\s*([\d.,]+)", html)
    out = sorted({f"{y}-{m}-{d}": float(v.replace(",", ".")) for d, m, y, v in rows}.items())
    if len(out) < 10:
        raise RuntimeError("TCMB faiz tablosu okunamadı")
    return [list(x) for x in out]


def fetch_next_meeting() -> str | None:
    """Sonraki PPK tarihini TCMB ana sayfasının kullandığı JSON dosyasından okur (yedek: ana sayfa metni)."""
    try:
        data = json.loads(http_text(TCMB_RATES_JSON))
        for r in data.get("rates", []):
            if r.get("name") == "next-meeting-date" and re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(r.get("value", ""))):
                return r["value"]
    except Exception as e:
        log(f"     TCMB faiz JSON okunamadı: {e}")
    text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", http_text(TCMB_HOME_URL)))
    m = re.search(r"Sonraki Toplant\S* Tarihi\s*:?\s*(\d{1,2})\s+(\S+)\s+(\d{4})", text)
    if not m or m[2].lower() not in AYLAR:
        return None
    return f"{m[3]}-{AYLAR[m[2].lower()]:02d}-{int(m[1]):02d}"


def decisions_to_monthly(dec: list[list]) -> list[list]:
    """Karar listesini aylık basamak serisine çevirir (her ay için ay sonunda geçerli oran; içinde bulunulan ay için bugünkü oran)."""
    today = datetime.now(TZ).date()
    y, m = int(dec[0][0][:4]), int(dec[0][0][5:7])
    out = []
    while (y, m) <= (today.year, today.month):
        nxt = date(y + (m == 12), m % 12 + 1, 1)
        cutoff = min(nxt - timedelta(days=1), today).isoformat()
        rate = [r for d, r in dec if d <= cutoff]
        if rate:
            out.append([f"{y}-{m:02d}-01", rate[-1]])
        y, m = nxt.year, nxt.month
    return out


def merge_manual(rows: list[list], manual: list[dict]) -> list[list]:
    """PPK kararı gibi elle girilen değerleri aylık seriye ekler (daha yeniyse)."""
    if not manual:
        return rows
    latest = max(manual, key=lambda m: m["tarih"])
    if not rows or latest["tarih"] > rows[-1][0]:
        rows = rows + [[latest["tarih"], float(latest["oran"])]]
    return rows


def real_rate(a: list[list], b: list[list]) -> list[list]:
    """Aynı ayda gözlenen iki seri arasındaki fark (a − b)."""
    bm = {d[:7]: v for d, v in b}
    out, last_by_month = [], {}
    for d, v in a:
        last_by_month[d[:7]] = (d, v)  # ay içinde birden çok değer varsa sonuncu
    for m, (d, v) in sorted(last_by_month.items()):
        if m in bm:
            out.append([m + "-01", round(v - bm[m], 4)])
    # en son beklenti varsa ve manuel faiz daha yeniyse onu da kullan
    if a and b and a[-1][0][:7] > (out[-1][0][:7] if out else ""):
        out.append([a[-1][0][:7] + "-01", round(a[-1][1] - b[-1][1], 4)])
    return out


def ratio(ind: dict, raw: dict) -> list[list]:
    """Aynı tarihli değerlerden (pay toplamı ÷ payda toplamı) × mult. Payda yoksa pay toplamı × mult."""
    keys = ind["num"] + ind.get("den", [])
    if any(not raw.get(k) for k in keys):
        return []
    maps = {k: dict((d, v) for d, v in raw[k]) for k in keys}
    dates = sorted(set.intersection(*(set(m) for m in maps.values())))
    out = []
    for d in dates:
        num = sum(maps[k][d] for k in ind["num"])
        den = sum(maps[k][d] for k in ind.get("den", [])) if ind.get("den") else 1
        if den:
            out.append([d, round(num / den * ind.get("mult", 1), 6)])
    return out


def avg12(monthly: list[list]) -> list[list]:
    """Aylık % değişimden endeks kurar; son 12 ay ortalamasının önceki 12 aya göre % değişimi (TÜİK yöntemi)."""
    lv, x = [], 100.0
    for d, v in monthly:
        x *= 1 + v / 100
        lv.append((d, x))
    out = []
    for i in range(23, len(lv)):
        a = sum(v for _, v in lv[i - 11 : i + 1]) / 12
        b = sum(v for _, v in lv[i - 23 : i - 11]) / 12
        out.append([lv[i][0], round((a / b - 1) * 100, 4)])
    return out


RM_LIST_URL = "https://www.riskmerkezi.org/istatistiki-raporlar-liste/2565"
RM_FILE_KEY = "Kesidecilerin-Gecmis-Donemlere"
_rm_cache: dict | None = None


def fetch_riskmerkezi() -> dict[str, list[list]]:
    """Hata da önbelleğe alınır; aynı kaynağı kullanan ikinci kart yeniden denemez."""
    global _rm_cache
    if isinstance(_rm_cache, Exception):
        raise _rm_cache
    try:
        return _fetch_riskmerkezi()
    except Exception as e:
        _rm_cache = RuntimeError(str(e))
        raise


def _fetch_riskmerkezi() -> dict[str, list[list]]:
    """TBB Risk Merkezi aylık çek bülteni listesinden en yeni 'keşidecilerin geçmiş dönemlere ilişkin durumu'
    Excel'ini bulur, okur. Dosya adı her ay değiştiği için bağlantı liste sayfasından yakalanır.
    Dönüş: {"adet": [[tarih, v]], "kisi": [...], "tekrar12": [...]} (son 13 ay)."""
    global _rm_cache
    if _rm_cache is not None:
        return _rm_cache
    import io
    import zipfile
    html = http_text(RM_LIST_URL)
    links = re.findall(r'href="(/download/node/(\d+)/field_raporlar_ekler/(\d+))"[^>]*title="([^"]+)"', html)
    links = [l for l in links if RM_FILE_KEY in l[3] and l[3].lower().endswith(".xlsx")]
    if not links:
        raise RuntimeError("Risk Merkezi listesinde keşideci Excel'i bulunamadı")
    href = max(links, key=lambda l: (int(l[1]), int(l[2])))[0]
    req = urllib.request.Request("https://www.riskmerkezi.org" + href, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=25) as r:
        z = zipfile.ZipFile(io.BytesIO(r.read()))
    ss = [re.sub(r"<[^>]+>", "", m) for m in re.findall(r"<si>(.*?)</si>", z.read("xl/sharedStrings.xml").decode("utf-8"), re.S)]
    sheet = z.read("xl/worksheets/sheet1.xml").decode("utf-8")
    out = {"adet": [], "kisi": [], "tekrar12": []}
    for row in re.findall(r"<row [^>]*>(.*?)</row>", sheet, re.S):
        cells = {}
        for col, attrs, body in re.findall(r'<c r="([A-Z]+)\d+"([^>]*?)(?:/>|>(.*?)</c>)', row, re.S):
            v = re.search(r"<v>([^<]*)</v>", body or "")
            if v:
                cells[col] = ss[int(v.group(1))] if 't="s"' in attrs else v.group(1)
        per = cells.get("C", "").strip()
        if not re.fullmatch(r"\d{4}-\d{2}", per):
            continue
        try:
            adet, kisi, tekrar = float(cells["D"]), float(cells["E"]), float(cells["H"])
        except (KeyError, ValueError):
            continue
        d = per + "-01"
        out["adet"].append([d, adet])
        out["kisi"].append([d, kisi])
        out["tekrar12"].append([d, round(tekrar, 4)])
    if len(out["kisi"]) < 6:
        raise RuntimeError(f"Risk Merkezi tablosu beklenen biçimde değil ({len(out['kisi'])} satır)")
    _rm_cache = out
    return out


def merge_history(old: list[list], new: list[list]) -> list[list]:
    """Kaynak yalnızca son 13 ayı veriyor; önceki çalıştırmalarda kaydedilen geçmişle birleştirir (yeni değer öncelikli)."""
    m = {d: v for d, v in old}
    m.update({d: v for d, v in new})
    return sorted([d, v] for d, v in m.items())


SGK_URL = "https://www.sgk.gov.tr/download/downloadfilestatistic?k=3&y={y}&m={m}"  # k=3: Mali İstatistikler
SGK_AYLAR = ["ocak", "şubat", "mart", "nisan", "mayıs", "haziran", "temmuz", "ağustos", "eylül", "ekim", "kasım", "aralık"]
_sgk_cache: dict | None = None


def _xlsx_sheet(z, prefix: str) -> list[dict]:
    """xlsx içinden adı prefix ile başlayan sayfayı {sütun: değer} satırları olarak döndürür."""
    ss = [re.sub(r"<[^>]+>", "", m) for m in re.findall(r"<si>(.*?)</si>", z.read("xl/sharedStrings.xml").decode("utf-8"), re.S)]
    wb = z.read("xl/workbook.xml").decode("utf-8")
    rels = z.read("xl/_rels/workbook.xml.rels").decode("utf-8")
    rid = next(r for n, r in re.findall(r'<sheet [^>]*name="([^"]+)"[^>]*r:id="([^"]+)"', wb) if n.startswith(prefix))
    tgt = re.search(r'<Relationship [^>]*Id="%s"[^>]*Target="([^"]+)"' % rid, rels) or re.search(r'<Relationship [^>]*Target="([^"]+)"[^>]*Id="%s"' % rid, rels)
    x = z.read("xl/" + tgt.group(1).replace("/xl/", "").lstrip("/")).decode("utf-8")
    rows = []
    for row in re.findall(r"<row [^>]*>(.*?)</row>", x, re.S):
        cells = {}
        for col, attrs, body in re.findall(r'<c r="([A-Z]+)\d+"([^>]*?)(?:/>|>(.*?)</c>)', row, re.S):
            v = re.search(r"<v>([^<]*)</v>", body or "")
            if v:
                cells[col] = ss[int(v.group(1))] if 't="s"' in attrs else v.group(1)
        rows.append(cells)
    return rows


def _sgk_months(z, year: int) -> dict[str, dict[str, float]]:
    """Tablo 28 ve 29'daki aylık satırlar: {"YYYY-MM-01": {"prim", "odeme", "gelir", "gider"}} (bin TL)."""
    def col(rows, pattern):
        for r in rows[:12]:
            for c, v in r.items():
                if re.match(pattern, str(v).strip(), re.I):
                    return c
        raise RuntimeError(f"SGK tablosunda başlık bulunamadı: {pattern}")
    out: dict[str, dict[str, float]] = {}
    for prefix, fields in (("29-", {"prim": r"(Devlet Katkısı Hariç\s+)?Prim Gelirleri\s", "odeme": r"Toplam Ödeme"}),
                           ("28-", {"gelir": r"Toplam\s+Total", "gider": r"Giderler"})):
        rows = _xlsx_sheet(z, prefix)
        cols = {k: col(rows, p) for k, p in fields.items()}
        for r in rows:
            ay = str(r.get("B", "")).strip().lower().split("-")[0].strip()
            if ay not in SGK_AYLAR:
                continue
            try:
                vals = {k: float(r[c]) for k, c in cols.items()}
            except (KeyError, ValueError):
                continue  # henüz yayımlanmamış ay
            out.setdefault(f"{year}-{SGK_AYLAR.index(ay) + 1:02d}-01", {}).update(vals)
    return {d: v for d, v in out.items() if len(v) == 4}


def fetch_sgk() -> dict[str, list[list]]:
    """Hata da önbelleğe alınır; aynı kaynağı kullanan ikinci kart yeniden denemez."""
    global _sgk_cache
    if isinstance(_sgk_cache, Exception):
        raise _sgk_cache
    try:
        return _fetch_sgk()
    except Exception as e:
        _sgk_cache = RuntimeError(str(e))
        raise


def _fetch_sgk() -> dict[str, list[list]]:
    """SGK aylık mali istatistik bülteni (Excel). Son yayımlanan ay bulunur; önceki 4 yılın aralık bültenleriyle
    aylık seri kurulur. Dönüş: {"karsilama12": [[tarih, %]], "denge12": [[tarih, milyar TL]]}."""
    global _sgk_cache
    if _sgk_cache is not None:
        return _sgk_cache
    import io
    import zipfile

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None  # yayımlanmamış ay yönlendirme döndürür
    opener = urllib.request.build_opener(NoRedirect)

    def get(y, m):
        req = urllib.request.Request(SGK_URL.format(y=y, m=m), headers={"User-Agent": "Mozilla/5.0"})
        try:
            with opener.open(req, timeout=25) as r:
                data = r.read()
        except urllib.error.HTTPError:
            return None  # yayımlanmamış ay (yönlendirme) ya da sunucu hatası
        # Zaman aşımı veya bağlantı hatası burada yakalanmaz: tüm SGK çekimi tek denemede biter.
        return zipfile.ZipFile(io.BytesIO(data)) if data[:2] == b"PK" else None

    today = datetime.now(TZ).date()
    months: dict[str, dict[str, float]] = {}
    latest = None
    for back in range(0, 6):  # son yayımlanan ayı bul (genellikle 2-3 ay gecikmeli)
        y, m = today.year, today.month - back
        if m <= 0:
            y, m = y - 1, m + 12
        z = get(y, m)
        if z:
            months.update(_sgk_months(z, y))
            latest = y
            break
    if latest is None:
        raise RuntimeError("SGK bülteni indirilemedi")
    for y in range(latest - 4, latest):
        z = get(y, 12)
        if z:
            months.update(_sgk_months(z, y))
        time.sleep(0.5)
    ds = sorted(months)
    kars, denge = [], []
    for i in range(11, len(ds)):
        w = ds[i - 11 : i + 1]
        # 12 ardışık ay değilse (eksik bülten) hesaplama
        y0, m0 = map(int, w[0][:7].split("-"))
        y1, m1 = map(int, w[-1][:7].split("-"))
        if (y1 - y0) * 12 + (m1 - m0) != 11:
            continue
        p = sum(months[d]["prim"] for d in w)
        o = sum(months[d]["odeme"] for d in w)
        g = sum(months[d]["gelir"] for d in w)
        gd = sum(months[d]["gider"] for d in w)
        kars.append([w[-1], round(p / o * 100, 4)])
        denge.append([w[-1], round((g - gd) / 1e6, 4)])
    if not kars:
        raise RuntimeError("SGK verisi 12 aylık hesap için yetersiz")
    _sgk_cache = {"karsilama12": kars, "denge12": denge}
    return _sgk_cache


TMA_URL = "https://tma-turkey.org/wp-json/dkg/v1/data?years="


def fetch_konkordato() -> list[list]:
    """TMA Türkiye Konkordato Takip Platformu'nun grafik verisi (aylık konkordato ilan sayısı).
    Henüz yayımlanmamış aylar 0 olarak gelir; son yılın sondaki sıfırları ve içinde bulunulan ay atılır."""
    req = urllib.request.Request(TMA_URL, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=40) as r:
        d = json.loads(r.read().decode("utf-8"))
    series = d["series"]
    if len(d.get("labels", [])) != 12:
        raise RuntimeError("TMA verisi beklenen biçimde değil")
    today = datetime.now(TZ).date()
    rows = []
    for y in sorted(series, key=int):
        for i, v in enumerate(series[y]):
            dt = date(int(y), i + 1, 1)
            if (dt.year, dt.month) >= (today.year, today.month):
                continue
            rows.append([dt.isoformat(), float(v)])
    last_year = max(series, key=int)
    while rows and rows[-1][1] == 0 and rows[-1][0][:4] == last_year:
        rows.pop()
    if len(rows) < 24:
        raise RuntimeError("TMA verisi yetersiz")
    return rows


def fetch_gold() -> list[list]:
    """Günlük ons altın ($). Önce Yahoo Finance (GC=F), olmazsa Stooq (XAU/USD)."""
    hdr = {"User-Agent": "Mozilla/5.0 (ekonomi-panel)", "Accept": "*/*"}
    try:
        req = urllib.request.Request("https://query1.finance.yahoo.com/v8/finance/chart/GC=F?range=3y&interval=1d", headers=hdr)
        with urllib.request.urlopen(req, timeout=40) as r:
            res = json.loads(r.read().decode("utf-8"))["chart"]["result"][0]
        ts, cl = res["timestamp"], res["indicators"]["quote"][0]["close"]
        rows = {}
        for t, c in zip(ts, cl):
            if c:
                rows[datetime.fromtimestamp(t, TZ).date().isoformat()] = round(c, 2)
        if len(rows) > 100:
            return sorted([d, v] for d, v in rows.items())
        raise RuntimeError("Yahoo verisi eksik")
    except Exception as e:
        log(f"     Yahoo altın okunamadı ({e}); Stooq deneniyor")
    req = urllib.request.Request("https://stooq.com/q/d/l/?s=xauusd&i=d", headers=hdr)
    with urllib.request.urlopen(req, timeout=40) as r:
        lines = r.read().decode("utf-8").strip().splitlines()
    start = (date.today() - timedelta(days=365 * 3)).isoformat()
    rows = []
    for ln in lines[1:]:
        p = ln.split(",")
        if len(p) >= 5 and p[0] >= start:
            rows.append([p[0], round(float(p[4]), 2)])
    if not rows:
        raise RuntimeError("altın verisi alınamadı")
    return rows


def gram_from_ons(ons: list[list], usd: list[list]) -> list[list]:
    """Her gün için o güne kadarki son TCMB USD/TL kuruyla gram has altın (TL)."""
    out, j, last = [], 0, None
    for d, v in ons:
        while j < len(usd) and usd[j][0] <= d:
            last = usd[j][1]
            j += 1
        if last:
            out.append([d, round(v * last / 31.1035, 2)])
    return out


def rolling_sum(rows: list[list], n: int) -> list[list]:
    out = []
    for i in range(n - 1, len(rows)):
        out.append([rows[i][0], round(sum(r[1] for r in rows[i - n + 1 : i + 1]), 4)])
    return out


def summarize(ind: dict, rows: list[list], expect_rows: list[list] | None) -> dict:
    last_d, last_v = rows[-1]
    prev = rows[-2] if len(rows) > 1 else None
    # geçen yılın aynı dönemi: 1 yıl önceki tarihe en yakın (en fazla 20 gün sapma)
    target = (datetime.fromisoformat(last_d) - timedelta(days=365)).date().isoformat()
    year_ago = None
    for d, v in reversed(rows):
        if d <= target:
            if (datetime.fromisoformat(target) - datetime.fromisoformat(d)).days <= 20:
                year_ago = [d, v]
            break
    # son 5 yıl içindeki yüzdelik dilim
    cutoff = (datetime.fromisoformat(last_d) - timedelta(days=365 * 5)).date().isoformat()
    window = [v for d, v in rows if d >= cutoff]
    pct = round(100 * sum(1 for v in window if v <= last_v) / len(window)) if len(window) >= 12 else None
    n_spark = {"D": 120, "W": 52, "M": 24, "Q": 16}.get(ind["freq"], 24)
    s = {
        "last": [last_d, last_v],
        "prev": prev,
        "year_ago": year_ago,
        "pct5y": pct,
        "spark": rows[-n_spark:],
    }
    if ind.get("roll"):
        rs = rolling_sum(rows, ind["roll"])
        if rs:
            s["roll"] = {"n": ind["roll"], "last": rs[-1]}
    if expect_rows:
        em = {d[:7]: v for d, v in expect_rows}
        if last_d[:7] in em:
            s["expectation"] = {"period": last_d[:7], "value": em[last_d[:7]], "surprise": round(last_v - em[last_d[:7]], 4)}
    return s


def fetch_calendar(key: str, groups: set[str]) -> list[dict]:
    today = datetime.now(TZ).date()
    months = {(today.year, today.month)}
    nxt = (today.replace(day=1) + timedelta(days=32))
    months.add((nxt.year, nxt.month))
    out = []
    for y, m in sorted(months):
        try:
            items = http_get(f"{BASE}/calendar/aylikYayinlar?yil={y}&ay={m}", key)
        except Exception as e:
            log(f"  takvim {y}-{m}: {e}")
            continue
        for it in items or []:
            info = it.get("yayinBilgi") or {}
            dg = info.get("veriGrubuKodu")
            t = it.get("tarih", "")
            if not t or t[:10] < today.isoformat():
                continue
            out.append({
                "tarih": t,
                "ad": info.get("yayimAdi"),
                "donem": it.get("donem"),
                "datagroup": dg,
                "panelde": dg in groups,
            })
    out.sort(key=lambda x: x["tarih"])
    # tekrar edenleri ayıkla
    seen, uniq = set(), []
    for x in out:
        k = (x["tarih"], x["ad"])
        if k not in seen:
            seen.add(k)
            uniq.append(x)
    return uniq[:60]


import threading

EVDS_FAIL_LIMIT = 3  # art arda bu kadar EVDS serisi bağlantı hatası verirse kalan EVDS serileri atlanır
RUN_BUDGET = 420  # saniye: tüm veri çekimi için üst sınır (iş akışının 15 dk sınırının çok altında)
EXTERNAL_DEADLINE = 90  # saniye: EVDS dışı kaynakların hepsi için toplam üst sınır
_ext_jobs: dict[str, dict] = {}


def start_external(name: str, fn) -> None:
    """Yavaş/erişilemez olabilecek dış kaynağı arka planda (daemon iş parçacığı) başlatır.
    Takılan bir bağlantı (DNS dahil) iş akışını bekletmez; program çıkışında da beklenmez."""
    job = {"done": threading.Event(), "result": None, "error": None}

    def run():
        try:
            job["result"] = fn()
        except Exception as e:
            job["error"] = e
        finally:
            job["done"].set()
    _ext_jobs[name] = job
    threading.Thread(target=run, daemon=True).start()


def wait_external(name: str, t0: float):
    job = _ext_jobs[name]
    left = max(0.0, t0 + EXTERNAL_DEADLINE - time.monotonic())
    if not job["done"].wait(left):
        raise RuntimeError(f"{name} kaynağı {EXTERNAL_DEADLINE} sn içinde yanıt vermedi; atlandı")
    if job["error"]:
        raise job["error"]
    return job["result"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="yalnızca kontrol et, dosya yazma")
    args = ap.parse_args()

    key = os.environ.get("EVDS_API_KEY", "").strip()
    if not key:
        log("HATA: EVDS_API_KEY ortam değişkeni tanımlı değil.")
        return 2

    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    manual = json.loads(MANUAL.read_text(encoding="utf-8")) if MANUAL.exists() else {}
    inds = cfg["indicators"]
    raw: dict[str, list[list]] = {}
    errors: dict[str, str] = {}
    policy_info: dict = {}
    try:
        nm = fetch_next_meeting()
        if nm:
            policy_info["next_meeting"] = nm
    except Exception as e:
        log(f"     sonraki PPK tarihi okunamadı: {e}")

    t_ext = time.monotonic()
    markets = {i.get("market") for i in inds}
    for name, fn in (("riskmerkezi", fetch_riskmerkezi), ("sgk", fetch_sgk), ("konkordato", fetch_konkordato)):
        if name in markets:
            start_external(name, fn)

    t_run = time.monotonic()
    evds_fail = 0  # art arda başarısız EVDS serisi sayısı
    for ind in inds:
        if ind.get("derived"):
            continue
        is_evds = not ind.get("market") and not ind.get("tcmb_policy")
        if is_evds and evds_fail >= EVDS_FAIL_LIMIT:
            # EVDS yanıt vermiyorsa her seride ~90 sn beklemek yerine kalanlar atlanır (son değerleri korunur).
            errors[ind["id"]] = f"EVDS art arda {EVDS_FAIL_LIMIT} seride yanıt vermedi; atlandı"
            log(f"ATLA {ind['id']:<16} EVDS yanıt vermiyor")
            continue
        if time.monotonic() - t_run > RUN_BUDGET:
            # Süre aşıldıysa kalan seriler atlanır (son değerleri korunur) ki veri yine de kaydedilsin.
            errors[ind["id"]] = f"toplam süre sınırı ({RUN_BUDGET} sn) aşıldı; atlandı"
            log(f"ATLA {ind['id']:<16} süre sınırı")
            continue
        t_ind = time.monotonic()
        try:
            rows = None
            if ind.get("tcmb_policy"):
                try:
                    dec = fetch_policy_decisions()
                    rows = decisions_to_monthly(dec)
                    policy_info["decision"] = {"date": dec[-1][0], "rate": dec[-1][1], "change": round(dec[-1][1] - dec[-2][1], 4)}
                    log(f"     politika faizi TCMB tablosundan alındı (son karar {dec[-1]})")
                except Exception as e:
                    log(f"     TCMB faiz tablosu okunamadı ({e}); EVDS aylık serisi kullanılıyor")
            if rows is None and ind.get("market") == "riskmerkezi":
                rows = wait_external("riskmerkezi", t_ext)[ind["field"]]
                prev_file = OUT / "series" / f"{ind['id']}.json"
                if prev_file.exists():
                    rows = merge_history(json.loads(prev_file.read_text(encoding="utf-8")), rows)
            if rows is None and ind.get("market") == "sgk":
                rows = wait_external("sgk", t_ext)[ind["field"]]
            if rows is None and ind.get("market") == "konkordato":
                rows = wait_external("konkordato", t_ext)
                if ind.get("sum12"):
                    rows = rolling_sum(rows, 12)
            if rows is None and ind.get("market") == "gold":
                rows = fetch_gold()
            if rows is None:
                rows = fetch_series(ind, key)
            if ind.get("manual_override"):
                rows = merge_manual(rows, manual.get(ind["manual_override"], []))
            raw[ind["id"]] = rows
            if is_evds:
                evds_fail = 0
            log(f"     ({time.monotonic() - t_ind:.1f} sn)")
            log(f"OK   {ind['id']:<16} {ind.get('code', ind.get('market', '')):<24} son={rows[-1]}  n={len(rows)}")
        except Exception as e:
            errors[ind["id"]] = str(e)
            if is_evds and not str(e).startswith("HTTP 4"):
                evds_fail += 1  # 4xx seriye özgüdür (ör. kod değişmiş); bağlantı sorunu sayılmaz
            log(f"HATA {ind['id']:<16} {ind.get('code','')}: {e}")
        time.sleep(0.4)  # EVDS'ye nazik davran

    for ind in inds:
        if ind.get("derived") == "real_rate":
            a, b = (raw.get(x) for x in ind["inputs"])
            if a and b:
                raw[ind["id"]] = real_rate(a, b)
            else:
                errors[ind["id"]] = "girdi serisi eksik"
        elif ind.get("derived") == "gram":
            o, u = (raw.get(x) for x in ind["inputs"])
            rows = gram_from_ons(o, u) if o and u else []
            if rows:
                raw[ind["id"]] = rows
            else:
                errors[ind["id"]] = "girdi serisi eksik"
        elif ind.get("derived") == "tam":
            g = raw.get(ind["inputs"][0])
            if g:
                raw[ind["id"]] = [[d, round(v * 7.016 * 0.916, 2)] for d, v in g]
            else:
                errors[ind["id"]] = "girdi serisi eksik"
        elif ind.get("derived") == "ratio":
            rows = ratio(ind, raw)
            if rows:
                raw[ind["id"]] = rows
            else:
                errors[ind["id"]] = "girdi serisi eksik"
        elif ind.get("derived") == "avg12":
            src = raw.get(ind["inputs"][0])
            if src and len(src) >= 24:
                raw[ind["id"]] = avg12(src)
            else:
                errors[ind["id"]] = "girdi serisi eksik"

    if args.check:
        return 1 if errors else 0

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "series").mkdir(exist_ok=True)

    # Önceki başarılı veriyi koru: bir seri bugün çekilemezse eski dosya kalır.
    prev_latest = {}
    prev_calendar = []
    if (OUT / "latest.json").exists():
        try:
            prev_doc = json.loads((OUT / "latest.json").read_text(encoding="utf-8"))
            prev_latest = prev_doc.get("indicators", {})
            prev_calendar = prev_doc.get("calendar", [])
        except Exception:
            pass

    latest = {}
    for ind in inds:
        meta = {k: ind.get(k) for k in ("id", "section", "title", "unit", "decimals", "good", "source", "note", "freq", "code", "formula", "hero", "hidden", "also", "alt_title")}
        rows = raw.get(ind["id"])
        if rows:
            (OUT / "series" / f"{ind['id']}.json").write_text(json.dumps(rows, separators=(",", ":")), encoding="utf-8")
            exp = raw.get(ind["expectation"]) if ind.get("expectation") else None
            latest[ind["id"]] = {**meta, **summarize(ind, rows, exp), "stale": False}
            if ind.get("tcmb_policy") and policy_info:
                latest[ind["id"]].update(policy_info)
        elif ind["id"] in prev_latest:
            latest[ind["id"]] = {**prev_latest[ind["id"]], "stale": True}

    groups = {i["datagroup"] for i in inds if i.get("datagroup")}
    if evds_fail >= EVDS_FAIL_LIMIT:
        calendar = prev_calendar  # EVDS kapalıyken takvim de çekilmez; önceki takvim korunur
    else:
        calendar = fetch_calendar(key, groups)
    if policy_info.get("next_meeting"):
        calendar.append({"tarih": policy_info["next_meeting"] + " 14:00", "ad": "PPK faiz kararı", "donem": "Para Politikası Kurulu",
                         "datagroup": "ppk", "panelde": True})
        calendar.sort(key=lambda x: x["tarih"])

    now = datetime.now(TZ).isoformat(timespec="minutes")
    payload = {"updated": now, "sections": cfg["sections"], "indicators": latest, "calendar": calendar, "errors": errors}
    (OUT / "latest.json").write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    # Çalıştırma günlüğü (son 200 kayıt)
    logf = OUT / "runs.json"
    runs = json.loads(logf.read_text(encoding="utf-8")) if logf.exists() else []
    runs.append({"t": now, "ok": len(raw), "errors": errors})
    logf.write_text(json.dumps(runs[-200:], ensure_ascii=False, indent=0), encoding="utf-8")

    log(f"\nTamam: {len(raw)} seri, {len(errors)} hata, {len(calendar)} takvim kaydı.")
    # Bazı seriler hatalıysa iş akışı yine de yayınlasın; hepsi hatalıysa başarısız say.
    return 1 if not raw else 0


if __name__ == "__main__":
    sys.exit(main())
