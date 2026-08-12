#!/usr/bin/env python3
"""
Issue Tracker TUI — feature tracker dashboard.

Exact copy of the willhaben-plus issue_tui.py so the tool stays familiar
across projects. Interactive terminal dashboard for browsing open bugs,
feature requests, needs-input items, and feedback.

Usage:
    python3 scripts/tools/issue_tui.py          # open items only (default)
    python3 scripts/tools/issue_tui.py --all    # all items
    python3 scripts/tools/issue_tui.py --bugs   # bugs only
    python3 scripts/tools/issue_tui.py --feats  # features only

Keybindings:
    j/k or ↑/↓        — navigate
    q                  — quit
    Enter              — show full details
    a                  — toggle show all / open only
    r / u              — refresh all data
    b                  — bugs panel focus
    f                  — features panel focus
    i                  — needs input panel focus
    p                  — feedback panel focus
    g / G              — top / bottom
"""

from __future__ import annotations

import argparse
import os
import select
import sys
import termios
import tty
from pathlib import Path
from typing import Optional

from rich.segment import Segment, Segments
from rich.style import Style

from rich import box
from rich.console import Console, Group
from rich.live import Live
from rich.markdown import Markdown
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

REPO_ROOT = Path(__file__).resolve().parent.parent.parent

BUGS_INDEX = REPO_ROOT / ".opencode" / "bugs" / ".index.md"
FEATURES_INDEX = REPO_ROOT / ".opencode" / "features" / ".index.md"
BUGS_DIR = REPO_ROOT / ".opencode" / "bugs"
FEATURES_DIR = REPO_ROOT / ".opencode" / "features"
NEEDS_INPUT_PATH = REPO_ROOT / ".opencode" / "needs_input.json"

# ── feedback database paths ───────────────────────────────────────────────────
# No feedback system exists yet in this repo; the paths are kept so the tool
# is identical to willhaben-plus and lights up when feedback lands.
STAGING_DB = REPO_ROOT.parent / "job_curator-staging" / "data" / "feedback.db"
DEV_DB = REPO_ROOT / "data" / "feedback.db"
FALLBACK_FILE = REPO_ROOT / "data" / "feedback_fallback.json"

# ── colour mapping ──────────────────────────────────────────────────────────

SEVERITY_COLORS = {
    "critical": "bold red",
    "high": "bold yellow",
    "medium": "bold blue",
    "low": "green",
}

STATUS_BUG_COLORS = {
    "open": "bold red",
    "in-progress": "bold yellow",
    "fixed": "green",
    "fixed-by-feature": "green",
    "wontfix": "bright_black",
    "duplicate": "bright_black",
}

STATUS_FEAT_COLORS = {
    "proposed": "bold yellow",
    "in-progress": "bold blue",
    "implemented": "green",
    "deferred": "bright_black",
    "rejected": "bold red",
}

PRIORITY_COLORS = {
    "critical": "bold red",
    "high": "bold yellow",
    "medium": "bold blue",
    "low": "green",
}


def color_status(status: str, kind: str = "bug") -> Text:
    colors = STATUS_BUG_COLORS if kind == "bug" else STATUS_FEAT_COLORS
    c = colors.get(status.lower(), "")
    return Text(status, style=c)


def color_severity(s: str) -> Text:
    c = SEVERITY_COLORS.get(s.lower(), "")
    return Text(s, style=c)


def color_priority(p: str) -> Text:
    c = PRIORITY_COLORS.get(p.lower(), "")
    return Text(p, style=c)


# ── markdown table parser ────────────────────────────────────────────────────

def parse_md_table(filepath: Path) -> list[dict[str, str]]:
    """Parse a markdown table from .index.md into a list of row dicts."""
    text = filepath.read_text(encoding="utf-8")
    lines = [line.strip() for line in text.splitlines() if line.strip()]

    # find the first table line
    table_start = None
    for i, line in enumerate(lines):
        if line.startswith("|") and line.endswith("|") and "---" not in line:
            # count pipes to determine columns
            if lines[i + 1].startswith("|") and "---" in lines[i + 1]:
                table_start = i
                break

    if table_start is None:
        return []

    header_line = lines[table_start]
    headers = [h.strip() for h in header_line.strip("|").split("|")]

    rows: list[dict[str, str]] = []
    for line in lines[table_start + 2:]:  # skip header + separator
        if not line.startswith("|"):
            continue  # skip comments, blank lines between rows
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) != len(headers):
            continue
        row = {}
        for h, c in zip(headers, cells):
            row[h.lower()] = c
        rows.append(row)

    return rows


def find_detail_file(directory: Path, number: str) -> Optional[Path]:
    """Find the markdown file for a given issue number."""
    # Try zero-padded (3 digits)
    padded = number.zfill(3)
    pattern = f"{padded}-*.md"
    matches = list(directory.glob(pattern))
    if matches:
        return matches[0]
    # Try bare number
    bare = directory / f"{padded}.md"
    if bare.exists():
        return bare
    return None


def read_detail(path: Path) -> str:
    """Read a detail markdown file and return its content."""
    return path.read_text(encoding="utf-8")


# ── sorting ──────────────────────────────────────────────────────────────────

_SEV_RANK = {"critical": 0, "high": 1, "medium": 2, "low": 3}
_PRI_RANK = {"critical": 0, "high": 1, "medium": 2, "low": 3}
_BUG_STATUS_RANK = {"open": 0, "in-progress": 1, "fixed": 2, "fixed-by-feature": 2, "resolved": 2, "wontfix": 3, "duplicate": 3}
_FEAT_STATUS_RANK = {"in-progress": 0, "proposed": 1, "implemented": 2, "deferred": 3, "rejected": 4}


