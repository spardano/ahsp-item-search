# AHSP Item Search & Unit Pricing API

API pencarian cerdas untuk item **Analisis Harga Satuan Pekerjaan (AHSP) Bidang Cipta Karya** berbasis teks bebas (*free-text search*) serta pengambilan rincian komponen (tenaga kerja, bahan, dan peralatan) beserta koefisiennya untuk perhitungan harga satuan pekerjaan konstruksi.

Dataset bersumber dari **Surat Edaran Dirjen Bina Konstruksi No. 182/SE/Dk/2025 Lampiran VI** dan referensi **Permen PUPR No. 8 Tahun 2023**.

---

## ✨ Fitur Utama

- **Pencarian Bebas Toleran Typo & Variasi Istilah**: Menggunakan kombinasi TF-IDF tingkat kata dan karakter (*character n-grams*) untuk menangani singkatan, kesalahan ketik ringan, dan variasi penulisan.
- **Normalisasi Terminologi Konstruksi Indonesia**:
  - Deteksi dan standarisasi rasio adukan/campuran (misal `1SP : 3PP`, `1 sp:3 pp`, `1:3` $\rightarrow$ `rasio_1_3`).
  - Standarisasi mutu beton (misal `f'c 21 MPa`, `fc 21` $\rightarrow$ `fc_21`).
  - Penyeragaman dimensi dan pecahan (misal `40 cm x 40 cm` $\rightarrow$ `40x40`, `3/4"` $\rightarrow$ `frac_3_4`).
  - Kamus sinonim umum konstruksi (contoh: *bekesting/acuan* $\rightarrow$ *bekisting*, *fondasi* $\rightarrow$ *pondasi*, *closet/wc* $\rightarrow$ *kloset*).
- **FastAPI Startup Lifespan**: Matriks TF-IDF dan data diindeks satu kali saat server dinyalakan, menjamin respon pencarian cepat pada setiap *request*.
- **Rincian Komponen Lengkap**: Menyajikan daftar rincian tenaga kerja, bahan, dan alat beserta kode komponen, satuan, dan koefisien standar untuk estimasi RAB.
- **Swagger / OpenAPI Interaktif**: Dokumentasi langsung siap uji di peramban web.

---

## 🚀 Panduan Instalasi

### Prasyarat
- Python 3.10 atau versi yang lebih baru
- Virtual environment (direkomendasikan)

### Langkah Instalasi

1. **Clone repositori**:
   ```bash
   git clone <url-repo-anda>
   cd search-unit-pricing
   ```

2. **Buat dan aktifkan virtual environment**:
   ```bash
   # Di Linux / macOS:
   python3 -m venv .venv
   source .venv/bin/activate

   # Di Windows (PowerShell):
   python -m venv .venv
   .venv\Scripts\Activate.ps1
   ```

3. **Install dependensi**:
   ```bash
   pip install -r requirements.txt
   ```

---

## 💻 Menjalankan Aplikasi

Jalankan server API menggunakan Uvicorn:

```bash
uvicorn main:app --reload --port 8000
```

> **Catatan**: Jika file data CSV diletakkan di direktori lain, tentukan path melalui *environment variable* `AHSP_DATA_DIR`:
> ```bash
> AHSP_DATA_DIR=/path/ke/data uvicorn main:app --reload
> ```

