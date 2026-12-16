#!/usr/bin/env python3
"""Tasarım önizlemesi için SENTETİK veri üretir. Gerçek veri değildir."""
import json
import math
import random
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from fetch_evds import CONFIG, real_rate, summarize  # noqa: E402

random.seed(7)
STEP = {"D": 1, "W": 7, "M": 30, "Q": 91}
# (başlangıç, bitiş, gürültü) — yalnızca görsel amaçlı kaba aralıklar
SHAPE = {
    "tufe_yillik": (65, 31, 1.2), "politika": (45, 38, 0), "usdtry": (32, 43, 0.05), "rek": (88, 104, 1.2),
    "cari_12a": (-40, -18, 1.5), "tufe_aylik": (3.2, 1.6, 0.6), "cekirdek_b": (70, 32, 1.0), "cekirdek_c": (72, 33, 1.0),
    "yiufe": (50, 26, 2.0), "beklenti_pka12": (34, 23, 0.6), "beklenti_hane12": (72, 54, 2.0), "beklenti_cari_ay": (3.0, 1.7, 0.3),
    "aofm": (46, 38, 0.3), "mevduat_tl": (50, 40, 1.0), "ticari_kredi": (58, 46, 1.2), "tuketici_kredi": (66, 55, 1.5),
    "eurtry": (35, 49, 0.06), "rezerv": (140, 175, 4), "dyy_12a": (-4, -6, 0.6), "yabanci_hisse": (0, 0, 180),
    "yabanci_dibs": (0, 0, 260), "kv_dis_borc": (160, 172, 2), "butce_12a": (-2100, -1700, 80), "faizdisi_12a": (-300, 250, 60),
    "ic_borc": (5200, 9800, 60), "gsyh": (4.5, 3.4, 1.0), "sanayi": (1.5, 3.0, 2.5), "issizlik": (8.8, 8.4, 0.25),
    "kko": (75.5, 74.0, 0.5), "rkge": (102, 99, 1.5), "tuketici_guven": (78, 85, 2.0), "brent": (82, 68, 3), "fed": (5.25, 3.75, 0), "ecb": (4.0, 2.0, 0),
}


def gen(ind):
    today = date(2026, 12, 15)
    n = {"D": 900, "W": 400, "M": 120, "Q": 40}[ind["freq"]]
    a, b, noise = SHAPE.get(ind["id"], (10, 10, 1))
    rows, d = [], today - timedelta(days=STEP[ind["freq"]] * (n - 1))
    if ind["freq"] == "M":
        d = date(today.year - 10, 12, 1)
    walk = 0.0
    for i in range(n):
        t = i / (n - 1)
        base = a + (b - a) * (1 - math.cos(math.pi * t)) / 2
        walk = walk * 0.85 + random.gauss(0, noise)
        v = base + walk
        if ind["freq"] == "M":
            m = d.month - 1 + i
            dd = date(d.year + m // 12, m % 12 + 1, 1)
        elif ind["freq"] == "Q":
            q = (today.year - 10) * 4 + i
            dd = date(q // 4, (q % 4) * 3 + 1, 1)
            if dd > date(2026, 7, 1):
                break
        else:
            dd = d + timedelta(days=STEP[ind["freq"]] * i)
            if ind["freq"] == "D" and dd.weekday() >= 5:
                continue
        if ind["id"] in ("politika", "fed", "ecb"):
            v = round(v * 4) / 4
        rows.append([dd.isoformat(), round(v, 4)])
    return rows


def main():
    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    raw = {i["id"]: gen(i) for i in cfg["indicators"] if not i.get("derived")}
    for i in cfg["indicators"]:
        if i.get("derived") == "real_rate":
            raw[i["id"]] = real_rate(raw[i["inputs"][0]], raw[i["inputs"][1]])
    latest = {}
    for ind in cfg["indicators"]:
        meta = {k: ind.get(k) for k in ("id", "section", "title", "unit", "decimals", "good", "source", "note", "freq", "code", "formula", "hero", "hidden")}
        exp = raw.get(ind["expectation"]) if ind.get("expectation") else None
        latest[ind["id"]] = {**meta, **summarize(ind, raw[ind["id"]], exp), "stale": False}
    cal = [
        {"tarih": "2026-12-17 14:00", "ad": "Haftalık Menkul Kıymet İstatistikleri", "donem": "50. Hafta 2026", "datagroup": "bie_mknethar", "panelde": True},
        {"tarih": "2026-12-18 14:30", "ad": "Merkez Bankası Rezervleri", "donem": "50. Hafta 2026", "datagroup": "bie_abres2", "panelde": True},
        {"tarih": "2026-12-22 10:00", "ad": "Reel Kesim Güven Endeksi ve Kapasite Kullanım Oranı", "donem": "Aralık 2026", "datagroup": "bie_rkgema", "panelde": True},
        {"tarih": "2026-12-23 10:00", "ad": "Tüketici Güven Endeksi", "donem": "Aralık 2026", "datagroup": "bie_mbgven2", "panelde": True},
        {"tarih": "2026-12-26 14:30", "ad": "Faiz ve Kâr Payı İstatistikleri", "donem": "51. Hafta 2026", "datagroup": "bie_mt100h", "panelde": True},
        {"tarih": "2027-01-05 10:00", "ad": "Tüketici Fiyat Endeksi", "donem": "Aralık 2026", "datagroup": "bie_tukfiy2025", "panelde": True},
    ]
    payload = {"updated": "2026-12-16T15:40+03:00", "sample": True, "sections": cfg["sections"], "indicators": latest, "calendar": cal, "errors": {}}
    series = {k: v for k, v in raw.items()}
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "sample.json")
    out.write_text(json.dumps({"latest": payload, "series": series}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("yazıldı:", out, out.stat().st_size)


if __name__ == "__main__":
    main()
