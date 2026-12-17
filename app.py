"""Aplikasi Web Entri & Pencarian Data Pelanggan PLN (Streamlit + Supabase)."""

from __future__ import annotations

import hmac
import json
import os
from typing import Any

import pandas as pd
import streamlit as st

import db

st.set_page_config(
    page_title="Entri PPOB PLN Online",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded",
)

CUSTOM_CSS = """
<style>
.block-container,
[data-testid="stMainBlockContainer"] {
    padding-top: 4.5rem;
    padding-bottom: 2rem;
}
.idpel-preview {
    background: #EFF6FF;
    border: 1px solid #BFDBFE;
    border-radius: 0.6rem;
    padding: 0.75rem 1rem;
    margin: 0.4rem 0 0.8rem 0;
}
.idpel-code {
    font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
    font-size: 1.25rem;
    font-weight: 700;
    color: #0F4C81;
}
.customer-card {
    background: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 0.75rem;
    padding: 1rem 1.25rem;
    box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
}
</style>
"""
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

NAV_PAGES = [
    "📝 Entri & Pencarian IDPEL",
    "🔍 Pencarian Pelanggan",
    "📋 Riwayat Pencarian",
    "🗄️ Info Database",
]


def _get_secret(name: str, default: str = "") -> str:
    """Mengambil nilai konfigurasi dari st.secrets atau environment variable."""
    try:
        if name in st.secrets:
            val = str(st.secrets[name]).strip()
            if val:
                return val
    except Exception:
        pass
    return os.environ.get(name, default).strip()


def _get_supabase_config() -> tuple[str, str]:
    """Mengambil SUPABASE_URL dan SUPABASE_SERVICE_ROLE_KEY (atau fallback SUPABASE_KEY)."""
    url = _get_secret("SUPABASE_URL")
    key = (
        _get_secret("SUPABASE_SERVICE_ROLE_KEY")
        or _get_secret("SUPABASE_SECRET_KEY")
        or _get_secret("SUPABASE_KEY")
        or _get_secret("SUPABASE_ANON_KEY")
    )
    return url, key


@st.cache_resource(show_spinner=False)
def _cached_supabase_client(url: str, key: str):
    return db.build_supabase_client(url, key)


@st.cache_data(ttl=300, show_spinner=False)
def _cached_master_count(url: str, key: str) -> int:
    client = _cached_supabase_client(url, key)
    return db.get_master_stats(client)


def _render_login_gate() -> bool:
    """Menampilkan layar login berbasis APP_PASSWORD dan mengembalikan True jika lolos."""
    expected_pw = _get_secret("APP_PASSWORD")
    url, key = _get_supabase_config()

    if not expected_pw or not url or not key or "ISI_DENGAN_" in key or "ganti-dengan-" in expected_pw:
        st.title("⚡ Entri PPOB PLN Online")
        st.error(
            "Konfigurasi aplikasi belum lengkap. Pastikan `SUPABASE_URL`, "
            "`SUPABASE_SERVICE_ROLE_KEY`, dan `APP_PASSWORD` sudah diisi di "
            "`.streamlit/secrets.toml` (lokal) atau **App settings → Secrets** (Streamlit Cloud)."
        )
        with st.expander("Lihat contoh isi Secrets", expanded=True):
            st.code(
                'SUPABASE_URL = "https://wnzedfyiublmzmjkzsrq.supabase.co"\n'
                'SUPABASE_SERVICE_ROLE_KEY = "eyJ... atau sb_secret_..."\n'
                'APP_PASSWORD = "password-kuat-anda"',
                language="toml",
            )
        return False

    if st.session_state.get("authenticated") is True:
        return True

    col_left, col_center, col_right = st.columns([1, 1.3, 1])
    with col_center:
        st.title("⚡ Entri PPOB PLN Online")
        st.caption("Silakan masuk untuk mengakses database pelanggan & riwayat pencarian.")
        with st.form("login_form", clear_on_submit=False):
            password_input = st.text_input(
                "Password Aplikasi",
                type="password",
                placeholder="Masukkan password...",
                key="login_password",
            )
            submitted = st.form_submit_button("🔓 Masuk", type="primary", width="stretch")

        if submitted:
            if hmac.compare_digest(password_input, expected_pw):
                st.session_state["authenticated"] = True
                st.rerun()
            else:
                st.error("Password salah. Silakan coba lagi.")
    return False


