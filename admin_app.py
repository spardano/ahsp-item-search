"""Dashboard Admin Streamlit untuk Migrasi & Manajemen Data AHSP & SHS ke Supabase.
Mendukung Delta / Inheritance Versioning (Pewarisan Edisi Berantai).

Jalankan dengan perintah:
    .venv/bin/streamlit run admin_app.py
"""
import os
import json
import hashlib
import urllib.request
import urllib.error
from pathlib import Path
import pandas as pd
import streamlit as st

BATCH_SIZE = 500

# Konfigurasi halaman
st.set_page_config(
    page_title="Admin AHSP & SHS Supabase Migrator",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Helper functions
def load_env_file() -> dict:
    """Membaca file .env jika ada tanpa perlu dependency tambahan."""
    env_vars = {}
    env_path = Path(".env")
    if env_path.exists():
        with open(env_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    env_vars[k.strip()] = v.strip().strip("'\"")
    return env_vars

def clean_supabase_url(url: str) -> str:
    url = url.strip()
    if not url.startswith("http://") and not url.startswith("https://"):
        url = "https://" + url
    url = url.rstrip("/")
    if url.endswith("/rest/v1"):
        url = url[:-8].rstrip("/")
    return url

def get_headers(api_key: str) -> dict:
    return {
        "apikey": api_key,
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "Prefer": "resolution=merge-duplicates"
    }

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

def get_data(url: str, headers: dict) -> tuple[int, list]:
    req = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        return 500, []

def fetch_all_paged(url: str, headers: dict) -> list:
    """Mengambil seluruh data PostgREST dengan pagination otomatis."""
    all_data = []
    offset = 0
    limit = 1000
    sep = "&" if "?" in url else "?"
    while True:
        paged_url = f"{url}{sep}limit={limit}&offset={offset}"
        st_code, data = get_data(paged_url, headers)
        if st_code != 200 or not data:
            break
        all_data.extend(data)
        if len(data) < limit:
            break
        offset += limit
    return all_data

def get_table_count(base_url: str, table_name: str, headers: dict) -> int:
    url = f"{base_url}/rest/v1/{table_name}?select=count"
    req_headers = headers.copy()
    req_headers["Prefer"] = "count=exact"
    req_headers["Range-Unit"] = "items"
    req_headers["Range"] = "0-0"
    req = urllib.request.Request(url, headers=req_headers, method="HEAD")
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            content_range = resp.headers.get("Content-Range", "")
            if "/" in content_range:
                return int(content_range.split("/")[1])
    except Exception:
        # Fallback query
        status, data = get_data(f"{base_url}/rest/v1/{table_name}?select=id&limit=10000", headers)
        if status == 200:
            return len(data)
    return 0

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

# Sidebar kredensial Supabase
env_vars = load_env_file()
default_url = os.getenv("SUPABASE_URL", env_vars.get("SUPABASE_URL", ""))
default_key = os.getenv("SUPABASE_KEY", env_vars.get("SUPABASE_KEY", ""))

with st.sidebar:
    st.header("Kredensial Supabase")
    st.markdown("Masukkan URL dan API Key proyek Supabase:")
    
    supabase_url_input = st.text_input(
        "Supabase Project URL",
        value=default_url,
        placeholder="https://xxxx.supabase.co"
    )
    supabase_key_input = st.text_input(
        "Supabase Service Role Key",
        value=default_key,
        type="password",
        help="Gunakan service_role key untuk izin insert/update bypass RLS"
    )
    
    supabase_url = clean_supabase_url(supabase_url_input) if supabase_url_input else ""
    supabase_key = supabase_key_input.strip() if supabase_key_input else ""
    
    if supabase_url and supabase_key:
        headers = get_headers(supabase_key)
        test_url = f"{supabase_url}/rest/v1/ahsp_editions?limit=1"
        status, _ = get_data(test_url, headers)
        if status in [200, 206]:
            st.success("Terhubung ke Supabase")
        else:
            st.error("Gagal terhubung. Pastikan URL & Key benar dan schema_supabase.sql sudah dijalankan.")
    else:
        st.warning("Masukkan URL & Key Supabase terlebih dahulu.")

    st.markdown("---")
    st.caption("Tip: kredensial dapat disimpan di file `.env` di root project:")
    st.code("SUPABASE_URL=https://xxxx.supabase.co\nSUPABASE_KEY=eyJhbGciOi...", language="bash")

# Tampilan utama
st.title("AHSP & SHS Data Management")
st.markdown("Unggah dan kelola data **AHSP Nasional (PUPR)** serta **Standar Harga Satuan (SHS Daerah)** dengan sistem delta versioning.")

if not supabase_url or not supabase_key:
    st.info("Isi kredensial Supabase pada sidebar di sebelah kiri untuk melanjutkan.")
    st.stop()

headers = get_headers(supabase_key)

tab1, tab2, tab3 = st.tabs([
    "Upload AHSP Nasional (Delta)",
    "Upload SHS Harga Daerah",
    "Monitoring & Cek Data"
])

# Tab 1: Upload AHSP Nasional
with tab1:
    st.subheader("Pembaruan Regulasi AHSP Nasional (PUPR)")
    st.markdown("Pilih **Edisi Induk** untuk mengaktifkan delta: sistem hanya menyimpan item baru dan revisi.")

    # 1. Ambil daftar edisi yang sudah ada di Supabase
    st_e, db_editions = get_data(f"{supabase_url}/rest/v1/ahsp_editions?select=id,nama,tahun,parent_edition_id&order=tahun.desc", headers)
    edition_parent_options = {"None (Root / Base Edition - Simpan Lengkap)": None}
    if st_e == 200 and db_editions:
        for ed in db_editions:
            edition_parent_options[f"{ed['id']} - {ed['nama']} ({ed['tahun']})"] = ed['id']

    col_p, col_e1 = st.columns([2, 2])
    with col_p:
        selected_parent_label = st.selectbox(
            "Edisi Induk Acuan (Parent Edition)",
            list(edition_parent_options.keys()),
            help="Pilih edisi sebelumnya sebagai acuan delta. Jika ini adalah edisi dasar pertama (Base 2026), pilih 'None'."
        )
        parent_edition_id = edition_parent_options[selected_parent_label]

    with col_e1:
        default_eid = "2027_REVISI_01" if parent_edition_id else "2026_SE_182"
        edition_id = st.text_input("ID Edisi Baru (Unik)", value=default_eid, help="Contoh: 2026_SE_182, 2027_PERMEN_PUPR")

    col_e2, col_e3, col_e4 = st.columns([3, 1, 1])
    with col_e2:
        default_ename = "Revisi Regulasi PUPR Tahun 2027" if parent_edition_id else "SE Dirjen Bina Konstruksi 182/SE/Dk/2025 Lampiran VI (Acuan Dasar 2026)"
        edition_name = st.text_input("Nama Regulasi Resmi", value=default_ename)
    with col_e3:
        default_yr = 2027 if parent_edition_id else 2026
        edition_year = st.number_input("Tahun Regulasi", min_value=2020, max_value=2035, value=default_yr)
    with col_e4:
        is_active = st.checkbox("Set Aktif Default", value=True)

    if parent_edition_id:
        st.info(f"**Delta Mode**: Edisi `{edition_id}` mewarisi data dari `{parent_edition_id}`. Hanya item baru dan item yang berubah yang disimpan.")
    else:
        st.info(f"**Base Edition Mode**: Edisi `{edition_id}` bertindak sebagai acuan dasar. Seluruh item dan komponen disimpan penuh.")

    st.markdown("---")
    col_u1, col_u2 = st.columns(2)

    with col_u1:
        st.markdown("##### 1. File CSV Master Item (`ahsp_items.csv`)")
        items_file = st.file_uploader("Upload CSV Item Pekerjaan", type=["csv"], key="upload_items")
        df_items = None
        if items_file is not None:
            df_items = pd.read_csv(items_file, dtype=str).fillna("")
            st.success(f"File terdeteksi: **{len(df_items):,} baris**")
            req_cols = {"id", "uraian"}
            missing = req_cols - set(df_items.columns)
            if missing:
                st.error(f"Kolom wajib hilang di CSV: {missing}")
            else:
                st.dataframe(df_items[["id", "uraian", "satuan", "divisi", "kategori"]].head(5), use_container_width=True)

    with col_u2:
        st.markdown("##### 2. File CSV Rincian Komponen (`ahsp_components.csv`)")
        comp_file = st.file_uploader("Upload CSV Rincian Komponen Koefisien", type=["csv"], key="upload_components")
        df_comp = None
        if comp_file is not None:
            df_comp = pd.read_csv(comp_file, dtype=str).fillna("")
            st.success(f"File terdeteksi: **{len(df_comp):,} baris**")
            req_cols = {"item_id", "nama_komponen", "koefisien"}
            missing = req_cols - set(df_comp.columns)
            if missing:
                st.error(f"Kolom wajib hilang di CSV: {missing}")
            else:
                sat_col = "satuan_komponen" if "satuan_komponen" in df_comp.columns else "satuan"
                st.dataframe(df_comp[["item_id", "urutan", "nama_komponen", sat_col, "koefisien"]].head(5), use_container_width=True)

    # Analisis perbedaan (diff)
    new_ids = []
    modified_ids = []
    identik_ids = []
    deprecated_candidates = []
    mark_deprecated = False

    if df_items is not None and df_comp is not None and parent_edition_id:
        st.markdown("---")
        st.markdown(f"#### Hasil Analisis Perbedaan (Diff) vs `{parent_edition_id}`")
        
        with st.spinner("Membaca data acuan induk dari Supabase untuk analisis perbedaan..."):
            parent_items = fetch_all_paged(f"{supabase_url}/rest/v1/ahsp_items?edition_id=eq.{parent_edition_id}&select=id,uraian,satuan,divisi,kategori,subkategori,tipe,status", headers)
            parent_comps = fetch_all_paged(f"{supabase_url}/rest/v1/ahsp_item_components?edition_id=eq.{parent_edition_id}&select=item_id,urutan,component_id,koefisien", headers)

            p_items_map = {str(r.get("id") or "").strip(): r for r in parent_items if r.get("status") != "DEPRECATED"}
            p_comps_map = {}
            for c in parent_comps:
                raw_k = c.get("koefisien")
                k_val = round(float(raw_k), 6) if (raw_k is not None and str(raw_k).strip() != "") else 0.0
                raw_u = c.get("urutan")
                u_val = int(raw_u) if (raw_u is not None and str(raw_u).isdigit()) else 1
                c_item_id = str(c.get("item_id") or "").strip()
                p_comps_map.setdefault(c_item_id, []).append((u_val, c.get("component_id"), k_val))

            df_comp["comp_id"] = df_comp.apply(make_comp_id, axis=1)
            u_comps_map = {}
            for _, c in df_comp.iterrows():
                raw_k = c.get("koefisien")
                k_val = round(float(raw_k), 6) if (raw_k is not None and str(raw_k).strip() != "") else 0.0
                raw_u = c.get("urutan")
                u_val = int(raw_u) if (raw_u is not None and str(raw_u).isdigit()) else 1
                c_item_id = str(c.get("item_id") or "").strip()
                u_comps_map.setdefault(c_item_id, []).append((u_val, c.get("comp_id"), k_val))

            for _, r in df_items.iterrows():
                i_id = str(r.get("id") or "").strip()
                if not i_id:
                    continue
                if i_id not in p_items_map:
                    new_ids.append(i_id)
                else:
                    p_item = p_items_map[i_id]
                    p_uraian = str(p_item.get("uraian") or "").strip().lower()
                    r_uraian = str(r.get("uraian") or "").strip().lower()
                    p_satuan = str(p_item.get("satuan") or "").strip().lower()
                    r_satuan = str(r.get("satuan") or "").strip().lower()
                    fields_same = (p_uraian == r_uraian and p_satuan == r_satuan)

                    comps_same = sorted(p_comps_map.get(i_id, [])) == sorted(u_comps_map.get(i_id, []))
                    if fields_same and comps_same:
                        identik_ids.append(i_id)
                    else:
                        modified_ids.append(i_id)

            u_item_ids = {str(x).strip() for x in df_items["id"] if str(x).strip()}
            deprecated_candidates = list(set(p_items_map.keys()) - u_item_ids)

        cd1, cd2, cd3, cd4 = st.columns(4)
        cd1.metric("Item Baru", f"{len(new_ids):,} item")
        cd2.metric("Item Direvisi", f"{len(modified_ids):,} item")
        cd3.metric("Identik (Diabaikan)", f"{len(identik_ids):,} item", help="Sama dengan edisi induk, tidak perlu disimpan ulang.")
        cd4.metric("Tidak Ada di File Baru", f"{len(deprecated_candidates):,} item")

        if deprecated_candidates:
            mark_deprecated = st.checkbox(
                f"Tandai {len(deprecated_candidates)} item yang hilang dari file baru sebagai status 'DEPRECATED'",
                value=False,
                help="Jika dicentang, item-item ini akan dicatat berstatus DEPRECATED agar tidak muncul saat pengguna mencari edisi ini."
            )

    st.markdown("---")
    btn_label = f"Simpan Delta ({len(new_ids) + len(modified_ids):,} Item Berubah) ke Supabase" if parent_edition_id and (df_items is not None) else "Mulai Migrasi AHSP Nasional ke Supabase"
    
    if st.button(btn_label, type="primary", use_container_width=True):
        if df_items is None or df_comp is None:
            st.error(" Harap unggah kedua file (Item dan Komponen) sebelum memulai migrasi.")
        else:
            progress_bar = st.progress(0)
            status_text = st.empty()

            # 1. Tentukan Item & Komponen yang wajib di-upload
            if parent_edition_id:
                items_to_save_ids = set(new_ids + modified_ids)
                df_items_save = df_items[df_items["id"].str.strip().isin(items_to_save_ids)].copy()
                df_comp_save = df_comp[df_comp["item_id"].str.strip().isin(items_to_save_ids)].copy()
            else:
                df_items_save = df_items.copy()
                df_comp_save = df_comp.copy()

            # 2. Daftarkan Edisi
            status_text.text("1/4 Mendaftarkan Edisi AHSP...")
            editions_payload = [{
                "id": edition_id.strip(),
                "nama": edition_name.strip(),
                "tahun": int(edition_year),
                "parent_edition_id": parent_edition_id.strip() if parent_edition_id else None,
                "keterangan": f"Edisi Delta dari {parent_edition_id}" if parent_edition_id else "Edisi Dasar (Base Edition)",
                "is_active": bool(is_active)
            }]
            st_code, msg = post_batch(f"{supabase_url}/rest/v1/ahsp_editions", editions_payload, headers)
            if st_code not in [200, 201]:
                st.error(f"Gagal mendaftarkan edisi: {msg}")
                st.stop()
            progress_bar.progress(15)

            # 3. Master Components (hanya komponen yang diperlukan)
            status_text.text("2/4 Memproses dan mengunggah Katalog Master Komponen Baku...")
            df_comp_save["comp_id"] = df_comp_save.apply(make_comp_id, axis=1)
            unique_comps = df_comp_save.drop_duplicates(subset=["comp_id"])
            satuan_col = "satuan_komponen" if "satuan_komponen" in unique_comps.columns else "satuan"

            total_u = len(unique_comps)
            if total_u > 0:
                for i in range(0, total_u, BATCH_SIZE):
                    batch = unique_comps.iloc[i : i + BATCH_SIZE]
                    records = [{
                        "id": c["comp_id"],
                        "kode_standar": c.get("kode_komponen") or None,
                        "jenis": c["jenis"],
                        "nama_standar": c["nama_komponen"],
                        "satuan": c.get(satuan_col) or ""
                    } for _, c in batch.iterrows()]
                    post_batch(f"{supabase_url}/rest/v1/master_components", records, headers)
            progress_bar.progress(40)

            # 4. Upload Item AHSP (Delta)
            status_text.text("3/4 Mengunggah Master Item AHSP...")
            total_items = len(df_items_save)
            if total_items > 0:
                for i in range(0, total_items, BATCH_SIZE):
                    batch = df_items_save.iloc[i : i + BATCH_SIZE]
                    records = [{
                        "id": r["id"].strip(),
                        "edition_id": edition_id.strip(),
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
                    } for _, r in batch.iterrows()]
                    post_batch(f"{supabase_url}/rest/v1/ahsp_items", records, headers)

            # Jika ada item deprecated yang dicentang
            if mark_deprecated and deprecated_candidates:
                dep_records = [{
                    "id": d_id,
                    "edition_id": edition_id.strip(),
                    "uraian": "[ITEM DICABUT PADA EDISI INI]",
                    "status": "DEPRECATED"
                } for d_id in deprecated_candidates]
                for i in range(0, len(dep_records), BATCH_SIZE):
                    post_batch(f"{supabase_url}/rest/v1/ahsp_items", dep_records[i : i + BATCH_SIZE], headers)

            progress_bar.progress(70)

            # 5. Upload Item Components (Delta)
            status_text.text("4/4 Mengunggah Koefisien Komponen...")
            total_comp = len(df_comp_save)
            if total_comp > 0:
                for i in range(0, total_comp, BATCH_SIZE):
                    batch = df_comp_save.iloc[i : i + BATCH_SIZE]
                    records = [{
                        "edition_id": edition_id.strip(),
                        "item_id": str(c.get("item_id") or "").strip(),
                        "urutan": int(c["urutan"]) if str(c.get("urutan", "")).isdigit() else 1,
                        "component_id": c["comp_id"],
                        "koefisien": float(c["koefisien"]) if (c.get("koefisien") is not None and str(c.get("koefisien")).strip() != "") else 0.0,
                        "perlu_cek": (c.get("perlu_cek") in ["1", "true", "True", 1, True]) or (c.get("status_pencocokan") == "Unmatched")
                    } for _, c in batch.iterrows()]
                    post_batch(f"{supabase_url}/rest/v1/ahsp_item_components", records, headers)
            progress_bar.progress(100)

            status_text.empty()
            if parent_edition_id:
                st.success(
                    f"**Sukses menyimpan delta.** Edisi **{edition_id}** dibuat dengan "
                    f"**{total_items:,}** item (baru/revisi). "
                    f"**{len(identik_ids):,} item identik** diwarisi dari `{parent_edition_id}`."
                )
            else:
                st.success(f"Sukses memigrasikan Base Edisi **{edition_id}** ({total_items:,} item & {total_comp:,} koefisien) ke Supabase.")


# Tab 2: Upload SHS Harga Daerah
with tab2:
    st.subheader("Pembaruan Standar Harga Satuan (SHS) Daerah")
    st.markdown("Unggah harga satuan dasar bahan, upah, dan alat untuk wilayah/daerah tertentu pada tahun anggaran berjalan.")

    st_r, existing_regions = get_data(f"{supabase_url}/rest/v1/regions?select=id,nama,provinsi", headers)
    region_options = {}
    if st_r == 200 and existing_regions:
        for r in existing_regions:
            region_options[f"{r['nama']} ({r['id']})"] = r['id']

    col_reg1, col_reg2, col_reg3 = st.columns([2, 1, 2])
    with col_reg1:
        if region_options:
            selected_label = st.selectbox("Pilih Wilayah Terdaftar", list(region_options.keys()))
            selected_region_id = region_options[selected_label]
        else:
            st.warning("Belum ada data wilayah.")
            selected_region_id = None

    with col_reg2:
        shs_year = st.number_input("Tahun Anggaran", min_value=2020, max_value=2035, value=2026, key="shs_year")

    with col_reg3:
        shs_source = st.text_input("Dasar Hukum / Nomor SK Pemda", value="SK Kepala Daerah Tahun 2026", placeholder="mis. Perwako Pekanbaru No. 15 Tahun 2026")

    with st.expander("Tambah Wilayah Baru"):
        c_nw1, c_nw2, c_nw3, c_nw4 = st.columns([1, 2, 2, 1])
        with c_nw1:
            new_reg_id = st.text_input("Kode Wilayah (BPS/ID)", placeholder="mis. 1471")
        with c_nw2:
            new_reg_name = st.text_input("Nama Kota/Kabupaten", placeholder="mis. Kota Pekanbaru")
        with c_nw3:
            new_reg_prov = st.text_input("Provinsi", placeholder="mis. Riau")
        with c_nw4:
            new_reg_type = st.selectbox("Tingkat", ["kota", "kabupaten", "provinsi", "nasional"])

        if st.button("Simpan Wilayah Baru"):
            if new_reg_id and new_reg_name:
                reg_payload = [{
                    "id": new_reg_id.strip(),
                    "nama": new_reg_name.strip(),
                    "provinsi": new_reg_prov.strip(),
                    "tingkat": new_reg_type
                }]
                c_st, c_msg = post_batch(f"{supabase_url}/rest/v1/regions", reg_payload, headers)
                if c_st in [200, 201]:
                    st.success(f"Wilayah {new_reg_name} berhasil ditambahkan! Silakan refresh halaman.")
                else:
                    st.error(f"Gagal menambahkan wilayah: {c_msg}")

    st.markdown("---")
    st.markdown("##### Upload File CSV Harga SHS Daerah")
    st.caption("File CSV dapat berupa `ahsp_components_with_prices.csv` atau CSV dengan kolom: `nama_komponen`, `satuan_komponen`, `harga_satuan`.")

    shs_file = st.file_uploader("Upload CSV Harga Satuan", type=["csv"], key="upload_shs")
    df_shs = None
    if shs_file is not None:
        df_shs = pd.read_csv(shs_file, dtype=str).fillna("")
        st.success(f"File harga terdeteksi: **{len(df_shs):,} baris**")
        df_shs_valid = df_shs[df_shs["harga_satuan"] != ""]
        st.info(f"Komponen dengan nominal harga: **{len(df_shs_valid):,} baris**")
        st.dataframe(df_shs_valid.head(5), use_container_width=True)

    if st.button("Migrasikan Harga SHS ke Supabase", type="primary", use_container_width=True):
        if df_shs is None or not selected_region_id:
            st.error(" Harap pilih wilayah dan unggah file CSV harga.")
        else:
            prog_shs = st.progress(0)
            df_shs["comp_id"] = df_shs.apply(make_comp_id, axis=1)
            prices_subset = df_shs[df_shs["harga_satuan"] != ""].drop_duplicates(subset=["comp_id"])
            total_p = len(prices_subset)

            for i in range(0, total_p, BATCH_SIZE):
                batch = prices_subset.iloc[i : i + BATCH_SIZE]
                records = [{
                    "region_id": selected_region_id,
                    "tahun_anggaran": int(shs_year),
                    "component_id": c["comp_id"],
                    "harga_satuan": float(c["harga_satuan"]),
                    "nama_shs_asli": c.get("nama_shs_cocok") or c.get("nama_komponen"),
                    "status_pencocokan": c.get("status_pencocokan") or None,
                    "sumber_sk": shs_source.strip()
                } for _, c in batch.iterrows()]
                post_batch(f"{supabase_url}/rest/v1/shs_prices", records, headers)
                prog_shs.progress(min(1.0, (i + BATCH_SIZE) / total_p))

            st.success(f"Sukses mengunggah **{total_p:,}** item harga SHS untuk wilayah **{selected_region_id}** tahun **{shs_year}**.")


# Tab 3: Monitoring & Cek Data
with tab3:
    st.subheader("Monitoring Data & Rantai Pewarisan")
    st.markdown("Statistik jumlah data fisik vs data hasil resolusi di database Supabase:")

    c_m1, c_m2, c_m3 = st.columns(3)
    c_m4, c_m5, c_m6 = st.columns(3)

    with c_m1:
        cnt_editions = get_table_count(supabase_url, "ahsp_editions", headers)
        st.metric("Edisi Terdaftar", f"{cnt_editions:,}")
    with c_m2:
        cnt_regions = get_table_count(supabase_url, "regions", headers)
        st.metric("Master Wilayah", f"{cnt_regions:,}")
    with c_m3:
        cnt_master = get_table_count(supabase_url, "master_components", headers)
        st.metric("Katalog Komponen Baku", f"{cnt_master:,}")
    with c_m4:
        cnt_items = get_table_count(supabase_url, "ahsp_items", headers)
        st.metric("Fisik Baris Item di DB", f"{cnt_items:,}", help="Jumlah fisik baris item tersimpan (Base + Delta)")
    with c_m5:
        cnt_koef = get_table_count(supabase_url, "ahsp_item_components", headers)
        st.metric("Fisik Baris Koefisien", f"{cnt_koef:,}")
    with c_m6:
        cnt_prices = get_table_count(supabase_url, "shs_prices", headers)
        st.metric("Entri Harga SHS", f"{cnt_prices:,}")

    # Tampilkan tabel pohon edisi
    st.markdown("---")
    st.markdown("##### Hirarki Edisi Terdaftar")
    st_ed, ed_list = get_data(f"{supabase_url}/rest/v1/ahsp_editions?select=id,nama,tahun,parent_edition_id,is_active&order=tahun.desc", headers)
    if st_ed == 200 and ed_list:
        df_ed_disp = pd.DataFrame(ed_list)
        st.dataframe(df_ed_disp, use_container_width=True)
    else:
        st.caption("Belum ada edisi terdaftar di tabel ahsp_editions.")

    st.markdown("---")
    st.markdown("##### Uji Coba Kueri View (`v_ahsp_regional_pricing`)")
    
    col_t1, col_t2, col_t3 = st.columns([2, 2, 1])
    with col_t1:
        search_item_id = st.text_input("Cari Berdasarkan Item ID", value="3.7.3", placeholder="mis. 3.7.3, 1.1.1.1")
    with col_t2:
        # Pilihan edisi untuk testing
        tested_editions = [ed['id'] for ed in ed_list] if (st_ed == 200 and ed_list) else ["2026_SE_182"]
        selected_test_edition = st.selectbox("Pilih Edisi yang Di-query", tested_editions)
    with col_t3:
        limit_rows = st.selectbox("Batas Baris", [10, 25, 50, 100], index=1)

    if st.button("Jalankan Kueri View Regional Pricing"):
        query_url = f"{supabase_url}/rest/v1/v_ahsp_regional_pricing?edition_id=eq.{selected_test_edition}&item_id=eq.{search_item_id}&limit={limit_rows}&order=urutan.asc"
        st_v, view_data = get_data(query_url, headers)
        if st_v == 200 and view_data:
            df_view = pd.DataFrame(view_data)
            
            # Deteksi pewarisan
            first_row = view_data[0]
            def_ed = first_row.get("defined_in_edition_id", selected_test_edition)
            depth = first_row.get("inheritance_depth", 0)
            
            if def_ed != selected_test_edition or depth > 0:
                st.info(f"**Status Pewarisan**: Item `{search_item_id}` diwarisi dari Edisi **`{def_ed}`** (Kedalaman rantai: {depth}).")
            else:
                st.success(f"**Status Mandiri**: Item `{search_item_id}` didefinisikan langsung pada Edisi **`{selected_test_edition}`**.")

            display_cols = [c for c in ["item_id", "defined_in_edition_id", "inheritance_depth", "uraian_pekerjaan", "urutan", "nama_komponen", "satuan_komponen", "koefisien", "harga_satuan", "jumlah_harga", "nama_daerah", "tahun_anggaran"] if c in df_view.columns]
            st.dataframe(df_view[display_cols], use_container_width=True)
            
            if "jumlah_harga" in df_view.columns:
                total_hsp = df_view["jumlah_harga"].dropna().astype(float).sum()
                st.success(f"Total Harga Satuan Pekerjaan (HSP): **Rp {total_hsp:,.2f}**")
        else:
            st.warning(f"Data tidak ditemukan atau View 'v_ahsp_regional_pricing' belum aktif untuk item '{search_item_id}' pada edisi '{selected_test_edition}'.")
