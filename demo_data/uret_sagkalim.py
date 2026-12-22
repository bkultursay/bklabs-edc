"""sagkalim.csv dosyasını üretir: python demo_data/uret_sagkalim.py > demo_data/sagkalim.csv

Tamamı sentetik, 200 vakalık takip çalışması. Hiçbir hasta kaydından veya yayından alınmamıştır; değişkenler arasındaki
ilişkiler (ör. düşük peak VO2 ile olay riski) analiz ekranını göstermek için yapılmış varsayımlardır.
"""
import csv
import math
import random
import sys
from datetime import date, timedelta

R = random.Random(20261222)
N = 200
FIELDS = ["vaka", "merkez", "durum", "kayit_tarihi", "yas", "cinsiyet", "iskemik", "dm", "nyha", "odem", "lvef", "sbp", "kreatinin",
          "hemoglobin", "nt_probnp", "crp", "peak_vo2",
          "ay3_nyha", "ay3_odem", "ay3_lvef", "ay3_kreatinin", "ay3_nt_probnp", "ay3_crp", "ay3_peak_vo2",
          "son_son_gorulme", "son_olum", "son_lvad", "son_nakil", "son_kompozit"]
END = date(2026, 6, 30)


def clip(x, low, high):
    return max(low, min(high, x))


def main():
    w = csv.writer(sys.stdout, lineterminator="\n")
    w.writerow(FIELDS)
    for i in range(N):
        site = "a" if i % 5 < 3 else "b"
        severity = R.gauss(0, 1)                         # ortak hastalık ağırlığı
        enrolled = date(2023, 1, 9) + timedelta(days=R.randrange(0, 900))
        age = round(clip(R.gauss(54, 11), 20, 80))
        sex, isch, dm = int(R.random() < .24), int(R.random() < .45), int(R.random() < .3)
        nyha = 2 + (severity + R.gauss(0, .7) > -.3) + (severity + R.gauss(0, .7) > 1.3)
        edema = int(R.random() < 1 / (1 + math.exp(.4 - 1.1 * severity)))
        lvef = round(clip(R.gauss(24 - 1.8 * severity, 5), 8, 40))
        sbp = round(clip(R.gauss(106 - 4 * severity, 12), 75, 160))
        crea = round(clip(math.exp(R.gauss(.12 + .012 * (age - 54) + .07 * severity, .24)), .5, 4.5), 2)
        hb = round(clip(R.gauss(13.3 - .4 * severity, 1.7), 7, 18), 1)
        bnp = round(clip(math.exp(R.gauss(7.35 + .55 * severity, .75)), 60, 30000))
        crp = round(math.exp(R.gauss(1.0 + .3 * severity, 1.0)), 1)
        crp = 0 if crp < 1 else crp                      # ölçüm sınırının altı 0 olarak girilmiş
        vo2 = round(clip(R.gauss(14.2 - 1.7 * severity - .06 * (age - 54), 2.4), 5.5, 30), 1)

        hazard = .00055 * math.exp(-.17 * (vo2 - 14) + .45 * math.log2(bnp / 1550) * .6 + .02 * (age - 54))
        t_death, t_lvad, t_tx = (R.expovariate(hazard * k) for k in (.55, .25, .2 if age < 66 else .02))
        t_end = (END - enrolled).days if R.random() < .93 else R.randrange(60, 700)  # %7 takipten çıkma
        t = max(2, math.ceil(min(t_death, t_lvad, t_tx, t_end)))
        death = int(t_death <= min(t_lvad, t_tx, t_end))
        lvad = int(t_lvad < min(t_death, t_tx, t_end))
        tx = int(t_tx < min(t_death, t_lvad, t_end))

        base = [age, sex, isch, dm, nyha, edema, lvef, sbp, crea, hb, bnp, crp, vo2]
        for k, rate in ((9, .02), (10, .04), (11, .05), (12, .06)):   # yapılmamış testler
            if R.random() < rate:
                base[k] = "YOK"
        if t >= 90:
            follow = [int(clip(nyha - (R.random() < .38) + (R.random() < .08), 1, 4)), int(R.random() < (.45 if edema else .1)),
                      round(clip(lvef + R.gauss(2.2, 3.2), 8, 50)), round(clip(crea * math.exp(R.gauss(.03, .12)), .5, 5), 2),
                      round(clip(bnp * math.exp(R.gauss(-.28, .42)), 50, 30000)), round(max(0, crp * math.exp(R.gauss(-.2, .6))), 1),
                      round(clip(vo2 + R.gauss(.9, 1.5), 5, 32), 1)]
            for k, rate in ((4, .05), (5, .06), (6, .08)):
                if R.random() < rate:
                    follow[k] = "YOK"
        else:
            follow = ["YOK"] * 7                         # 3. aydan önce sonlanan takip
        locked = "baslangic+ay3+son" if i % 25 != 7 else "baslangic"
        w.writerow([f"sk-{site}-{i + 1:03d}", f"Merkez {site.upper()}", locked, enrolled, *base, *follow,
                    enrolled + timedelta(days=t), death, lvad, tx, int(death or lvad or tx)])


if __name__ == "__main__":
    main()