def _apply_pending_entry_state() -> None:
    """Menerapkan prefill atau reset form Entri sebelum widget dibuat."""
    if "entry_form_nonce" not in st.session_state:
        st.session_state["entry_form_nonce"] = 0
    if st.session_state.pop("pending_entry_reset", False):
        st.session_state["entry_form_nonce"] += 1
        st.session_state["entry_prefix"] = db.PREFIX_OPTIONS[0]
        st.session_state["entry_suffix"] = ""
        st.session_state["entry_active_idpel"] = ""
    prefill = st.session_state.pop("prefill_idpel", None)
    if prefill:
        clean = str(prefill).strip()
        matched_prefix = next((p for p in db.PREFIX_OPTIONS if clean.startswith(p)), None)
        if matched_prefix and len(clean) == 12:
            st.session_state["entry_prefix"] = matched_prefix
            st.session_state["entry_suffix"] = clean[len(matched_prefix) :]
        else:
            st.session_state["entry_prefix"] = "MANUAL"
            st.session_state["entry_suffix"] = clean
        st.session_state["entry_active_idpel"] = clean
        st.session_state["entry_just_prefilled"] = True
        st.session_state["entry_form_nonce"] += 1


def _focus_input_script(aria_prefix: str, focus_token: str, select_text: bool = False) -> None:
    """Memindahkan fokus keyboard ke input tertentu agar alur Enter-Enter berjalan tanpa mouse."""
    prefix_js = json.dumps(aria_prefix)
    token_js = json.dumps(focus_token)
    select_js = "true" if select_text else "false"
    html = f"""
    <!-- focus-{focus_token} -->
    <script>
    (function() {{
        try {{
            const parentWin = window.parent;
            const doc = parentWin.document;
            const token = {token_js};
            if (parentWin.__entriFocusToken === token) return;
            const prefix = {prefix_js};
            const doSelect = {select_js};
            let tries = 0;
            function attemptFocus() {{
                const inputs = doc.querySelectorAll('input');
                for (const el of inputs) {{
                    const label = el.getAttribute('aria-label') || '';
                    if (label.startsWith(prefix) && !el.disabled) {{
                        parentWin.__entriFocusToken = token;
                        el.focus({{ preventScroll: true }});
                        if (doSelect && el.value) {{
                            el.select();
                        }}
                        return;
                    }}
                }}
                tries += 1;
                if (tries < 8) {{
                    setTimeout(attemptFocus, 60);
                }}
            }}
            setTimeout(attemptFocus, 50);
        }} catch (e) {{}}
    }})();
    </script>
    """
    st.iframe(html, height=1)


def _render_recent_and_download(client) -> None:
    """Menampilkan ringkasan riwayat terbaru dan tombol download Excel/CSV di halaman Entri."""
    st.divider()
    st.markdown("### 📥 Hasil Entrian & Download")
    try:
        all_rows = db.list_all_history(client)
    except Exception as exc:
        st.error(db.explain_supabase_error(exc))
        return
    if not all_rows:
        st.info("Belum ada data tersimpan di Riwayat Pencarian.")
        return

    st.write(f"Total tersimpan di Supabase: **{len(all_rows)}** data (menampilkan 5 terbaru di bawah).")
    df_all = db.history_rows_to_dataframe(all_rows).drop(columns=["ID"], errors="ignore")

    col_d1, col_d2, _ = st.columns([1.4, 1.4, 2.2])
    with col_d1:
        st.download_button(
            "📥 Download Excel (.xlsx)",
            data=db.export_history_to_excel_bytes(all_rows),
            file_name="riwayat_pencarian_ppob.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            width="stretch",
            key="entry_dl_xlsx",
        )
    with col_d2:
        st.download_button(
            "📥 Download CSV (.csv)",
            data=df_all.to_csv(index=False).encode("utf-8-sig"),
            file_name="riwayat_pencarian_ppob.csv",
            mime="text/csv",
            width="stretch",
            key="entry_dl_csv",
        )

    st.dataframe(df_all.head(5), width="stretch", hide_index=True)


