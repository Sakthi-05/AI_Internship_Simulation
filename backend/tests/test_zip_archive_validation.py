import io
import stat
from pathlib import Path
from zipfile import ZIP_BZIP2, ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo

import pytest
from fastapi import HTTPException

from app.services.internship_submission_evidence import archive_evidence
from app.services import internship_submission_evidence as evidence_module


def archive(entries, compression=ZIP_DEFLATED):
    stream = io.BytesIO()
    with ZipFile(stream, "w", compression) as output:
        for name, value in entries:
            output.writestr(name, value)
    return stream.getvalue()


@pytest.mark.parametrize("name", ["python", "powershell"])
def test_generated_project_archives(name):
    path = Path(__file__).resolve().parents[2] / "examples" / f"fastapi-foundation-{name}.zip"
    if not path.exists():
        pytest.skip("local reproduction archive is not available")
    with ZipFile(path) as source:
        for entry in source.infolist():
            print(repr(entry.filename), oct(entry.external_attr >> 16), entry.create_system, entry.compress_type, entry.flag_bits)
    assert "app/main.py" in archive_evidence(path.read_bytes()).files


@pytest.mark.parametrize("compression", [ZIP_STORED, ZIP_DEFLATED])
def test_source_metadata_and_windows_separators(compression):
    permissions = ZipInfo("app/core/config.py")
    permissions.create_system = 3
    permissions.external_attr = 0o644 << 16
    regular = ZipInfo("app/main.py")
    regular.create_system = 3
    regular.external_attr = (stat.S_IFREG | 0o644) << 16
    data = archive([("app\\", ""), (r"app\__init__.py", ""),
                    (permissions, "SETTING = True"), (regular, "print('ok')")], compression)
    evidence = archive_evidence(data)
    assert evidence.files["app/__init__.py"] == ""
    assert "app/core/config.py" in evidence.files


@pytest.mark.parametrize("entries,code", [
    ([(r"app\..\secret.py", "x")], "UNSAFE_ZIP_ENTRY"),
    ([(r"\absolute.py", "x")], "UNSAFE_ZIP_ENTRY"),
    ([("/absolute.py", "x")], "UNSAFE_ZIP_ENTRY"),
    ([("C:/absolute.py", "x")], "UNSAFE_ZIP_ENTRY"),
    ([("node_modules/package.json", "{}")], "PROHIBITED_ZIP_FILE"),
    ([("app/.env", "EXAMPLE=value")], "PROHIBITED_ZIP_FILE"),
    ([("app/a.py", "a"), (r"app\a.py", "b")], "DUPLICATE_ZIP_PATH"),
    ([("app/a.py", "a"), ("APP/A.py", "b")], "DUPLICATE_ZIP_PATH"),
    ([("app/file.py", "a"), ("app/file.py/other.py", "b")], "DUPLICATE_ZIP_PATH"),
    ([("nested.zip", "PK")], "UNSUPPORTED_ZIP_FILE"),
    ([("main.py", "x" * 500001)], "EXTRACTED_SIZE"),
    ([("main.py", "x" * 100001)], "EVIDENCE_TOO_LARGE"),
    ([(f"{i}.py", "x") for i in range(51)], "ZIP_FILE_COUNT"),
])
def test_unsafe_entries_remain_rejected(entries, code):
    with pytest.raises(HTTPException) as exc:
        archive_evidence(archive(entries))
    assert exc.value.detail["code"] == code


@pytest.mark.parametrize("file_type", [stat.S_IFLNK, stat.S_IFIFO, stat.S_IFCHR])
def test_special_unix_files_are_rejected(file_type):
    info = ZipInfo("app/link.py")
    info.create_system = 3
    info.external_attr = (file_type | 0o644) << 16
    with pytest.raises(HTTPException) as exc:
        archive_evidence(archive([(info, "target")]))
    assert exc.value.detail["code"] == "UNSAFE_ZIP_ENTRY"
    assert exc.value.detail["entry"] == "app/link.py"


def test_encryption_and_unsupported_compression():
    data = archive([("app/main.py", "x")], ZIP_STORED)
    # Set the encrypted flag in local and central directory headers.
    encrypted = bytearray(data)
    central = encrypted.index(b"PK\x01\x02")
    encrypted[6] |= 1
    encrypted[central + 8] |= 1
    for payload in (bytes(encrypted), archive([("app/main.py", "x")], ZIP_BZIP2)):
        with pytest.raises(HTTPException) as exc:
            archive_evidence(payload)
        assert exc.value.detail["code"] == "UNSAFE_ZIP_ENTRY"


def test_secret_content_is_not_exposed():
    secret = "-----BEGIN PRIVATE KEY-----"
    with pytest.raises(HTTPException) as exc:
        archive_evidence(archive([("notes.md", secret)]))
    assert exc.value.detail["code"] == "EXPOSED_SECRET"
    assert exc.value.detail["entry"] == "notes.md"
    assert secret not in str(exc.value.detail)


def test_aggregate_and_compressed_limits(monkeypatch):
    payload = archive([("a.py", "123456"), ("b.py", "123456")])
    monkeypatch.setattr(evidence_module, "EXTRACTED_BYTES", 10)
    with pytest.raises(HTTPException) as exc:
        archive_evidence(payload)
    assert exc.value.detail["code"] == "EXTRACTED_SIZE"
    monkeypatch.setattr(evidence_module, "ZIP_BYTES", 10)
    with pytest.raises(HTTPException) as exc:
        archive_evidence(payload)
    assert exc.value.detail["code"] == "ZIP_TOO_LARGE"