def _bug_sort_key(b: dict) -> tuple:
    """Sort bugs: open first → critical first → oldest number first."""
    return (
        _BUG_STATUS_RANK.get(b.get("status", "").lower(), 99),
        _SEV_RANK.get(b.get("severity", "").lower(), 99),
        int(b.get("#", 0)),
    )


def _feat_sort_key(f: dict) -> tuple:
    """Sort features: in-progress first → critical first → oldest number first."""
    return (
        _FEAT_STATUS_RANK.get(f.get("status", "").lower(), 99),
        _PRI_RANK.get(f.get("priority", "").lower(), 99),
        int(f.get("#", 0)),
    )


# ── data loading ─────────────────────────────────────────────────────────────

def load_data(show_all: bool = False) -> tuple[list[dict], list[dict]]:
    """Load and filter bugs and features from index files."""
    bugs = parse_md_table(BUGS_INDEX)
    features = parse_md_table(FEATURES_INDEX)

    if not show_all:
        bugs = [b for b in bugs if b.get("status", "").lower() in ("open", "in-progress")]
        features = [f for f in features if f.get("status", "").lower() in ("proposed", "in-progress", "partially implemented")]

    # Load body content from detail .md files for full-text search
    for row in bugs + features:
        row.setdefault("short title", row.get("title", ""))
        num = row.get("#", "")
        directory = BUGS_DIR if row in bugs else FEATURES_DIR
        detail_path = find_detail_file(directory, num)
        if detail_path:
            row["body"] = detail_path.read_text(encoding="utf-8", errors="ignore")
        else:
            row["body"] = ""

    bugs.sort(key=_bug_sort_key)
    features.sort(key=_feat_sort_key)

    return bugs, features


# ── rendering ────────────────────────────────────────────────────────────────

def load_needs_input() -> list[dict]:
    """Load needs_input.json items."""
    if not NEEDS_INPUT_PATH.exists():
        return []
    try:
        import json
        return json.loads(NEEDS_INPUT_PATH.read_text(encoding="utf-8"))
    except Exception:
        return []


def load_feedback(show_all: bool = False) -> list[dict]:
    """Load user feedback from staging DB + dev DB + fallback file.

    Args:
        show_all: If True, includes processed entries too.

    Returns list of dicts with keys: id, title, description, category,
    created_at, processed, source (label for which DB/file).
    """
    import sqlite3
    results = []

    # Try staging DB first (primary), then dev DB
    for path, label in [(STAGING_DB, "STAGING"), (DEV_DB, "DEV")]:
        if not path.exists():
            continue
        try:
            conn = sqlite3.connect(str(path))
            conn.row_factory = sqlite3.Row
            where = "" if show_all else "WHERE processed = 0"
            rows = conn.execute(
                f"SELECT id, title, description, category, created_at, processed "
                f"FROM feedback {where} ORDER BY created_at DESC"
            ).fetchall()
            for r in rows:
                results.append({
                    "id": str(r["id"]),
                    "title": r["title"],
                    "description": r["description"],
                    "category": r["category"],
                    "created_at": r["created_at"],
                    "processed": r["processed"],
                    "source": label,
                })
            conn.close()
        except Exception:
            pass

    # Try fallback file (all entries are unprocessed by nature)
    if not show_all and FALLBACK_FILE.exists():
        try:
            import json
            entries = json.loads(FALLBACK_FILE.read_text(encoding="utf-8"))
            for i, entry in enumerate(entries):
                results.append({
                    "id": f"FALLBACK-{i}",
                    "title": entry.get("title", "(no title)"),
                    "description": entry.get("description", ""),
                    "category": entry.get("category", "general"),
                    "created_at": entry.get("created_at", ""),
                    "processed": 0,
                    "source": "FALLBACK",
                })
        except Exception:
            pass

    return results


