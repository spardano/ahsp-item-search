"""Skrip migrasi data AHSP & SHS Multi-Wilayah ke Supabase (PostgreSQL).

Menggunakan library standar Python (urllib & json) - TIDAK butuh install library tambahan!

Langkah:
1. Jalankan isi file 'schema_supabase.sql' di SQL Editor Supabase terlebih dahulu.
2. Dapatkan SUPABASE_URL dan SUPABASE_KEY (disarankan service_role key dari menu Project Settings > API).
3. Jalankan:
     python migrate_to_supabase.py
"""
import os
import sys
import json
import hashlib
import urllib.request
import urllib.error
from pathlib import Path
import pandas as pd

BATCH_SIZE = 500

EDITION_ID = "2026_SE_182"
EDITION_NAME = "SE Dirjen Bina Konstruksi 182/SE/Dk/2025 Lampiran VI (Acuan Dasar 2026)"
EDITION_YEAR = 2026

def post_batch(url: str, data: list, headers: dict) -> tuple[int, str]:
    payload = json.dumps(data).encode("utf-8")
    req = urllib.request.Request(url, data=payload, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.status, resp.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8")
    except Exception as e:
        return 500, str(e)


def get_headers(api_key: str) -> dict:
    return {
        "apikey": api_key,
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "Prefer": "resolution=merge-duplicates"
    }


def make_comp_id(row) -> str:
    kode = str(row.get("kode_komponen", "")).strip()
    nama = str(row.get("nama_komponen", "")).strip()
    sat = str(row.get("satuan_komponen", row.get("satuan", ""))).strip()
    jenis = str(row.get("jenis", "")).strip()
    sig = f"{jenis}|{nama}|{sat}".lower()
    h = hashlib.md5(sig.encode("utf-8")).hexdigest()[:8]
    if kode:
        return f"{kode}_{h}"
    return f"CMP_{h}"


def clean_supabase_url(url: str) -> str:
    url = url.strip()
    if not url.startswith("http://") and not url.startswith("https://"):
        url = "https://" + url
    url = url.rstrip("/")
    if url.endswith("/rest/v1"):
        url = url[:-8].rstrip("/")
    return url


def migrate_editions_and_regions(base_url: str, headers: dict):
    print("\n[1/5] Memigrasikan Edisi AHSP & Master Wilayah...")
    print(f"  Endpoint target: {base_url}/rest/v1/ahsp_editions")
    
    # 1. Edition (Base Edition: parent_edition_id = None)
    editions = [{
        "id": EDITION_ID,
        "nama": EDITION_NAME,
        "tahun": EDITION_YEAR,
        "parent_edition_id": None,
        "keterangan": "Edisi Dasar (Base Edition) AHSP Cipta Karya Nasional",
        "is_active": True
    }]
    status, text = post_batch(f"{base_url}/rest/v1/ahsp_editions", editions, headers)
    if status in [200, 201]:
        print(f"  [OK] Sukses daftarkan edisi: {EDITION_ID}")
    else:
        print(f"  [ERR] Gagal edisi: HTTP {status} - {text}")
        if "PGRST125" in text or status == 404:
            print("\nPetunjuk error 404 (PGRST125):")
            print("  1. Pastikan skrip SQL 'schema_supabase.sql' sudah dijalankan di SQL Editor Supabase.")
            print("  2. Pastikan tabel 'ahsp_editions' ada di Table Editor Supabase.")
            print(f"  3. Pastikan URL Supabase benar: '{base_url}' (tanpa /rest/v1).")
        sys.exit(1)

    # 2. Sample Regions
    regions = [
        {"id": "DEFAULT", "nama": "Nasional (Baseline)", "provinsi": "Nasional", "tingkat": "nasional"},
        {"id": "1471", "nama": "Kota Pekanbaru", "provinsi": "Riau", "tingkat": "kota"},
        {"id": "3171", "nama": "Kota Jakarta Pusat", "provinsi": "DKI Jakarta", "tingkat": "kota"},
    ]
    status, text = post_batch(f"{base_url}/rest/v1/regions", regions, headers)
    if status in [200, 201]:
        print(f"  [OK] Sukses daftarkan {len(regions)} wilayah (DEFAULT, Pekanbaru, Jakarta Pusat)")
    else:
        print(f"  [ERR] Gagal regions: HTTP {status} - {text}")
        sys.exit(1)


def migrate_master_components(base_url: str, headers: dict, df_comp: pd.DataFrame):
    print("\n[2/5] Memigrasikan Katalog Master Komponen Baku...")
    unique_df = df_comp.drop_duplicates(subset=["comp_id"])
    total = len(unique_df)
    satuan_col = "satuan_komponen" if "satuan_komponen" in unique_df.columns else "satuan"

    print(f"  Total {total} komponen unik...")
    for i in range(0, total, BATCH_SIZE):
        batch = unique_df.iloc[i : i + BATCH_SIZE]
        records = []
        for _, c in batch.iterrows():
            records.append({
                "id": c["comp_id"],
                "kode_standar": c.get("kode_komponen") or None,
                "jenis": c["jenis"],
                "nama_standar": c["nama_komponen"],
                "satuan": c.get(satuan_col) or ""
            })
        status, text = post_batch(f"{base_url}/rest/v1/master_components", records, headers)
        if status in [200, 201]:
            print(f"  [OK] Komponen {i + 1}..{min(i + BATCH_SIZE, total)} / {total}")
        else:
            print(f"  [ERR] Gagal komponen {i + 1}: HTTP {status} - {text}")
            sys.exit(1)


def migrate_items(base_url: str, headers: dict):
    print("\n[3/5] Memigrasikan Master Item AHSP...")
    file_path = Path("ahsp_items.csv")
    if not file_path.exists():
        file_path = Path("ahsp_file/ahsp_items.csv")
    if not file_path.exists():
        print("[ERR] File ahsp_items.csv tidak ditemukan di root maupun folder ahsp_file/.")
        sys.exit(1)

    df = pd.read_csv(file_path, dtype=str).fillna("")
    total = len(df)
    print(f"  Total {total} item AHSP...")

    for i in range(0, total, BATCH_SIZE):
        batch = df.iloc[i : i + BATCH_SIZE]
        records = []
        for _, r in batch.iterrows():
            records.append({
                "id": r["id"],
                "edition_id": EDITION_ID,
                "uraian": r["uraian"],
                "satuan": r["satuan"] or None,
                "divisi": r["divisi"] or None,
                "kategori": r["kategori"] or None,
                "subkategori": r.get("subkategori") or None,
                "sumber": r.get("sumber") or None,
                "halaman_cetak": r.get("halaman_cetak") or None,
                "ref_permen": r.get("ref_permen") or None,
                "jumlah_komponen": int(r["jumlah_komponen"]) if str(r.get("jumlah_komponen", "")).isdigit() else None,
                "tipe": r.get("tipe") or "standar",
                "status": "ACTIVE"
            })
        status, text = post_batch(f"{base_url}/rest/v1/ahsp_items", records, headers)
        if status in [200, 201]:
            print(f"  [OK] Item {i + 1}..{min(i + BATCH_SIZE, total)} / {total}")
        else:
            print(f"  [ERR] Gagal item {i + 1}: HTTP {status} - {text}")
            sys.exit(1)


def migrate_item_components(base_url: str, headers: dict, df_comp: pd.DataFrame):
    print("\n[4/5] Memigrasikan Rincian Koefisien Komponen...")
    total = len(df_comp)
    print(f"  Total {total} koefisien pengali...")

    for i in range(0, total, BATCH_SIZE):
        batch = df_comp.iloc[i : i + BATCH_SIZE]
        records = []
        for _, c in batch.iterrows():
            status = c.get("status_pencocokan", "") or None
            perlu_cek_raw = c.get("perlu_cek", "")
            is_perlu_cek = (perlu_cek_raw in ["1", "true", "True", 1, True]) or (status == "Unmatched")

            records.append({
                "edition_id": EDITION_ID,
                "item_id": c["item_id"],
                "urutan": int(c["urutan"]),
                "component_id": c["comp_id"],
                "koefisien": float(c["koefisien"]) if c.get("koefisien") != "" else 0.0,
                "perlu_cek": is_perlu_cek
            })
        status, text = post_batch(f"{base_url}/rest/v1/ahsp_item_components", records, headers)
        if status in [200, 201]:
            print(f"  [OK] Koefisien {i + 1}..{min(i + BATCH_SIZE, total)} / {total}")
        else:
            print(f"  [ERR] Gagal koefisien {i + 1}: HTTP {status} - {text}")
            sys.exit(1)


def migrate_shs_prices(base_url: str, headers: dict, df_comp: pd.DataFrame):
    print("\n[5/5] Memigrasikan Standar Harga Satuan (SHS Baseline)...")
    # Ambil baris yang memiliki harga satuan dan hapus duplikat per comp_id
    with_prices = df_comp[df_comp["harga_satuan"] != ""].drop_duplicates(subset=["comp_id"])
    total = len(with_prices)
    print(f"  Total {total} item harga dasar untuk region 'DEFAULT'...")

    for i in range(0, total, BATCH_SIZE):
        batch = with_prices.iloc[i : i + BATCH_SIZE]
        records = []
        for _, c in batch.iterrows():
            records.append({
                "region_id": "DEFAULT",
                "tahun_anggaran": EDITION_YEAR,
                "component_id": c["comp_id"],
                "harga_satuan": float(c["harga_satuan"]),
                "nama_shs_asli": c.get("nama_shs_cocok") or c.get("nama_komponen"),
                "status_pencocokan": c.get("status_pencocokan") or None,
                "sumber_sk": "Baseline SE 182/2025"
            })
        status, text = post_batch(f"{base_url}/rest/v1/shs_prices", records, headers)
        if status in [200, 201]:
            print(f"  [OK] Harga {i + 1}..{min(i + BATCH_SIZE, total)} / {total}")
        else:
            print(f"  [ERR] Gagal harga {i + 1}: HTTP {status} - {text}")
            sys.exit(1)


def main():
    print("Migrasi data AHSP & SHS multi-wilayah ke Supabase")
    print("-" * 50)
    
    supabase_url = os.getenv("SUPABASE_URL", "")
    supabase_key = os.getenv("SUPABASE_KEY", "")

    if not supabase_url or not supabase_key:
        print("Kredensial Supabase: Dashboard Supabase > Project Settings > API > URL & service_role key\n")
        supabase_url = input("Masukkan Supabase URL (mis. https://xxxx.supabase.co): ")
        supabase_key = input("Masukkan Supabase Key (service_role): ").strip()

    supabase_url = clean_supabase_url(supabase_url)

    if not supabase_url or not supabase_key:
        print("[ERR] URL dan Key wajib diisi.")
        return

    # Siapkan data komponen
    file_prices = Path("ahsp_components_with_prices.csv")
    if not file_prices.exists():
        file_prices = Path("ahsp_file/ahsp_components_with_prices.csv")
    file_comp = Path("ahsp_components.csv")
    if not file_comp.exists():
        file_comp = Path("ahsp_file/ahsp_components.csv")
    file_to_use = file_prices if file_prices.exists() else file_comp
    if not file_to_use.exists():
        print("[ERR] File komponen tidak ditemukan di root maupun folder ahsp_file/.")
        return

    print(f"\nMembaca dataset {file_to_use.name}...")
    df_comp = pd.read_csv(file_to_use, dtype=str).fillna("")
    if file_to_use == file_prices and file_comp.exists():
        df_old = pd.read_csv(file_comp, dtype=str).fillna("")
        if "perlu_cek" in df_old.columns:
            df_comp = df_comp.merge(df_old[["item_id", "urutan", "perlu_cek"]], on=["item_id", "urutan"], how="left").fillna("")

    df_comp["comp_id"] = df_comp.apply(make_comp_id, axis=1)

    headers = get_headers(supabase_key)

    # Eksekusi migrasi berurutan sesuai relasi Foreign Key
    migrate_editions_and_regions(supabase_url, headers)
    migrate_master_components(supabase_url, headers, df_comp)
    migrate_items(supabase_url, headers)
    migrate_item_components(supabase_url, headers, df_comp)
    migrate_shs_prices(supabase_url, headers, df_comp)

    print("\nMigrasi selesai. Seluruh data berhasil dikirim ke Supabase.")


if __name__ == "__main__":
    main()
