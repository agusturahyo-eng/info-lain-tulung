# ⚡ Entri PPOB PLN Online (Streamlit + Supabase)

Aplikasi web **Streamlit** pengganti workbook `entri_ppob_-_Salin.xlsm`, terhubung langsung ke database **Supabase** (`OlahdataTlg2`).

## Fitur Utama
1. **Entri & Pencarian IDPEL**:
   - Pilih awalan IDPEL (`52405`, `52404`, `52403`, `52402`, `52401`, `52055`, atau input manual 12 digit) + ketik angka belakang 7 digit.
   - Lookup otomatis ke tabel master `public.dataplg3` (`109.984` pelanggan).
   - Cek duplikat otomatis di `public.riwayat_pencarian` sebelum menyimpan.
   - Simpan `KETERANGAN BARU` dan reset form otomatis untuk entri berikutnya.
2. **Pencarian Pelanggan Multi-Kriteria**:
   - Cari sebagian teks berdasarkan **Nama**, **IDPEL**, **Nomor KWH**, **Alamat**, atau **KOKED / KDDK**.
   - Didukung indeks `GIN pg_trgm` di Supabase sehingga pencarian berlangsung sangat cepat (~1–2 ms).
   - Bisa kirim hasil pencarian langsung ke Panel Entri atau simpan cepat ke riwayat.
3. **Riwayat Pencarian**:
   - Lihat seluruh riwayat dengan waktu WIB (`Asia/Jakarta`), filter pencarian, ubah `KETERANGAN BARU`, hapus baris terpilih, dan **Download Excel (`.xlsx`) / CSV**.
4. **Keamanan**:
   - Layar login `APP_PASSWORD` di Streamlit.
   - `public.riwayat_pencarian` dilindungi **Row Level Security (RLS)** (akses Data API hanya lewat `service_role` di Secrets server Streamlit).

---

## Cara Upload ke GitHub & Deploy ke Streamlit Community Cloud

### 1. Upload Proyek ke GitHub
1. Buka [github.com](https://github.com) dan buat repository baru (misalnya `entri-ppob-pln`, boleh **Private** maupun **Public**).
2. Klik **Add file → Upload files**, lalu seret seluruh isi folder proyek ini:
   - `app.py`
   - `db.py`
   - `requirements.txt`
   - `.gitignore`
   - `README.md`
   - folder `.streamlit/` (hanya `config.toml` dan `secrets.toml.example` — **JANGAN upload** `secrets.toml` jika Anda membuatnya secara lokal!)
   - folder `sql/`
3. Klik **Commit changes**.

### 2. Deploy di Streamlit Community Cloud
1. Buka [share.streamlit.io](https://share.streamlit.io) dan login menggunakan akun GitHub Anda.
2. Klik **Create app** → pilih repository GitHub Anda, branch `main`, dan main file path `app.py`.
3. Sebelum atau sesudah deploy, buka **Settings → Secrets** pada aplikasi Streamlit Anda, lalu tempel konfigurasi berikut:
   ```toml
   SUPABASE_URL = "https://wnzedfyiublmzmjkzsrq.supabase.co"
   SUPABASE_SERVICE_ROLE_KEY = "TEMPEL_SERVICE_ROLE_KEY_DARI_SUPABASE_DASHBOARD"
   APP_PASSWORD = "buat-password-login-aplikasi-anda"
   ```
   > **Lokasi `service_role` key:** Buka Supabase Dashboard proyek **OlahdataTlg2** → **Project Settings** → **API** (atau **API Keys**) → salin kunci `service_role` / `secret`. Jangan pernah menaruh kunci ini ke file GitHub!
4. Simpan Secrets dan klik **Reboot app** jika diperlukan. Aplikasi siap dipakai online dari HP maupun komputer.

---

## Menjalankan Secara Lokal (Opsional)
```bash
pip install -r requirements.txt
# Salin .streamlit/secrets.toml.example menjadi .streamlit/secrets.toml dan isi nilainya
streamlit run app.py
```
