"""Write files only when their content changed (keeps iCloud/Dropbox/Obsidian sync quiet)."""
import os

STATS = {"written": 0, "unchanged": 0}


def dump_page(doc):
    """THE format of a source/albums/albumN/data/page_N.json file: indent 1, UTF-8 (no \\u escapes), no trailing newline.
    Every script (and any ad hoc edit) must write page files through this, so a file never changes format and a
    diff only ever shows real changes. lint_data.py checks it."""
    import json
    return json.dumps(doc, ensure_ascii=False, indent=1)


def write_if_changed(path, data):
    """data: str (utf-8) or bytes. Returns True if the file was written."""
    b = data.encode("utf-8") if isinstance(data, str) else data
    try:
        with open(path, "rb") as fh:
            if fh.read() == b:
                STATS["unchanged"] += 1
                return False
    except FileNotFoundError:
        pass
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(b)
    STATS["written"] += 1
    return True


def summary():
    return f"files written: {STATS['written']}, unchanged (left alone): {STATS['unchanged']}"
