"""Compact workshop exchange formats."""

import csv
from dataclasses import asdict
from html import escape
from io import StringIO
from pathlib import Path
from tempfile import NamedTemporaryFile


def cell(value):
    if value is None:
        return ""
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    if isinstance(value, (tuple, list)):
        return " · ".join(str(item) for item in value)
    if isinstance(value, float):
        return f"{value:.5g}"
    return value


def csv_text(keys, records):
    stream = StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(keys)
    for record in records:
        row = record if isinstance(record, dict) else asdict(record)
        writer.writerow([cell(row.get(key)) for key in keys])
    return stream.getvalue()


def replace_text(path, body):
    target = Path(path)
    temporary = None
    try:
        with NamedTemporaryFile("w", dir=target.parent, delete=False, encoding="utf-8", newline="") as stream:
            temporary = Path(stream.name)
            stream.write(body)
        temporary.replace(target)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def html_table(headers, records):
    def tr(tag, content):
        clean = (f"<{tag}>{escape(str(cell(value)))}</{tag}>" for value in content)
        return "<tr>" + "".join(clean) + "</tr>"

    return ("<table><thead>" + tr("th", headers) + "</thead><tbody>" +
            "".join(tr("td", row) for row in records) + "</tbody></table>")


def report_html(heading, project, content):
    return ("<!doctype html><html lang='en'><meta charset='utf-8'><title>" + escape(heading) +
            "</title><style>body{font:11pt system-ui;color:#203738;margin:15mm;max-width:80rem}"
            "h1{font-size:23pt;margin-bottom:.25em}h2{font-size:15pt}"
            "table{width:100%;border-collapse:collapse;margin-bottom:1em}"
            "td,th{padding:.35em;border:1px solid #9db0a7;text-align:left}"
            "thead{display:table-header-group;background:#e4ede5}tr{break-inside:avoid}"
            "footer{border-top:1px solid #a5b8ad;color:#4b655d;margin-top:1em;padding:.4em}"
            "@media print{body{margin:0}}</style><h1>" + escape(heading) + "</h1><p>" +
            escape(project) + "</p>" + content + "<footer>GlyphSplice workshop</footer></html>\n")
