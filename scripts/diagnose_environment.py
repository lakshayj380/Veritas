#!/usr/bin/env python3
"""Cross-Machine Environment Diagnostic Tool for MedSecure.

Generates a sanitized environment fingerprint for local debugging and
cross-machine comparison (macOS, Linux, Windows) without exposing any secrets,
API keys, or patient records.
"""

from __future__ import annotations

import json
import os
import platform
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path


def get_git_info(repo_root: Path) -> dict:
    info = {"commit": None, "branch": None, "is_dirty": False, "ahead_behind": None}
    try:
        commit = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=repo_root, text=True, stderr=subprocess.DEVNULL
        ).strip()
        info["commit"] = commit
    except Exception:
        pass

    try:
        branch = subprocess.check_output(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=repo_root, text=True, stderr=subprocess.DEVNULL
        ).strip()
        info["branch"] = branch
    except Exception:
        pass

    try:
        status = subprocess.check_output(
            ["git", "status", "--porcelain"], cwd=repo_root, text=True, stderr=subprocess.DEVNULL
        ).strip()
        info["is_dirty"] = len(status) > 0
    except Exception:
        pass

    try:
        upstream = subprocess.check_output(
            ["git", "status", "-sb"], cwd=repo_root, text=True, stderr=subprocess.DEVNULL
        ).splitlines()[0]
        info["ahead_behind"] = upstream
    except Exception:
        pass

    return info


def get_python_info() -> dict:
    in_venv = sys.prefix != sys.base_prefix
    packages = {}
    key_pkgs = [
        "fastapi", "uvicorn", "pydantic", "sqlalchemy", "pymupdf",
        "pytesseract", "pillow", "opencv-python-headless", "spacy",
        "firebase_admin", "cryptography", "pytest"
    ]
    try:
        import importlib.metadata
        for pkg in key_pkgs:
            try:
                packages[pkg] = importlib.metadata.version(pkg)
            except Exception:
                packages[pkg] = "MISSING"
    except Exception:
        pass

    return {
        "version": platform.python_version(),
        "executable": sys.executable,
        "is_venv": in_venv,
        "venv_path": sys.prefix if in_venv else None,
        "key_packages": packages,
    }


def get_node_info() -> dict:
    info = {"node": None, "npm": None}
    node_path = shutil.which("node")
    if node_path:
        try:
            info["node"] = subprocess.check_output([node_path, "-v"], text=True, stderr=subprocess.DEVNULL).strip()
        except Exception:
            pass
    npm_path = shutil.which("npm")
    if npm_path:
        try:
            info["npm"] = subprocess.check_output([npm_path, "-v"], text=True, stderr=subprocess.DEVNULL).strip()
        except Exception:
            pass
    return info


def get_docker_info() -> dict:
    info = {"docker": None, "compose": None, "daemon_running": False}
    docker_path = shutil.which("docker")
    if docker_path:
        try:
            info["docker"] = subprocess.check_output([docker_path, "--version"], text=True, stderr=subprocess.DEVNULL).strip()
            # check if daemon is reachable
            subprocess.check_output([docker_path, "info"], text=True, stderr=subprocess.DEVNULL)
            info["daemon_running"] = True
        except Exception:
            info["daemon_running"] = False
    return info


def get_tesseract_diagnostics() -> dict:
    diag = {
        "in_path": shutil.which("tesseract"),
        "tesseract_cmd_env": os.environ.get("MEDSHIELD_TESSERACT_CMD"),
        "standard_locations_found": [],
        "version": None,
        "languages": [],
        "can_import_pytesseract": False,
        "ocr_verifier_ready": False,
    }

    candidates = [
        "/opt/homebrew/bin/tesseract",
        "/usr/local/bin/tesseract",
        "/usr/bin/tesseract",
        "C:\\Program Files\\Tesseract-OCR\\tesseract.exe",
        "C:\\Program Files (x86)\\Tesseract-OCR\\tesseract.exe",
    ]
    for c in candidates:
        if os.path.isfile(c) and os.access(c, os.X_OK):
            diag["standard_locations_found"].append(c)

    chosen_bin = diag["tesseract_cmd_env"] or diag["in_path"] or (diag["standard_locations_found"][0] if diag["standard_locations_found"] else None)

    if chosen_bin and os.path.exists(chosen_bin):
        try:
            ver = subprocess.check_output([chosen_bin, "--version"], text=True, stderr=subprocess.DEVNULL).splitlines()[0]
            diag["version"] = ver
            langs_out = subprocess.check_output([chosen_bin, "--list-langs"], text=True, stderr=subprocess.DEVNULL).splitlines()[1:]
            diag["languages"] = [l.strip() for l in langs_out if l.strip()]
        except Exception as e:
            diag["error"] = str(e)

    try:
        import pytesseract
        diag["can_import_pytesseract"] = True
        if chosen_bin:
            pytesseract.pytesseract.tesseract_cmd = chosen_bin
        langs = set(pytesseract.get_languages(config=""))
        diag["pytesseract_languages"] = sorted(list(langs))
        if any(l in langs for l in ("eng", "hin")):
            diag["ocr_verifier_ready"] = True
    except Exception as e:
        diag["pytesseract_error"] = str(e)

    return diag