def _render_customer_detail_card(customer: dict[str, Any]) -> None:
    """Menampilkan detail data pelanggan PLN dengan tata letak rapi."""
    st.markdown('<div class="customer-card">', unsafe_allow_html=True)
    c1, c2 = st.columns(2)
    with c1:
        st.text_input("IDPEL", value=customer["idpel"], disabled=True, key="disp_idpel")
        st.text_input("KOKED / KDDK", value=customer["koked"], disabled=True, key="disp_koked")
        st.text_input("NAMA", value=customer["nama"], disabled=True, key="disp_nama")
        st.text_input("ALAMAT", value=customer["alamat"], disabled=True, key="disp_alamat")
    with c2:
        st.text_input("TARIF", value=customer["tarif"], disabled=True, key="disp_tarif")
        daya_txt = str(customer["daya"]) if customer["daya"] is not None else "-"
        st.text_input("DAYA (VA)", value=daya_txt, disabled=True, key="disp_daya")
        st.text_input("NOMOR KWH", value=customer["nomor_kwh"], disabled=True, key="disp_nokwh")
        st.text_input("NIK / NO. IDENTITAS", value=customer["nik"], disabled=True, key="disp_nik")

    with st.expander("Info Tambahan (Gardu, Tiang, Merek KWH, No HP)"):
        e1, e2 = st.columns(2)
        with e1:
            st.write(f"**Nomor Gardu:** {customer['nomor_gardu']}")
            st.write(f"**Nama Gardu:** {customer['nama_gardu']}")
        with e2:
            st.write(f"**No. Tiang:** {customer['notiang']}")
            st.write(f"**Merek KWH:** {customer['merekkwh']}")
            st.write(f"**No. HP:** {customer['no_hp']}")
    st.markdown("</div>", unsafe_allow_html=True)


