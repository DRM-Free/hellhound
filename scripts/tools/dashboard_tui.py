#!/usr/bin/env python3
"""Interactive curses dashboard for the job curation pipeline.

Reads the same artifacts as src/dashboard.py (needs_input.json,
output/pipeline_state.json, output/scored_jobs.json) but renders a live,
keyboard-driven terminal UI: needs-input queue, stage heartbeats, platform
health, and top leads. Data refreshes on a timer and on any keypress.

Usage:
    python3 scripts/tools/dashboard_tui.py [--interval 2]

Keys:
    q / Ctrl-C   quit
    Tab or t     cycle focused panel
    j / k        move selection within the focused list
    n / Enter    mark the highlighted needs-input item done
    r            refresh immediately
"""

from __future__ import annotations

import argparse
import curses
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
SRC_DIR = REPO_ROOT / "src"
sys.path.insert(0, str(SRC_DIR))

from dashboard import (  # noqa: E402
    TIER_LABELS,
    load_needs_input,
    load_top_leads,
    load_version,
    mark_needs_input_done,
    overall_status,
)
from status import load_state  # noqa: E402

HEADER_ROWS = 3
FOOTER_ROWS = 1

NEEDS_PANEL = 0
LEADS_PANEL = 1
PANEL_NAMES = {NEEDS_PANEL: "Needs Input", LEADS_PANEL: "Top Leads"}


class DashboardData:
    """A snapshot of pipeline artifacts for rendering."""

    def __init__(self, state: Dict[str, Any], needs: Dict[str, Any], version: str) -> None:
        self.state = state
        self.needs = needs
        self.version = version
        self.status = overall_status(state)
        self.leads = load_top_leads(limit=6)
        self.refreshed = time.strftime("%Y-%m-%d %H:%M:%S")

    @classmethod
    def refresh(cls) -> "DashboardData":
        """Load a fresh snapshot from the pipeline artifacts."""
        return cls(load_state(), load_needs_input(), load_version())


def _status_color(status: str) -> int:
    """Map a status string to a curses color pair index."""
    return {"ok": 2, "healthy": 2, "error": 3, "degraded": 3}.get(status, 4)


def _clip(text: str, width: int) -> str:
    """Truncate text to fit a panel width without crashing curses."""
    if width <= 1:
        return ""
    return text if len(text) <= width - 1 else text[: width - 2] + "~"


def _draw_panel(
    win: "curses.window",
    title: str,
    lines: List[str],
    focus: bool,
    selected: int = -1,
    title_color: int = 1,
) -> None:
    """Draw a bordered panel with an optional selectable list."""
    maxy, maxx = win.getmaxyx()
    if maxy < 2 or maxx < 2:
        return
    win.erase()
    attr = curses.A_BOLD if focus else curses.A_NORMAL
    win.border()
    win.addnstr(0, 2, f" {title} ", maxx - 4, curses.color_pair(title_color) | attr)
    selected = max(selected, -1)
    for idx, line in enumerate(lines):
        row = 2 + idx
        if row >= maxy - 1:
            break
        if idx == selected and focus:
            win.addnstr(row, 1, _clip(line, maxx - 2), curses.A_REVERSE)
        else:
            win.addnstr(row, 1, _clip(line, maxx - 2), curses.A_NORMAL)
    win.noutrefresh()


def _needs_lines(needs: Dict[str, Any]) -> List[str]:
    """Render the needs-input queue as panel lines; returns the open items too."""
    items = needs.get("items", [])
    open_items = [item for item in items if isinstance(item, dict) and not item.get("done")]
    if not items:
        return ["(no items)"], []
    if not open_items:
        return ["(all done)"], []
    lines = []
    for item in open_items:
        marker = "o" if not item.get("done") else "x"
        lines.append(f"[{marker}] #{item.get('id', '?')} {item.get('title', 'untitled')}")
    return lines, open_items


def _stages_lines(state: Dict[str, Any]) -> List[str]:
    """Render stage heartbeats as panel lines."""
    order = ["fetcher", "curator", "organizer", "dashboard"]
    if not state:
        return ["(no runs yet)"]
    lines = []
    for stage in order:
        entry = state.get(stage)
        if not isinstance(entry, dict):
            continue
        lines.append(
            f"{stage:<10} {entry.get('status', '?'):<9} dur {entry.get('duration_seconds', '?')}s"
        )
    return lines


def _platform_lines(state: Dict[str, Any]) -> List[str]:
    """Render per-platform health as panel lines."""
    fetcher = state.get("fetcher")
    platforms = fetcher.get("platforms") if isinstance(fetcher, dict) else None
    if not isinstance(platforms, dict) or not platforms:
        return ["(no fetcher data yet)"]
    lines = []
    for name, info in platforms.items():
        err = info.get("error", "") or ""
        lines.append(f"{name:<14} {info.get('status', '?'):<8} {info.get('jobs', 0):>3} jobs {err}")
    return lines


def _leads_lines(leads: List[Any]) -> List[str]:
    """Render the top leads as panel lines."""
    if not leads:
        return ["(no curated leads yet)"]
    lines = []
    for job in leads:
        raw = job.raw
        lines.append(
            f"{job.score:>5.1f}  {raw.title[:28]:<28}  {raw.company or 'unknown':<16} "
            f"{TIER_LABELS[job.tier][:6]}"
        )
    return lines


