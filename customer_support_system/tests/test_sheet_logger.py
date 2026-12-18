from openpyxl import load_workbook

from models import SHEET_HEADERS, ResolvedBy, Ticket
from sheet_logger import ExcelSheetLogger, sanitize_cell


def test_excel_creates_header_and_appends_rows(tmp_path):
    path = tmp_path / "log.xlsx"
    logger = ExcelSheetLogger(path)
    logger.append(Ticket("Q1", "A1", ResolvedBy.KNOWLEDGE_BASE, ["a.md"]))
    logger.append(Ticket("Q2", "A2", ResolvedBy.WEB_SEARCH, ["https://x.com"]))

    ws = load_workbook(path)["Support Log"]
    rows = list(ws.iter_rows(values_only=True))
    assert list(rows[0]) == SHEET_HEADERS
    assert len(rows) == 3
    assert rows[1][2] == "Q1" and rows[2][6] == ResolvedBy.WEB_SEARCH.value


def test_formula_injection_is_neutralised(tmp_path):
    path = tmp_path / "log.xlsx"
    ExcelSheetLogger(path).append(Ticket("=HYPERLINK(\"http://evil\")", "ok", ResolvedBy.NONE))
    cell = load_workbook(path)["Support Log"]["C2"]
    assert cell.data_type == "s" and cell.value.startswith("'=")


def test_sanitize_cell_leaves_normal_text():
    assert sanitize_cell("Where is my order?") == "Where is my order?"
    assert sanitize_cell("+1 555") == "'+1 555"
