"""Lapisan akses data Supabase dan utilitas bisnis untuk aplikasi Entri PPOB PLN."""

from __future__ import annotations

import io
import os
import re
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
import pandas as pd
from supabase import Client, create_client

PREFIX_OPTIONS = ["52405", "52404", "52403", "52402", "52401", "52055"]

MASTER_TABLE = "dataplg3"
HISTORY_TABLE = "riwayat_pencarian"

MASTER_SELECT_COLUMNS = (
    '"IDPEL", "KDDK", "NAMA", "ALAMAT", "TARIF", "DAYA", '
    '"NOMORKWH", "NOIDENTITAS", "NOMOR GARDU", "NAMA GARDU", '
    '"NOTIANG", "MEREKKWH", "NO HP"'
)

HISTORY_SELECT_COLUMNS = (
    "id, waktu_input, idpel, koked, nama, alamat, tarif, daya, "
    "nomor_kwh, nik, keterangan_baru, updated_at"
)

SEARCH_FIELD_MAP = {
    "Nama Pelanggan": "NAMA",
    "IDPEL": "IDPEL",
    "Nomor KWH": "NOMORKWH",
    "Alamat": "ALAMAT",
    "KOKED / KDDK": "KDDK",
}


def get_wib_timezone() -> timezone | ZoneInfo:
    """Mengembalikan zona waktu WIB (Asia/Jakarta, UTC+7)."""
    try:
        return ZoneInfo("Asia/Jakarta")
    except Exception:
        return timezone(timedelta(hours=7))


def safe_str(val: Any, default: str = "-") -> str:
    """Mengonversi nilai menjadi string bersih tanpa spasi berlebih."""
    if val is None:
        return default
    text = str(val).strip()
    return text if text else default


def safe_int(val: Any) -> int | None:
    """Mengonversi nilai menjadi integer jika memungkinkan."""
    if val is None or val == "":
        return None
    try:
        return int(float(val))
    except (ValueError, TypeError):
        return None


def normalize_digits(text: str) -> str:
    """Menghapus semua karakter selain digit angka."""
    return re.sub(r"\D", "", text or "")


def format_idpel(prefix: str, suffix_input: str) -> str:
    """
    Membentuk IDPEL 12 digit dari awalan dan angka belakang (seperti =D6 & TEXT(D7,"0000000")).
    Jika pengguna menempelkan 12 digit IDPEL penuh di kolom angka belakang, gunakan langsung.
    """
    digits = normalize_digits(suffix_input)
    if not digits:
        return ""
    if prefix == "MANUAL":
        return digits
    if len(digits) == 12 and digits.startswith("52"):
        return digits
    if len(digits) > 7:
        return digits
    return f"{prefix}{digits.zfill(7)}"