def _draw(stdscr: "curses.window", data: DashboardData, focus: int, selected: int) -> None:
    """Redraw the full TUI layout."""
    maxy, maxx = stdscr.getmaxyx()
    stdscr.erase()

    header = (
        f" Job Curator Dashboard  v{data.version}  overall: {data.status} "
        f" refreshed: {data.refreshed} "
    )
    stdscr.addnstr(0, 0, header, maxx - 1, curses.A_BOLD)
    stdscr.addnstr(1, 0, " Needs Input  |  Stages  |  Platforms  |  Top Leads", maxx - 1)
    stdscr.addnstr(2, 0, "-" * min(maxx, 60), curses.A_NORMAL)

    body_rows = maxy - HEADER_ROWS - FOOTER_ROWS
    if body_rows < 4 or maxx < 30:
        stdscr.addnstr(HEADER_ROWS, 0, "Terminal too small for the dashboard.", maxx - 1)
        stdscr.noutrefresh()
        return

    left_w = maxx // 2
    right_w = maxx - left_w - 1
    upper_h = body_rows // 2
    lower_h = body_rows - upper_h - 1
    body_y = HEADER_ROWS

    needs_lines, open_items = _needs_lines(data.needs)
    if focus == NEEDS_PANEL:
        selected = min(selected, max(len(open_items) - 1, 0)) if open_items else -1
    leads_lines = _leads_lines(data.leads)
    if focus == LEADS_PANEL:
        selected = min(selected, max(len(data.leads) - 1, 0)) if data.leads else -1

    win_needs = stdscr.subwin(upper_h, left_w, body_y, 0)
    win_stages = stdscr.subwin(lower_h, left_w, body_y + upper_h + 1, 0)
    win_platforms = stdscr.subwin(upper_h, right_w, body_y, left_w + 1)
    win_leads = stdscr.subwin(lower_h, right_w, body_y + upper_h + 1, left_w + 1)

    _draw_panel(win_needs, "Needs Input", needs_lines, focus == NEEDS_PANEL, selected)
    _draw_panel(win_stages, "Pipeline Stages", _stages_lines(data.state), False)
    _draw_panel(win_platforms, "Platform Health", _platform_lines(data.state), False)
    _draw_panel(win_leads, "Top Leads", leads_lines, focus == LEADS_PANEL, selected)

    footer = (
        f" [{PANEL_NAMES.get(focus, '?')}] "
        "j/k move  n=mark done  t=panel  r=refresh  q=quit"
    )
    stdscr.addnstr(maxy - 1, 0, _clip(footer, maxx - 1), curses.A_BOLD)
    stdscr.noutrefresh()


def _run(stdscr: "curses.window", interval: int) -> None:
    """Main curses loop: refresh data periodically and handle keys."""
    curses.curs_set(0)
    curses.start_color()
    curses.use_default_colors()
    curses.init_pair(1, curses.COLOR_CYAN, -1)
    curses.init_pair(2, curses.COLOR_GREEN, -1)
    curses.init_pair(3, curses.COLOR_RED, -1)
    curses.init_pair(4, curses.COLOR_YELLOW, -1)

    data = DashboardData.refresh()
    focus = NEEDS_PANEL
    selected = 0
    last_ticks = time.monotonic()

    while True:
        _draw(stdscr, data, focus, selected)
        curses.doupdate()
        key = stdscr.getch()

        now = time.monotonic()
        if now - last_ticks >= interval:
            data = DashboardData.refresh()
            last_ticks = now

        if key in (ord("q"), ord("Q"), 27):
            break
        if key in (ord("\t"), ord("t"), ord("T")):
            focus = LEADS_PANEL if focus == NEEDS_PANEL else NEEDS_PANEL
            selected = 0
        if key in (ord("r"), ord("R")):
            data = DashboardData.refresh()
        if key in (ord("j"), ord("J"), curses.KEY_DOWN):
            selected += 1
        if key in (ord("k"), ord("K"), curses.KEY_UP):
            selected = max(0, selected - 1)
        if key in (ord("n"), ord("N"), 10, 13) and focus == NEEDS_PANEL:
            open_items = [
                item
                for item in data.needs.get("items", [])
                if isinstance(item, dict) and not item.get("done")
            ]
            if open_items and 0 <= selected < len(open_items):
                item_id = open_items[selected].get("id")
                if item_id is not None and mark_needs_input_done(item_id):
                    data = DashboardData.refresh()
                    selected = max(0, selected - 1)


def parse_args(argv: List[str]) -> argparse.Namespace:
    """Parse command-line arguments for the TUI dashboard."""
    parser = argparse.ArgumentParser(description="Interactive dashboard for the job curation pipeline.")
    parser.add_argument(
        "--interval",
        type=int,
        default=2,
        help="Auto-refresh interval in seconds (default: 2).",
    )
    return parser.parse_args(argv)


def main(argv: List[str] | None = None) -> int:
    """CLI entry point for the TUI dashboard."""
    args = parse_args(sys.argv[1:] if argv is None else argv)
    try:
        curses.wrapper(_run, args.interval)
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
