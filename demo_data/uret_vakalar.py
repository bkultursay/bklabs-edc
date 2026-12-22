"""vakalar.csv dosyasını üretir: python demo_data/uret_vakalar.py > demo_data/vakalar.csv

Gerçek hasta kaydı KULLANILMAZ. Değerler, calisma.json içinde atıf yapılan yayının Tablo 1'indeki özet istatistiklere
(ortalama, standart sapma, medyan, yüzde) yakın olacak biçimde sentetik olarak üretilir. Değişkenler arasındaki ilişkiler
(MR-PAMP, CI-peak VO2, yaş-kreatinin) ve 3. ay değerleri gösterim için yapılmış varsayımlardır, yayının bulgusu değildir.
"""
import csv
import random
import sys
from datetime import date, timedelta
from statistics import NormalDist

R = random.Random(2026)
N = 20
Z = [NormalDist().inv_cdf((i + 0.5) / N) for i in range(N)]


def spread(values, driver=None, weight=0.0):
    """Hazır değer listesini hastalara dağıtır; driver verilirse onunla ilişkili sırada."""
    noise = Z[:]
    R.shuffle(noise)
    score = [weight * (driver[i] if driver else 0) + (1 - weight) * noise[i] for i in range(N)]
    order = sorted(range(N), key=lambda i: score[i])
    result = [None] * N
    for value, i in zip(sorted(values), order):
        result[i] = value
    return result


def z(values):
    m = sum(values) / N
    s = (sum((v - m) ** 2 for v in values) / N) ** 0.5
    return [(v - m) / s for v in values]


def flags(k):
    return spread([1] * k + [0] * (N - k))


age = spread([round(51.3 + 10.8 * q) for q in Z])
lvef = spread([14, 17, 17, 18, 20, 20, 20, 20, 20, 22, 22, 23, 23, 24, 25, 25, 25, 25, 25, 25])
mr = spread([1] * 7 + [2] * 9 + [3] * 4)
pamp = spread([14, 16, 18, 20, 22, 25, 27, 29, 31, 32, 34, 35, 37, 38, 40, 41, 43, 46, 48, 52], z(mr), 0.6)
ci = spread([round(1.77 + 0.44 * q, 1) for q in Z])
crea = spread([0.6, 0.7, 0.8, 0.8, 0.8, 0.9, 0.9, 0.9, 1.0, 1.0, 1.0, 1.0, 1.1, 1.1, 1.2, 1.2, 1.3, 1.4, 1.5, 1.7], z(age), 0.4)
hb = spread([round(13.8 + 2.0 * q, 1) for q in Z])
vo2 = spread([7.8, 8.6, 9.4, 10.0, 10.6, 11.2, 11.8, 12.4, 12.9, 13.3, 13.7, 14.2, 14.8, 15.4, 16.0, 16.6, 17.4, 18.3, 19.6, 22.1], z(ci), 0.6)
sex, ht, dm, isk = flags(3), flags(8), flags(7), flags(9)
low = set(sorted(range(N), key=lambda i: vo2[i])[:7])
NOTES = {1: ["Dekompansasyon nedeniyle kısa süreli yatış", "Yatış sonrası diüretik dozu artırıldı"],
         0: ["Tedavi uyumu iyi", "Kontrolde yakınması yok", "Efor kapasitesi arttı", "Tedavi değişikliği yapılmadı"]}

FIELDS = ["vaka", "merkez", "durum", "yas", "cinsiyet", "ht", "dm", "iskemik", "lvef", "mr", "pamp", "ci", "kreatinin", "hemoglobin",
          "peak_vo2", "test_tarihi", "ay3_lvef", "ay3_mr", "ay3_kreatinin", "ay3_hemoglobin", "ay3_peak_vo2", "ay3_ky_yatis", "ay3_kisa_not"]
codes = [("a", i) for i in range(1, 13)] + [("b", i) for i in range(1, 9)]
# Durum: hangi zaman noktaları kilitli. "YOK" = "Veri yok" işareti, boş = girilmemiş
STATUS = {("a", 2): "baslangic", ("a", 3): "baslangic", ("a", 4): ""}
w = csv.writer(sys.stdout, lineterminator="\n")
w.writerow(FIELDS)
for i, code in enumerate(codes):
    row = [f"demo-{code[0]}-{code[1]:03d}", f"Merkez {code[0].upper()}", STATUS.get(code, "baslangic+ay3"),
           age[i], sex[i], ht[i], dm[i], isk[i], lvef[i], mr[i], pamp[i], ci[i], crea[i], hb[i], vo2[i],
           date(2026, 2, 2) + timedelta(days=R.randrange(0, 150)),
           min(45, max(12, lvef[i] + round(R.gauss(2.5, 2)))), max(1, mr[i] - (R.random() < 0.3)),
           round(crea[i] * R.uniform(0.92, 1.12), 1), round(hb[i] + R.gauss(0.2, 0.5), 1), round(vo2[i] + R.gauss(1.2, 0.9), 1),
           int(i in low and R.random() < 0.6), ""]
    c = dict(zip(FIELDS, row))
    options = NOTES[c["ay3_ky_yatis"]]
    c["ay3_kisa_not"] = options[i % len(options)]
    if code == ("a", 2):  # 3. ay yarım
        c.update(ay3_hemoglobin="", ay3_peak_vo2="", ay3_ky_yatis="", ay3_kisa_not="")
    if code == ("a", 3):  # kateterizasyon yapılmamış
        c.update(pamp="YOK", ci="YOK")
    if code == ("a", 4):  # yalnızca demografi girilmiş
        c.update({f: "" for f in FIELDS[8:]})
    if code == ("b", 1):  # beklenen aralığın dışında ama onaylanmış
        c.update(kreatinin=3.4, ay3_kreatinin=3.1)
    w.writerow([c[f] for f in FIELDS])
