import csv
import io
from datetime import date, datetime
from decimal import Decimal

from django.http import HttpResponse
from openpyxl import Workbook
from openpyxl.utils import get_column_letter


FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _sanitize_cell_value(value, *, for_csv=False):
    if value is None:
        return ""
    if isinstance(value, Decimal):
        return str(value) if for_csv else float(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    text = str(value)
    if for_csv and text.startswith(FORMULA_PREFIXES):
        return f"'{text}"
    return text


def export_csv_response(*, filename, headers, rows):
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(headers)
    for row in rows:
        writer.writerow([_sanitize_cell_value(cell, for_csv=True) for cell in row])

    response = HttpResponse(
        buffer.getvalue(),
        content_type="text/csv; charset=utf-8",
    )
    response["Content-Disposition"] = f'attachment; filename="{filename}.csv"'
    return response


def export_xlsx_response(*, filename, headers, rows, sheet_title="Report"):
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = sheet_title[:31]
    worksheet.append(list(headers))

    for row in rows:
        worksheet.append([_sanitize_cell_value(cell, for_csv=False) for cell in row])

    for col_idx, header in enumerate(headers, start=1):
        column_letter = get_column_letter(col_idx)
        max_len = len(str(header))
        for cell in worksheet[column_letter]:
            cell_val = str(cell.value or "")
            if len(cell_val) > max_len:
                max_len = len(cell_val)
        worksheet.column_dimensions[column_letter].width = min(max_len + 4, 50)

    output = io.BytesIO()
    workbook.save(output)
    output.seek(0)

    response = HttpResponse(
        output.getvalue(),
        content_type=(
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        ),
    )
    response["Content-Disposition"] = f'attachment; filename="{filename}.xlsx"'
    return response


def build_export_response(*, export_format, filename, headers, rows, sheet_title="Report"):
    fmt = (export_format or "").strip().lower()
    if fmt == "csv":
        return export_csv_response(filename=filename, headers=headers, rows=rows)
    if fmt == "xlsx":
        return export_xlsx_response(
            filename=filename,
            headers=headers,
            rows=rows,
            sheet_title=sheet_title,
        )
    raise ValueError(f"Unsupported export format: {export_format}")
