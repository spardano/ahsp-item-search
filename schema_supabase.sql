-- ====================================================================
-- SKEMA ARSITEKTUR AHSP & STANDAR HARGA SATUAN (SHS) MULTI-WILAYAH
-- SISTEM DATABASE SUPABASE (POSTGRESQL) DENGAN DELTA / INHERITANCE VERSIONING
-- ====================================================================

-- 1. Tabel Edisi Regulasi AHSP Nasional (PUPR)
CREATE TABLE IF NOT EXISTS ahsp_editions (
    id VARCHAR(50) PRIMARY KEY,              -- misal: '2026_SE_182'
    nama TEXT NOT NULL,                      -- 'SE Dirjen Bina Konstruksi 182/SE/Dk/2025 Lampiran VI'
    tahun INT NOT NULL,                      -- 2026
    parent_edition_id VARCHAR(50) REFERENCES ahsp_editions(id) ON DELETE SET NULL, -- Edisi induk yang diwarisi
    keterangan TEXT,
    is_active BOOLEAN DEFAULT FALSE,         -- Penanda edisi acuan aktif default
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Migrasi tambahan untuk tabel yang sudah terlanjur dibuat
ALTER TABLE ahsp_editions ADD COLUMN IF NOT EXISTS parent_edition_id VARCHAR(50) REFERENCES ahsp_editions(id) ON DELETE SET NULL;

-- 2. Master Wilayah Indonesia (BPS / Kemendagri / Custom)
CREATE TABLE IF NOT EXISTS regions (
    id VARCHAR(20) PRIMARY KEY,              -- misal: 'DEFAULT', '1471' (Kota Pekanbaru), '3171' (Jakarta Pusat)
    nama VARCHAR(100) NOT NULL,              -- 'Kota Pekanbaru'
    provinsi VARCHAR(100) NOT NULL,          -- 'Riau'
    tingkat VARCHAR(20) DEFAULT 'kota',      -- 'nasional', 'provinsi', 'kota', 'kabupaten'
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- 3. Katalog Master Komponen Baku (Tenaga Kerja, Bahan, Alat)
CREATE TABLE IF NOT EXISTS master_components (
    id VARCHAR(50) PRIMARY KEY,              -- ID unik komponen (misal: 'L.01_xxxx' atau 'CMP_xxxx')
    kode_standar VARCHAR(50),                -- 'L.01', 'M.04' (bisa null untuk non-standar)
    jenis VARCHAR(50) NOT NULL,              -- 'tenaga_kerja', 'bahan', 'alat'
    nama_standar TEXT NOT NULL,              -- 'Pekerja', 'Semen Portland'
    satuan VARCHAR(50) NOT NULL,             -- 'OH', 'kg', 'm3'
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- 4. Tabel Master Item Pekerjaan AHSP Nasional (Mendukung Delta & Status Deprecate)
CREATE TABLE IF NOT EXISTS ahsp_items (
    id VARCHAR(50) NOT NULL,                 -- Kode item misal: '3.7.3', '1.1.1.1'
    edition_id VARCHAR(50) NOT NULL REFERENCES ahsp_editions(id) ON DELETE CASCADE,
    uraian TEXT NOT NULL,
    satuan VARCHAR(50),
    divisi VARCHAR(100),
    kategori VARCHAR(150),
    subkategori VARCHAR(150),
    sumber TEXT,
    halaman_cetak VARCHAR(50),
    ref_permen TEXT,
    jumlah_komponen INT,
    tipe VARCHAR(50) DEFAULT 'standar',
    status VARCHAR(20) DEFAULT 'ACTIVE',     -- 'ACTIVE', 'DEPRECATED'
    created_at TIMESTAMPTZ DEFAULT NOW(),
    PRIMARY KEY (edition_id, id)
);

-- Migrasi tambahan untuk tabel yang sudah terlanjur dibuat
ALTER TABLE ahsp_items ADD COLUMN IF NOT EXISTS status VARCHAR(20) DEFAULT 'ACTIVE';

-- 5. Tabel Koefisien Komponen AHSP Nasional (Murni Rumus/Koefisien Pengali)
CREATE TABLE IF NOT EXISTS ahsp_item_components (
    id BIGSERIAL PRIMARY KEY,
    edition_id VARCHAR(50) NOT NULL,
    item_id VARCHAR(50) NOT NULL,
    urutan INT NOT NULL,
    component_id VARCHAR(50) NOT NULL REFERENCES master_components(id) ON DELETE CASCADE,
    koefisien NUMERIC(15, 6) NOT NULL,
    perlu_cek BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    FOREIGN KEY (edition_id, item_id) REFERENCES ahsp_items(edition_id, id) ON DELETE CASCADE,
    CONSTRAINT uq_edition_item_urutan UNIQUE (edition_id, item_id, urutan)
);

-- 6. Standar Harga Satuan (SHS) Daerah per Wilayah & Tahun Anggaran
CREATE TABLE IF NOT EXISTS shs_prices (
    id BIGSERIAL PRIMARY KEY,
    region_id VARCHAR(20) NOT NULL REFERENCES regions(id) ON DELETE CASCADE,
    tahun_anggaran INT NOT NULL,
    component_id VARCHAR(50) NOT NULL REFERENCES master_components(id) ON DELETE CASCADE,
    harga_satuan NUMERIC(18, 2) NOT NULL,
    nama_shs_asli TEXT,                      -- Nama item di SK Pemda
    status_pencocokan VARCHAR(50),           -- 'Match by Kode', 'Fuzzy Match', dll
    sumber_sk TEXT,                          -- SK Kepala Daerah
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    CONSTRAINT uq_region_year_component UNIQUE (region_id, tahun_anggaran, component_id)
);

-- ====================================================================
-- INDEKS PERFORMA
-- ====================================================================
CREATE INDEX IF NOT EXISTS idx_ahsp_items_kategori ON ahsp_items(kategori);
CREATE INDEX IF NOT EXISTS idx_ahsp_items_divisi ON ahsp_items(divisi);
CREATE INDEX IF NOT EXISTS idx_ahsp_items_status ON ahsp_items(status);
CREATE INDEX IF NOT EXISTS idx_item_comp_component ON ahsp_item_components(component_id);
CREATE INDEX IF NOT EXISTS idx_item_comp_item ON ahsp_item_components(edition_id, item_id);
CREATE INDEX IF NOT EXISTS idx_shs_prices_lookup ON shs_prices(region_id, tahun_anggaran, component_id);

-- ====================================================================
-- SISTEM PEWARISAN REKURSIF (INHERITANCE / DELTA RESOLUTION)
-- ====================================================================

-- Hapus view lama jika ada agar perubahan struktur & urutan kolom dapat diterapkan tanpa error 42P16
DROP VIEW IF EXISTS v_ahsp_regional_pricing CASCADE;
DROP VIEW IF EXISTS v_ahsp_resolved_components CASCADE;
DROP VIEW IF EXISTS v_ahsp_resolved_items CASCADE;
DROP VIEW IF EXISTS v_ahsp_edition_hierarchy CASCADE;

-- 1. View Rantai Hirarki Edisi (Mencatat jarak kedalaman antar edisi)
CREATE OR REPLACE VIEW v_ahsp_edition_hierarchy AS
WITH RECURSIVE edition_chain AS (
    -- Anggota Awal: Setiap edisi pada depth 0 terhadap dirinya sendiri
    SELECT 
        id AS target_edition_id,
        id AS source_edition_id,
        parent_edition_id,
        0 AS depth
    FROM ahsp_editions
    
    UNION ALL
    
    -- Rekursif: Mengikuti parent_edition_id
    SELECT 
        c.target_edition_id,
        e.id AS source_edition_id,
        e.parent_edition_id,
        c.depth + 1 AS depth
    FROM edition_chain c
    JOIN ahsp_editions e ON c.parent_edition_id = e.id
)
SELECT * FROM edition_chain;

-- 2. View Item Hasil Resolusi Hirarki (Mengambil versi terbaru & filter DEPRECATED)
CREATE OR REPLACE VIEW v_ahsp_resolved_items AS
WITH ranked_items AS (
    SELECT 
        h.target_edition_id,
        i.id AS item_id,
        i.edition_id AS defined_in_edition_id,
        i.uraian,
        i.satuan,
        i.divisi,
        i.kategori,
        i.subkategori,
        i.sumber,
        i.halaman_cetak,
        i.ref_permen,
        i.jumlah_komponen,
        i.tipe,
        i.status,
        h.depth,
        ROW_NUMBER() OVER (
            PARTITION BY h.target_edition_id, i.id 
            ORDER BY h.depth ASC
        ) AS rank_order
    FROM v_ahsp_edition_hierarchy h
    JOIN ahsp_items i ON h.source_edition_id = i.edition_id
)
SELECT 
    target_edition_id AS edition_id,
    item_id,
    defined_in_edition_id,
    uraian,
    satuan,
    divisi,
    kategori,
    subkategori,
    sumber,
    halaman_cetak,
    ref_permen,
    jumlah_komponen,
    tipe,
    status,
    depth AS inheritance_depth
FROM ranked_items
WHERE rank_order = 1 AND status != 'DEPRECATED';

-- 3. View Komponen Hasil Resolusi
CREATE OR REPLACE VIEW v_ahsp_resolved_components AS
SELECT 
    ri.edition_id AS target_edition_id,
    ri.item_id,
    ri.defined_in_edition_id,
    c.urutan,
    c.component_id,
    c.koefisien,
    c.perlu_cek
FROM v_ahsp_resolved_items ri
JOIN ahsp_item_components c 
  ON ri.defined_in_edition_id = c.edition_id 
 AND ri.item_id = c.item_id;

-- 4. View Kalkulasi Harga Regional On-the-Fly (Berbasis Data Hasil Resolusi)
CREATE OR REPLACE VIEW v_ahsp_regional_pricing AS
SELECT 
    ri.edition_id,
    e.nama AS nama_edisi,
    e.tahun AS tahun_edisi,
    ri.item_id,
    ri.defined_in_edition_id,
    ri.inheritance_depth,
    ri.uraian AS uraian_pekerjaan,
    ri.satuan AS satuan_pekerjaan,
    ri.divisi,
    ri.kategori,
    rc.urutan,
    mc.jenis AS jenis_komponen,
    mc.kode_standar,
    mc.nama_standar AS nama_komponen,
    mc.satuan AS satuan_komponen,
    rc.koefisien,
    r.id AS region_id,
    r.nama AS nama_daerah,
    r.provinsi AS provinsi_daerah,
    COALESCE(p.tahun_anggaran, e.tahun) AS tahun_anggaran,
    p.harga_satuan,
    ROUND((rc.koefisien * p.harga_satuan), 2) AS jumlah_harga,
    p.status_pencocokan,
    (rc.perlu_cek OR p.harga_satuan IS NULL OR p.status_pencocokan = 'Unmatched') AS perlu_cek
FROM v_ahsp_resolved_items ri
JOIN v_ahsp_resolved_components rc 
  ON ri.edition_id = rc.target_edition_id 
 AND ri.item_id = rc.item_id
JOIN ahsp_editions e ON ri.edition_id = e.id
JOIN master_components mc ON rc.component_id = mc.id
CROSS JOIN regions r
LEFT JOIN shs_prices p 
    ON p.component_id = rc.component_id 
   AND p.region_id = r.id;

-- ====================================================================
-- ROW LEVEL SECURITY (RLS) POLICIES
-- ====================================================================
ALTER TABLE ahsp_editions ENABLE ROW LEVEL SECURITY;
ALTER TABLE regions ENABLE ROW LEVEL SECURITY;
ALTER TABLE master_components ENABLE ROW LEVEL SECURITY;
ALTER TABLE ahsp_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE ahsp_item_components ENABLE ROW LEVEL SECURITY;
ALTER TABLE shs_prices ENABLE ROW LEVEL SECURITY;

-- Izinkan public membaca semua data katalog
DO $$ 
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE policyname = 'Public read ahsp_editions') THEN
        CREATE POLICY "Public read ahsp_editions" ON ahsp_editions FOR SELECT TO anon, authenticated USING (true);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE policyname = 'Public read regions') THEN
        CREATE POLICY "Public read regions" ON regions FOR SELECT TO anon, authenticated USING (true);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE policyname = 'Public read master_components') THEN
        CREATE POLICY "Public read master_components" ON master_components FOR SELECT TO anon, authenticated USING (true);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE policyname = 'Public read ahsp_items') THEN
        CREATE POLICY "Public read ahsp_items" ON ahsp_items FOR SELECT TO anon, authenticated USING (true);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE policyname = 'Public read ahsp_item_components') THEN
        CREATE POLICY "Public read ahsp_item_components" ON ahsp_item_components FOR SELECT TO anon, authenticated USING (true);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE policyname = 'Public read shs_prices') THEN
        CREATE POLICY "Public read shs_prices" ON shs_prices FOR SELECT TO anon, authenticated USING (true);
    END IF;
