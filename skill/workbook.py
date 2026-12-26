"""Verified static XLSX snapshot for the synthetic Receipt Desk exercise."""
from decimal import Decimal
from io import BytesIO
from math import ceil
from pathlib import Path
from unicodedata import east_asian_width

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter


UNITS = ("CNY", "USD", "USDC", "sats")
STATES = {
    "MATCH": ("金额相符", "09694F", "DBF4EB"),
    "REVIEW": ("人工复核", "8A4811", "FFF0D9"),
    "WAIT": ("等待跟进", "3D4BBA", "E9EEFF"),
    "CLOSED": ("已关闭", "515C73", "E9EDF3"),
}
SIGNALS = {"REVIEW": "审核中", "APPROVED": "已验收", "SENT": "声称已付",
           "DECLINED": "未通过", "UNCLEAR": "无法确定"}
NAVY, INK, MUTED, BLUE = "182847", "233451", "51627F", "3F4DCC"
WHITE, PALE = "FFFFFF", "F3F6FC"
DEMO = "虚构演示 · 不自动入账"


def _amount(minor, unit):
    if type(minor) is not int or abs(minor) >= 10**15:
        raise ValueError("Amount must be an integer with at most 15 digits")
    return minor if unit == "sats" else Decimal(minor).scaleb(-2)


def _cell(sheet, row, col, value, *, bg=WHITE, fg=INK, bold=False, size=10,
          align="left", span=1, unit=None):
    if span > 1:
        sheet.merge_cells(start_row=row, end_row=row, start_column=col, end_column=col + span - 1)
    cell = sheet.cell(row, col)
    if isinstance(value, str):
        if len(value) > 32767:
            raise ValueError("Text exceeds the Excel cell limit")
        cell.value = value
        # Force inline strings, including formulas, error references and copied messages.
        cell.data_type = "s"
        if value.lstrip().startswith(("=", "+", "-", "@")):
            cell.quotePrefix = True
    else:
        cell.value = value
    cell.font = Font(name="Microsoft YaHei", size=size, color=fg, bold=bold)
    cell.fill = PatternFill("solid", fgColor=bg)
    cell.alignment = Alignment(horizontal=align, vertical="center", wrap_text=isinstance(value, str),
                               indent=0 if align == "center" else 1)
    if unit:
        cell.number_format = "#,##0" if unit == "sats" else "#,##0.00"


def _sheet(book, title, widths, caption, accent):
    sheet = book.create_sheet(title)
    sheet.sheet_view.showGridLines = False
    sheet.sheet_view.zoomScale = 90
    sheet.sheet_properties.pageSetUpPr.fitToPage = True
    sheet.sheet_properties.tabColor = accent
    sheet.page_setup.orientation = "landscape"
    sheet.page_setup.paperSize = sheet.PAPERSIZE_A3
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    sheet.oddFooter.left.text = DEMO
    sheet.oddFooter.right.text = "&P / &N"
    for col, width in enumerate(widths, 1):
        sheet.column_dimensions[get_column_letter(col)].width = width
    _cell(sheet, 1, 1, "Receipt Desk    /    " + title, bg=NAVY, fg=WHITE, size=16,
          bold=True, span=len(widths))
    _cell(sheet, 2, 1, DEMO + "     ·     " + caption, bg="E9EEFF", fg="34458B",
          bold=True, span=len(widths))
    sheet.row_dimensions[1].height = 38
    sheet.row_dimensions[2].height = 28
    sheet.row_dimensions[3].height = 9
    return sheet


def _headers(sheet, headers, row=4):
    for col, title in enumerate(headers, 1):
        _cell(sheet, row, col, title, bg="34476B", fg=WHITE, bold=True)
    sheet.row_dimensions[row].height = 29


def _height(text, width):
    lines = sum(max(1, ceil(sum(2 if east_asian_width(c) in "WF" else 1 for c in part) / (width - 4)))
                for part in str(text or "").split("\n"))
    return min(405, max(33, lines * 17 + 10))


