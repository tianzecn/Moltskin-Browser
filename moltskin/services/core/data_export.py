"""Zero-dependency structured data exporters for Agent results (XLSX / CSV / JSON / Markdown)."""

from __future__ import annotations

import csv
import io
import json
import re
import zipfile
from typing import Any
from xml.sax.saxutils import escape as xml_escape


def _safe_filename(title: str, ext: str) -> str:
    clean = re.sub(r'[\\/:*?"<>|\r\n]+', "_", (title or "moltskin-data").strip())
    clean = re.sub(r"\s+", "_", clean).strip("._") or "moltskin-data"
    return f"{clean[:64]}.{ext}"


def _normalize_rows(rows: list[Any] | None, raw: Any) -> list[dict[str, Any]]:
    if isinstance(rows, list) and rows:
        out: list[dict[str, Any]] = []
        for item in rows:
            if isinstance(item, dict):
                out.append(item)
            else:
                out.append({"value": item})
        if out:
            return out
    if isinstance(raw, list) and raw:
        return [x if isinstance(x, dict) else {"value": x} for x in raw]
    if isinstance(raw, dict):
        if isinstance(raw.get("items"), list) and raw["items"]:
            return [x if isinstance(x, dict) else {"value": x} for x in raw["items"]]
        return [raw]
    return []


def _collect_columns(rows: list[dict[str, Any]]) -> list[str]:
    cols: list[str] = []
    seen: set[str] = set()
    for r in rows:
        for k in r.keys():
            ks = str(k)
            if ks not in seen:
                seen.add(ks)
                cols.append(ks)
    return cols


def _cell_text(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, (dict, list)):
        return json.dumps(val, ensure_ascii=False)
    return str(val)


def _col_letter(idx_1based: int) -> str:
    chars: list[str] = []
    n = idx_1based
    while n > 0:
        n, rem = divmod(n - 1, 26)
        chars.append(chr(65 + rem))
    return "".join(reversed(chars))


def _strip_xml_illegal(text: str) -> str:
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text)


def _build_xlsx(rows: list[dict[str, Any]], sheet_name: str = "Data") -> bytes:
    """Build a valid OOXML .xlsx workbook with bold header, frozen top row, and auto column widths."""
    cols = _collect_columns(rows) or ["value"]
    safe_sheet = re.sub(r'[\[\]:*?/\\]', "_", (sheet_name or "Data").strip())[:31] or "Data"

    # Estimate column widths (count wide CJK chars as 2)
    widths: list[float] = []
    for col in cols:
        max_len = sum(2 if ord(ch) > 127 else 1 for ch in col)
        for r in rows[:200]:
            txt = _cell_text(r.get(col))[:120]
            ln = sum(2 if ord(ch) > 127 else 1 for ch in txt)
            if ln > max_len:
                max_len = ln
        widths.append(min(48.0, max(12.0, max_len + 3.0)))

    cols_xml = "".join(
        f'<col min="{i}" max="{i}" width="{w:.1f}" customWidth="1"/>'
        for i, w in enumerate(widths, start=1)
    )

    row_xml_parts: list[str] = []
    # Header row (row 1, bold + soft fill style index 1)
    hdr_cells = "".join(
        f'<c r="{_col_letter(ci)}1" t="inlineStr" s="1"><is><t>{xml_escape(_strip_xml_illegal(col))}</t></is></c>'
        for ci, col in enumerate(cols, start=1)
    )
    row_xml_parts.append(f'<row r="1" ht="22" customHeight="1">{hdr_cells}</row>')

    for ri, r in enumerate(rows, start=2):
        cells: list[str] = []
        for ci, col in enumerate(cols, start=1):
            val = r.get(col)
            ref = f"{_col_letter(ci)}{ri}"
            if isinstance(val, bool):
                cells.append(f'<c r="{ref}" t="inlineStr"><is><t>{"true" if val else "false"}</t></is></c>')
            elif isinstance(val, (int, float)) and val == val:  # exclude NaN
                cells.append(f'<c r="{ref}" t="n"><v>{val}</v></c>')
            else:
                txt = xml_escape(_strip_xml_illegal(_cell_text(val)))
                cells.append(f'<c r="{ref}" t="inlineStr"><is><t xml:space="preserve">{txt}</t></is></c>')
        row_xml_parts.append(f'<row r="{ri}">{"".join(cells)}</row>')

    sheet_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<sheetViews><sheetView workbookViewId="0">'
        '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>'
        "</sheetView></sheetViews>"
        f"<cols>{cols_xml}</cols>"
        f'<sheetData>{"".join(row_xml_parts)}</sheetData>'
        "</worksheet>"
    )

    styles_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<fonts count="2">'
        '<font><sz val="11"/><name val="Arial"/></font>'
        '<font><b/><sz val="11"/><color rgb="FF0F172A"/><name val="Arial"/></font>'
        "</fonts>"
        '<fills count="3">'
        '<fill><patternFill patternType="none"/></fill>'
        '<fill><patternFill patternType="gray125"/></fill>'
        '<fill><patternFill patternType="solid"><fgColor rgb="FFF1F5F9"/><bgColor indexed="64"/></patternFill></fill>'
        "</fills>"
        '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
        '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
        '<cellXfs count="2">'
        '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
        '<xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1"/>'
        "</cellXfs>"
        "</styleSheet>"
    )

    workbook_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f'<sheets><sheet name="{xml_escape(safe_sheet)}" sheetId="1" r:id="rId1"/></sheets>'
        "</workbook>"
    )

    wb_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
        "</Relationships>"
    )

    root_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
        "</Relationships>"
    )

    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
        "</Types>"
    )

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", root_rels)
        zf.writestr("xl/workbook.xml", workbook_xml)
        zf.writestr("xl/_rels/workbook.xml.rels", wb_rels)
        zf.writestr("xl/styles.xml", styles_xml)
        zf.writestr("xl/worksheets/sheet1.xml", sheet_xml)
    return buf.getvalue()