def render_needs_panel(
    items: list[dict],
    max_width: int,
    max_rows: int = 3,
    selected_idx: int = -1,
    focused: bool = False,
) -> Panel:
    """Render a compact panel showing items needing human input."""
    title_str = f" Needs Input ({len(items)}) "

    if not items:
        return Panel(
            Text("No blocked items — good to go", style="italic bright_black"),
            title=title_str, border_style="dim", padding=(0, 1), box=box.ROUNDED,
        )

    # Viewport window (same pattern as render_compact_table)
    total = len(items)
    if total > max_rows:
        # 1. Decide how many indicators we can fit
        show_top = selected_idx > 0
        show_bot = selected_idx < total - 1
        if max_rows < 3:
            show_top = False
            show_bot = False
        n_dots = 0
        data_budget = max_rows

        # 2. Center window within data_budget
        half = data_budget // 2
        start = max(0, selected_idx - half)
        end = min(total, start + data_budget)
        if end - start < data_budget:
            start = max(0, end - data_budget)

        if selected_idx < start:
            start = selected_idx
            end = min(total, start + data_budget)
        if selected_idx >= end:
            end = selected_idx + 1
            start = max(0, end - data_budget)

        # 3. Recompute indicators from actual window position.
        # Only re-enable if intended (step 1) AND items actually hidden.
        n_above = start
        n_below = total - end
        if show_top:
            show_top = n_above > 0
        if show_bot:
            show_bot = n_below > 0

        # 4. Expand if reclaimed space
        n_dots = (1 if show_top else 0) + (1 if show_bot else 0)
        while (end - start) + n_dots < max_rows:
            if not show_top and start > 0:
                start -= 1
                n_above = start
                show_top = True
                n_dots += 1
            elif not show_bot and end < total:
                end += 1
                n_below = total - end
                show_bot = True
                n_dots += 1
            elif start > 0:
                start -= 1
                n_above = start
            elif end < total:
                end += 1
                n_below = total - end
            else:
                break

        window = items[start:end]
        rel_selected = selected_idx - start if focused else -1
    else:
        window = items
        rel_selected = selected_idx if focused else -1
        show_top = False
        show_bot = False
        n_above = 0
        n_below = 0

    table = Table(box=None, show_header=False, padding=(0, 1), collapse_padding=True)
    blocks_width = 8
    title_width = max(15, max_width - blocks_width - 8)
    pri_width = 7
    table.add_column("Blk", width=blocks_width, no_wrap=True)
    table.add_column("Title", width=title_width, no_wrap=True)
    table.add_column("Pri", width=pri_width, no_wrap=True)

    pri_colors = {"critical": "bold red", "high": "bold yellow", "medium": "bold blue", "low": "green"}

    if show_top:
        table.add_row(
            Text(""),
            Text(f"↑ {n_above} more", style="bright_black italic"),
            Text(""),
        )

    for i, item in enumerate(window):
        pri = item.get("priority", "low")
        color = pri_colors.get(pri, "green")
        blocking = item.get("blocking", [])
        blocks_str = ", ".join(
            f"#{b.split('#')[-1].rstrip(')').lstrip('0')}" if "#" in b else b[:8]
            for b in blocking[:2]
        )
        style = "reverse" if focused and i == rel_selected else ""
        pri_style = f"{color} reverse" if style else color
        table.add_row(
            Text(blocks_str, style="bright_black"),
            Text(item.get("title", "?")[:title_width], style=style),
            Text(pri, style=pri_style),
        )

    if show_bot:
        table.add_row(
            Text(""),
            Text(f"↓ {n_below} more", style="bright_black italic"),
            Text(""),
        )

    return Panel(table, title=title_str, border_style="bold yellow", padding=(0, 1), box=box.ROUNDED)


def render_feedback_panel(
    rows: list[dict],
    selected_idx: int,
    max_width: int,
    max_rows: int | None = None,
    focused: bool = False,
) -> Panel:
    """Render a compact panel showing user feedback."""
    title_str = f" Feedback ({len(rows)}) "
    if not rows:
        return Panel(
            Text("No unprocessed feedback", style="italic bright_black"),
            title=title_str, border_style="dim", padding=(0, 1), box=box.ROUNDED,
        )

    table = Table(box=None, show_header=True, padding=(0, 1), collapse_padding=True, width=max_width)
    table.add_column("#", width=4, no_wrap=True, header_style="dim")
    table.add_column("Source", width=8, no_wrap=True, header_style="dim")
    table.add_column("Cat", width=8, no_wrap=True, header_style="dim")
    table.add_column("Title", ratio=1, no_wrap=True, header_style="dim")
    table.add_column("Date", width=10, no_wrap=True, header_style="dim")

    total = len(rows)
    if max_rows is not None and total > max_rows:
        # Viewport window (same pattern as render_compact_table)
        show_top_dots = selected_idx > 0
        show_bot_dots = selected_idx < total - 1
        if max_rows < 3:
            show_top_dots = False
            show_bot_dots = False
        n_dots = 0
        data_budget = max_rows
        half = data_budget // 2
        start = max(0, selected_idx - half)
        end = min(total, start + data_budget)
        if end - start < data_budget:
            start = max(0, end - data_budget)
        if selected_idx < start:
            start = selected_idx
            end = min(total, start + data_budget)
        if selected_idx >= end:
            end = selected_idx + 1
            start = max(0, end - data_budget)
        n_hidden_top = start
        n_hidden_bot = total - end
        if show_top_dots:
            show_top_dots = n_hidden_top > 0
        if show_bot_dots:
            show_bot_dots = n_hidden_bot > 0
        n_dots = (1 if show_top_dots else 0) + (1 if show_bot_dots else 0)
        while (end - start) + n_dots < max_rows:
            if not show_top_dots and start > 0:
                start -= 1
                n_hidden_top = start
                show_top_dots = True
                n_dots += 1
            elif not show_bot_dots and end < total:
                end += 1
                n_hidden_bot = total - end
                show_bot_dots = True
                n_dots += 1
            elif start > 0:
                start -= 1
                n_hidden_top = start
            elif end < total:
                end += 1
                n_hidden_bot = total - end
            else:
                break
        window = rows[start:end]
        rel_selected = selected_idx - start
    else:
        window = rows
        rel_selected = selected_idx
        show_top_dots = False
        show_bot_dots = False
        n_hidden_top = 0
        n_hidden_bot = 0

    CAT_COLORS = {"bug": "bold red", "feature": "bold blue", "general": "green"}
    SOURCE_COLORS = {"STAGING": "bold cyan", "DEV": "bold yellow", "FALLBACK": "bold magenta"}

    if show_top_dots:
        table.add_row("", Text(f"↑ {n_hidden_top} more", style="bright_black italic"), "", "", "")

    for i, item in enumerate(window):
        style = "reverse" if focused and i == rel_selected else ""
        cat_style = CAT_COLORS.get(item.get("category", "").lower(), "green")
        cat_style = f"{cat_style} reverse" if style else cat_style
        src_style = SOURCE_COLORS.get(item.get("source", ""), "dim")
        table.add_row(
            Text(item.get("id", "?"), style=style),
            Text(item.get("source", ""), style=f"{src_style} {style}" if style else src_style),
            Text(item.get("category", "?"), style=cat_style),
            Text(item.get("title", "?"), style=style),
            Text(str(item.get("created_at", ""))[:10], style=style),
        )

    if show_bot_dots:
        table.add_row("", Text(f"↓ {n_hidden_bot} more", style="bright_black italic"), "", "", "")

    return Panel(table, title=title_str, border_style="bold magenta", padding=(0, 1), box=box.ROUNDED)