def test_unicode_normalization_conflict_and_safe_secret_example():
    with pytest.raises(HTTPException) as exc:
        archive_evidence(archive([("café.py", "a"), ("cafe\u0301.py", "b")]))
    assert exc.value.detail["code"] == "DUPLICATE_ZIP_PATH"
    result = archive_evidence(archive([("README.md", 'api_key = "your_api_key_here"')]))
    assert "README.md" in result.files


@pytest.mark.parametrize("path", [".env.example", ".env.sample", ".env.template",
                                   "project/config/.env.example", r"project\config\.env.sample"])
def test_safe_environment_templates(path):
    evidence = archive_evidence(archive([(path, "DATABASE_URL=postgresql://localhost/example\n")]))
    assert path.replace("\\", "/") in evidence.files


@pytest.mark.parametrize("path", [".env", ".env.local", ".env.production", ".env.example.local",
                                   "nested/.env.production", ".env.example/config.py", ".env.example/"])
def test_environment_files_and_template_directories_rejected(path):
    with pytest.raises(HTTPException) as exc:
        archive_evidence(archive([(path, "not a secret")]))
    assert exc.value.detail["code"] == "PROHIBITED_ZIP_FILE"


@pytest.mark.parametrize("path", [".env.example", "nested/.env.sample", r"nested\.env.template"])
def test_template_content_is_still_checked_for_secrets(path):
    secret = "-----BEGIN PRIVATE KEY-----"
    with pytest.raises(HTTPException) as exc:
        archive_evidence(archive([(path, secret)]))
    assert exc.value.detail["code"] == "EXPOSED_SECRET"
    assert secret not in str(exc.value.detail)


def test_template_exceptions_do_not_bypass_security():
    for entries, code in [
        ([("../.env.example", "SAFE=1")], "UNSAFE_ZIP_ENTRY"),
        ([("node_modules/.env.example", "SAFE=1")], "PROHIBITED_ZIP_FILE"),
        ([("project/.env.example", "a"), (r"project\.env.example", "b")], "DUPLICATE_ZIP_PATH"),
    ]:
        with pytest.raises(HTTPException) as exc:
            archive_evidence(archive(entries))
        assert exc.value.detail["code"] == code
    link = ZipInfo(".env.example")
    link.create_system = 3
    link.external_attr = (stat.S_IFLNK | 0o777) << 16
    with pytest.raises(HTTPException) as exc:
        archive_evidence(archive([(link, "target")]))
    assert exc.value.detail["code"] == "UNSAFE_ZIP_ENTRY"


def test_representative_fastapi_with_template():
    project = Path(__file__).resolve().parents[2] / "examples" / "fastapi_foundation"
    if not (project / "app/main.py").exists():
        pytest.skip("local synthetic FastAPI example is not available")
    files = [(path.relative_to(project).as_posix(), path.read_bytes())
             for path in project.rglob("*") if path.is_file() and "__pycache__" not in path.parts
             and ".pytest_cache" not in path.parts]
    files.append((".env.example", "APP_DATABASE_URL=postgresql://localhost/internship\n"))
    evidence = archive_evidence(archive(files))
    assert "app/main.py" in evidence.files and ".env.example" in evidence.files


def test_zip_endpoint_returns_structured_validation_feedback(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.api.routes import internship_submissions as route
    from app.core.database import get_db
    from app.core.security import require_student

    class FakeSession:
        def commit(self):
            pass

    app = FastAPI()
    app.include_router(route.router)
    app.dependency_overrides[get_db] = lambda: FakeSession()
    app.dependency_overrides[require_student] = lambda: "synthetic-student"
    monkeypatch.setattr(route.submissions, "authorize_zip", lambda *args: None)
    path = "/api/internships-v2/workspaces/00000000-0000-0000-0000-000000000001/task/00000000-0000-0000-0000-000000000002/submissions/zip"
    with TestClient(app) as client:
        response = client.post(path, params={"request_id": "00000000-0000-0000-0000-000000000003"},
                               content=archive([("node_modules/a.js", "x")]),
                               headers={"Content-Type": "application/zip"})
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "PROHIBITED_ZIP_FILE"
    assert "node_modules/a.js" in response.json()["detail"]["message"]


def test_zip_endpoint_accepts_valid_source_bytes(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.api.routes import internship_submissions as route
    from app.core.database import get_db
    from app.core.security import require_student

    class FakeSession:
        def commit(self):
            pass

    app = FastAPI()
    app.include_router(route.router)
    app.dependency_overrides[get_db] = lambda: FakeSession()
    app.dependency_overrides[require_student] = lambda: "synthetic-student"
    monkeypatch.setattr(route.submissions, "authorize_zip", lambda *args: None)
    captured = []
    def save(*args, archive):
        captured.append(archive)
        return {"id": "00000000-0000-0000-0000-000000000004", "version": 1, "format": "zip",
                "submitted_at": "2026-01-01T00:00:00Z", "manifest": archive.manifest, "status": "submitted"}
    monkeypatch.setattr(route.submissions, "submit", save)
    path = "/api/internships-v2/workspaces/00000000-0000-0000-0000-000000000001/task/00000000-0000-0000-0000-000000000002/submissions/zip"
    with TestClient(app) as client:
        response = client.post(path, params={"request_id": "00000000-0000-0000-0000-000000000003"},
                               content=archive([(r"app\main.py", "print('ok')")]),
                               headers={"Content-Type": "application/zip"})
    assert response.status_code == 200
    assert captured[0].files == {"app/main.py": "print('ok')"}