def _render_entri_page(client) -> None:
    """Halaman utama: Pencarian IDPEL & Input Keterangan (pengganti sheet Pencarian_idpel)."""
    _apply_pending_entry_state()
    just_prefilled = st.session_state.pop("entry_just_prefilled", False)
    nonce = st.session_state.get("entry_form_nonce", 0)

    st.subheader("📝 Panel Pencarian IDPEL & Input Keterangan")
    st.caption(
        "Alur cepat (tanpa mouse): Ketik angka belakang -> **Enter** (kursor otomatis pindah ke Keterangan) -> "
        "**Enter** lagi untuk Simpan & Reset."
    )

    flash_msg = st.session_state.pop("flash_saved", None)
    if flash_msg:
        st.success(flash_msg)

    prefix_choices = db.PREFIX_OPTIONS + ["MANUAL"]
    if st.session_state.get("entry_prefix") not in prefix_choices:
        st.session_state["entry_prefix"] = db.PREFIX_OPTIONS[0]

    col_p1, col_p2, col_p3 = st.columns([1.2, 2.0, 1.0])
    with col_p1:
        prefix = st.selectbox(
            "Awalan IDPEL",
            options=prefix_choices,
            key="entry_prefix",
            format_func=lambda x: "Ketik Manual 12 Digit" if x == "MANUAL" else x,
        )
    with col_p2:
        suffix_raw = st.text_input(
            "Masukkan Angka Belakang (7 digit / tempel 12 digit)",
            key="entry_suffix",
            placeholder="Contoh: 455531 atau 524050455531",
        )
    with col_p3:
        st.write("")
        st.write("")
        if st.button("🔄 Bersihkan Form", width="stretch"):
            st.session_state["pending_entry_reset"] = True
            st.rerun()

    auto_save = st.checkbox(
        "⚡ Mode 1x Enter (langsung simpan '-' otomatis saat IDPEL ditemukan)",
        key="entry_auto_save",
    )

    converted_idpel = db.format_idpel(prefix, suffix_raw)
    if converted_idpel:
        st.session_state["entry_active_idpel"] = converted_idpel
        st.markdown(
            f'<div class="idpel-preview">IDPEL Hasil Konversi: '
            f'<span class="idpel-code">{converted_idpel}</span></div>',
            unsafe_allow_html=True,
        )
    else:
        st.session_state["entry_active_idpel"] = ""
        st.info("Ketik angka belakang IDPEL di atas lalu tekan **Enter** untuk mencari data pelanggan.")
        _focus_input_script("Masukkan Angka Belakang", f"suffix-empty-{nonce}")
        _render_recent_and_download(client)
        return

    try:
        with st.spinner("Mencari pelanggan di database..."):
            customer = db.lookup_customer_by_idpel(client, converted_idpel)
            duplicate = db.check_history_duplicate(client, converted_idpel) if customer else None
    except Exception as exc:
        st.error(db.explain_supabase_error(exc))
        _render_recent_and_download(client)
        return

    if not customer:
        st.warning(f"DATA TIDAK DITEMUKAN untuk IDPEL `{converted_idpel}` di tabel `{db.MASTER_TABLE}`.")
        _focus_input_script("Masukkan Angka Belakang", f"suffix-notfound-{converted_idpel}", select_text=True)
        _render_recent_and_download(client)
        return

    if duplicate:
        _render_customer_detail_card(customer)
        st.write("")
        waktu_dup = db.format_timestamp_wib(duplicate.get("waktu_input"))
        ket_dup = db.safe_str(duplicate.get("keterangan_baru"), "-")
        st.warning(
            f"⚠️ **DATA SUDAH ADA!** IDPEL `{converted_idpel}` ({customer['nama']}) "
            f"sudah pernah disimpan di Riwayat Pencarian pada **{waktu_dup}** "
            f"dengan keterangan: **`{ket_dup}`**."
        )
        _focus_input_script("Masukkan Angka Belakang", f"suffix-dup-{converted_idpel}", select_text=True)
        _render_recent_and_download(client)
        return

    if auto_save and not just_prefilled:
        try:
            saved = db.save_to_history(client, customer, "-")
            st.session_state["flash_saved"] = (
                f"✅ Tersimpan otomatis (1x Enter): **{saved['idpel']}** ({saved['nama']}) | "
                f"Keterangan: `{saved['keterangan_baru']}`"
            )
            st.session_state["pending_entry_reset"] = True
            st.rerun()
        except Exception as exc:
            st.error(db.explain_supabase_error(exc))
            _render_recent_and_download(client)
            return

    _render_customer_detail_card(customer)
    st.write("")

    with st.form(f"save_history_form_{nonce}", clear_on_submit=True):
        ket_baru = st.text_input(
            "Keterangan Baru (tekan Enter langsung untuk '-', atau ketik keterangan lalu Enter)",
            placeholder="Langsung tekan Enter untuk '-', atau ketik keterangan lalu Enter...",
        )
        submitted = st.form_submit_button(
            "💾 Simpan ke Riwayat & Reset Form",
            type="primary",
            width="stretch",
        )

    if submitted:
        try:
            saved = db.save_to_history(client, customer, ket_baru)
            st.session_state["flash_saved"] = (
                f"✅ Tersimpan: **{saved['idpel']}** ({saved['nama']}) | "
                f"Keterangan: `{saved['keterangan_baru']}`"
            )
            st.session_state["pending_entry_reset"] = True
            st.rerun()
        except Exception as exc:
            st.error(db.explain_supabase_error(exc))

    _focus_input_script("Keterangan Baru", f"ket-{converted_idpel}-{nonce}")
    _render_recent_and_download(client)


