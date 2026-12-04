"""
MS Word (.docx) creation, writing, appending, and opening for LINAX.

All file-modifying Word actions are gated through `core.confirm.request()` so
the user explicitly confirms on the HUD before LINAX writes and saves a
document or opens Microsoft Word.
"""
from __future__ import annotations

import os
import platform
import subprocess
from pathlib import Path

from core import confirm as confirm_gate

_OS = platform.system()
_SAFE_ROOTS = (Path.home(),)


def _resolve_doc_path(folder_or_path: str, file_name: str = "") -> Path:
    """Resolve a target .docx path safely inside the user's home directory."""
    raw = (folder_or_path or "").strip()
    low = raw.lower()
    shortcuts = {
        "desktop":   Path.home() / "Desktop",
        "documents": Path.home() / "Documents",
        "docs":      Path.home() / "Documents",
        "downloads": Path.home() / "Downloads",
        "home":      Path.home(),
    }

    if low in shortcuts:
        base = shortcuts[low]
        name = (file_name or "assignment.docx").strip()
        target = base / name
    elif raw:
        p = Path(raw).expanduser()
        if file_name and (p.is_dir() or not p.suffix):
            target = p / file_name.strip()
        else:
            target = p
    else:
        name = (file_name or "assignment.docx").strip()
        target = Path.home() / "Documents" / name

    if target.suffix.lower() != ".docx":
        target = target.with_suffix(".docx")

    resolved = target.resolve()
    if not any(resolved == r.resolve() or resolved.is_relative_to(r.resolve()) for r in _SAFE_ROOTS):
        raise ValueError(f"Path '{resolved}' is outside your user directory.")
    return resolved


def _open_in_word(target: Path) -> str:
    """Launch Microsoft Word (or default .docx handler) on the saved file."""
    try:
        if _OS == "Windows":
            os.startfile(str(target))
        elif _OS == "Darwin":
            subprocess.Popen(["open", "-a", "Microsoft Word", str(target)])
        else:
            subprocess.Popen(["xdg-open", str(target)])
        return "Opened in Microsoft Word."
    except Exception as e:
        return f"Saved, but could not auto-open Word: {e}"


def _write_docx(target: Path, title: str, content: str, append: bool = False) -> str:
    try:
        from docx import Document
    except ImportError:
        return "python-docx is not installed. Run: pip install python-docx"

    target.parent.mkdir(parents=True, exist_ok=True)
    if append and target.exists():
        doc = Document(str(target))
        if title:
            doc.add_heading(title, level=1)
    else:
        doc = Document()
        if title:
            doc.add_heading(title, level=0)

    for block in (content or "").split("\n\n"):
        lines = [ln.rstrip() for ln in block.splitlines()]
        for ln in lines:
            stripped = ln.strip()
            if not stripped:
                continue
            if stripped.startswith("## "):
                doc.add_heading(stripped[3:].strip(), level=2)
            elif stripped.startswith("# "):
                doc.add_heading(stripped[2:].strip(), level=1)
            elif stripped.startswith("- ") or stripped.startswith("* "):
                doc.add_paragraph(stripped[2:].strip(), style="List Bullet")
            else:
                doc.add_paragraph(ln)

    doc.save(str(target))
    return f"Saved Word document to {target}."


def word_writer(
    parameters: dict | None = None,
    response=None,
    player=None,
    session_memory=None,
) -> str:
    params = parameters or {}
    action = str(params.get("action", "create") or "create").strip().lower()
    folder_or_path = str(params.get("file_path") or params.get("path") or "documents").strip()
    file_name = str(params.get("file_name") or params.get("name") or "").strip()
    title = str(params.get("title") or "").strip()
    content = str(params.get("content") or "").strip()
    open_after = bool(params.get("open_in_word", True))

    if action == "open":
        try:
            target = _resolve_doc_path(folder_or_path, file_name)
        except Exception as e:
            return f"Invalid path: {e}"
        if not target.exists():
            return f"Word file not found: {target}"
        return confirm_gate.request(
            key="word_open",
            title=f"Open '{target.name}' in MS Word",
            detail=str(target),
            run=lambda: _open_in_word(target),
        )

    if action not in ("create", "write", "save", "append"):
        return f"Unknown word_writer action: '{action}'. Use create | write | save | append | open."

    if not content and not title:
        return "Provide 'title' or 'content' to write into the Word document."

    if not file_name and title and folder_or_path.lower() in ("desktop", "documents", "docs", "downloads", "home"):
        safe_slug = "".join(c if c.isalnum() or c in " _-" else "_" for c in title).strip()[:60]
        file_name = f"{safe_slug or 'assignment'}.docx"

    try:
        target = _resolve_doc_path(folder_or_path, file_name)
    except Exception as e:
        return f"Invalid Word document path: {e}"

    is_append = action == "append"
    verb = "Append to" if is_append else "Write & save"

    def _run() -> str:
        msg = _write_docx(target, title=title, content=content, append=is_append)
        if open_after and target.exists():
            open_msg = _open_in_word(target)
            return f"{msg} {open_msg}"
        return msg

    return confirm_gate.request(
        key=f"word_{action}",
        title=f"MS Word: {verb} '{target.name}'",
        detail=f"Path: {target}" + (" (opens in Word after saving)" if open_after else ""),
        run=_run,
    )


TOOL = {
    "name": "word_writer",
    "description": (
        "Creates, writes, appends, saves, and opens Microsoft Word (.docx) documents "
        "such as assignments, reports, and notes. Always gated by on-screen user confirmation "
        "before modifying files or opening Word."
    ),
    "brief": "Create, write, save, and open MS Word (.docx) documents (with user confirmation).",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "create | write | save | append | open",
            },
            "path": {
                "type": "STRING",
                "description": "Folder shortcut ('documents', 'desktop', 'downloads') or full .docx file path.",
            },
            "file_name": {
                "type": "STRING",
                "description": "File name (e.g. 'physics_assignment.docx').",
            },
            "title": {
                "type": "STRING",
                "description": "Document title / heading.",
            },
            "content": {
                "type": "STRING",
                "description": "Body text of the document (supports # / ## headings and - bullet lists).",
            },
            "open_in_word": {
                "type": "BOOLEAN",
                "description": "Whether to open the saved document in Microsoft Word (default true).",
            },
        },
        "required": ["action"],
    },
    "handler": word_writer,
}