def escape_like_pattern(keyword: str) -> str:
    """Membersihkan karakter wildcard SQL LIKE agar pencarian literal aman."""
    cleaned = (keyword or "").strip()
    return cleaned.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def quote_postgrest_value(val: str) -> str:
    """Membungkus nilai filter PostgREST agar koma atau tanda kurung aman di dalam .or_()."""
    escaped = val.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def format_timestamp_wib(iso_str: Any) -> str:
    """Memformat timestamp ISO dari Supabase menjadi string waktu WIB yang rapi."""
    if not iso_str:
        return "-"
    try:
        raw = str(iso_str).replace("Z", "+00:00")
        dt = datetime.fromisoformat(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(get_wib_timezone()).strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return str(iso_str)


def build_supabase_client(url: str, key: str) -> Client:
    """Membuat instance Supabase Client dari URL dan API key."""
    if not url or not key:
        raise ValueError("SUPABASE_URL dan SUPABASE_KEY belum dikonfigurasi.")
    return create_client(url.strip(), key.strip())


def map_master_row(row: dict[str, Any]) -> dict[str, Any]:
    """Memetakan baris public.dataplg3 ke format kolom aplikasi Entri PPOB."""
    return {
        "idpel": safe_str(row.get("IDPEL"), ""),
        "koked": safe_str(row.get("KDDK"), "-"),
        "nama": safe_str(row.get("NAMA"), "-"),
        "alamat": safe_str(row.get("ALAMAT"), "-"),
        "tarif": safe_str(row.get("TARIF"), "-"),
        "daya": safe_int(row.get("DAYA")),
        "nomor_kwh": safe_str(row.get("NOMORKWH"), "-"),
        "nik": safe_str(row.get("NOIDENTITAS"), "-"),
        "nomor_gardu": safe_str(row.get("NOMOR GARDU"), "-"),
        "nama_gardu": safe_str(row.get("NAMA GARDU"), "-"),
        "notiang": safe_str(row.get("NOTIANG"), "-"),
        "merekkwh": safe_str(row.get("MEREKKWH"), "-"),
        "no_hp": safe_str(row.get("NO HP"), "-"),
    }


def lookup_customer_by_idpel(client: Client, idpel: str) -> dict[str, Any] | None:
    """Mencari satu pelanggan secara tepat berdasarkan IDPEL di tabel dataplg3."""
    clean_idpel = normalize_digits(idpel)
    if not clean_idpel:
        return None
    resp = (
        client.table(MASTER_TABLE)
        .select(MASTER_SELECT_COLUMNS)
        .eq("IDPEL", clean_idpel)
        .limit(1)
        .execute()
    )
    rows = resp.data or []
    if not rows:
        return None
    return map_master_row(rows[0])


def search_customers(
    client: Client,
    field_label: str,
    keyword: str,
    limit: int = 100,
) -> list[dict[str, Any]]:
    """Mencari pelanggan di dataplg3 berdasarkan Nama, IDPEL, Nomor KWH, Alamat, atau KOKED."""
    column = SEARCH_FIELD_MAP.get(field_label)
    if not column:
        raise ValueError(f"Mode pencarian tidak dikenal: {field_label}")
    cleaned = (keyword or "").strip()
    if not cleaned:
        return []
    if field_label in ("IDPEL", "Nomor KWH"):
        digits_only = re.sub(r"[\s\-]", "", cleaned)
        pattern_val = escape_like_pattern(digits_only or cleaned)
    else:
        pattern_val = escape_like_pattern(cleaned)
    bounded_limit = max(1, min(int(limit), 500))
    resp = (
        client.table(MASTER_TABLE)
        .select(MASTER_SELECT_COLUMNS)
        .ilike(column, f"%{pattern_val}%")
        .limit(bounded_limit)
        .execute()
    )
    return [map_master_row(r) for r in (resp.data or [])]


def get_master_stats(client: Client) -> int:
    """Mengambil jumlah total data pelanggan di public.dataplg3."""
    resp = client.table(MASTER_TABLE).select('"IDPEL"', count="exact").limit(1).execute()
    return int(resp.count or 0)


def get_master_preview(client: Client, limit: int = 50, offset: int = 0) -> list[dict[str, Any]]:
    """Mengambil sebagian baris dari public.dataplg3 untuk pratinjau database."""
    start = max(0, int(offset))
    end = start + max(1, min(int(limit), 200)) - 1
    resp = (
        client.table(MASTER_TABLE)
        .select(MASTER_SELECT_COLUMNS)
        .order("IDPEL")
        .range(start, end)
        .execute()
    )
    return [map_master_row(r) for r in (resp.data or [])]


def check_history_duplicate(client: Client, idpel: str) -> dict[str, Any] | None:
    """Memeriksa apakah IDPEL sudah pernah disimpan di riwayat_pencarian."""
    clean_idpel = normalize_digits(idpel)
    if not clean_idpel:
        return None
    resp = (
        client.table(HISTORY_TABLE)
        .select(HISTORY_SELECT_COLUMNS)
        .eq("idpel", clean_idpel)
        .limit(1)
        .execute()
    )
    rows = resp.data or []
    return rows[0] if rows else None


def save_to_history(
    client: Client,
    customer: dict[str, Any],
    keterangan_baru: str,
) -> dict[str, Any]:
    """Menyimpan data pelanggan dan keterangan baru ke tabel public.riwayat_pencarian."""
    ket = safe_str(keterangan_baru, "-")
    payload = {
        "idpel": safe_str(customer.get("idpel"), ""),
        "koked": safe_str(customer.get("koked"), "-"),
        "nama": safe_str(customer.get("nama"), "-"),
        "alamat": safe_str(customer.get("alamat"), "-"),
        "tarif": safe_str(customer.get("tarif"), "-"),
        "daya": safe_int(customer.get("daya")),
        "nomor_kwh": safe_str(customer.get("nomor_kwh"), "-"),
        "nik": safe_str(customer.get("nik"), "-"),
        "keterangan_baru": ket,
    }
    resp = client.table(HISTORY_TABLE).insert(payload).execute()
    rows = resp.data or []
    return rows[0] if rows else payload


def list_history(
    client: Client,
    search_text: str = "",
    limit: int = 500,
) -> list[dict[str, Any]]:
    """Mengambil daftar riwayat tersimpan urut dari yang paling baru."""
    bounded_limit = max(1, min(int(limit), 2000))
    query = (
        client.table(HISTORY_TABLE)
        .select(HISTORY_SELECT_COLUMNS)
        .order("waktu_input", desc=True)
    )
    cleaned = (search_text or "").strip()
    if cleaned:
        escaped = escape_like_pattern(cleaned)
        pat = quote_postgrest_value(f"%{escaped}%")
        query = query.or_(
            f"idpel.ilike.{pat},"
            f"nama.ilike.{pat},"
            f"koked.ilike.{pat},"
            f"nomor_kwh.ilike.{pat},"
            f"keterangan_baru.ilike.{pat}"
        )
    resp = query.limit(bounded_limit).execute()
    return resp.data or []


def list_all_history(client: Client, batch_size: int = 1000) -> list[dict[str, Any]]:
    """Mengambil seluruh baris riwayat untuk ekspor Excel/CSV tanpa terpotong limit default."""
    step = max(100, min(int(batch_size), 1000))
    all_rows: list[dict[str, Any]] = []
    offset = 0
    while True:
        resp = (
            client.table(HISTORY_TABLE)
            .select(HISTORY_SELECT_COLUMNS)
            .order("waktu_input", desc=True)
            .range(offset, offset + step - 1)
            .execute()
        )
        batch = resp.data or []
        all_rows.extend(batch)
        if len(batch) < step:
            break
        offset += step
    return all_rows


def update_history_note(client: Client, record_id: int, new_note: str) -> None:
    """Memperbarui kolom keterangan_baru pada baris riwayat tertentu."""
    ket = safe_str(new_note, "-")
    (
        client.table(HISTORY_TABLE)
        .update(
            {
                "keterangan_baru": ket,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }
        )
        .eq("id", int(record_id))
        .execute()
    )


def delete_history_rows(client: Client, record_ids: list[int]) -> int:
    """Menghapus baris terpilih dari riwayat_pencarian."""
    clean_ids = [int(rid) for rid in record_ids]
    if not clean_ids:
        return 0
    resp = client.table(HISTORY_TABLE).delete().in_("id", clean_ids).execute()
    return len(resp.data or clean_ids)


def delete_all_history(client: Client) -> int:
    """Menghapus seluruh baris pada tabel public.riwayat_pencarian."""
    resp = client.table(HISTORY_TABLE).delete().gt("id", 0).execute()
    return len(resp.data or [])


def history_rows_to_dataframe(rows: list[dict[str, Any]]) -> pd.DataFrame:
    """Mengubah daftar dict riwayat menjadi DataFrame dengan header gaya Excel."""
    records = []
    for row in rows:
        records.append(
            {
                "ID": row.get("id"),
                "Waktu Input": format_timestamp_wib(row.get("waktu_input")),
                "IDPEL": safe_str(row.get("idpel"), ""),
                "KOKED": safe_str(row.get("koked"), "-"),
                "NAMA": safe_str(row.get("nama"), "-"),
                "ALAMAT": safe_str(row.get("alamat"), "-"),
                "TARIF": safe_str(row.get("tarif"), "-"),
                "DAYA": safe_int(row.get("daya")),
                "NOMOR KWH": safe_str(row.get("nomor_kwh"), "-"),
                "NIK": safe_str(row.get("nik"), "-"),
                "KETERANGAN BARU": safe_str(row.get("keterangan_baru"), "-"),
            }
        )
    if not records:
        return pd.DataFrame(
            columns=[
                "ID",
                "Waktu Input",
                "IDPEL",
                "KOKED",
                "NAMA",
                "ALAMAT",
                "TARIF",
                "DAYA",
                "NOMOR KWH",
                "NIK",
                "KETERANGAN BARU",
            ]
        )
    return pd.DataFrame(records)


def export_history_to_excel_bytes(rows: list[dict[str, Any]]) -> bytes:
    """
    Mengekspor riwayat ke file Excel (.xlsx) dengan format teks pada IDPEL,
    NOMOR KWH, dan NIK agar nol di depan dan 16 digit NIK tidak rusak.
    """
    df = history_rows_to_dataframe(rows).drop(columns=["ID"], errors="ignore")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Riwayat_Pencarian"

    headers = list(df.columns)
    header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)
    thin_side = Side(style="thin", color="D0D7DE")
    border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)

    for col_idx, h in enumerate(headers, start=1):
        cell = ws.cell(row=1, column=col_idx, value=h)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = border

    text_cols = {"IDPEL", "NOMOR KWH", "NIK"}
    for row_idx, (_, rec) in enumerate(df.iterrows(), start=2):
        for col_idx, h in enumerate(headers, start=1):
            val = rec[h]
            if pd.isna(val):
                val = None
            elif h in text_cols:
                val = str(val)
            cell = ws.cell(row=row_idx, column=col_idx, value=val)
            cell.border = border
            if h in text_cols:
                cell.number_format = "@"

    for col_idx, h in enumerate(headers, start=1):
        max_len = max(
            [len(str(h))] + [len(str(v)) for v in df[h].fillna("").tolist()]
        )
        ws.column_dimensions[get_column_letter(col_idx)].width = min(max_len + 4, 48)

    ws.freeze_panes = "A2"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def explain_supabase_error(exc: Exception) -> str:
    """Menerjemahkan error Supabase/PostgREST menjadi pesan yang mudah dipahami pengguna."""
    msg = str(exc)
    lower = msg.lower()
    if "42501" in lower or "permission denied" in lower or "row-level security" in lower:
        return (
            "Akses ke tabel ditolak oleh Postgres/RLS (kode 42501). "
            "Pastikan `SUPABASE_SERVICE_ROLE_KEY` (bukan `anon` / `publishable` key) "
            "sudah diisi pada Secrets aplikasi Streamlit."
        )
    if "23505" in lower or "duplicate key" in lower:
        return "DATA SUDAH ADA! IDPEL ini sudah pernah disimpan di Riwayat Pencarian."
    if "pgrst205" in lower or "could not find the table" in lower:
        return (
            "Tabel tidak ditemukan pada schema cache Supabase. "
            "Pastikan tabel `public.dataplg3` dan `public.riwayat_pencarian` sudah tersedia."
        )
    return f"Terjadi kesalahan koneksi Supabase: {msg}"