def render_compact_table(
    rows: list[dict],
    kind: str,
    selected_idx: int,
    max_width: int,
    max_rows: int | None = None,
    focused: bool = True,
    sev_width: int = 9,
    stat_width: int = 12,
) -> Panel:
    """Render a compact table panel for bugs or features.

    Titles are drawn from the `short title` column (manually written,
    ≤55 ch meaningful summaries). Full title is visible in detail view.
    """
    title = "Bugs" if kind == "bug" else "Features"
    count = len(rows)
    title_str = f" {title} ({count}) "

    if not rows:
        return Panel(
            Text("No open items", style="italic bright_black"),
            title=title_str,
            border_style="dim",
            padding=(0, 1),
            box=box.ROUNDED,
        )

    num_width = 4

    table = Table(
        box=None,
        show_header=True,
        padding=(0, 1),
        collapse_padding=True,
        width=max_width,
    )

    if kind == "bug":
        table.add_column("#", width=num_width, no_wrap=True, header_style="dim")
        table.add_column("Title", ratio=1, no_wrap=True, header_style="dim")
        table.add_column("Severity", width=sev_width, no_wrap=True, header_style="dim")
        table.add_column("", width=1, no_wrap=True, header_style="dim")
        table.add_column("Status", width=stat_width, no_wrap=True, header_style="dim")
    else:
        table.add_column("#", width=num_width, no_wrap=True, header_style="dim")
        table.add_column("Title", ratio=1, no_wrap=True, header_style="dim")
        table.add_column("Priority", width=sev_width, no_wrap=True, header_style="dim")
        table.add_column("", width=1, no_wrap=True, header_style="dim")
        table.add_column("Status", width=stat_width, no_wrap=True, header_style="dim")

    # ── viewport window ────────────────────────────────────────────────
    total = len(rows)
    if max_rows is not None and total > max_rows:
        # 1. Decide how many indicators we can fit
        show_top_dots = selected_idx > 0
        show_bot_dots = selected_idx < total - 1

        # If only 1-2 rows available, drop indicators entirely
        if max_rows < 3:
            show_top_dots = False
            show_bot_dots = False

        n_dots = 0
        data_budget = max_rows

        # 2. Center window within data_budget
        half = data_budget // 2
        start = max(0, selected_idx - half)
        end = min(total, start + data_budget)
        if end - start < data_budget:
            start = max(0, end - data_budget)

        # Guard: selected item must be visible
        if selected_idx < start:
            start = selected_idx
            end = min(total, start + data_budget)
        if selected_idx >= end:
            end = selected_idx + 1
            start = max(0, end - data_budget)

        # 3. Recompute indicators from actual window position.
        # Only re-enable an indicator if it was intended (step 1)
        # AND there are actually hidden items.
        n_hidden_top = start
        n_hidden_bot = total - end
        if show_top_dots:
            show_top_dots = n_hidden_top > 0
        if show_bot_dots:
            show_bot_dots = n_hidden_bot > 0

        # 4. If we reclaimed indicator space, expand window
        n_dots = (1 if show_top_dots else 0) + (1 if show_bot_dots else 0)
        while (end - start) + n_dots < max_rows:
            if not show_top_dots and start > 0:
                start -= 1
                n_hidden_top = start
                show_top_dots = True
                n_dots += 1
            elif not show_bot_dots and end < total:
                end += 1
                n_hidden_bot = total - end
                show_bot_dots = True
                n_dots += 1
            elif start > 0:
                start -= 1
                n_hidden_top = start
            elif end < total:
                end += 1
                n_hidden_bot = total - end
            else:
                break

        window = rows[start:end]
        rel_selected = selected_idx - start
    else:
        window = rows
        rel_selected = selected_idx
        show_top_dots = False
        show_bot_dots = False
        n_hidden_top = 0
        n_hidden_bot = 0

    # ── top truncation indicator ───────────────────────────────────────
    if show_top_dots:
        dots_text = (
            f"↑ {n_hidden_top} more"
            if n_hidden_top <= 99
            else f"↑ {n_hidden_top}"
        )
        table.add_row(
            Text(""),
            Text(dots_text, style="bright_black italic"),
            Text(""),
            Text(""),
            Text(""),
        )

    # ── visible rows ───────────────────────────────────────────────────
    for i, row in enumerate(window):
        num = row.get("#", "?")
        title = row.get("short title", row.get("title", "?"))
        is_sel = focused and i == rel_selected

        def _cell(text: str, base_style: str = "") -> Text:
            """Create a cell Text. If selected, apply reverse via internal
            spans so only the visible characters are inverted — Table cell
            padding does NOT inherit the style."""
            t = Text(text, style=base_style or None)
            if is_sel:
                t.stylize("reverse")
            return t

        def _cell_markup(markup: Text, base_style: str = "") -> Text:
            """Same as _cell but for an already-styled Text (markup)."""
            if is_sel:
                markup.stylize("reverse")
            return markup

        sep = _cell("│", base_style="dim")
        if kind == "bug":
            sev = _cell_markup(color_severity(row.get("severity", "")))
            st = _cell_markup(color_status(row.get("status", ""), "bug"))
            table.add_row(
                _cell(num), _cell(title),
                sev, sep, st,
            )
        else:
            pri = _cell_markup(color_priority(row.get("priority", "")))
            st = _cell_markup(color_status(row.get("status", ""), "feat"))
            table.add_row(
                _cell(num), _cell(title),
                pri, sep, st,
            )

    # ── bottom truncation indicator ────────────────────────────────────
    if show_bot_dots:
        dots_text = (
            f"↓ {n_hidden_bot} more"
            if n_hidden_bot <= 99
            else f"↓ {n_hidden_bot}"
        )
        table.add_row(
            Text(""),
            Text(dots_text, style="bright_black italic"),
            Text(""),
            Text(""),
            Text(""),
        )

    return Panel(
        table,
        title=title_str,
        border_style="bright_blue" if kind == "bug" else "bright_green",
        padding=(0, 1),
        box=box.ROUNDED,
    )


