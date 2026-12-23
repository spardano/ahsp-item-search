"""Normalisasi teks AHSP.
 
Satu-satunya tempat untuk menambah aturan penyamaan penulisan. Fungsi normalize()
dipakai SAMA PERSIS untuk teks item dan teks query, supaya bentuk yang artinya
sama menghasilkan token yang sama.
 
Menambah aturan baru:
  - sinonim kata  -> tambahkan pasangan di SINONIM
  - pola angka    -> tambahkan satu re.sub di normalize(), lalu ukur dampaknya
Setiap perubahan di sini mengubah indeks, jadi mesin harus dibangun ulang (restart API).
"""
import re

NUM = r"\d+(?:_\d+)?"
FRAKSI_UNICODE = {"½": " 1/2 ", "¼": " 1/4 ", "¾": " 3/4 ", "⅓": " 1/3 ", "⅔": " 2/3 "}

# Kamus Sinonim 
SINONIM = {
    # Struktur & Bekisting
    "acuan": "bekisting", "bekesting": "bekisting",
    "pembesian": "penulangan",
    "bramat": "wiremesh",

    # Pekerjaan Tanah & Pondasi
    "urugan": "urukan",
    "fondasi": "pondasi",
    "penggalian": "galian",
    "boplank": "bouwplank", "bowplank": "bouwplank",

    # Dinding & Pasangan
    "hebel": "bata ringan", "aac": "bata ringan",
    "conblock": "paving", "konblok": "paving",

    # Kusen, Plafon & Atap
    "kosen": "kusen",
    "genting": "genteng",
    "plafond": "plafon",
    "gipsum": "gypsum",
    "holo": "hollow",
    "kalsiboard": "grc", "caliboard": "grc",

    # Finishing & Pekerjaan
    "pengecatan": "cat", "mengecat": "cat",
    "pengecoran": "cor",
    "pemasangan": "pasang",

    # Sanitair & Plumbing (MEP)
    "closet": "kloset", "wc": "kloset",
    "keran": "kran", "faucet": "kran",
    "washtafel": "wastafel", "sink": "wastafel",
    "urinal": "urinoir",
    "paralon": "pipa pvc", "pralon": "pipa pvc",
    "knee": "elbow", "keni": "elbow",

    # Elektrikal
    "sakelar": "saklar",
}

def normalize(text: str) -> str:
    text = text.lower()

    #WARNING: DONT REORDER THE NUMBER.

    # 1. samakan karakter dan pecahan unicode
    for k, v in FRAKSI_UNICODE.items():
        text = text.replace(k, v)
    text = text.replace("’", "'").replace("m²", "m2").replace("m³", "m3").replace("×", "x")

    # 2. ubah rasio campuran ke standar yang sama: "1SP : 3PP", "1 sp:3 pp", "1:3" -> rasio_1_3
    #    (huruf sp/pp dibuang karena query user biasanya hanya menulis "1:3")
    text = re.sub(r"(\d+)\s*[a-z]{0,2}\s*:\s*(\d+)\s*[a-z]{0,2}(?:\s*:\s*(\d+)\s*[a-z]{0,2})?",
                  lambda m: "rasio_" + "_".join(g for g in m.groups() if g), text)

    # 3. angka desimal: "19,3" atau "0.75" -> 19_3 / 0_75 (agar tanda baca tidak memecahnya)
    text = re.sub(r"(\d+)[,.](\d+)", r"\1_\2", text)

    # 4. mutu beton: "f'c 21", "fc 19,3" -> fc_21, fc_19_3
    text = re.sub(r"\bf['’]?c['’]?\s*(\d+(?:_\d+)?)", r"fc_\1", text)

    # 5. ukuran: "40 cm x 40 cm", "40x40", "40 x 40 cm" -> 40x40
    for _ in range(2):
        text = re.sub(rf"({NUM})\s*(?:cm|mm|m)?\s*x\s*({NUM})", r"\1x\2", text)

    # 6. pecahan: "3/4", "1-1/2" -> frac_3_4
    text = re.sub(r"(\d+)\s*/\s*(\d+)", r"frac_\1_\2", text)

    # 7. angka menempel satuan: "15mm" -> "15 mm"
    text = re.sub(r"(\d)(mm|cm|kg|mpa|m2|m3)\b", r"\1 \2", text)

    # 8. buang tanda baca (garis bawah dipertahankan), rapikan spasi
    text = re.sub(r"[^a-z0-9_\s]", " ", text)

    # 9. sinonim: ganti tiap kata dengan bentuk bakunya
    return " ".join(SINONIM.get(tok, tok) for tok in text.split())

    

