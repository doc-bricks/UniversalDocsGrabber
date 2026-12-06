# -*- coding: utf-8 -*-
"""High-End Architecture, Localization, P-022 & Performance Contract Tests (TW-UDG-04..06)."""

from __future__ import annotations

import ast
import os
from datetime import date
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QDate
from PySide6.QtWidgets import QApplication

import cli
import UniversalDocsGrabberV1 as app
from translator import TranslationSystem, get_translator

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def qapp():
    inst = QApplication.instance()
    if inst is None:
        inst = QApplication([])
    return inst


def test_export_core_ui_free_and_gui_cli_schema_parity(tmp_path):
    """TW-UDG-05: export_core is UI-free and unifies GUI + CLI on schema docsgrabber-library 1.0."""
    import export_core

    core_source = (ROOT / "export_core.py").read_text(encoding="utf-8")
    tree = ast.parse(core_source)
    imported_roots = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported_roots.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported_roots.add(node.module.split(".")[0])
    assert "PySide6" not in imported_roots

    assert export_core.EXPORT_SCHEMA == "docsgrabber-library"
    assert export_core.EXPORT_SCHEMA_VERSION == "1.0"
    assert app.EXPORT_SCHEMA == "docsgrabber-library"
    assert app.EXPORT_SCHEMA_VERSION == "1.0"
    assert cli.EXPORT_SCHEMA == "docsgrabber-library"
    assert cli.EXPORT_SCHEMA_VERSION == "1.0"

    # Extended Windows/DOS device names
    for raw_dev in ("CON.pdf", "NUL", "COM0.txt", "LPT0.doc", "COM¹.pdf", "LPT².png"):
        sanitized = export_core.sanitize_filename(raw_dev)
        assert sanitized.startswith("file_"), f"Expected file_ prefix for {raw_dev}, got {sanitized}"

    downloads = tmp_path / "UnivDocs"
    cat_dir = downloads / "Invoices" / "Rechnungen"
    cat_dir.mkdir(parents=True)
    pdf_path = cat_dir / "inv_01.pdf"
    pdf_path.write_bytes(b"%PDF-1.4 parity test")

    gui_payload = app.build_library_export_payload(
        profiles=[
            app.SearchProfile(
                "p-1",
                "Invoices",
                "Finance",
                "Primary",
                query_subject="Invoice",
                target_folder="Invoices",
                override_settings=app.DownloadSettings(
                    auto_categorize=True,
                    max_emails_per_run=75,
                    category_rules=[{"keyword": "invoice", "folder": "Rechnungen"}],
                ),
            )
        ],
        accounts=[app.MailAccount("Primary", "imap.example.org", "user@example.org")],
        documents=[app.Document("Invoices", "inv_01.pdf", "2026-11-20", str(pdf_path))],
        global_settings=app.DownloadSettings(
            max_emails_per_run=30,
            category_rules=[{"keyword": "steuer", "folder": "Steuer"}],
        ),
        base_path=downloads,
        scheduler_interval=30,
    )

    cli_payload = cli.build_library_export_payload(
        base_path_str=str(downloads),
        global_settings={
            "max_emails_per_run": 30,
            "category_rules": [{"keyword": "steuer", "folder": "Steuer"}],
        },
        profiles=[
            {
                "id": "p-1",
                "name": "Invoices",
                "group": "Finance",
                "account_name": "Primary",
                "query_subject": "Invoice",
                "target_folder": "Invoices",
                "active": True,
                "override_settings": {
                    "auto_categorize": True,
                    "max_emails_per_run": 75,
                    "category_rules": [{"keyword": "invoice", "folder": "Rechnungen"}],
                },
            }
        ],
        accounts=[{"name": "Primary"}],
        scheduler_interval=30,
        documents=[{"profile": "Invoices", "filename": "inv_01.pdf", "date": "2026-11-20", "path": str(pdf_path)}],
    )

    assert gui_payload["schema"] == cli_payload["schema"] == "docsgrabber-library"
    assert gui_payload["schema_version"] == cli_payload["schema_version"] == "1.0"
    assert gui_payload["accounts"] == cli_payload["accounts"]
    assert gui_payload["documents"] == cli_payload["documents"]
    assert gui_payload["categories"] == cli_payload["categories"]
    assert gui_payload["profiles"] == cli_payload["profiles"]
    assert gui_payload["profiles"][0]["effective_settings"]["max_emails_per_run"] == 75

    rechnungen_cat = next(c for c in gui_payload["categories"] if c["name"] == "Rechnungen")
    assert rechnungen_cat["document_count"] == 1
    assert rechnungen_cat["rule_count"] == 1
    assert "profile_rule" in rechnungen_cat["sources"]
    assert "document_path" in rechnungen_cat["sources"]
    assert isinstance(rechnungen_cat["source"], str) and rechnungen_cat["source"]