def _overview(book, report):
    rows = report["rows"]
    sheet = _sheet(book, "回款概览", [15, 15, 18, 18, 18, 15, 15, 15],
                   "金额相符仅代表样例对账通过。实际收款需人工查验。", BLUE)
    queue = [r for r in rows if r["state"] == "REVIEW"]
    counts = [("任务", len(rows)), ("通知", report["message_count"]),
              ("凭据源记录", report["source_count"]), ("重复记录", report["duplicates"])]
    for n, (label, count) in enumerate(counts):
        _cell(sheet, 4, n * 2 + 1, label, span=2, bg=PALE, fg=MUTED, bold=True)
        _cell(sheet, 5, n * 2 + 1, count, span=2, bg=PALE, fg=BLUE, bold=True, size=18)
    sheet.row_dimensions[4].height = 22
    sheet.row_dimensions[5].height = 32
    sheet.row_dimensions[6].height = 9
    _headers(sheet, ("币种", "任务数", "约定金额", "同币凭据", "相符金额", "相符笔数", "待复核数", "待跟进数"), 7)
    for i, unit in enumerate(UNITS, 8):
        group = [r for r in rows if r["unit"] == unit]
        sums = [sum(r[key] for r in group) for key in ("due", "evidence", "matched")]
        if sums[2] != report["totals"].get(unit, 0):
            raise ValueError(f"{unit} matched total differs from detail")
        states = [sum(r["state"] == code for r in group) for code in ("MATCH", "REVIEW", "WAIT")]
        for col, value in enumerate([unit, len(group), *sums, *states], 1):
            money = unit if 3 <= col <= 5 else None
            _cell(sheet, i, col, _amount(value, money) if money else value, unit=money,
                  align="left" if col == 1 else "right", bold=col in (1, 5),
                  fg="09694F" if col == 5 else INK,
                  bg="E6F7F1" if col == 5 else PALE if i % 2 == 0 else WHITE)
        sheet.row_dimensions[i].height = 29
    _cell(sheet, 12, 1, "各币种独立核对。sats 按整聪显示，其他币种显示两位小数。已关闭任务计入任务数。",
          span=8, fg=MUTED, size=9)
    sheet.row_dimensions[12].height = 26
    _cell(sheet, 13, 1, f"需要人工复核    /    {len(queue)} 项     ·     最多预览前 4 项，完整清单见「核对明细」",
          span=8, fg="8A4811", bg="FFF0D9", bold=True)
    sheet.row_dimensions[13].height = 30
    for i, r in enumerate(queue[:4], 14):
        for col, span, value in ((1, 1, r["job"]), (2, 2, r["title"]), (4, 5, r["action"])):
            _cell(sheet, i, col, value, span=span, fg=BLUE if col == 1 else INK,
                  bold=col == 1, bg=PALE if i % 2 == 0 else WHITE)
        sheet.row_dimensions[i].height = max(_height(r["title"], 33), _height(r["action"], 81))
    if not queue:
        _cell(sheet, 14, 1, "没有标记为人工复核的任务。", span=8, bg=PALE)
        sheet.row_dimensions[14].height = 28
    _cell(sheet, 19, 1, "复核顺序    01  筛选处理状态       02  按任务编号核对通知原文       03  对照独立凭据与币种",
          span=8, bg=NAVY, fg=WHITE, bold=True)
    sheet.row_dimensions[19].height = 30
    _cell(sheet, 20, 1, "本表是运行时快照。修改或筛选明细不会改写概览。重新计算时请用相同输入重跑。",
          span=8, fg=MUTED, size=9)
    sheet.row_dimensions[20].height = 24
    sheet.page_setup.fitToHeight = 1


def _tables(book, rows):
    specs = [
        ("核对明细", "筛选处理状态，按任务编号查找原始通知。金额均按本行币种列示。", "08775D",
         (15, 23, 12, 16, 16, 16, 16, 36, 42, 21, 16, 16),
         ("任务编号", "任务", "币种", "约定金额", "同币凭据", "相符金额", "处理状态", "下一步", "核对依据", "凭据编号", "通知判断", "状态代码")),
        ("通知证据", "通知判断来自本地模型。核对原文语境后，再检查独立凭据。", "B0702B",
         (15, 23, 16, 32, 59, 21, 17),
         ("任务编号", "任务", "通知判断", "原文摘录", "完整通知", "凭据编号", "判断代码")),
    ]
    for title, caption, accent, widths, headers in specs:
        sheet = _sheet(book, title, widths, caption, accent)
        _headers(sheet, headers)
        sheet.auto_filter.ref = f"A4:{get_column_letter(len(headers))}{len(rows) + 4}"
        sheet.freeze_panes = "C5"
        sheet.print_title_rows = "1:4"
        details = title == "核对明细"
        for i, r in enumerate(rows, 5):
            state, ink, tint = STATES[r["state"]]
            signal = SIGNALS[r["signal"]]
            refs = "、".join(r["refs"]) or "—"
            values = ([r["job"], r["title"], r["unit"], r["due"], r["evidence"], r["matched"],
                       state, r["action"], r["reason"], refs, signal, r["state"]] if details else
                      [r["job"], r["title"], signal, r["quote"] or "—", r["text"], refs, r["signal"]])
            for col, value in enumerate(values, 1):
                amount = r["unit"] if details and col in (4, 5, 6) else None
                badge = details and col == 7
                _cell(sheet, i, col, _amount(value, amount) if amount else value, unit=amount,
                      bg=tint if badge else PALE if i % 2 else WHITE,
                      fg=ink if badge else BLUE if col == 1 else INK,
                      bold=badge or col == 1 or (details and col == 6),
                      align="right" if amount else "center" if badge else "left")
            sheet.row_dimensions[i].height = max(_height(v, w) for v, w in zip(values, widths))


def write_book(path, report):
    """Write the static comparison and verify the serialized workbook before delivery."""
    rows = report["rows"]
    if not rows or any(r["unit"] not in UNITS for r in rows) or set(report["totals"]) - set(UNITS):
        raise ValueError("Expected nonempty rows in supported currencies")
    book = Workbook()
    book.remove(book.active)
    book.properties.creator = "Receipt Desk"
    book.properties.title = "回款核对 · 虚构演示"
    _overview(book, report)
    _tables(book, rows)
    stream = BytesIO()
    book.save(stream)
    stream.seek(0)
    saved = load_workbook(stream)
    try:
        if any(cell.data_type == "f" or cell.hyperlink for sheet in saved for row in sheet for cell in row):
            raise ValueError("Unexpected formula or hyperlink in static snapshot")
        for i, row in enumerate(rows, 5):
            unit = row["unit"]
            for col, field in (("D", "due"), ("E", "evidence"), ("F", "matched")):
                if Decimal(str(saved["核对明细"][f"{col}{i}"].value)) != _amount(row[field], unit):
                    raise ValueError("Serialized amount differs from the input")
        for i, unit in enumerate(UNITS, 8):
            if Decimal(str(saved["回款概览"][f"E{i}"].value)) != _amount(report["totals"].get(unit, 0), unit):
                raise ValueError("Serialized currency total differs from the input")
    finally:
        saved.close()
    Path(path).write_bytes(stream.getvalue())
