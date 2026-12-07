"""Human-readable workshop records for fit, coverage and handoff."""

from collections import Counter
from html import escape

from glyphsplice.proofing.exports import html_table, report_html
from glyphsplice.proofing.specimens import tile_readings
from .audit import inspect
from .coverage import specimen


def review_summary(project, case, sheet):
    outcomes = Counter(note.state for note in case.notes)
    whole = Counter(issue.code for issue in inspect(project))
    rows = list(tile_readings(sheet))
    proof = specimen(project, sheet.tiles[0].proof.weight, case.proof.body)
    chars = [(row.codepoint, row.value, row.glyph, len(row.occur), row.problem)
             for row in proof["characters"]]
    sections = [
        "<h2>Decision states</h2>", html_table(("State", "Observations"), sorted(outcomes.items())),
        "<h2>Printed sizes</h2>", html_table(("Tile", "Weight", "Pt", "Unresolved", "Slots"),
             [(r["label"], f"{r['weight']:.0%}", r["actual_points"], r["unavailable"], r["placements"]) for r in rows]),
        "<h2>Master checks</h2>", html_table(("Finding", "Count"), sorted(whole.items())),
        "<h2>Character coverage in first tile</h2>",
        html_table(("Code point", "Character", "Glyph", "Occurrences", "Problem"), chars),
        "<h2>Observations</h2>",
        html_table(("ID", "Type", "Glyph", "Weight", "Status", "Evidence", "Reviewer", "Checked at"),
                   [(n.id, n.kind, n.glyph, f"{n.weight:.0%}", n.state, n.remark, n.reviewer, n.checked)
                    for n in case.notes]),
        "<p>" + escape(f"Two source masters: {project.masters[0]} and {project.masters[1]}.") + "</p>",
    ]
    return report_html(case.caption, project.name, "".join(sections))
