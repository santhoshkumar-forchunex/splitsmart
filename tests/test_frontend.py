"""Static checks that the frontend and backend agree (no browser needed).

* every element id that app.js looks up with $("#...") exists in index.html,
* every form field app.js reads (form.<name>) exists as name="..." in index.html,
* every API path app.js calls exists in the FastAPI app.
"""

import re
from pathlib import Path

from app.main import app

STATIC = Path(__file__).resolve().parent.parent / "static"
JS = (STATIC / "app.js").read_text(encoding="utf-8")
HTML = (STATIC / "index.html").read_text(encoding="utf-8")


def test_element_ids_used_in_js_exist_in_html():
    used = set(re.findall(r'\$\("#([\w-]+)"\)', JS))
    defined = set(re.findall(r'\bid="([\w-]+)"', HTML))
    assert used, "no ids found - regex broken?"
    assert used - defined == set()


def test_form_fields_used_in_js_exist_in_html():
    used = set(re.findall(r"\bform\.(\w+)\.value", JS)) | set(re.findall(r"\)\.(\w+)\.value", JS))
    used -= {"split_type"}  # read via querySelector, not as form.<name>
    defined = set(re.findall(r'\bname="(\w+)"', HTML))
    assert used, "no form fields found - regex broken?"
    assert used - defined == set()


def _normalise(path: str) -> str:
    return re.sub(r"\{[^}]+\}", "{}", path)


def test_api_paths_used_in_js_exist():
    raw = {p for p in re.findall(r'[`"](/api/[^`"]*)[`"]', JS) if not p.endswith("/")}  # skip prefix checks
    used = {_normalise(re.sub(r"\$\{[^}]+\}", "{x}", p.split("?")[0])) for p in raw}  # ignore query strings
    known = {_normalise(path) for path in app.openapi()["paths"]}
    assert len(used) >= 8, used
    assert used - known == set()
