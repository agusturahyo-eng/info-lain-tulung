-- Script migrasi yang sudah diterapkan pada proyek Supabase OlahdataTlg2 (wnzedfyiublmzmjkzsrq)
-- Disimpan di repositori sebagai dokumentasi skema database.

-- 1. Aktifkan pg_trgm dan buat indeks GIN trigram untuk pencarian ILIKE cepat pada dataplg3
CREATE EXTENSION IF NOT EXISTS pg_trgm WITH SCHEMA extensions;

CREATE INDEX IF NOT EXISTS idx_dataplg3_nama_trgm
  ON public.dataplg3 USING gin ("NAMA" extensions.gin_trgm_ops);

CREATE INDEX IF NOT EXISTS idx_dataplg3_nomorkwh_trgm
  ON public.dataplg3 USING gin ("NOMORKWH" extensions.gin_trgm_ops);

CREATE INDEX IF NOT EXISTS idx_dataplg3_idpel_trgm
  ON public.dataplg3 USING gin ("IDPEL" extensions.gin_trgm_ops);

-- 2. Buat tabel riwayat_pencarian
CREATE TABLE IF NOT EXISTS public.riwayat_pencarian (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  waktu_input timestamptz NOT NULL DEFAULT now(),
  idpel text NOT NULL UNIQUE,
  koked text NOT NULL DEFAULT '-',
  nama text NOT NULL DEFAULT '-',
  alamat text NOT NULL DEFAULT '-',
  tarif text NOT NULL DEFAULT '-',
  daya bigint,
  nomor_kwh text NOT NULL DEFAULT '-',
  nik text NOT NULL DEFAULT '-',
  keterangan_baru text NOT NULL DEFAULT '-',
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_riwayat_pencarian_waktu_input
  ON public.riwayat_pencarian (waktu_input DESC);

-- 3. Aktifkan RLS dan batasi akses Data API hanya untuk backend service_role
ALTER TABLE public.riwayat_pencarian ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE public.riwayat_pencarian FROM public, anon, authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.riwayat_pencarian TO service_role;
GRANT USAGE, SELECT ON SEQUENCE public.riwayat_pencarian_id_seq TO service_role;
