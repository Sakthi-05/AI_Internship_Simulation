"""Validate static evidence without extracting files onto disk."""

import hashlib
import io
import json
import re
import stat
import unicodedata
from dataclasses import dataclass
from zipfile import BadZipFile, ZIP_DEFLATED, ZIP_STORED, ZipFile

from fastapi import HTTPException

ZIP_BYTES = 5_000_000
EXTRACTED_BYTES = 20_000_000
FILE_BYTES = 500_000
EVIDENCE_CHARS = 100_000
MAX_FILES = 50
_EXTENSIONS = frozenset("""
    c cpp h hpp cs css csv dart go html java js json jsx kt kts lock md mjs cjs php py r rs rb
    sh sql swift toml ts tsx txt xml yaml yml gradle properties ipynb scss vue svelte ini cfg
    gitignore editorconfig dockerignore dockerfile makefile svg
""".split())
_DIRECTORIES = frozenset("""
    .git .venv venv env node_modules vendor dist build target __pycache__ .next .gradle
    coverage .pytest_cache bin obj .idea .cache
""".split())
_ENV_TEMPLATES = frozenset({".env.example", ".env.sample", ".env.template"})
_SECRET = re.compile(
    r"-----BEGIN (?:[A-Z ]+ )?PRIVATE KEY-----|AIza[0-9A-Za-z_-]{35}|"
    r"\b(?:gh[pousr]_[a-zA-Z0-9]{20,}|AKIA[A-Z0-9]{16}|sk-[A-Za-z0-9_-]{20,})\b|"
    r"\beyJ[A-Za-z0-9_-]+\.eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]{16,}\b|"
    r"(?im:^\s*(?:password|secret|api[_-]?key|access[_-]?token)\s*[:=]\s*(?!example|fixture|placeholder|your[_-]|dummy|test)[A-Za-z0-9_+/-]{16,}={0,2}\s*$)|"
    r"""(?im:\b(?:password|secret|api[_-]?key|access[_-]?token)\s*[:=]\s*["'](?!example|fixture|placeholder|your[_-]|dummy|test|<|\$)[^"'\r\n]{8,}["'])"""
)


@dataclass(frozen=True, slots=True)
class Evidence:
    files: dict[str, str]
    manifest: list[dict]
    digest: str


def _fail(code: str, message: str, *, entry: str | None = None):
    detail = {"code": code, "message": message}
    if entry is not None:
        detail["entry"] = entry
    raise HTTPException(422, detail)


def check_text(value: str) -> None:
    if _SECRET.search(value):
        _fail("EXPOSED_SECRET", "Remove credentials, private keys and tokens before submitting.")
    if any(char == "\x00" or (ord(char) < 32 and char not in "\r\n\t") for char in value):
        _fail("NON_TEXT_EVIDENCE", "Use readable UTF-8 text files for static evaluation.")


def _evidence(files: dict[str, str], manifest: list[dict]) -> Evidence:
    identities = sorted((item["path"], item["sha256"]) for item in manifest)
    digest = hashlib.sha256(json.dumps(identities, separators=(",", ":")).encode()).hexdigest()
    return Evidence(files, sorted(manifest, key=lambda item: item["path"]), digest)


def document_evidence(document: str) -> Evidence:
    if not document.strip() or len(document) > EVIDENCE_CHARS:
        _fail("DOCUMENT_LENGTH", "Enter a nonempty document of at most 100,000 characters.")
    check_text(document)
    normal = unicodedata.normalize("NFC", document.replace("\r\n", "\n").replace("\r", "\n"))
    normalized = "\n".join(line.rstrip() for line in normal.split("\n")).strip()
    digest = hashlib.sha256(normalized.encode()).hexdigest()
    return _evidence({"document": document}, [{"path": "document", "bytes": len(document.encode()), "sha256": digest}])


