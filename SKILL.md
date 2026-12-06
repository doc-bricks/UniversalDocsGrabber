---
name: universaldocsgrabber
description: Local-first desktop and headless CLI tool for IMAP/Gmail attachment harvesting, PDF conversion, OCR, SHA-256 deduplication, and redacted Web/PWA library exports.
---

# UniversalDocsGrabber — Agent & Automation Skill (Policy P-022)

`UniversalDocsGrabber` (`doc-bricks/UniversalDocsGrabber`, v1.1.7) provides dual-use access for human operators (PySide6 desktop GUI + offline Web/PWA companion) and AI agents / automation pipelines (`cli.py` + UI-free `export_core.py`) with zero cloud egress.

## Architecture & Entry Surfaces

- **Headless CLI (`cli.py`):** Display-free JSON/text inspection, redacted companion export (`docsgrabber-library` `1.0`), CSV export with CWE-1236 formula-injection protection, and stack diagnostics.
- **UI-Free Domain Core (`export_core.py`):** Pure-Python path sanitization, Windows/DOS device-name protection, buffered SHA-256 hashing, category inference, and redacted payload assembly without `PySide6`.
- **Desktop GUI (`UniversalDocsGrabberV1.py`):** PySide6 application with OS Keyring credential storage (`keyring`), IMAP `UTF8=ACCEPT` / `X-GM-RAW` search, configurable `max_emails_per_run` (`30` default, `0` = unlimited), OCR (`pytesseract` + `pdf2image`), and 6-language UI (`de`, `en`, `es`, `zh`, `ja`, `ru`).
- **Offline Web/PWA Companion (`web_companion/`):** Static zero-dependency browser viewer reading redacted `docsgrabber-library-v1.json` exports locally.

## Headless CLI Usage (`--json` Recommended for Agents)

Always pass `--json` when invoking `cli.py` from an agent or automation script so stdout emits deterministic UTF-8 JSON without interactive dialogs:

```bash
# Version inquiry
python cli.py --version

# Runtime stack & storage writability diagnostics
python cli.py --diagnose --json

# List configured search profiles or masked IMAP accounts
python cli.py --list-profiles --json
python cli.py --list-accounts --json

# Query indexed documents (supports --profile, --category, and --limit 0 for all)
python cli.py --list-documents --profile "Rechnungen" --category "Steuer" --limit 0 --json

# Generate redacted Web/PWA companion export (schema: docsgrabber-library 1.0)
python cli.py --export-library ./docsgrabber-library-v1.json --json

# Export document index as UTF-8-BOM semicolon CSV (formula-injection safe)
python cli.py --export-csv ./documents_export.csv --json
```

### Custom Multi-Tenant / Test Paths

Override the default runtime directory (`~/.univ_docs_grabber/`) explicitly via:
- `--config <path/to/config_v1.json>`
- `--documents-db <path/to/documents.json>`

### CLI Exit Codes

- `0` — Command succeeded (or `--diagnose` confirmed core stack + storage writability ready).
- `1` — Export failed due to OS I/O error or `atomic_io` protected-path guard (`PermissionError`), or `--diagnose` detected missing core components / unwritable storage.
- `2` — Invalid CLI flags or mutually exclusive action conflict (`argparse`).

## Non-Goals & Current CLI Boundaries

- **No Headless Live IMAP Fetch in `cli.py` (v1.1.7):** Live IMAP connection, credential retrieval from OS Keyring, attachment downloading, and OCR execution currently run through the desktop application (`UniversalDocsGrabberV1.py`, manual Start or built-in scheduler). Extracting a `QThread`-free `imap_core.py` for `cli.py --run-profiles` is tracked as follow-up `TW-UDG-07`.
- **One-Way Redacted Companion Export:** `web_companion/` is a read-only local viewer; there is no cloud sync and no write-back import into `config_v1.json` or `documents.json`.

## Python API (`export_core.py`)

Agents and downstream Python tools that do not need Qt can import `export_core` directly:

```python
from pathlib import Path
import export_core

payload = export_core.build_library_export_payload(
    profiles=profiles,
    accounts=accounts,
    documents=documents,
    global_settings=global_settings,
    base_path=Path("./Downloads/UnivDocs"),
    scheduler_interval=30,
)
```

## Safety & Governance Invariants

1. **Zero Cloud Egress (`INV-LOCAL-01`):** Never transmit documents, mail bodies, or account credentials to external APIs.
2. **Credential Protection (`INV-CRED-03` & `INV-REDACT-04`):** Passwords reside in OS Keyring; `--list-accounts` masks passwords (`***MASKED***`), and `--export-library` emits hashed `account-<sha256[:12]>` references only.
3. **Atomic Path-Protected Writes:** Internal files (`config_v1.json`, `documents.json`, `token.json`) and transient `.tmp` / `.temp.pdf` artifacts are guarded by `atomic_io` and excluded from deduplication.
4. **Configurable UID Windowing:** `DownloadSettings.max_emails_per_run` defaults to `30` (`0` = process all matching UIDs without cap).

## Further Documentation

- Machine-readable repository summary & invariants: [llms.txt](llms.txt) (pointer: [llm.txt](llm.txt))
- Redacted Web/PWA export specification: [EXPORTFORMAT.md](EXPORTFORMAT.md)
- Full user & architecture documentation: [README.md](README.md) / [README-DE.md](README-DE.md)
