'''
Append-only Excel logging for hrAiBot: mandatory columns plus dynamic alumni pairs.
'''

from __future__ import annotations

import os
import re
from typing import Any

from openpyxl import Workbook, load_workbook

BASE_HEADERS = ["Title", "Company", "HR Name", "HR Link"]

# Always create at least this many Alumni Name k / Alumni Link k pairs so the sheet
# has visible columns even when early rows collect zero alumni (n_row == 0).
MIN_ALUMNI_HEADER_SLOTS = 10


def _alumni_header_pair(index: int) -> tuple[str, str]:
    return f"Alumni Name {index}", f"Alumni Link {index}"


def _build_headers(n_alumni_slots: int) -> list[str]:
    h = list(BASE_HEADERS)
    for i in range(1, n_alumni_slots + 1):
        a, b = _alumni_header_pair(i)
        h.extend([a, b])
    return h


def _max_alumni_index_from_headers(row_values: list[Any]) -> int:
    m = 0
    for cell in row_values:
        if cell is None:
            continue
        s = str(cell).strip()
        match = re.match(r"^Alumni Name\s+(\d+)\s*$", s, re.IGNORECASE)
        if match:
            m = max(m, int(match.group(1)))
    return m


def append_hr_info_row(
    file_path: str,
    title: str,
    company: str,
    hr_name: str,
    hr_link: str,
    alumni: list[tuple[str, str]],
) -> None:
    '''
    Append one row. Extends header row with Alumni Name k / Alumni Link k when needed.
    '''
    os.makedirs(os.path.dirname(file_path) or ".", exist_ok=True)

    n_row = len(alumni)

    if not os.path.isfile(file_path):
        n = max(n_row, MIN_ALUMNI_HEADER_SLOTS)
        headers = _build_headers(n)
        wb = Workbook()
        ws = wb.active
        ws.append(headers)
        data = [title, company, hr_name, hr_link]
        for i in range(1, n + 1):
            if i <= n_row:
                data.extend([alumni[i - 1][0], alumni[i - 1][1]])
            else:
                data.extend(["", ""])
        ws.append(data)
        wb.save(file_path)
        return

    wb = load_workbook(file_path)
    ws = wb.active
    existing_header = [ws.cell(row=1, column=c).value for c in range(1, ws.max_column + 1)]
    n_file = _max_alumni_index_from_headers(existing_header)
    n = max(n_file, n_row, MIN_ALUMNI_HEADER_SLOTS)
    headers = _build_headers(n)

    for col_idx, header_name in enumerate(headers, start=1):
        cell = ws.cell(row=1, column=col_idx)
        if cell.value is None or str(cell.value).strip() == "":
            cell.value = header_name

    data = [title, company, hr_name, hr_link]
    for i in range(1, n + 1):
        if i <= n_row:
            data.extend([alumni[i - 1][0], alumni[i - 1][1]])
        else:
            data.extend(["", ""])
    ws.append(data)
    wb.save(file_path)