def _highlight_in_lines(
    lines: list[list[Segment]], query: str,
) -> list[list[Segment]]:
    """Add reverse highlight to all occurrences of *query* in rendered lines."""
    if not query:
        return lines
    q = query.lower()
    out: list[list[Segment]] = []
    for line in lines:
        text = "".join(s.text for s in line)
        if q not in text.lower():
            out.append(line)
            continue
        new_line: list[Segment] = []
        # Walk through the line's segments and highlight matches
        seg_iter = iter(line)
        pos = 0  # character position in full line text
        for seg in seg_iter:
            seg_text = seg.text
            seg_style = seg.style or Style()
            seg_pos = 0
            while seg_pos < len(seg_text):
                # Find next match starting at or after current position
                remainder = text[pos + seg_pos:]
                idx_q = remainder.lower().find(q)
                if idx_q == -1 or (pos + seg_pos + idx_q) >= pos + len(seg_text):
                    # No (more) match in this segment
                    new_line.append(Segment(seg_text[seg_pos:], seg_style))
                    break
                # Calculate match offset within this segment
                local_match = (pos + seg_pos + idx_q) - (pos + seg_pos)
                # Text before the match in this segment
                if local_match > 0:
                    new_line.append(Segment(seg_text[seg_pos:seg_pos + local_match], seg_style))
                # The match text
                match_end = min(seg_pos + local_match + len(q), len(seg_text))
                new_line.append(Segment(
                    seg_text[seg_pos + local_match:match_end],
                    seg_style + Style.parse("reverse"),
                ))
                seg_pos = match_end
            pos += len(seg_text)
        out.append(new_line)
    return out


def render_detail_view(
    data: list[dict],
    idx: int,
    kind: str,
    console_width: int,
    scroll_offset: int = 0,
    max_height: int | None = None,
    search_highlight: str = "",
) -> tuple[Panel, int]:
    """Render the detail view for a selected item.

    Renders the markdown with full rich styling, then windows the
    rendered lines for scrollable display while preserving colours,
    bold, italic, etc.

    Returns (panel, total_lines).
    """
    if idx < 0 or idx >= len(data):
        return Panel("No item selected"), 0

    row = data[idx]
    num = row.get("#", "?")
    directory = BUGS_DIR if kind == "bug" else FEATURES_DIR
    detail_path = find_detail_file(directory, num)

    title = row.get("title", "Unknown")

    if detail_path:
        md_content = detail_path.read_text(encoding="utf-8")
    else:
        md_content = f"No detail file found for #{num}"

    # Render the title + markdown to styled segments
    render_console = Console(width=console_width - 4, color_system="truecolor")
    combined = Group(
        Markdown(f"# {title}"),
        Markdown(""),
        Markdown(md_content),
    )
    seg_list = render_console.render(combined, render_console.options)
    all_lines = list(Segment.split_lines(seg_list))
    total_lines = len(all_lines)

    if max_height is not None and total_lines > max_height:
        # Window the segment lines
        window = all_lines[scroll_offset: scroll_offset + max_height]
        remaining_below = total_lines - (scroll_offset + len(window))
        remaining_above = scroll_offset
        show_bot_dots = remaining_below > 0
        show_top_dots = remaining_above > 0

        display_lines: list[list[Segment]] = []

        if show_top_dots:
            dots = f"   \u2191 {remaining_above} more"
            display_lines.append([Segment(dots, style=Style.parse("bright_black italic"))])

        display_lines.extend(window)

        if show_bot_dots:
            dots = f"   \u2193 {remaining_below} more"
            display_lines.append([Segment(dots, style=Style.parse("bright_black italic"))])

        # Trim if indicators pushed us over — keep the BOTTOM lines
        if len(display_lines) > max_height:
            display_lines = display_lines[-max_height:]

        # Pad with empty lines to fill the panel — prevents "raised border"
        while len(display_lines) < max_height:
            display_lines.append([Segment(" ")])

        # Apply search highlighting
        display_lines = _highlight_in_lines(display_lines, search_highlight)

        # Flatten segment lines into a single list with newlines
        segs: list[Segment] = []
        for i, line in enumerate(display_lines):
            if i > 0:
                segs.append(Segment("\n"))
            segs.extend(line)
        body = Segments(segs)
    else:
        # Apply search highlighting across all lines
        all_lines = _highlight_in_lines(all_lines, search_highlight)

        # Flatten all lines
        segs = []
        for i, line in enumerate(all_lines):
            if i > 0:
                segs.append(Segment("\n"))
            segs.extend(line)
        body = Segments(segs)

    label = f" Bug #{num} " if kind == "bug" else f" Feature #{num} "
    panel = Panel(
        body,
        title=label,
        border_style="bright_blue" if kind == "bug" else "bright_green",
        padding=(0, 1),
        box=box.ROUNDED,
    )
    return panel, total_lines


def search_rows(rows: list[dict], query: str) -> list[dict]:
    """Filter *rows* to only those whose title, short title, or body
    contains *query* (case-insensitive)."""
    if not query:
        return rows
    q = query.lower()
    result = []
    for r in rows:
        if q in r.get("title", "").lower():
            result.append(r)
            continue
        if q in r.get("short title", "").lower():
            result.append(r)
            continue
        if q in r.get("body", "").lower():
            result.append(r)
            continue
    return result