def _render_search_page(client) -> None:
    """Halaman Pencarian Pelanggan (pengganti Pencarian_nama, Pencarian_ID, Pencarian_KWH)."""
    st.subheader("🔍 Pencarian Data Pelanggan")
    st.caption(
        "Cari sebagian teks berdasarkan Nama, IDPEL, Nomor KWH, Alamat, atau KOKED "
        "dari 109.984+ data pelanggan di Supabase."
    )

    with st.form("search_customers_form"):
        c1, c2, c3 = st.columns([1.4, 2.6, 0.9])
        with c1:
            mode = st.selectbox(
                "Cari Berdasarkan",
                options=list(db.SEARCH_FIELD_MAP.keys()),
                key="search_mode",
            )
        with c2:
            keyword = st.text_input(
                "Kata Kunci Pencarian",
                key="search_keyword",
                placeholder="Contoh: sardjono / 668819 / 72419419",
            )
        with c3:
            limit = st.number_input("Maks. Hasil", min_value=10, max_value=500, value=100, step=10)
        do_search = st.form_submit_button("🔎 Cari Pelanggan", type="primary")

    if do_search:
        if not keyword.strip():
            st.warning("Masukkan kata kunci pencarian terlebih dahulu.")
            st.session_state.pop("search_results", None)
        else:
            try:
                with st.spinner("Mencari di database Supabase..."):
                    results = db.search_customers(client, mode, keyword, int(limit))
                st.session_state["search_results"] = results
                st.session_state["search_last_query"] = (mode, keyword.strip())
            except Exception as exc:
                st.error(db.explain_supabase_error(exc))
                return

    results = st.session_state.get("search_results")
    if results is None:
        return

    last_mode, last_kw = st.session_state.get("search_last_query", ("", ""))
    if not results:
        st.info(f"DATA TIDAK DITEMUKAN untuk **{last_mode}**: `{last_kw}`.")
        return

    st.success(f"Ditemukan **{len(results)}** pelanggan untuk **{last_mode}**: `{last_kw}`.")
    df_display = pd.DataFrame(
        [
            {
                "IDPEL": r["idpel"],
                "KOKED": r["koked"],
                "NAMA": r["nama"],
                "ALAMAT": r["alamat"],
                "TARIF": r["tarif"],
                "DAYA": r["daya"],
                "NOMOR KWH": r["nomor_kwh"],
                "NIK": r["nik"],
            }
            for r in results
        ]
    )
    st.dataframe(df_display, width="stretch", hide_index=True)

    st.markdown("**Aksi Cepat dari Hasil Pencarian**")
    options_map = {
        f"{r['idpel']} — {r['nama']} ({r['alamat'][:40]})": r for r in results
    }
    selected_label = st.selectbox(
        "Pilih pelanggan untuk dikirim ke Panel Entri atau langsung disimpan:",
        options=list(options_map.keys()),
    )
    selected_cust = options_map[selected_label]

    col_a1, col_a2 = st.columns([1.2, 2.5])
    with col_a1:
        if st.button("➡️ Buka di Panel Entri IDPEL", type="primary", width="stretch"):
            st.session_state["prefill_idpel"] = selected_cust["idpel"]
            st.session_state["pending_nav_page"] = NAV_PAGES[0]
            st.rerun()
    with col_a2:
        with st.form("quick_save_from_search"):
            q1, q2 = st.columns([2.2, 1.0])
            with q1:
                quick_ket = st.text_input(
                    "Keterangan Baru (simpan langsung)",
                    placeholder="Kosongkan untuk '-'",
                    label_visibility="collapsed",
                )
            with q2:
                quick_submit = st.form_submit_button("💾 Simpan Cepat ke Riwayat", width="stretch")
            if quick_submit:
                try:
                    dup = db.check_history_duplicate(client, selected_cust["idpel"])
                    if dup:
                        st.warning(
                            f"⚠️ IDPEL `{selected_cust['idpel']}` sudah ada di riwayat "
                            f"(keterangan: `{dup.get('keterangan_baru', '-')}`)."
                        )
                    else:
                        db.save_to_history(client, selected_cust, quick_ket)
                        st.success(
                            f"✅ Berhasil menyimpan `{selected_cust['idpel']}` "
                            f"({selected_cust['nama']}) ke Riwayat Pencarian."
                        )
                except Exception as exc:
                    st.error(db.explain_supabase_error(exc))


