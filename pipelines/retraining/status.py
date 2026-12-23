"""Atomic JSON status files shared by the request handlers and failure callbacks."""

import json


def write_status(path, content):
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(content, ensure_ascii=False, indent=2), encoding='utf-8')
    temporary.replace(path)
