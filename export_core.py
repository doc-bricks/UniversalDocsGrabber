#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""UI-free domain core for path sanitization, SHA-256 hashing, and redacted library export.

Shared by both the PySide6 desktop application (UniversalDocsGrabberV1.py) and the
headless automation CLI (cli.py) so schema identifiers, redaction rules, category
inference, and Windows/DOS device-name guards remain 100% identical across surfaces.
"""

from __future__ import annotations

import hashlib
import math
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Set

EXPORT_SCHEMA = "docsgrabber-library"
EXPORT_SCHEMA_VERSION = "1.0"
DEFAULT_LIBRARY_FILENAME = "docsgrabber-library-v1.json"
DEFAULT_GROUP = "Allgemein"
DEFAULT_MAX_EMAILS_PER_RUN = 30
DEFAULT_FORMATS = ("pdf", "docx", "doc", "jpg", "png")

_RESERVED_DEVICE_NAMES: Set[str] = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    "CLOCK$",
    "CONIN$",
    "CONOUT$",
    *(f"COM{i}" for i in range(0, 10)),
    *(f"LPT{i}" for i in range(0, 10)),
    "COM¹",
    "COM²",
    "COM³",
    "LPT¹",
    "LPT²",
    "LPT³",
}


def extract_field(item: Any, field_name: str, default: Any = "") -> Any:
    """Safely extracts a field from either a mapping or a dataclass/object instance."""
    if item is None:
        return default
    if isinstance(item, dict):
        val = item.get(field_name, default)
        return default if val is None else val
    val = getattr(item, field_name, default)
    return default if val is None else val


def normalize_max_emails_per_run(
    value: Any,
    default: int = DEFAULT_MAX_EMAILS_PER_RUN,
) -> int:
    """Normalizes max_emails_per_run (0 = unlimited, >0 = last N matching UIDs)."""
    if value is None or isinstance(value, bool):
        return default
    if isinstance(value, float) and not math.isfinite(value):
        return default
    try:
        parsed = int(value)
    except (TypeError, ValueError, OverflowError):
        return default
    return max(0, parsed)


def sanitize_filename(name: str) -> str:
    """Sanitizes filenames for cross-platform safety, length bounds, and Windows device names."""
    if not name or not isinstance(name, str):
        return "unnamed"
    cleaned = re.sub(r"[^\w\s\.-]", "", name)
    cleaned = re.sub(r"\s+", "_", cleaned)
    result = cleaned.strip().rstrip(". ")[:100].rstrip(". ")
    if not result:
        return "unnamed"
    stem = result.split(".")[0].upper()
    if result.upper() in _RESERVED_DEVICE_NAMES or stem in _RESERVED_DEVICE_NAMES:
        result = f"file_{result}"
    return result


def build_account_ref(account_name: Optional[str]) -> str:
    """Builds a stable, redacted SHA-256 reference for a mail account."""
    if not account_name or not str(account_name).strip():
        return "account-unknown"
    normalized = str(account_name).strip().encode("utf-8")
    digest = hashlib.sha256(normalized).hexdigest()[:12]
    return f"account-{digest}"


def redact_path_hint(path_value: Optional[str | Path], base_path: Path) -> dict:
    """Redacts absolute filesystem paths to relative hints under base_path or basenames."""
    if not path_value or not isinstance(path_value, (str, Path)):
        return {"kind": "basename", "value": ""}
    path = Path(path_value)
    try:
        rel_path = path.resolve(strict=False).relative_to(base_path.resolve(strict=False))
        return {"kind": "relative", "value": rel_path.as_posix()}
    except (ValueError, TypeError, OSError):
        return {"kind": "basename", "value": path.name}


def infer_document_category(
    path_value: Optional[str | Path],
    base_path: Path,
    profile_name: str,
    target_folder: str = "",
) -> str:
    """Infers an optional category subfolder under the profile or target folder."""
    if not path_value or not isinstance(path_value, (str, Path)):
        return ""
    profile_folder = sanitize_filename(profile_name or "")
    target_folder_sanitized = sanitize_filename(target_folder) if target_folder else ""
    path = Path(path_value)
    try:
        rel_path = path.resolve(strict=False).relative_to(base_path.resolve(strict=False))
    except (ValueError, TypeError, OSError):
        return ""

    parts = list(rel_path.parts[:-1])
    if len(parts) < 2:
        return ""
    if parts[0] == profile_folder or (
        target_folder_sanitized and parts[0] == target_folder_sanitized
    ):
        return parts[1]
    return ""


def calculate_file_hash(
    path: Optional[Path | str],
    on_error: Optional[Callable[[Path, Exception], None]] = None,
) -> Optional[str]:
    """Calculates cryptographic SHA-256 hex digest of a file using 64 KiB buffered reads."""
    if not path:
        return None
    file_path = Path(path)
    digest = hashlib.sha256()
    try:
        with open(file_path, "rb") as handle:
            for chunk in iter(lambda: handle.read(65536), b""):
                digest.update(chunk)
        return digest.hexdigest()
    except (FileNotFoundError, PermissionError, OSError, TypeError) as exc:
        if on_error is not None:
            on_error(file_path, exc)
        return None


def _extract_rule_folder(rule: Any) -> str:
    if isinstance(rule, dict):
        raw = rule.get("folder", "")
    elif hasattr(rule, "folder"):
        raw = getattr(rule, "folder", "")
    else:
        raw = ""
    return raw.strip() if isinstance(raw, str) else ""


def collect_category_entries(
    global_settings: Any,
    profiles: Sequence[Any],
    documents: Sequence[Any],
    base_path: Path,
) -> List[dict]:
    """Collects unified category metadata across global rules, profile overrides, and document paths."""
    category_map: Dict[str, Dict[str, Any]] = {}
    profile_target_map = {
        extract_field(p, "name", ""): extract_field(p, "target_folder", "")
        for p in profiles
        if p is not None
    }

    def ensure_entry(name: str) -> Optional[Dict[str, Any]]:
        cleaned = name.strip() if isinstance(name, str) else ""
        if not cleaned:
            return None
        return category_map.setdefault(
            cleaned,
            {
                "name": cleaned,
                "sources": set(),
                "profile_names": set(),
                "rule_count": 0,
                "document_count": 0,
            },
        )

    global_rules = extract_field(global_settings, "category_rules", []) or []
    for rule in global_rules:
        folder = _extract_rule_folder(rule)
        entry = ensure_entry(folder)
        if entry is not None:
            entry["sources"].add("global_rule")
            entry["rule_count"] += 1

    for profile in profiles:
        if profile is None:
            continue
        prof_name = extract_field(profile, "name", "")
        over = extract_field(profile, "override_settings", None)
        if over is not None:
            profile_rules = extract_field(over, "category_rules", []) or []
            for rule in profile_rules:
                folder = _extract_rule_folder(rule)
                entry = ensure_entry(folder)
                if entry is not None:
                    entry["sources"].add("profile_rule")
                    if prof_name:
                        entry["profile_names"].add(prof_name)
                    entry["rule_count"] += 1

    for doc in documents:
        if doc is None:
            continue
        doc_path = extract_field(doc, "path", "")
        doc_prof = extract_field(doc, "profile", "")
        target_folder = profile_target_map.get(doc_prof, "")
        cat = infer_document_category(doc_path, base_path, doc_prof, target_folder)
        entry = ensure_entry(cat)
        if entry is not None:
            entry["sources"].add("document_path")
            if doc_prof:
                entry["profile_names"].add(doc_prof)
            entry["document_count"] += 1

    result: List[dict] = []
    for name, entry in sorted(category_map.items()):
        sorted_sources = sorted(entry["sources"])
        result.append(
            {
                "name": name,
                "source": ", ".join(sorted_sources) if sorted_sources else "unknown",
                "sources": sorted_sources,
                "profile_names": sorted(entry["profile_names"]),
                "rule_count": entry["rule_count"],
                "document_count": entry["document_count"],
            }
        )
    return result


def build_library_export_payload(
    *,
    profiles: Sequence[Any],
    accounts: Sequence[Any],
    documents: Sequence[Any],
    global_settings: Any,
    base_path: Path | str,
    scheduler_interval: int = 0,
    exported_at: Optional[datetime] = None,
    app_name: str = "UniversalDocsGrabber",
    app_version: str = "1.1.7",
    hash_fn: Callable[[Path], Optional[str]] = calculate_file_hash,
) -> dict:
    """Builds the canonical redacted Web/PWA companion payload (schema docsgrabber-library 1.0)."""
    resolved_base = Path(base_path)
    export_dt = exported_at or datetime.now().astimezone()
    export_timestamp = export_dt.isoformat(timespec="seconds")

    account_refs = {
        extract_field(a, "name", ""): build_account_ref(extract_field(a, "name", ""))
        for a in accounts
        if a is not None
    }
    profile_target_map = {
        extract_field(p, "name", ""): extract_field(p, "target_folder", "")
        for p in profiles
        if p is not None
    }

    documents_by_profile: Dict[str, List[dict]] = {}
    exported_documents: List[dict] = []

    for doc in documents:
        if doc is None:
            continue
        raw_path = extract_field(doc, "path", "")
        doc_path = Path(raw_path) if raw_path else None
        exists = doc_path.exists() if doc_path else False
        prof_name = extract_field(doc, "profile", "")
        target_folder = profile_target_map.get(prof_name, "")
        category = infer_document_category(raw_path, resolved_base, prof_name, target_folder)

        exported_doc = {
            "profile_name": prof_name,
            "filename": extract_field(doc, "filename", ""),
            "document_date": extract_field(doc, "date", ""),
            "file_type": doc_path.suffix.lower().lstrip(".") if doc_path else "",
            "category": category or None,
            "path_hint": redact_path_hint(raw_path, resolved_base),
            "status": "available" if exists else "missing",
            "sha256": hash_fn(doc_path) if exists and doc_path else None,
        }
        exported_documents.append(exported_doc)
        documents_by_profile.setdefault(prof_name, []).append(exported_doc)

    exported_profiles: List[dict] = []
    profile_stats: List[dict] = []

    for profile in profiles:
        if profile is None:
            continue
        prof_name = extract_field(profile, "name", "")
        over = extract_field(profile, "override_settings", None)
        effective_settings = over if over is not None else global_settings
        profile_docs = documents_by_profile.get(prof_name, [])
        last_doc_date = max(
            (d["document_date"] for d in profile_docs if d.get("document_date")),
            default=None,
        )

        acc_name = extract_field(profile, "account_name", "")
        acc_ref = account_refs.get(acc_name, build_account_ref(acc_name))

        filters_obj = extract_field(profile, "filters", None)
        if isinstance(filters_obj, dict):
            f_subject = filters_obj.get("subject", "") or ""
            f_sender = filters_obj.get("sender", "") or ""
            f_since = filters_obj.get("since", "") or ""
            f_gmail = filters_obj.get("gmail_query", "") or ""
        else:
            f_subject = extract_field(profile, "query_subject", "")
            f_sender = extract_field(profile, "query_sender", "")
            f_since = extract_field(profile, "query_since", "")
            f_gmail = extract_field(profile, "gmail_query", "")

        cat_rules = extract_field(effective_settings, "category_rules", []) or []
        raw_formats = extract_field(effective_settings, "formats", None)
        if raw_formats is None and (
            effective_settings is None
            or (isinstance(effective_settings, dict) and "formats" not in effective_settings)
        ):
            formats_list = list(DEFAULT_FORMATS)
        else:
            formats_list = list(raw_formats or [])
        active_flag = bool(extract_field(profile, "active", True))

        exported_profiles.append(
            {
                "id": extract_field(profile, "id", ""),
                "name": prof_name,
                "group": extract_field(profile, "group", DEFAULT_GROUP) or DEFAULT_GROUP,
                "active": active_flag,
                "account_ref": acc_ref,
                "target_folder": extract_field(profile, "target_folder", ""),
                "filters": {
                    "subject": f_subject,
                    "sender": f_sender,
                    "since": f_since,
                    "gmail_query": f_gmail,
                },
                "effective_settings": {
                    "download_attachments": bool(
                        extract_field(effective_settings, "download_attachments", True)
                    ),
                    "convert_body_to_pdf": bool(
                        extract_field(effective_settings, "convert_body_to_pdf", True)
                    ),
                    "convert_all_to_pdf": bool(
                        extract_field(effective_settings, "convert_all_to_pdf", False)
                    ),
                    "enable_hash_check": bool(
                        extract_field(effective_settings, "enable_hash_check", False)
                    ),
                    "auto_categorize": bool(
                        extract_field(effective_settings, "auto_categorize", False)
                    ),
                    "max_emails_per_run": normalize_max_emails_per_run(
                        extract_field(
                            effective_settings,
                            "max_emails_per_run",
                            DEFAULT_MAX_EMAILS_PER_RUN,
                        ),
                        default=DEFAULT_MAX_EMAILS_PER_RUN,
                    ),
                    "category_rule_count": len(cat_rules),
                    "formats": list(formats_list),
                },
                "document_count": len(profile_docs),
                "last_document_date": last_doc_date,
            }
        )

        profile_stats.append(
            {
                "profile_name": prof_name,
                "document_count": len(profile_docs),
                "last_document_date": last_doc_date,
                "active": active_flag,
            }
        )

    exported_accounts = [
        {
            "ref": account_refs.get(
                extract_field(a, "name", ""),
                build_account_ref(extract_field(a, "name", "")),
            ),
            "profile_count": sum(
                1
                for p in profiles
                if p is not None
                and extract_field(p, "account_name", "") == extract_field(a, "name", "")
            ),
        }
        for a in accounts
        if a is not None
    ]

    categories = collect_category_entries(
        global_settings=global_settings,
        profiles=profiles,
        documents=documents,
        base_path=resolved_base,
    )

    return {
        "schema": EXPORT_SCHEMA,
        "schema_version": EXPORT_SCHEMA_VERSION,
        "app": {
            "name": app_name,
            "version": app_version,
            "exported_at": export_timestamp,
        },
        "capabilities": {
            "redacted": True,
            "contains_credentials": False,
            "contains_document_files": False,
            "contains_mail_body_text": False,
        },
        "base_path_hint": {
            "kind": "basename",
            "value": resolved_base.name,
        },
        "accounts": exported_accounts,
        "profiles": exported_profiles,
        "categories": categories,
        "documents": exported_documents,
        "run_summary": {
            "exported_profile_count": len(exported_profiles),
            "active_profile_count": sum(
                1 for p in profiles if p is not None and bool(extract_field(p, "active", True))
            ),
            "exported_document_count": len(exported_documents),
            "scheduler_interval_minutes": scheduler_interval,
            "profile_stats": profile_stats,
        },
    }