def check_storage_and_database(repo_root: Path) -> dict:
    backend_data = repo_root / "backend" / "data"
    diag = {
        "data_dir_exists": backend_data.is_dir(),
        "blobs_dir_writable": False,
        "keys_dir_exists": False,
        "master_key_present": False,
        "sqlite_db_present": False,
        "sqlite_tables": [],
        "firebase_sa_present": False,
        "shared_env_local_present": (repo_root / ".env.local").is_file(),
    }

    blobs_dir = backend_data / "blobs"
    if blobs_dir.is_dir() and os.access(blobs_dir, os.W_OK):
        diag["blobs_dir_writable"] = True

    keys_dir = backend_data / "keys"
    diag["keys_dir_exists"] = keys_dir.is_dir()
    diag["master_key_present"] = (keys_dir / "master.key").is_file()

    sa_file = backend_data / "firebase-service-account.json"
    diag["firebase_sa_present"] = sa_file.is_file()

    db_file = backend_data / "medshield.db"
    if db_file.is_file():
        diag["sqlite_db_present"] = True
        try:
            conn = sqlite3.connect(f"file:{db_file}?mode=ro", uri=True)
            cursor = conn.cursor()
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
            diag["sqlite_tables"] = sorted([r[0] for r in cursor.fetchall()])
            conn.close()
        except Exception as e:
            diag["sqlite_error"] = str(e)

    return diag


def main():
    repo_root = Path(__file__).resolve().parent.parent
    os_info = {
        "system": platform.system(),
        "release": platform.release(),
        "version": platform.version(),
        "machine": platform.machine(),
        "processor": platform.processor(),
    }

    report = {
        "timestamp": platform.uname().node,
        "os": os_info,
        "git": get_git_info(repo_root),
        "python": get_python_info(),
        "node": get_node_info(),
        "docker": get_docker_info(),
        "tesseract_ocr": get_tesseract_diagnostics(),
        "storage_and_db": check_storage_and_database(repo_root),
    }

    if "--json" in sys.argv:
        print(json.dumps(report, indent=2))
        return

    print("=" * 60)
    print("MEDSECURE ENVIRONMENT DIAGNOSTIC REPORT")
    print("=" * 60)
    print(f"OS: {os_info['system']} {os_info['release']} ({os_info['machine']})")
    print(f"Git: Branch={report['git']['branch']} Commit={report['git']['commit'][:10] if report['git']['commit'] else 'None'} Dirty={report['git']['is_dirty']}")
    print(f"Python: {report['python']['version']} ({report['python']['executable']})")
    print(f"Virtualenv: {report['python']['venv_path']}")
    print(f"Node / npm: Node={report['node']['node']} npm={report['node']['npm']}")
    print(f"Docker: {report['docker']['docker'] or 'Not found'}")
    print("\n--- OCR / Tesseract Diagnostics ---")
    tess = report["tesseract_ocr"]
    print(f"Tesseract in PATH: {tess['in_path']}")
    print(f"Standard Binaries Found: {tess['standard_locations_found']}")
    print(f"Tesseract Version: {tess['version']}")
    print(f"Languages: {tess['languages']}")
    print(f"OCR Verifier Ready: {tess['ocr_verifier_ready']}")
    if not tess['ocr_verifier_ready']:
        print("  [!] WARNING: OCR verification will cause Outcome.INCOMPLETE on PDFs/images")

    print("\n--- Storage & Database Diagnostics ---")
    st = report["storage_and_db"]
    print(f"SQLite DB Present: {st['sqlite_db_present']} (Tables: {len(st['sqlite_tables'])})")
    print(f"Blobs Directory Writable: {st['blobs_dir_writable']}")
    print(f"Master Key Present: {st['master_key_present']}")
    print(f"Firebase Service Account: {st['firebase_sa_present']}")
    print(f"Shared .env.local: {st['shared_env_local_present']}")
    print("=" * 60)


if __name__ == "__main__":
    main()
