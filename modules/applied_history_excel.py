"""Auto-save applied job history to CSV and Excel on every successful apply."""

from __future__ import annotations

import csv
import os
from typing import Any, Sequence

from openpyxl import Workbook, load_workbook

from modules.helpers import print_lg

APPLIED_FIELDNAMES = [
    "Job ID",
    "Title",
    "Company",
    "Work Location",
    "Work Style",
    "About Job",
    "Experience required",
    "Skills required",
    "HR Name",
    "HR Link",
    "Resume",
    "Re-posted",
    "Date Posted",
    "Date Applied",
    "Job Link",
    "External Job link",
    "Questions Found",
    "Connect Request",
]

_xlsx_sync_pending = False


def _xlsx_path_for(csv_path: str) -> str:
    root, _ = os.path.splitext(csv_path)
    return root + ".xlsx"


def _cell(value: Any) -> str:
    if value is None:
        return ""
    return str(value)


def _normalize_row(row: dict[str, Any], fields: Sequence[str]) -> dict[str, str]:
    return {f: _cell(row.get(f, "")) for f in fields}


def _read_csv_rows(csv_path: str) -> tuple[list[str], list[dict[str, str]]]:
    """Read applied history CSV; strips BOM from headers. Skips empty Job ID rows."""
    with open(csv_path, encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        fields = [((f or "").lstrip("\ufeff")) for f in (reader.fieldnames or APPLIED_FIELDNAMES)]
        rows: list[dict[str, str]] = []
        for raw in reader:
            row = {((k or "").lstrip("\ufeff")): _cell(v) for k, v in raw.items()}
            if (row.get("Job ID") or "").strip():
                rows.append({f: row.get(f, "") for f in fields})
    return fields or list(APPLIED_FIELDNAMES), rows


def _append_csv_row(csv_path: str, row: dict[str, Any], fields: Sequence[str]) -> None:
    os.makedirs(os.path.dirname(csv_path) or ".", exist_ok=True)
    normalized = _normalize_row(row, fields)
    new_file = (not os.path.isfile(csv_path)) or os.path.getsize(csv_path) == 0

    # utf-8-sig only when creating the file (BOM once at start). Append with plain utf-8.
    encoding = "utf-8-sig" if new_file else "utf-8"
    with open(csv_path, mode="a", newline="", encoding=encoding) as fh:
        writer = csv.DictWriter(fh, fieldnames=list(fields), extrasaction="ignore")
        if new_file:
            writer.writeheader()
        writer.writerow(normalized)


def _write_xlsx(xlsx_path: str, fields: Sequence[str], rows: Sequence[dict[str, str]]) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Applied"
    ws.append(list(fields))
    for row in rows:
        ws.append([row.get(f, "") for f in fields])
    tmp_path = xlsx_path + ".tmp"
    wb.save(tmp_path)
    os.replace(tmp_path, xlsx_path)


def append_applied_row_xlsx(
    csv_path: str, row: dict[str, Any], fieldnames: Sequence[str] | None = None
) -> None:
    """Append one row to sibling .xlsx (create workbook if missing)."""
    global _xlsx_sync_pending
    fields = list(fieldnames or APPLIED_FIELDNAMES)
    path = _xlsx_path_for(csv_path)
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    normalized = _normalize_row(row, fields)

    try:
        if not os.path.isfile(path):
            _write_xlsx(path, fields, [normalized])
            return

        wb = load_workbook(path)
        ws = wb.active
        # Fix BOM-polluted header from older writes
        header_cell = ws.cell(row=1, column=1).value
        if isinstance(header_cell, str) and header_cell.startswith("\ufeff"):
            ws.cell(row=1, column=1).value = header_cell.lstrip("\ufeff")
        ws.append([normalized.get(f, "") for f in fields])
        tmp_path = path + ".tmp"
        wb.save(tmp_path)
        os.replace(tmp_path, path)
    except PermissionError:
        _xlsx_sync_pending = True
        print_lg(
            "[applied_history] Excel file is open/locked — CSV saved; "
            "will sync .xlsx at end of run (close Excel if sync still fails)."
        )
        raise
    except Exception:
        _xlsx_sync_pending = True
        raise


def sync_xlsx_from_csv(csv_path: str) -> int:
    """
    Rebuild .xlsx from CSV only (does not rewrite CSV).
    Safe to call at end of every bot run. Returns number of data rows written.
    """
    global _xlsx_sync_pending
    if not os.path.isfile(csv_path):
        return 0

    fields, rows = _read_csv_rows(csv_path)
    xlsx_path = _xlsx_path_for(csv_path)
    try:
        _write_xlsx(xlsx_path, fields, rows)
        _xlsx_sync_pending = False
        print_lg(f"[applied_history] Synced Excel ({len(rows)} row(s)) -> {xlsx_path}")
        return len(rows)
    except PermissionError:
        _xlsx_sync_pending = True
        print_lg(
            "[applied_history] Could not sync Excel — file is open in Excel. "
            "Close it and the next bot run will sync automatically."
        )
        return -1


def record_applied_job(csv_path: str, row: dict[str, Any], fieldnames: Sequence[str] | None = None) -> None:
    """
    Single entry point used by the bot after each successful apply:
    append CSV, then append/sync Excel. CSV is source of truth if Excel is locked.
    """
    fields = list(fieldnames or APPLIED_FIELDNAMES)
    _append_csv_row(csv_path, row, fields)
    try:
        append_applied_row_xlsx(csv_path, row, fields)
    except Exception as e:
        print_lg(f"[applied_history] CSV saved; Excel append failed ({e!s}). Will retry sync later.")


def rebuild_applied_history_xlsx_from_csv(csv_path: str) -> tuple[int, str]:
    """
    Optional maintenance: clean empty CSV rows, then sync Excel.
    Refuses to wipe a non-empty CSV if parse yields 0 rows.
    """
    if not os.path.isfile(csv_path):
        raise FileNotFoundError(csv_path)

    fields, rows = _read_csv_rows(csv_path)

    if not rows:
        existing_size = os.path.getsize(csv_path)
        if existing_size > 200:
            raise RuntimeError(
                f"Refusing to rebuild {csv_path}: parsed 0 data rows but file size is "
                f"{existing_size} bytes. Check CSV encoding (use utf-8-sig)."
            )

    with open(csv_path, "w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for r in rows:
            writer.writerow({f: r.get(f, "") for f in fields})

    xlsx_path = _xlsx_path_for(csv_path)
    _write_xlsx(xlsx_path, fields, rows)
    return len(rows), xlsx_path