def _render_history_page(client) -> None:
    """Halaman Riwayat Pencarian (pengganti sheet Riwayat_Pencarian)."""
    if st.session_state.pop("pending_reset_del_all", False):
        st.session_state["confirm_delete_all_history"] = False

    st.subheader("📋 Riwayat Pencarian Tersimpan")
    st.caption("Semua data tersimpan di tabel Supabase `public.riwayat_pencarian` (waktu WIB).")

    flash_hist = st.session_state.pop("flash_history_msg", None)
    if flash_hist:
        st.success(flash_hist)

    f1, f2, f3 = st.columns([2.5, 0.8, 0.8])
    with f1:
        filter_txt = st.text_input(
            "Filter Riwayat (IDPEL / Nama / KOKED / Nomor KWH / Keterangan)",
            key="history_filter",
            placeholder="Ketik untuk menyaring...",
        )
    with f2:
        limit_val = st.selectbox("Tampilkan", [100, 300, 500, 1000, 2000], index=2)
    with f3:
        st.write("")
        st.write("")
        st.button("🔄 Muat Ulang", width="stretch")

    try:
        rows = db.list_history(client, search_text=filter_txt, limit=int(limit_val))
    except Exception as exc:
        st.error(db.explain_supabase_error(exc))
        return

    if not rows:
        st.info("Belum ada data di Riwayat Pencarian (atau tidak cocok dengan filter).")
        return

    df_full = db.history_rows_to_dataframe(rows)
    st.write(f"Menampilkan **{len(df_full)}** baris riwayat.")

    # Tombol Export Excel & CSV
    col_e1, col_e2, _ = st.columns([1.2, 1.2, 2.6])
    with col_e1:
        excel_bytes = db.export_history_to_excel_bytes(rows)
        st.download_button(
            "📥 Download Excel (.xlsx)",
            data=excel_bytes,
            file_name="riwayat_pencarian_ppob.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            width="stretch",
        )
    with col_e2:
        csv_bytes = df_full.drop(columns=["ID"], errors="ignore").to_csv(index=False).encode("utf-8-sig")
        st.download_button(
            "📥 Download CSV (.csv)",
            data=csv_bytes,
            file_name="riwayat_pencarian_ppob.csv",
            mime="text/csv",
            width="stretch",
        )

    # Editor untuk ubah Keterangan atau tandai Hapus
    df_edit = df_full.copy()
    df_edit.insert(0, "Hapus?", False)
    edited_df = st.data_editor(
        df_edit,
        width="stretch",
        hide_index=True,
        column_config={
            "Hapus?": st.column_config.CheckboxColumn("Hapus?", default=False),
            "ID": None,
            "Waktu Input": st.column_config.TextColumn("Waktu Input", disabled=True),
            "IDPEL": st.column_config.TextColumn("IDPEL", disabled=True),
            "KOKED": st.column_config.TextColumn("KOKED", disabled=True),
            "NAMA": st.column_config.TextColumn("NAMA", disabled=True),
            "ALAMAT": st.column_config.TextColumn("ALAMAT", disabled=True),
            "TARIF": st.column_config.TextColumn("TARIF", disabled=True),
            "DAYA": st.column_config.NumberColumn("DAYA", disabled=True),
            "NOMOR KWH": st.column_config.TextColumn("NOMOR KWH", disabled=True),
            "NIK": st.column_config.TextColumn("NIK", disabled=True),
            "KETERANGAN BARU": st.column_config.TextColumn("KETERANGAN BARU", max_chars=500),
        },
        key="history_editor",
    )

    col_b1, col_b2, _ = st.columns([1.4, 1.4, 2.2])
    with col_b1:
        if st.button("💾 Simpan Perubahan Keterangan", type="primary", width="stretch"):
            updated_count = 0
            try:
                for idx in range(len(df_full)):
                    old_note = db.safe_str(df_full.loc[idx, "KETERANGAN BARU"], "-")
                    new_note = db.safe_str(edited_df.loc[idx, "KETERANGAN BARU"], "-")
                    if old_note != new_note:
                        rec_id = int(df_full.loc[idx, "ID"])
                        db.update_history_note(client, rec_id, new_note)
                        updated_count += 1
                if updated_count:
                    st.success(f"✅ {updated_count} baris keterangan berhasil diperbarui.")
                    st.rerun()
                else:
                    st.info("Tidak ada perubahan keterangan.")
            except Exception as exc:
                st.error(db.explain_supabase_error(exc))

    with col_b2:
        selected_ids = [
            int(edited_df.loc[idx, "ID"])
            for idx in range(len(edited_df))
            if bool(edited_df.loc[idx, "Hapus?"])
        ]
        if st.button(
            f"🗑️ Hapus Terpilih ({len(selected_ids)})",
            disabled=len(selected_ids) == 0,
            width="stretch",
        ):
            try:
                deleted = db.delete_history_rows(client, selected_ids)
                st.session_state["flash_history_msg"] = f"✅ {deleted} baris riwayat berhasil dihapus."
                st.rerun()
            except Exception as exc:
                st.error(db.explain_supabase_error(exc))

    st.write("")
    with st.expander("⚠️ Hapus Semua Riwayat Pencarian"):
        st.warning(
            "Tindakan ini akan menghapus **SEMUA** data di tabel `riwayat_pencarian` "
            "secara permanen (master data pelanggan `dataplg3` tidak ikut terhapus)."
        )
        confirm_all = st.checkbox(
            "Saya yakin ingin menghapus SEMUA riwayat pencarian",
            key="confirm_delete_all_history",
        )
        if st.button(
            "🔥 Hapus Semua Riwayat",
            disabled=not confirm_all,
            type="primary",
            key="btn_delete_all_history",
        ):
            try:
                deleted_count = db.delete_all_history(client)
                st.session_state["flash_history_msg"] = (
                    f"✅ Semua riwayat pencarian ({deleted_count} baris) berhasil dihapus."
                )
                st.session_state["pending_reset_del_all"] = True
                st.rerun()
            except Exception as exc:
                st.error(db.explain_supabase_error(exc))