def render_footer(mode: str, show_all: bool, focus: str, width: int) -> Text:
    """Render the keybinding footer."""
    focus_hint = f"[bold]{'(' + focus + ')'}[/]"
    parts = []
    parts.append("[bold]j[/]/[bold]k[/] ↑/↓")
    parts.append("[bold]/[/] search")
    parts.append("[bold]b[/] bug [bold]f[/] feat [bold]i[/] input [bold]p[/] feedback")
    parts.append("[bold]Enter[/] details")
    parts.append("[bold]a[/] all" if not show_all else "[bold]a[/] open")
    parts.append("[bold]u[/] update")
    parts.append("[bold]q[/] quit")
    parts.append(focus_hint)
    footer = "  ".join(parts)
    return Text.from_markup(footer)


# ── keyboard input ───────────────────────────────────────────────────────────

_ESC_TIMEOUT = 0.2  # seconds to wait for rest of escape sequence (tmux latency)


def read_key() -> str:
    """Read a keypress with robust escape sequence handling.

    Sets raw mode for the duration of the read to avoid cooked-mode
    interference, then immediately restores it so rich's Live output
    processing (\\n → \\r\\n translation) is not affected.

    Uses select() with a 200ms timeout to collect the rest of an escape
    sequence, handling the case where tmux splits the bytes across reads.

    Returns:
        Single-char strings for regular keys (q, j, k, a, r, etc.)
        "UP", "DOWN", "LEFT", "RIGHT", "HOME", "END" for navigation keys
        Raw string for unrecognised sequences.
    """
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    try:
        tty.setraw(fd)
        raw = os.read(fd, 1)
        if not raw:
            return ""
        ch = raw.decode(errors="ignore")
        if ch == "\x1b" and select.select([fd], [], [], _ESC_TIMEOUT)[0]:
            ch += os.read(fd, 3).decode(errors="ignore")
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)

    if ch == "\x1b[A":
        return "UP"
    if ch == "\x1b[B":
        return "DOWN"
    if ch == "\x1b[C":
        return "RIGHT"
    if ch == "\x1b[D":
        return "LEFT"
    if ch == "\x1b[H":
        return "HOME"
    if ch == "\x1b[F":
        return "END"
    return ch


