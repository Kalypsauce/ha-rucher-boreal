"""Repository consistency checks: manifest, version, translations (no Home Assistant needed)."""

from __future__ import annotations

import json
from pathlib import Path
import re

from pure_loader import PKG_DIR, load

const = load("const")


def _keys(tree: object, prefix: str = "") -> set[str]:
    if isinstance(tree, dict):
        out: set[str] = set()
        for key, value in tree.items():
            out |= _keys(value, f"{prefix}{key}.")
        return out
    return {prefix.rstrip(".")}


def test_manifest_matches_constants() -> None:
    manifest = json.loads((PKG_DIR / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["domain"] == const.DOMAIN == "rucher_boreal"
    assert manifest["version"] == const.INTEGRATION_VERSION
    assert manifest["config_flow"] is True
    assert manifest["iot_class"] == "cloud_polling"
    assert manifest["integration_type"] == "hub"


def test_hacs_json() -> None:
    hacs = json.loads((PKG_DIR.parents[1] / "hacs.json").read_text(encoding="utf-8"))
    assert hacs["name"] == "Rucher Boréal"
    assert re.fullmatch(r"\d{4}\.\d+\.\d+", hacs["homeassistant"])


def test_translations_share_the_same_keys() -> None:
    strings = json.loads((PKG_DIR / "strings.json").read_text(encoding="utf-8"))
    en = json.loads((PKG_DIR / "translations" / "en.json").read_text(encoding="utf-8"))
    fr = json.loads((PKG_DIR / "translations" / "fr.json").read_text(encoding="utf-8"))
    assert strings == en
    assert _keys(fr) == _keys(en)


def test_api_key_regex() -> None:
    assert re.fullmatch(const.API_KEY_REGEX, "rb_live_" + "a_-B9" * 8 + "xyz")
    assert not re.fullmatch(const.API_KEY_REGEX, "rb_live_short")
    assert not re.fullmatch(const.API_KEY_REGEX, "rb_test_" + "A" * 43)


def test_no_write_tools_referenced() -> None:
    """The integration is read-only: only list_* tools may be called."""
    sources = "\n".join(p.read_text(encoding="utf-8") for p in Path(PKG_DIR).glob("*.py"))
    called = set(re.findall(r'async_call_tool\(\s*"([a-z_]+)"', sources))
    assert called == {"list_apiaries", "list_devices", "list_missions"}


REPO_DIR = PKG_DIR.parents[1]
_SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", ".ruff_cache", ".venv", "node_modules"}
_TEXT_SUFFIXES = {".py", ".json", ".md", ".yml", ".yaml", ".txt", ".toml", ".ini", ".cfg"}


def _text_files() -> list[Path]:
    return [
        p
        for p in REPO_DIR.rglob("*")
        if p.is_file()
        and p.suffix in _TEXT_SUFFIXES
        and not any(part in _SKIP_DIRS or part.startswith(".venv") for part in p.relative_to(REPO_DIR).parts)
    ]


def test_no_insecure_transport_in_sources() -> None:
    """TLS must always be verified and nothing may use cleartext HTTP (the API key is a bearer secret)."""
    forbidden = ("ssl=False", "verify_ssl", "http://", "CERT_NONE", "check_hostname")
    for path in Path(PKG_DIR).rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        for needle in forbidden:
            assert needle not in text, f"{needle!r} found in {path.name}"


def test_no_base_url_option_left() -> None:
    """The endpoint is a constant: no configurable base URL anywhere in the integration."""
    for path in Path(PKG_DIR).rglob("*"):
        if path.suffix in {".py", ".json"}:
            assert "BASE_URL" not in path.read_text(encoding="utf-8"), path.name
    assert not hasattr(const, "CONF_BASE_URL")
    assert const.MCP_ENDPOINT == "https://rucherboreal.com/api/mcp"


def test_no_personal_data_in_repository() -> None:
    """No e-mail address (except the public contact), local OS path or home directory in any text file."""
    email = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
    local_paths = [r"[A-Za-z]:\\(?:Users|DATA|dev)\b", r"/home/\w+", r"/Users/\w+"]
    allowed_emails = {"contact@rucherboreal.com"}
    for path in _text_files():
        if path.name == "test_repo.py":  # holds the patterns themselves
            continue
        text = path.read_text(encoding="utf-8")
        found = set(email.findall(text)) - allowed_emails
        assert not found, f"e-mail address in {path.name}: {found}"
        for pattern in local_paths:
            assert not re.search(pattern, text), f"local path in {path.name}"


def test_sample_data_uses_only_obviously_fake_ids() -> None:
    """Sample UUIDs are repeating-digit placeholders; the key is a dummy."""
    text = (PKG_DIR.parents[1] / "tests" / "sample_data.py").read_text(encoding="utf-8")
    uuids = re.findall(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", text)
    assert uuids
    for value in uuids:
        assert len(set(value.replace("-", ""))) <= 4, value
    assert 'API_KEY = "rb_live_" + "A" * 43' in text


def test_workflow_is_least_privilege_and_pinned() -> None:
    """validate.yml: read-only token, no persisted credentials, every action pinned to a full commit SHA."""
    text = (REPO_DIR / ".github" / "workflows" / "validate.yml").read_text(encoding="utf-8")
    assert re.search(r"^permissions:\s*\n\s+contents: read\s*$", text, re.MULTILINE)
    uses = re.findall(r"^\s*-?\s*uses:\s*(\S+)(.*)$", text, re.MULTILINE)
    assert uses
    for ref, rest in uses:
        assert re.fullmatch(r"[\w./-]+@[0-9a-f]{40}", ref), ref
        assert rest.strip().startswith("# "), f"missing version comment for {ref}"
    assert text.count("persist-credentials: false") == text.count("actions/checkout@")


def test_requirements_are_pinned() -> None:
    lines = [
        line.strip()
        for line in (REPO_DIR / "requirements_test.txt").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    ]
    assert lines
    for line in lines:
        assert re.fullmatch(r"[A-Za-z0-9_.-]+==[\w.]+", line), line


def test_security_docs_exist() -> None:
    security = (REPO_DIR / "SECURITY.md").read_text(encoding="utf-8")
    assert "contact@rucherboreal.com" in security
    assert (REPO_DIR / ".github" / "dependabot.yml").exists()
