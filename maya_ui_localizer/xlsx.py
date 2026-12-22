# -*- coding: utf-8 -*-
"""Dependency-free XLSX writer/reader (enough for the offline translation worksheet)."""
from __future__ import print_function

import os
import re
import zipfile
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape as _xml_escape, quoteattr

NS_MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
NS_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def _attr(value):
    return quoteattr(_safe_text(value))


def _safe_text(value):
    if value is None:
        return u""
    if not isinstance(value, str):
        try:
            value = str(value)
        except Exception:
            value = u""
    # XML 1.0 illegal control chars
    value = re.sub(u"[\x00-\x08\x0b\x0c\x0e-\x1f]", u"", value)
    if len(value) > 32000:
        value = value[:32000]
    return value


def col_letter(index):
    """1-based column index -> A, B, ... AA."""
    letters = []
    n = int(index)
    while n > 0:
        n, rem = divmod(n - 1, 26)
        letters.append(chr(65 + rem))
    return "".join(reversed(letters))


def col_index(ref):
    letters = re.match(r"([A-Za-z]+)", ref or "")
    if not letters:
        return 1
    n = 0
    for ch in letters.group(1).upper():
        n = n * 26 + (ord(ch) - 64)
    return n


def _cell_xml(ref, value, style=0):
    text = _safe_text(value)
    preserve = ' xml:space="preserve"' if (text != text.strip() or "  " in text or "\n" in text) else ""
    style_attr = ' s="%d"' % style if style else ""
    return '<c r="%s" t="inlineStr"%s><is><t%s>%s</t></is></c>' % (
        ref, style_attr, preserve, _xml_escape(text)
    )


def _sheet_xml(headers, rows, highlight_rows=None, widths=None, sheet_name="Sheet1"):
    highlight_rows = set(highlight_rows or [])
    all_rows = [list(headers)] + [list(r) for r in rows]
    ncols = max([len(r) for r in all_rows] + [1])
    nrows = len(all_rows)
    out = []
    out.append('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>')
    out.append('<worksheet xmlns="%s" xmlns:r="%s">' % (NS_MAIN, NS_REL))
    out.append('<dimension ref="A1:%s%d"/>' % (col_letter(ncols), nrows))
    out.append('<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>')
    out.append('<sheetFormatPr defaultRowHeight="15"/>')
    if widths:
        out.append("<cols>")
        for i, w in enumerate(widths[:ncols], 1):
            out.append('<col min="%d" max="%d" width="%s" customWidth="1"/>' % (i, i, w))
        out.append("</cols>")
    out.append("<sheetData>")
    for r_idx, row in enumerate(all_rows, 1):
        if r_idx == 1:
            style = 1
            height = '<row r="1" ht="24" customHeight="1">'
        else:
            style = 2 if (r_idx - 2) in highlight_rows else 0
            height = '<row r="%d">' % r_idx
        cells = []
        for c_idx in range(ncols):
            val = row[c_idx] if c_idx < len(row) else ""
            cells.append(_cell_xml("%s%d" % (col_letter(c_idx + 1), r_idx), val, style))
        out.append(height + "".join(cells) + "</row>")
    out.append("</sheetData>")
    out.append('<autoFilter ref="A1:%s%d"/>' % (col_letter(ncols), nrows))
    out.append('</worksheet>')
    return "".join(out)


def write_xlsx(path, headers, rows, highlight_rows=None, widths=None, sheet_name=u"待翻译"):
    """Write a single-sheet XLSX file. Rows may be lists or tuples."""
    parent = os.path.dirname(os.path.abspath(path))
    if parent and not os.path.isdir(parent):
        os.makedirs(parent)
    sheet_xml = _sheet_xml(headers, rows, highlight_rows=highlight_rows, widths=widths, sheet_name=sheet_name)
    safe_sheet = _xml_escape(_safe_text(sheet_name))
    content_types = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>
</Types>'''
    rels = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
</Relationships>'''
    workbook = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<workbook xmlns="%s" xmlns:r="%s"><sheets><sheet name="%s" sheetId="1" r:id="rId1"/></sheets></workbook>''' % (NS_MAIN, NS_REL, safe_sheet)
    wb_rels = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
</Relationships>'''
    styles = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="%s">