def archive_evidence(content: bytes) -> Evidence:
    if len(content) > ZIP_BYTES:
        _fail("ZIP_TOO_LARGE", "Upload a ZIP archive of at most 5 MB.")
    files, manifest, seen, file_paths, parent_paths = {}, [], set(), set(), set()
    total_bytes = total_chars = 0
    try:
        with ZipFile(io.BytesIO(content)) as archive:
            entries = archive.infolist()
            if len(entries) > MAX_FILES * 4 or sum(not entry.orig_filename.endswith(("/", "\\")) for entry in entries) > MAX_FILES:
                _fail("ZIP_FILE_COUNT", "Keep the archive to 50 files and remove unnecessary directories.")
            for entry in entries:
                raw_path = entry.orig_filename
                path = unicodedata.normalize("NFC", raw_path.replace("\\", "/")).rstrip("/")
                parts = path.split("/")
                mode = stat.S_IFMT(entry.external_attr >> 16)
                if (
                    not path or any(ord(char) < 32 or char in ':<>"|?*' for char in path)
                    or any(not part or part in {".", ".."} or part.endswith((" ", ".")) for part in parts)
                    or len(path) > 240
                ):
                    _fail("UNSAFE_ZIP_ENTRY", "Remove absolute paths, traversal and unsafe archive paths.")
                is_directory = raw_path.endswith(("/", "\\"))
                display = path if not _SECRET.search(path) else "an entry with a sensitive name"
                safe_entry = path if display == path else None
                if mode not in (0, stat.S_IFREG, stat.S_IFDIR) or (is_directory and mode == stat.S_IFREG) or (not is_directory and mode == stat.S_IFDIR):
                    _fail("UNSAFE_ZIP_ENTRY", f"Remove the unsupported link or special file: {display}.", entry=safe_entry)
                if entry.flag_bits & 1:
                    _fail("UNSAFE_ZIP_ENTRY", f"Remove encryption from archive entry: {display}.", entry=safe_entry)
                if entry.compress_type not in (ZIP_STORED, ZIP_DEFLATED):
                    _fail("UNSAFE_ZIP_ENTRY", f"Use stored or deflate compression for: {display}.", entry=safe_entry)
                lowered = [part.casefold() for part in parts]
                if any(part in _DIRECTORIES or part == ".env" or
                       (part.startswith(".env.") and not (
                           index == len(lowered) - 1 and not is_directory and part in _ENV_TEMPLATES))
                       for index, part in enumerate(lowered)):
                    _fail("PROHIBITED_ZIP_FILE", f"Remove the secret file, dependency or generated entry: {display}.", entry=safe_entry)
                key = path.casefold()
                ancestors = {"/".join(lowered[:index]) for index in range(1, len(lowered))}
                if key in seen or ancestors & file_paths or (not is_directory and key in parent_paths):
                    _fail("DUPLICATE_ZIP_PATH", f"Remove the duplicate or conflicting path: {display}.", entry=safe_entry)
                seen.add(key)
                parent_paths.update(ancestors)
                if is_directory:
                    continue
                file_paths.add(key)
                if lowered[-1] not in _ENV_TEMPLATES and lowered[-1].rsplit(".", 1)[-1] not in _EXTENSIONS:
                    _fail("UNSUPPORTED_ZIP_FILE", f"Remove the unsupported file: {display}.", entry=safe_entry)
                total_bytes += entry.file_size
                if entry.file_size > FILE_BYTES or total_bytes > EXTRACTED_BYTES:
                    _fail("EXTRACTED_SIZE", f"Check {display}: each file is limited to 500 KB and the total to 20 MB.", entry=safe_entry)
                with archive.open(entry) as stream:
                    data = stream.read(FILE_BYTES + 1)
                if len(data) != entry.file_size or len(data) > FILE_BYTES:
                    _fail("EXTRACTED_SIZE", "The extracted file exceeds its declared size.")
                value = data.decode("utf-8-sig")
                try:
                    check_text(value)
                except HTTPException as exc:
                    if exc.detail["code"] in {"EXPOSED_SECRET", "NON_TEXT_EVIDENCE"}:
                        _fail(exc.detail["code"], f"{exc.detail['message']} Check: {display}.", entry=safe_entry)
                    raise
                total_chars += len(value)
                if total_chars > EVIDENCE_CHARS:
                    _fail("EVIDENCE_TOO_LARGE", "Reduce the archive to at most 100,000 characters of static evidence.")
                files[path] = value
                manifest.append({"path": path, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()})
    except (BadZipFile, UnicodeError, NotImplementedError, RuntimeError, OSError, ValueError, EOFError):
        _fail("INVALID_ZIP", "Upload a valid, unencrypted ZIP containing readable UTF-8 files.")
    if not any(value.strip() for value in files.values()):
        _fail("EMPTY_ZIP", "Include nonempty task evidence in the ZIP.")
    return _evidence(files, manifest)