def _render_database_info_page(client, total_master: int) -> None:
    """Halaman informasi & pratinjau master database Supabase (dataplg3)."""
    st.subheader("🗄️ Master Database Pelanggan (`public.dataplg3`)")
    st.write(f"Total pelanggan terdaftar di Supabase: **{total_master:,}** baris.")

    page_size = 50
    max_page = max(1, (total_master + page_size - 1) // page_size)
    page_num = st.number_input("Halaman", min_value=1, max_value=max_page, value=1, step=1)
    offset = (int(page_num) - 1) * page_size

    try:
        rows = db.get_master_preview(client, limit=page_size, offset=offset)
        if rows:
            df = pd.DataFrame(rows)
            df.columns = [c.upper() for c in df.columns]
            st.dataframe(df, width="stretch", hide_index=True)
    except Exception as exc:
        st.error(db.explain_supabase_error(exc))


def main() -> None:
    """Entry point aplikasi Streamlit."""
    if not _render_login_gate():
        return

    url, key = _get_supabase_config()
    try:
        client = _cached_supabase_client(url, key)
        total_master = _cached_master_count(url, key)
    except Exception as exc:
        st.error(db.explain_supabase_error(exc))
        return

    with st.sidebar:
        st.title("⚡ Entri PPOB PLN")
        st.caption("Terhubung ke Supabase `OlahdataTlg2`")
        st.metric("Master Pelanggan", f"{total_master:,}")
        st.divider()
        if st.button("🔓 Logout", width="stretch"):
            st.session_state["authenticated"] = False
            st.rerun()

    pending_nav = st.session_state.pop("pending_nav_page", None)
    if pending_nav in NAV_PAGES:
        st.session_state["nav_page"] = pending_nav
    elif "nav_page" not in st.session_state:
        st.session_state["nav_page"] = NAV_PAGES[0]

    selected_page = st.radio(
        "Menu Navigasi",
        options=NAV_PAGES,
        key="nav_page",
        horizontal=True,
    )
    st.divider()

    if selected_page == NAV_PAGES[0]:
        _render_entri_page(client)
    elif selected_page == NAV_PAGES[1]:
        _render_search_page(client)
    elif selected_page == NAV_PAGES[2]:
        _render_history_page(client)
    else:
        _render_database_info_page(client, total_master)


if __name__ == "__main__":
    main()