Akses dokumentasi interaktif (Swagger UI) di browser:
👉 **[http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)** atau ReDoc di **[http://127.0.0.1:8000/redoc](http://127.0.0.1:8000/redoc)**

---

### 2. Cari Item AHSP (`GET /search`)
Mencari item pekerjaan AHSP berdasarkan kalimat atau kata kunci bebas.

- **Parameter Query**:
  | Parameter | Tipe | Wajib | Default | Batasan | Keterangan |
  | :--- | :--- | :---: | :---: | :---: | :--- |
  | `q` | `string` | **Ya** | - | 2 - 200 karakter | Kata kunci teks pekerjaan (mis. `"plesteran 1:3"`) |
  | `k` | `integer` | Tidak | `5` | 1 - 20 | Jumlah kandidat teratas yang ingin ditampilkan |

- **Contoh Request**:
  ```bash
  curl -X GET "http://127.0.0.1:8000/search?q=plesteran%201:3&k=3"
  ```

- **Contoh Response** (`200 OK`):
  ```json
  {
    "query_ternormalisasi": "plesteran rasio_1_3",
    "ada_hasil_yakin": true,
    "hasil": [
      {
        "id": "3.7.3",
        "uraian": "Pemasangan 1 m2 plesteran 1 SP : 3 PP tebal 15 mm",
        "satuan": "m2",
        "divisi": "STRUKTUR/ARSITEKTUR",
        "kategori": "PEKERJAAN PLESTERAN DAN ACIAN",
        "tipe": "standar",
        "skor": 0.725
      },
      {
        "id": "3.7.4",
        "uraian": "Pemasangan 1 m2 plesteran 1 SP : 3 PP tebal 20 mm",
        "satuan": "m2",
        "divisi": "STRUKTUR/ARSITEKTUR",
        "kategori": "PEKERJAAN PLESTERAN DAN ACIAN",
        "tipe": "standar",
        "skor": 0.718
      }
    ]
  }
  ```

> [!NOTE]
> Nilai `ada_hasil_yakin: true` menandakan adanya item dengan skor kemiripan di atas ambang batas, namun aplikasi klien disarankan tetap menampilkan daftar kandidat agar pengguna dapat memvalidasi spesifikasi yang paling tepat.

---

### 4. Detail Item & Komponen (`GET /items/{item_id}`)
Mengambil informasi lengkap satu item AHSP beserta uraian koefisien komponen tenaga kerja, bahan baku, dan peralatan.

- **Parameter Path**:
  - `item_id` (`string`): Kode ID item pekerjaan.
  > [!IMPORTANT]
  > Sebagian ID dokumen sumber memuat karakter `#` (misalnya `2.2.1.1.5#2`). Pastikan melakukan URL-encoding menjadi `%23` saat memanggil URL: `/items/2.2.1.1.5%232`.

- **Contoh Request**:
  ```bash
  curl -X GET "http://127.0.0.1:8000/items/3.7.3"
  ```

- **Contoh Response** (`200 OK`):
  ```json
  {
    "id": "3.7.3",
    "uraian": "Pemasangan 1 m2 plesteran 1 SP : 3 PP tebal 15 mm",
    "satuan": "m2",
    "divisi": "STRUKTUR/ARSITEKTUR",
    "kategori": "PEKERJAAN PLESTERAN DAN ACIAN",
    "subkategori": "Plesteran",
    "tipe": "standar",
    "sumber": "SE Dirjen Bina Konstruksi 182/SE/Dk/2025 Lampiran VI (AHSP Bidang Cipta Karya)",
    "ref_permen": "Lihat Permen PUPR Nomor 8 Tahun 2023 Lampiran B U.3.7.3 (a)",
    "komponen": [
      {
        "urutan": 1,
        "jenis": "tenaga_kerja",
        "kode_komponen": "L.01",
        "nama_komponen": "Pekerja",
        "satuan": "OH",
        "koefisien": 0.2,
        "perlu_cek": false,
        "nama_shs_cocok": "Pekerja",
        "harga_satuan": 100000.0,
        "jumlah_harga": 20000.0,
        "status_pencocokan": "Match by Kode"
      },
      {
        "urutan": 2,
        "jenis": "tenaga_kerja",
        "kode_komponen": "L.02",
        "nama_komponen": "Tukang",
        "satuan": "OH",
        "koefisien": 0.1,
        "perlu_cek": false,
        "nama_shs_cocok": "Tukang batu",
        "harga_satuan": 145000.0,
        "jumlah_harga": 14500.0,
        "status_pencocokan": "Match by Kode"
      },
      {
        "urutan": 5,
        "jenis": "bahan",
        "kode_komponen": "M.04",
        "nama_komponen": "Semen Portland",
        "satuan": "kg",
        "koefisien": 7.776,
        "perlu_cek": false,
        "nama_shs_cocok": "Semen portland",
        "harga_satuan": 1300.0,
        "jumlah_harga": 10108.8,
        "status_pencocokan": "Fuzzy Match"
      },
      {
        "urutan": 6,
        "jenis": "bahan",
        "kode_komponen": "M.07",
        "nama_komponen": "Pasir Pasang",
        "satuan": "m3",
        "koefisien": 0.023,
        "perlu_cek": false,
        "nama_shs_cocok": "Pasir pasang",
        "harga_satuan": 200000.0,
        "jumlah_harga": 4600.0,
        "status_pencocokan": "Match by Name & Unit"
      }
    ]
  }
  ```


---

## Manajemen Database Supabase & Delta Versioning

Skema database mendukung data regulasi AHSP multi-tahun dan Standar Harga Satuan (SHS) multi-daerah di Supabase (PostgreSQL) dengan delta versioning:
- **Edisi Dasar (Base 2026)**: disimpan penuh sebagai acuan awal.
- **Edisi Revisi**: hanya menyimpan item baru dan item yang berubah. Item yang identik diwarisi dari edisi induk melalui view `v_ahsp_resolved_items`.

### 1. Eksekusi Skema Database
Jalankan isi file [`schema_supabase.sql`](schema_supabase.sql) di **Supabase Dashboard > SQL Editor**.

### 2. Dashboard Admin (Streamlit)
```bash
.venv/bin/streamlit run admin_app.py
```

- **Upload AHSP Nasional (Delta)**: membandingkan CSV baru terhadap edisi induk dan hanya mengunggah item baru/berubah.
- **Upload SHS Harga Daerah**: memperbarui harga satuan per kota/kabupaten dan tahun anggaran.
- **Monitoring & Cek Data**: menampilkan jumlah baris per tabel, hirarki edisi, dan kueri uji `v_ahsp_regional_pricing`.

### 3. Migrasi CLI
```bash
python migrate_to_supabase.py
```

---

## 📜 Lisensi & Referensi

- **Sumber Standar Analisis**:
  - Surat Edaran Direktur Jenderal Bina Konstruksi Kementerian Pekerjaan Umum dan Perumahan Rakyat Nomor 182/SE/Dk/2025 (Lampiran VI: AHSP Bidang Cipta Karya).
  - Peraturan Menteri PUPR Nomor 8 Tahun 2023 tentang Pedoman Penyusunan Perkiraan Biaya Pekerjaan Konstruksi Bidang Pekerjaan Umum dan Perumahan Rakyat.