def test_query_builder_dialog_language_independent_across_six_languages(qapp):
    """TW-UDG-04: QueryBuilderDialog uses index-based presets across all 6 languages and swaps inverted dates."""
    orig_lang = get_translator().current_lang
    today = date.today()
    seen_preset_labels = set()

    try:
        for lang in TranslationSystem.SUPPORTED_LANGUAGES:
            get_translator().set_language(lang)
            dlg = app.QueryBuilderDialog()
            assert dlg.cb_time.count() == 4
            seen_preset_labels.add(dlg.cb_time.itemText(1))

            # Index 0: All -> dates disabled, no after:/before:
            dlg.cb_time.setCurrentIndex(0)
            assert dlg.de_from.isEnabled() is False
            assert dlg.de_to.isEnabled() is False
            dlg.generate()
            q0 = dlg.get_query()
            assert "after:" not in q0 and "before:" not in q0

            # Index 1: This year -> after:<year>/01/01
            dlg.cb_time.setCurrentIndex(1)
            assert dlg.de_from.isEnabled() is False
            dlg.generate()
            q1 = dlg.get_query()
            assert f"after:{today.year}/01/01" in q1
            assert "before:" not in q1

            # Index 2: Last year -> after:<year-1>/01/01 before:<year-1>/12/31
            dlg.cb_time.setCurrentIndex(2)
            assert dlg.de_from.isEnabled() is False
            dlg.generate()
            q2 = dlg.get_query()
            assert f"after:{today.year - 1}/01/01" in q2
            assert f"before:{today.year - 1}/12/31" in q2

            # Index 3: Custom -> dates enabled + inverted date range auto-swapped
            dlg.cb_time.setCurrentIndex(3)
            assert dlg.de_from.isEnabled() is True
            assert dlg.de_to.isEnabled() is True
            dlg.de_from.setDate(QDate(2026, 8, 20))
            dlg.de_to.setDate(QDate(2026, 2, 10))
            dlg.generate()
            q3 = dlg.get_query()
            assert "after:2026/02/10" in q3
            assert "before:2026/08/20" in q3
            dlg.close()

        # Verify QueryBuilderDialog actually localized its preset labels across languages
        assert len(seen_preset_labels) >= 5
        assert app.QueryBuilderDialog._qdate_to_pydate(QDate()) == today
    finally:
        get_translator().set_language(orig_lang)


