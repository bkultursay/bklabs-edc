"""Kendi verim sayfasının örnek Excel dosyasını üretir: static/ornek/bklabs-ornek.xlsx

    python demo_data/uret_ornek_excel.py

Bütün değerler sentetiktir, hiçbir hastaya ait değildir. Hazırlık ekranında görülecek sorunlar (999 kodu, "<0,01", 120/80,
farklı yazımlar) bilerek konmuştur. Satır sayısı değişirse own_data.SAMPLE_ROWS da değişmelidir (test denetler).
"""
import math
import os
import random
from datetime import date, timedelta

from openpyxl import Workbook
from openpyxl.styles import Font

N = 186
HERE = os.path.dirname(os.path.abspath(__file__))
TARGET = os.path.join(os.path.dirname(HERE), "static", "ornek", "bklabs-ornek.xlsx")
HEAD = ["no", "ad_soyad", "telefon", "yas (yıl)", "cinsiyet", "tedavi", "dm", "nyha", "lvef (%)", "lvef_3ay (%)", "kreatinin (mg/dL)", "troponin (ng/mL)",
        "kan_basinci (mmHg)", "kayit_tarihi", "son_gorulme", "olum", "notlar"]
NOTES = ["kontrole geç geldi", "ilaç dozu artırıldı", "tetkik tekrarı istendi", "dış merkezden yönlendirildi", "eforla nefes darlığı tarifliyor", "diyet önerildi", "takip aralığı kısaltıldı"]


def rows():
    rnd = random.Random(2026)
    for i in range(1, N + 1):
        treated = i % 2 == 0 if rnd.random() < .9 else i % 2 == 1
        age = round(min(88, max(24, rnd.gauss(61, 12))))
        nyha = rnd.choices([1, 2, 3, 4], [12, 45, 33, 10])[0]
        lvef = round(min(52, max(12, rnd.gauss(35 - 2.4 * nyha, 6))))
        after = round(min(60, max(10, lvef + rnd.gauss(5.5 if treated else 1.2, 4.5))))
        krea = round(math.exp(rnd.gauss(.12 + .05 * nyha, .28)), 2)
        trop = round(math.exp(rnd.gauss(-3.6 + .35 * nyha, .7)), 3)
        start = date(2023, 1, 9) + timedelta(days=rnd.randrange(0, 720))
        hazard = .00022 * math.exp(.035 * (age - 60) + .55 * (nyha - 2) - .035 * (lvef - 28) - (.55 if treated else 0))
        time, limit = rnd.expovariate(hazard), (date(2026, 6, 30) - start).days
        dead = time < limit
        yield [i, f"Örnek Hasta {i}", f"0555 000 {i // 100:02d} {i % 100:02d}", age, rnd.choice(["Erkek", "Erkek", "Erkek", "Kadın", "Kadın"]), "Yeni ilaç" if treated else "Standart",
               int(rnd.random() < .22 + .05 * nyha), {1: "I", 2: "II", 3: "III", 4: "IV"}[nyha], lvef, after if rnd.random() > .09 else None, krea,
               f"{trop:.3f}".replace(".", ",") if trop >= .01 else "<0,01", f"{round(rnd.gauss(118, 15))}/{round(rnd.gauss(73, 9))}",
               start, start + timedelta(days=int(min(time, limit))), int(dead), rnd.choice(NOTES) + f" ({rnd.randrange(2, 60)}. gün)" if rnd.random() < .5 else None]


def main():
    book = Workbook()
    sheet = book.active
    sheet.title = "Hastalar"
    sheet.append(HEAD)
    data = [r for r in rows()]
    col = {name.split(" ")[0]: k for k, name in enumerate(HEAD)}
    for row, name, value in ((60, "lvef", 999), (139, "lvef", 999), (51, "troponin", "hemolizli"), (87, "kreatinin", 14.2)):
        data[row][col[name]] = value
    second = [r for r in data if r[col["nyha"]] == "II"]
    for k in (3, 11, 20, 31, 44):
        second[k][col["nyha"]] = "2"
    second[7][col["nyha"]] = "ii"
    for k in (5, 40, 77, 120, 161):
        data[k][col["cinsiyet"]] += " "
    for k in (25, 98, 150):
        data[k][col["dm"]] = None
    for k in (14, 93):
        data[k][col["kreatinin"]] = None
    for r in data:
        sheet.append(r)
    for cell in sheet[1]:
        cell.font = Font(bold=True)
    for letter, name in zip("ABCDEFGHIJKLMNOPQ", HEAD):
        sheet.column_dimensions[letter].width = max(9, len(name) + 2)
    for name in ("kayit_tarihi", "son_gorulme"):
        for cell in list(sheet.columns)[col[name]][1:]:
            cell.number_format = "dd.mm.yyyy"
    sheet.freeze_panes = "A2"
    about = book.create_sheet("Açıklama")
    for line in ("Bu dosyadaki bütün değerler sentetiktir, hiçbir hastaya ait değildir.",
                 "Hazırlık ekranını göstermek için bazı hücreler bilerek sorunlu bırakılmıştır (999, <0,01, 120/80, 2 / II / ii).",
                 "Kendi dosyanızda ad, telefon ve T.C. numarası sütunları olmamalıdır.", "dm ve olum: 1 = var, 0 = yok, boş = eksik veri"):
        about.append([line])
    about.column_dimensions["A"].width = 110
    os.makedirs(os.path.dirname(TARGET), exist_ok=True)
    book.properties.creator = "BKLabs"
    book.save(TARGET)


if __name__ == "__main__":
    main()