# ── main loop ────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Issue Tracker TUI")
    parser.add_argument("--all", action="store_true", help="Show all items (not just open)")
    parser.add_argument("--bugs", action="store_true", help="Bugs only")
    parser.add_argument("--feats", action="store_true", help="Features only")
    args = parser.parse_args()

    console = Console()
    console.clear()  # remove the startup command line, full height for the TUI

    show_all = args.all
    mode = "both"
    if args.bugs:
        mode = "bugs"
    if args.feats:
        mode = "feats"

    bugs, features = load_data(show_all)
    needs_items = load_needs_input()
    feedback_items = load_feedback(show_all)
    bug_idx = 0
    feat_idx = 0
    needs_idx = 0
    feedback_idx = 0
    focus = "feat"  # which panel is focused for navigation (more items)
    detail_mode = False  # showing detail view
    detail_idx = 0
    detail_kind = "bug"
    detail_scroll = 0
    detail_total = 0
    detail_search_query = ""  # search within detail content
    detail_search_active = False
    detail_search_line = -1  # last matched line index for "n" navigation
    search_query = ""  # active search filter
    search_active = False  # currently typing a query

    def clamp_idx(rows: list, idx: int) -> int:
        if not rows:
            return 0
        return max(0, min(idx, len(rows) - 1))

    with Live(console=console, screen=True, auto_refresh=False) as live:
        while True:
            console_width = console.width

            if detail_mode:
                data = bugs if detail_kind == "bug" else features
                detail_height = max(5, console.height - 3)
                detail, detail_total = render_detail_view(
                    data, detail_idx, detail_kind,
                    console_width,
                    scroll_offset=detail_scroll,
                    max_height=detail_height,
                    search_highlight=detail_search_query,
                )

                # Build searchable full text from the detail markdown
                row = data[detail_idx] if 0 <= detail_idx < len(data) else None
                detail_full_text = ""
                if row:
                    detail_full_text = f"# {row.get('title', '')}\n\n{row.get('body', '')}"

                que_footer = ""
                if detail_search_active:
                    que_footer = f"  /{detail_search_query}_"
                footer = Text.from_markup(
                    "  [bold]↑↓[/]/[bold]jk[/] scroll"
                    "  [bold]/[/] search [bold]n[/] next"
                    "  [bold]q[/] back"
                    + que_footer
                )
                layout = Group(detail, footer)
                live.update(layout, refresh=True)

                ch = read_key()

                # Search mode within detail
                if detail_search_active:
                    if ch == "\r" or ch == "\n":
                        detail_search_active = False
                        # Find first match and scroll to it
                        q = detail_search_query.lower()
                        if q and detail_full_text:
                            lines = detail_full_text.split("\n")
                            for i, line in enumerate(lines):
                                if q in line.lower():
                                    detail_search_line = i
                                    detail_scroll = max(0, i - detail_height // 2)
                                    break
                    elif ch == "\x1b":
                        detail_search_active = False
                        detail_search_query = ""
                    elif ch == "\x7f" or ch == "\b":
                        detail_search_query = detail_search_query[:-1]
                    elif len(ch) == 1 and ch.isprintable():
                        detail_search_query += ch
                    continue

                # "n" — next match
                if ch == "n" and detail_search_query and detail_full_text and detail_search_line >= 0:
                    q = detail_search_query.lower()
                    lines = detail_full_text.split("\n")
                    found = False
                    # Search from line after the last matched line
                    for i in range(detail_search_line + 1, len(lines)):
                        if q in lines[i].lower():
                            detail_search_line = i
                            detail_scroll = max(0, i - detail_height // 2)
                            found = True
                            break
                    if not found:
                        # Wrap around from top
                        for i in range(0, detail_search_line + 1):
                            if q in lines[i].lower():
                                detail_search_line = i
                                detail_scroll = max(0, i - detail_height // 2)
                                break
                    continue

                if ch == "/":
                    detail_search_query = ""
                    detail_search_active = True
                    detail_search_line = -1
                    continue
                if ch in ("q", "\r", "\n", " "):
                    detail_mode = False
                    detail_scroll = 0
                    detail_search_query = ""
                    detail_search_active = False
                    detail_search_line = -1
                elif ch in ("UP", "k") and detail_scroll > 0:
                    detail_scroll -= 1
                elif ch in ("DOWN", "j") and detail_scroll + detail_height < detail_total:
                    detail_scroll += 1
                continue

            # ── main view ──
            footer_text = render_footer(mode, show_all, focus, console_width)
            bug_rows = bugs if mode in ("both", "bugs") else []
            feat_rows = features if mode in ("both", "feats") else []

            bug_idx = clamp_idx(bug_rows, bug_idx)
            feat_idx = clamp_idx(feat_rows, feat_idx)

            # Calculate viewport rows per panel proportional to item count,
            # so the combined layout fills the terminal height perfectly.
            # Overhead: outer borders (2) + each panel's borders (2 per panel) +
            #           headers (1 per panel) + footer (1)
            # Needs panel: 5 content rows + 2 borders = 7 total
            # Feedback panel: compact, 4 content rows + 2 borders = 6 total
            con_height = console.height
            n_headers = 3 if mode == "both" else 1  # bug, feat, feedback
            needs_content_budget = 5
            needs_overhead = 2
            feedback_content_budget = 4
            feedback_overhead = 2
            avail_content = max(1, con_height - 7 - n_headers - needs_content_budget - needs_overhead - feedback_content_budget - feedback_overhead)
            if mode == "both":
                feat_ceiling = max(2, avail_content - len(bug_rows) - 3)
                total = max(1, len(bug_rows) + min(len(feat_rows), feat_ceiling))
                bug_max = max(1, round(avail_content * len(bug_rows) / total))
                feat_max = max(1, avail_content - bug_max)
                bug_cap = min(bug_max, max(1, len(bug_rows)))
                feat_cap = min(feat_max, max(1, len(feat_rows)))
                if bug_cap < bug_max:
                    feat_cap += bug_max - bug_cap
                if feat_cap < feat_max:
                    bug_cap += feat_max - feat_cap
                bug_max = bug_cap
                feat_max = feat_cap
            else:
                bug_max = feat_max = max(1, con_height - 5)

            # Compute shared column widths across both panels so
            # sev/pri/status columns align and are pushed right.
            all_statuses = [r.get("status", "") for r in bug_rows + feat_rows]
            all_sevs = [r.get("severity", "") for r in bug_rows] + [r.get("priority", "") for r in feat_rows]
            stat_w = min(16, max(9, max((len(s) for s in all_statuses), default=9) + 1))
            sev_w = 8  # width of "Severity"/"Priority" header — no extra filler

            table_width = max(40, console_width - 4)

            bug_panel = None
            feat_panel = None
            if mode in ("both", "bugs"):
                bug_panel = render_compact_table(
                    bug_rows, "bug", bug_idx, table_width, bug_max,
                    focused=(focus == "bug"), sev_width=sev_w, stat_width=stat_w,
                )
            if mode in ("both", "feats"):
                feat_panel = render_compact_table(
                    feat_rows, "feat", feat_idx, table_width, feat_max,
                    focused=(focus == "feat"), sev_width=sev_w, stat_width=stat_w,
                )
            needs_panel = render_needs_panel(needs_items, table_width, max_rows=needs_content_budget,
                                              selected_idx=needs_idx, focused=(focus == "needs"))
            feedback_panel = render_feedback_panel(
                feedback_items, feedback_idx, table_width, max_rows=feedback_content_budget,
                focused=(focus == "feedback"),
            )

            outer_title = " Open Issues " if not show_all else " All Issues "
            if mode == "both":
                body = Group(bug_panel, feat_panel, needs_panel, feedback_panel)
            elif mode == "bugs":
                body = Group(bug_panel or Panel(""), feedback_panel)
            else:
                body = Group(feat_panel or Panel(""), feedback_panel)

            layout = Panel(
                Group(body, footer_text),
                title=outer_title,
                border_style="bold cyan",
                padding=(0, 0),
            )
            live.update(layout, refresh=True)

            # ── keyboard handling ──
            ch = read_key()
            current_rows = (
                bug_rows if focus == "bug" else
                feat_rows if focus == "feat" else
                needs_items if focus == "needs" else
                feedback_items
            )

            # Search mode: accumulate query on "/"
            if ch == "/":
                search_query = ""
                search_active = True
                while search_active:
                    # Render prompt line
                    prompt = Text(f"/{search_query}_", style="bold cyan")
                    live.update(Panel(Group(body, prompt), title=outer_title,
                                      border_style="bold cyan", padding=(0, 0)),
                                refresh=True)
                    k = read_key()
                    if k == "\r" or k == "\n":
                        search_active = False  # execute
                    elif k == "\x1b" or k == "\x1b[":
                        search_query = ""
                        search_active = False  # cancel
                    elif k == "\x7f" or k == "\b":
                        search_query = search_query[:-1]  # backspace
                    elif len(k) == 1 and k.isprintable():
                        search_query += k
                # Apply filter
                if search_query:
                    bugs = search_rows(bugs, search_query)
                    features = search_rows(features, search_query)
                bug_idx = 0
                feat_idx = 0
                continue

            if ch == "q":
                break
            elif ch == "a":
                show_all = not show_all
                bugs, features = load_data(show_all)
                feedback_items = load_feedback(show_all)
                search_query = ""
                bug_idx = 0
                feat_idx = 0
                feedback_idx = 0
            elif ch in ("r", "u"):
                bugs, features = load_data(show_all)
                needs_items = load_needs_input()
                feedback_items = load_feedback(show_all)
                search_query = ""
                bug_idx = 0
                feat_idx = 0
                needs_idx = 0
                feedback_idx = 0
            elif ch == "b":
                focus = "bug"
            elif ch == "f":
                focus = "feat"
            elif ch == "i":
                focus = "needs" if needs_items else focus
            elif ch == "p":
                focus = "feedback" if feedback_items else focus
            elif ch in ("UP", "k") and current_rows:
                if focus == "bug":
                    if bug_idx > 0:
                        bug_idx -= 1
                elif focus == "feat":
                    if feat_idx > 0:
                        feat_idx -= 1
                    elif len(bug_rows) > 0:
                        focus = "bug"
                        bug_idx = len(bug_rows) - 1
                elif focus == "needs":
                    if needs_idx > 0:
                        needs_idx -= 1
                    elif len(feat_rows) > 0:
                        focus = "feat"
                        feat_idx = len(feat_rows) - 1
                elif focus == "feedback":
                    if feedback_idx > 0:
                        feedback_idx -= 1
                    elif len(needs_items) > 0:
                        focus = "needs"
                        needs_idx = len(needs_items) - 1
            elif ch in ("DOWN", "j") and current_rows:
                if focus == "bug":
                    if bug_idx < len(bug_rows) - 1:
                        bug_idx += 1
                    elif len(feat_rows) > 0:
                        focus = "feat"
                        feat_idx = 0
                elif focus == "feat":
                    if feat_idx < len(feat_rows) - 1:
                        feat_idx += 1
                    elif len(needs_items) > 0:
                        focus = "needs"
                        needs_idx = 0
                elif focus == "needs":
                    if needs_idx < len(needs_items) - 1:
                        needs_idx += 1
                    elif len(feedback_items) > 0:
                        focus = "feedback"
                        feedback_idx = 0
                elif focus == "feedback":
                    if feedback_idx < len(feedback_items) - 1:
                        feedback_idx += 1
            elif ch in ("\r", "\n") and current_rows:
                if focus == "bug" or focus == "feat":
                    detail_idx = bug_idx if focus == "bug" else feat_idx
                    detail_kind = focus
                    detail_mode = True
                elif focus == "feedback" and feedback_idx < len(feedback_items):
                    item = feedback_items[feedback_idx]
                    detail_text = (
                        f"# Feedback #{item['id']} ({item['source']})\n\n"
                        f"**Category:** {item.get('category', '?')}\n"
                        f"**Date:** {item.get('created_at', '?')}\n\n"
                        f"**{item.get('title', '?')}**\n\n"
                        f"{item.get('description', '')}"
                    )
                    detail = Panel(
                        Markdown(detail_text),
                        title=f" Feedback #{item['id']} ",
                        border_style="bold magenta",
                        padding=(0, 1), box=box.ROUNDED,
                    )
                    footer = Text.from_markup("  [bold]q[/] [bold]Esc[/] back")
                    live.update(Group(detail, footer), refresh=True)
                    while True:
                        k = read_key()
                        if k in ("q", "\r", "\n", " ", "\x1b"):
                            break
                    continue
                elif focus == "needs" and needs_idx < len(needs_items):
                    # Show the needs item's notes as a detail view
                    item = needs_items[needs_idx]
                    item_id = item.get("id", "")
                    item_title = item.get("title", "?")
                    item_notes = item.get("notes", "")
                    item_blocking = ", ".join(item.get("blocking", []))
                    detail_text = (
                        f"# {item_title}\n\n"
                        f"**Blocks:** {item_blocking}\n\n"
                        f"**Notes:**\n{item_notes}"
                    )
                    # Show as a simple detail panel
                    detail = Panel(
                        Markdown(detail_text),
                        title=f" Needs: {item_id} ",
                        border_style="bold yellow",
                        padding=(0, 1), box=box.ROUNDED,
                    )
                    footer = Text.from_markup("  [bold]q[/] [bold]Esc[/] back")
                    live.update(Group(detail, footer), refresh=True)
                    while True:
                        k = read_key()
                        if k in ("q", "\r", "\n", " ", "\x1b"):
                            break
                    continue
            elif ch == "g":
                if focus == "bug":
                    bug_idx = 0
                elif focus == "feat":
                    feat_idx = 0
                elif focus == "needs":
                    needs_idx = 0
                elif focus == "feedback":
                    feedback_idx = 0
            elif ch == "G":
                if focus == "bug":
                    bug_idx = max(0, len(bug_rows) - 1) if bug_rows else 0
                elif focus == "feat":
                    feat_idx = max(0, len(feat_rows) - 1) if feat_rows else 0
                elif focus == "needs":
                    needs_idx = max(0, len(needs_items) - 1) if needs_items else 0
                elif focus == "feedback":
                    feedback_idx = max(0, len(feedback_items) - 1) if feedback_items else 0


if __name__ == "__main__":
    main()