def test_configurable_max_emails_per_run_and_ui_persistence(qapp, tmp_path, monkeypatch):
    """TW-UDG-06: max_emails_per_run defaults to 30, supports custom caps and 0=unlimited, and persists via UI/CLI."""
    assert app.DownloadSettings().max_emails_per_run == 30
    assert app.DownloadSettings.from_dict({"max_emails_per_run": -7}).max_emails_per_run == 0
    assert app.DownloadSettings.from_dict({"max_emails_per_run": "invalid"}).max_emails_per_run == 30
    assert app.DownloadSettings.from_dict({"max_emails_per_run": float("inf")}).max_emails_per_run == 30
    assert app.DownloadSettings.from_dict({"max_emails_per_run": float("nan")}).max_emails_per_run == 30

    prof = app.SearchProfile("p1", "BatchProf", "G", "Acc", query_subject="Invoice")
    worker = app.GrabberWorker([prof], [], app.DownloadSettings(), tmp_path, [])

    uids_45 = [str(i).encode("ascii") for i in range(1, 46)]

    class FakeImap:
        capabilities = (b"IMAP4rev1",)

        def uid(self, cmd, *_args):
            if cmd == "search":
                return "OK", [b" ".join(uids_45)]
            return "OK", []

    fetched = []
    monkeypatch.setattr(worker, "process_email", lambda _c, uid, *_a: fetched.append(uid))

    # 1. Default 30 -> last 30 (16..45)
    worker.process_profile(FakeImap(), prof, app.DownloadSettings(max_emails_per_run=30))
    assert len(fetched) == 30 and fetched[0] == b"16" and fetched[-1] == b"45"

    # 2. Custom cap 5 -> last 5 (41..45)
    fetched.clear()
    worker.process_profile(FakeImap(), prof, app.DownloadSettings(max_emails_per_run=5))
    assert fetched == [b"41", b"42", b"43", b"44", b"45"]

    # 3. Unlimited 0 -> all 45 (1..45)
    fetched.clear()
    worker.process_profile(FakeImap(), prof, app.DownloadSettings(max_emails_per_run=0))
    assert len(fetched) == 45 and fetched[0] == b"1" and fetched[-1] == b"45"

    # UI + Config + CLI persistence roundtrip
    cfg_file = tmp_path / "config_v1.json"
    docs_file = tmp_path / "documents.json"
    monkeypatch.setattr(app, "CONFIG_FILE", cfg_file)
    monkeypatch.setattr(app, "DOCS_DB", docs_file)

    win = app.MainWindow()
    try:
        assert win.sp_max_emails.value() == 30
        win.sp_max_emails.setValue(0)
        win.save_glob()
        assert win.global_settings.max_emails_per_run == 0

        pdlg = app.ProfileDialog(
            [app.MailAccount("Acc", "imap.example.org", "u@example.org")],
            global_settings=win.global_settings,
        )
        pdlg.inp_name.setText("UnlimitedProf")
        pdlg.gb_over.setChecked(True)
        pdlg.sp_max_emails.setValue(120)
        built_prof = pdlg.get_profile()
        pdlg.close()
        assert built_prof.override_settings is not None
        assert built_prof.override_settings.max_emails_per_run == 120

        win.profiles = [built_prof]
        win.save_config()
    finally:
        win._scheduler_timer.stop()
        win.close()

    _, cli_settings, cli_profiles, _, _, _ = cli.load_data(str(cfg_file), str(docs_file))
    assert cli_settings["max_emails_per_run"] == 0
    assert cli_profiles[0]["override_settings"]["max_emails_per_run"] == 120

    # Legacy / negative / non-finite override_settings normalization in cli.load_data
    legacy_cfg = tmp_path / "legacy_config.json"
    legacy_cfg.write_text(
        '{"global_settings": {"max_emails_per_run": Infinity}, '
        '"profiles": ['
        '{"name": "LegacyMissing", "override_settings": {"download_attachments": true}}, '
        '{"name": "LegacyNeg", "override_settings": {"max_emails_per_run": -9}}, '
        '{"name": "LegacyInf", "override_settings": {"max_emails_per_run": Infinity}}'
        ']}',
        encoding="utf-8",
    )
    _, leg_settings, leg_profiles, _, _, _ = cli.load_data(str(legacy_cfg), str(docs_file))
    assert leg_settings["max_emails_per_run"] == 30
    assert leg_profiles[0]["override_settings"]["max_emails_per_run"] == 30
    assert leg_profiles[1]["override_settings"]["max_emails_per_run"] == 0
    assert leg_profiles[2]["override_settings"]["max_emails_per_run"] == 30