END $$;

-- Izinkan service_role (skrip migrasi / backend) mengelola seluruh data
DO $$ 
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE policyname = 'Admin full access ahsp_editions') THEN
        CREATE POLICY "Admin full access ahsp_editions" ON ahsp_editions FOR ALL TO service_role USING (true) WITH CHECK (true);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE policyname = 'Admin full access regions') THEN
        CREATE POLICY "Admin full access regions" ON regions FOR ALL TO service_role USING (true) WITH CHECK (true);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE policyname = 'Admin full access master_components') THEN
        CREATE POLICY "Admin full access master_components" ON master_components FOR ALL TO service_role USING (true) WITH CHECK (true);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE policyname = 'Admin full access ahsp_items') THEN
        CREATE POLICY "Admin full access ahsp_items" ON ahsp_items FOR ALL TO service_role USING (true) WITH CHECK (true);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE policyname = 'Admin full access ahsp_item_components') THEN
        CREATE POLICY "Admin full access ahsp_item_components" ON ahsp_item_components FOR ALL TO service_role USING (true) WITH CHECK (true);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE policyname = 'Admin full access shs_prices') THEN
        CREATE POLICY "Admin full access shs_prices" ON shs_prices FOR ALL TO service_role USING (true) WITH CHECK (true);
    END IF;
END $$;