def export_dataset(
    fmt: str,
    *,
    title: str = "moltskin-data",
    rows: list[Any] | None = None,
    raw: Any = None,
    summary: str = "",
) -> tuple[bytes, str, str]:
    """Export rows/raw payload to xlsx, csv, json, or md. Returns (bytes, mime_type, filename)."""
    kind = (fmt or "json").strip().lower()
    if kind not in ("xlsx", "csv", "json", "md"):
        raise ValueError("不支持的导出格式，仅支持 xlsx / csv / json / md")

    norm_rows = _normalize_rows(rows, raw)

    if kind == "json":
        payload = raw if raw is not None else norm_rows
        data = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        return data, "application/json; charset=utf-8", _safe_filename(title, "json")

    if kind == "csv":
        cols = _collect_columns(norm_rows)
        sio = io.StringIO()
        writer = csv.writer(sio)
        if cols:
            writer.writerow(cols)
            for r in norm_rows:
                writer.writerow([_cell_text(r.get(c)) for c in cols])
        return ("\ufeff" + sio.getvalue()).encode("utf-8"), "text/csv; charset=utf-8", _safe_filename(title, "csv")

    if kind == "md":
        cols = _collect_columns(norm_rows)
        lines = [f"# {title or 'Moltskin 数据报告'}", ""]
        if summary:
            lines.extend([summary.strip(), ""])
        if cols and norm_rows:
            esc_md = lambda s: _cell_text(s).replace("|", "\\|").replace("\n", " ")  # noqa: E731
            lines.append("| " + " | ".join(esc_md(c) for c in cols) + " |")
            lines.append("| " + " | ".join("---" for _ in cols) + " |")
            for r in norm_rows:
                lines.append("| " + " | ".join(esc_md(r.get(c)) for c in cols) + " |")
        else:
            lines.append("```json")
            lines.append(json.dumps(raw if raw is not None else norm_rows, ensure_ascii=False, indent=2))
            lines.append("```")
        return "\n".join(lines).encode("utf-8"), "text/markdown; charset=utf-8", _safe_filename(title, "md")

    # xlsx
    blob = _build_xlsx(norm_rows, sheet_name=title or "Data")
    return (
        blob,
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        _safe_filename(title, "xlsx"),
    )