<fonts count="2">
<font><sz val="10"/><name val="Microsoft YaHei"/><color rgb="FF1F2937"/></font>
<font><b/><sz val="10"/><name val="Microsoft YaHei"/><color rgb="FFFFFFFF"/></font>
</fonts>
<fills count="4">
<fill><patternFill patternType="none"/></fill>
<fill><patternFill patternType="gray125"/></fill>
<fill><patternFill patternType="solid"><fgColor rgb="FF1F4E79"/><bgColor indexed="64"/></patternFill></fill>
<fill><patternFill patternType="solid"><fgColor rgb="FFFFF2CC"/><bgColor indexed="64"/></patternFill></fill>
</fills>
<borders count="2">
<border><left/><right/><top/><bottom/><diagonal/></border>
<border><left style="thin"><color rgb="FFD0D7DE"/></left><right style="thin"><color rgb="FFD0D7DE"/></right><top style="thin"><color rgb="FFD0D7DE"/></top><bottom style="thin"><color rgb="FFD0D7DE"/></bottom><diagonal/></border>
</borders>
<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
<cellXfs count="3">
<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf>
<xf numFmtId="0" fontId="1" fillId="2" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>
<xf numFmtId="0" fontId="0" fillId="3" borderId="1" xfId="0" applyFill="1" applyBorder="1" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf>
</cellXfs>
<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>
</styleSheet>''' % NS_MAIN
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("xl/workbook.xml", workbook)
        zf.writestr("xl/_rels/workbook.xml.rels", wb_rels)
        zf.writestr("xl/styles.xml", styles)
        zf.writestr("xl/worksheets/sheet1.xml", sheet_xml.encode("utf-8"))
    return path


def _strip_ns(tag):
    return tag.split("}", 1)[-1] if "}" in tag else tag


def read_xlsx(path):
    """Read the first worksheet of an XLSX file into a list of string rows."""
    with zipfile.ZipFile(path, "r") as zf:
        names = set(zf.namelist())
        shared = []
        if "xl/sharedStrings.xml" in names:
            root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in root:
                if _strip_ns(si.tag) != "si":
                    continue
                shared.append("".join(t.text or "" for t in si.iter() if _strip_ns(t.tag) == "t"))
        sheet_name = "xl/worksheets/sheet1.xml"
        try:
            wb = ET.fromstring(zf.read("xl/workbook.xml"))
            rid = None
            for el in wb.iter():
                if _strip_ns(el.tag) == "sheet":
                    for k, v in el.attrib.items():
                        if k.endswith("}id") or k == "r:id":
                            rid = v
                            break
                    if rid:
                        break
            if rid and "xl/_rels/workbook.xml.rels" in names:
                rels = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
                for rel in rels:
                    if rel.attrib.get("Id") == rid:
                        target = rel.attrib.get("Target", "")
                        if target.startswith("/"):
                            sheet_name = target.lstrip("/")
                        else:
                            sheet_name = "xl/" + target.lstrip("./")
                        break
            if sheet_name not in names:
                candidates = sorted(n for n in names if n.startswith("xl/worksheets/") and n.endswith(".xml"))
                if candidates:
                    sheet_name = candidates[0]
        except Exception:
            pass
        root = ET.fromstring(zf.read(sheet_name))
    rows = []
    for row_el in root.iter():
        if _strip_ns(row_el.tag) != "row":
            continue
        cells = {}
        max_col = 0
        for c in row_el:
            if _strip_ns(c.tag) != "c":
                continue
            ref = c.attrib.get("r", "")
            ci = col_index(ref) if ref else max_col + 1
            ctype = c.attrib.get("t", "")
            val = ""
            if ctype == "inlineStr":
                val = "".join(t.text or "" for t in c.iter() if _strip_ns(t.tag) == "t")
            else:
                v = None
                for child in c:
                    if _strip_ns(child.tag) == "v":
                        v = child.text or ""
                        break
                if ctype == "s":
                    try:
                        val = shared[int(v)] if v is not None else ""
                    except Exception:
                        val = ""
                elif ctype == "b":
                    val = "TRUE" if v == "1" else "FALSE"
                else:
                    val = v or ""
            cells[ci] = val
            if ci > max_col:
                max_col = ci
        if max_col:
            rows.append([cells.get(i, "") for i in range(1, max_col + 1)])
        else:
            rows.append([])
    return rows