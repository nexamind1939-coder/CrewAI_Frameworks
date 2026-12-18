"""Agent 3's storage layer: append support tickets to Excel or Google Sheets.

Both backends share one interface, so the agent and pipeline do not care which
one is configured (SHEET_BACKEND=excel | google).
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from models import SHEET_HEADERS, Ticket

# Spreadsheet apps execute cells that start with these characters as formulas.
# Customer text is untrusted, so neutralise it (CSV/formula injection).
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


class SheetLogError(RuntimeError):
    pass


def sanitize_cell(value: str) -> str:
    return "'" + value if value.startswith(_FORMULA_PREFIXES) else value


class SheetLogger(Protocol):
    @property
    def location(self) -> str: ...

    def append(self, ticket: Ticket) -> None: ...


class ExcelSheetLogger:
    def __init__(self, path: Path, sheet_name: str = "Support Log") -> None:
        self.path = path
        self.sheet_name = sheet_name

    @property
    def location(self) -> str:
        return str(self.path)

    def append(self, ticket: Ticket) -> None:
        from openpyxl import Workbook, load_workbook
        from openpyxl.styles import Font, PatternFill

        if self.path.exists():
            wb = load_workbook(self.path)
            ws = wb[self.sheet_name] if self.sheet_name in wb.sheetnames else wb.create_sheet(
                self.sheet_name
            )
        else:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            wb = Workbook()
            ws = wb.active
            ws.title = self.sheet_name

        if ws["A1"].value is None:  # new/empty sheet: write header into row 1
            for col, header in enumerate(SHEET_HEADERS, start=1):
                cell = ws.cell(row=1, column=col, value=header)
                cell.font = Font(bold=True, color="FFFFFF")
                cell.fill = PatternFill("solid", fgColor="305496")
            widths = [24, 20, 45, 22, 10, 70, 32, 20, 40]
            for col, width in zip("ABCDEFGHI", widths):
                ws.column_dimensions[col].width = width
            ws.freeze_panes = "A2"

        ws.append([sanitize_cell(v) for v in ticket.to_row()])
        try:
            wb.save(self.path)
        except PermissionError as exc:
            raise SheetLogError(
                f"Cannot write {self.path}. Close it in Excel and try again."
            ) from exc


class GoogleSheetLogger:
    def __init__(self, sheet_id: str, credentials_file: Path, worksheet: str) -> None:
        self.sheet_id = sheet_id
        self.credentials_file = credentials_file
        self.worksheet_name = worksheet
        self._ws = None

    @property
    def location(self) -> str:
        return f"Google Sheet {self.sheet_id} / {self.worksheet_name}"

    def _worksheet(self):
        if self._ws is None:
            import gspread

            client = gspread.service_account(filename=str(self.credentials_file))
            spreadsheet = client.open_by_key(self.sheet_id)
            try:
                self._ws = spreadsheet.worksheet(self.worksheet_name)
            except gspread.WorksheetNotFound:
                self._ws = spreadsheet.add_worksheet(
                    self.worksheet_name, rows=1000, cols=len(SHEET_HEADERS)
                )
            if not self._ws.row_values(1):
                self._ws.append_row(SHEET_HEADERS, value_input_option="RAW")
        return self._ws

    def append(self, ticket: Ticket) -> None:
        try:
            # RAW stops Google Sheets from evaluating customer text as formulas.
            self._worksheet().append_row(ticket.to_row(), value_input_option="RAW")
        except Exception as exc:  # gspread raises several unrelated error types
            raise SheetLogError(f"Google Sheets write failed: {exc}") from exc


def create_sheet_logger(settings) -> SheetLogger:
    if settings.sheet_backend == "google":
        return GoogleSheetLogger(
            settings.google_sheet_id, settings.google_credentials_file, settings.google_worksheet
        )
    return ExcelSheetLogger(settings.excel_path)