def test_size_prebucketed_deduplication_and_o1_db_index(tmp_path, monkeypatch):
    """HE-UDG-04: run_deduplication skips unique-size files, protects indexed/protected files, and keeps O(1) _db_paths."""
    unique_a = tmp_path / "unique_101.pdf"
    unique_b = tmp_path / "unique_202.pdf"
    unique_c = tmp_path / "unique_303.pdf"
    unique_a.write_bytes(b"A" * 101)
    unique_b.write_bytes(b"B" * 202)
    unique_c.write_bytes(b"C" * 303)

    dup_payload = b"%PDF-1.4 identical duplicate content" * 12  # 432 bytes
    # Name 'aaa_untracked.pdf' sorts lexicographically BEFORE 'zzz_canonical.pdf'
    # to prove indexed DB files take deterministic precedence over lexicographic order!
    untracked_dup = tmp_path / "aaa_untracked.pdf"
    canonical_doc = tmp_path / "zzz_canonical.pdf"
    temp_inflight = tmp_path / ".tmp_inflight_write.pdf"
    atomic_io_tmp = tmp_path / ".aaa_untracked.pdf.tmp.1234_deadbeef"
    ocr_temp_pdf = tmp_path / "scan_ocr.temp.pdf"
    diag_tmp = tmp_path / ".write_test_12345.tmp"
    protected_cfg = tmp_path / "config_v1.json"

    untracked_dup.write_bytes(dup_payload)
    canonical_doc.write_bytes(dup_payload)
    temp_inflight.write_bytes(dup_payload)
    atomic_io_tmp.write_bytes(dup_payload)
    ocr_temp_pdf.write_bytes(dup_payload)
    diag_tmp.write_bytes(dup_payload)
    protected_cfg.write_bytes(dup_payload)

    # Second collision pair: orphaned atomic_io temp vs unindexed real document
    orphan_payload = b"%PDF-1.4 unindexed real document vs orphan tmp" * 11
    orphan_atomic_tmp = tmp_path / ".aaa_doc.pdf.tmp.9999_cafebabe"
    unindexed_real_doc = tmp_path / "zzz_unindexed_real.pdf"
    orphan_atomic_tmp.write_bytes(orphan_payload)
    unindexed_real_doc.write_bytes(orphan_payload)

    worker = app.GrabberWorker([], [], app.DownloadSettings(enable_hash_check=True), tmp_path, [])
    worker.add_db("Invoices", canonical_doc.name, "2026-11-20", str(canonical_doc), "s@example.org", "Subj")
    worker.add_db("Invoices", canonical_doc.name, "2026-11-20", str(canonical_doc), "s@example.org", "Subj")
    assert len(worker.db) == 1
    assert str(canonical_doc) in worker._db_paths

    hashed_files = []
    real_hash = app.calculate_file_hash

    def counting_hash(p):
        hashed_files.append(Path(p))
        return real_hash(p)

    monkeypatch.setattr(app, "calculate_file_hash", counting_hash)
    monkeypatch.setattr(app, "get_default_protected_paths", lambda base_dir=None: {protected_cfg.resolve()})

    worker.run_deduplication()

    # Only the 2 colliding regular non-protected, non-.tmp_ files may be hashed!
    assert len(hashed_files) == 2
    assert canonical_doc.exists(), "Indexed canonical document must be preserved over untracked duplicate"
    assert not untracked_dup.exists(), "Untracked duplicate must be removed"
    assert unindexed_real_doc.exists(), "Unindexed real file must never be deleted in favor of .tmp. orphan"
    assert temp_inflight.exists(), "In-flight .tmp_ file must never be touched by deduplication"
    assert atomic_io_tmp.exists(), "atomic_io .<name>.tmp.<pid>_<uuid> file must never be touched"
    assert ocr_temp_pdf.exists(), "OCR *.temp.pdf file must never be touched"
    assert diag_tmp.exists(), "Stack diagnostic *.tmp file must never be touched"
    assert protected_cfg.exists(), "Protected config file must never be touched by deduplication"
    assert [d.path for d in worker.db] == [str(canonical_doc)]


def test_policy_p022_skill_md_llm_txt_and_cwd_safe_basetemp():
    """TW-UDG-06 & HE-UDG-05: Verify SKILL.md, llm.txt, CWD-safe conftest.py basetemp, and setuptools py-modules."""
    skill_path = ROOT / "SKILL.md"
    llm_pointer_path = ROOT / "llm.txt"
    conftest_path = ROOT / "conftest.py"

    assert skill_path.is_file(), "SKILL.md required by Policy P-022"
    skill_text = skill_path.read_text(encoding="utf-8")
    assert skill_text.startswith("---\n")
    assert "name:" in skill_text and "description:" in skill_text
    for flag in ("--list-profiles", "--list-documents", "--export-library", "--export-csv", "--diagnose", "--json"):
        assert flag in skill_text
    assert "CLI Exit Codes" in skill_text
    assert "Non-Goals" in skill_text
    for doc_ref in ("llms.txt", "EXPORTFORMAT.md", "README.md"):
        assert doc_ref in skill_text

    spec_text = (ROOT / "UniversalDocsGrabber.spec").read_text(encoding="utf-8")
    for bundled in ("export_core.py", "SKILL.md", "llms.txt", "llm.txt"):
        assert bundled in spec_text

    assert llm_pointer_path.is_file(), "llm.txt pointer required by Policy P-022"
    llm_text = llm_pointer_path.read_text(encoding="utf-8").strip()
    assert "llms.txt" in llm_text and "SKILL.md" in llm_text

    pyproject_text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert "--basetemp=" not in pyproject_text, "Relative --basetemp in addopts violates T-20261114-932985855"
    assert '"export_core"' in pyproject_text or "'export_core'" in pyproject_text

    assert conftest_path.is_file(), "conftest.py must configure CWD-independent basetemp"
    conftest_text = conftest_path.read_text(encoding="utf-8")
    assert ".pytest_temp" in conftest_text and "rootpath" in conftest_text
