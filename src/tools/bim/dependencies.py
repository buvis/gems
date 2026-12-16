from __future__ import annotations

import functools
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol

from buvis.pybase.zettel.infrastructure.query import output_formatter, query_spec_parser

if TYPE_CHECKING:
    from buvis.pybase.result import CommandResult
    from buvis.pybase.zettel.domain.interfaces.expression_evaluator import ExpressionEvaluator
    from buvis.pybase.zettel.domain.interfaces.zettel_formatter import ZettelFormatter
    from buvis.pybase.zettel.domain.interfaces.zettel_repository import ZettelRepository
    from buvis.pybase.zettel.domain.templates import HookRunner, ZettelTemplate
    from buvis.pybase.zettel.domain.value_objects.query_spec import QuerySpec

    from bim.commands.doc.audit.audit import AuditServices
    from bim.commands.doc.migrate.migrate_layout import MigrateServices
    from bim.commands.doc.shared.classifier import Classifier
    from bim.commands.doc.shared.extractor import Extractor
    from bim.commands.doc.shared.issuers import IssuerRegistry
    from bim.commands.doc.shared.ocr import OCRRunner
    from bim.commands.doc.shared.pipeline import Pipeline
    from bim.commands.doc.shared.settings_models import DocSettings
    from bim.commands.doc.shared.state_db import StateDB
    from bim.commands.doc.shared.zettel_writer import ZettelWriter
    from bim.commands.doc.triage.triage import TriageApproveServices, TriageListServices
    from bim.commands.tx.shared.paths import TiromexPaths
    from bim.settings import BimSettings
    from bim.shared.llm import Backend, LLMBackendSettings
    from bim.shared.mirrors import MirrorRoots


def get_tiromex_paths(settings: BimSettings) -> TiromexPaths:
    """Resolve the tiromex paths from ``path_zettelkasten`` and ``tiromex_folder``.

    Raises:
        ValueError: When the folder name is bad or the zettelkasten is missing.
    """
    from bim.commands.tx.shared.paths import resolve_tiromex

    return resolve_tiromex(Path(settings.path_zettelkasten).expanduser(), settings.tiromex_folder)


def get_mirror_roots(settings: BimSettings) -> MirrorRoots:
    """Build the mirror roots from the ``mirrors`` setting."""
    from bim.shared.mirrors import build_mirror_roots

    return build_mirror_roots(settings.mirrors)


def get_tx_backend(settings: BimSettings, name: str | None = None) -> Backend:
    """Build the tx LLM backend ``name`` (default: the ``tx.backend`` setting) for an unattended run.

    ``claude`` needs no ``llm`` entry: the default adapter settings stand in when it is absent.

    Raises:
        LLMConfigError: The name is unknown, or the backend is not safe unattended.
    """
    from bim.shared.llm import ClaudeBackendSettings, build_registry

    name = name or settings.tx.backend
    entries = dict(settings.llm)
    if name == "claude" and name not in entries:
        entries[name] = ClaudeBackendSettings(kind="claude")
    return build_registry(entries).get(name, unattended=True)


class TxCommand(Protocol):
    """A built ``bim tx`` command; ``execute`` runs it."""

    def execute(self) -> CommandResult: ...


_TX_VERBS = ("status", "validate", "ingest", "maintain")


def _tx_args_error(settings: BimSettings, args: Mapping[str, object]) -> str | None:
    """Return why ``args`` are bad for ``build_tx_command``, or ``None``. Unknown keys are ignored."""
    for key in ("dry_run", "json"):
        if key in args and not isinstance(args[key], bool):
            return f"{key} must be true or false, got {args[key]!r}"
    if "backend" in args:
        backend = args["backend"]
        if not isinstance(backend, str):
            return f"backend must be a string, got {backend!r}"
        if backend != "claude" and backend not in settings.llm:
            return f"unknown LLM backend {backend!r}; configured: {sorted(settings.llm)}"
    for key, top in (("max_sources", 100), ("timeout", None)):
        value = args.get(key)
        if key in args and (
            isinstance(value, bool) or not isinstance(value, int) or value < 1 or (top is not None and value > top)
        ):
            bound = f"from 1 to {top}" if top is not None else "of at least 1"
            return f"{key} must be an integer {bound}, got {value!r}"
    if not isinstance(args.get("path"), Path | None):
        return f"path must be a path, got {args['path']!r}"
    return None


def _build_tx_ingest(
    settings: BimSettings, paths: TiromexPaths, args: Mapping[str, object]
) -> TxCommand | CommandResult:
    from buvis.pybase.result import CommandResult

    from bim.commands.tx.ingest import CommandTxIngest, IngestLimits
    from bim.commands.tx.shared.git import tx_identity
    from bim.shared.llm import LLMConfigError

    dry_run = args.get("dry_run") is True
    backend = None
    if not dry_run:
        name = args.get("backend")
        try:
            backend = get_tx_backend(settings, name if isinstance(name, str) else None)
        except LLMConfigError as exc:
            return CommandResult(success=False, error=str(exc))
    tx = settings.tx
    max_sources, timeout, path = args.get("max_sources"), args.get("timeout"), args.get("path")
    limits = IngestLimits(
        max_sources=max_sources if isinstance(max_sources, int) else tx.max_sources_per_run,
        timeout_seconds=timeout if isinstance(timeout, int) else tx.source_timeout_seconds,
        max_body_lines=tx.max_zettel_body_lines,
        settle_minutes=tx.mirror_settle_minutes,
    )
    return CommandTxIngest(
        paths,
        get_mirror_roots(settings),
        backend=backend,
        identity=tx_identity(tx),
        limits=limits,
        path=path if isinstance(path, Path) else None,
        dry_run=dry_run,
    )


def build_tx_command(verb: str, settings: BimSettings, args: Mapping[str, object]) -> TxCommand | CommandResult:
    """Build the tx ``verb`` command; bad args, folder or backend give a failed result, a bad verb ValueError."""
    from buvis.pybase.result import CommandResult

    if verb not in _TX_VERBS:
        raise ValueError(f"unknown tx verb {verb!r}; expected one of {', '.join(_TX_VERBS)}")
    error = _tx_args_error(settings, args)
    if error is not None:
        return CommandResult(success=False, error=error)
    try:
        paths = get_tiromex_paths(settings)
    except ValueError as exc:
        return CommandResult(success=False, error=str(exc))
    tx = settings.tx
    if verb == "status":
        from bim.commands.tx.status import CommandTxStatus

        return CommandTxStatus(
            paths,
            maintenance_window_days=tx.maintenance_window_days,
            prune_window_days=tx.prune_window_days,
            pruning_enabled=tx.pruning_enabled,
            mirrors=get_mirror_roots(settings),
            settle_minutes=tx.mirror_settle_minutes,
            max_sources=tx.max_sources_per_run,
        )
    if verb == "validate":
        from bim.commands.tx.validate import CommandTxValidate

        as_json = args.get("json") is True
        return CommandTxValidate(
            paths, as_json=as_json, max_body_lines=tx.max_zettel_body_lines, mirrors=get_mirror_roots(settings)
        )
    if verb == "maintain":
        from bim.commands.tx.maintain import CommandTxMaintain
        from bim.commands.tx.shared.git import tx_identity

        return CommandTxMaintain(
            paths,
            identity=tx_identity(tx),
            max_body_lines=tx.max_zettel_body_lines,
            prune_window_days=tx.prune_window_days,
            pruning_enabled=tx.pruning_enabled,
            dry_run=args.get("dry_run") is True,
        )
    return _build_tx_ingest(settings, paths, args)


def get_repo(*, extensions: list[str] | None = None) -> ZettelRepository:
    from buvis.pybase.zettel.infrastructure.persistence.markdown_zettel_repository.markdown_zettel_repository import (
        MarkdownZettelRepository,
    )

    return MarkdownZettelRepository(extensions=extensions)


def get_formatter() -> ZettelFormatter:
    from buvis.pybase.zettel.infrastructure.formatting.markdown_zettel_formatter.markdown_zettel_formatter import (
        MarkdownZettelFormatter,
    )

    return MarkdownZettelFormatter()


def get_evaluator() -> ExpressionEvaluator:
    from buvis.pybase.zettel.infrastructure.query.expression_engine import python_eval

    return python_eval


def get_templates() -> dict[str, ZettelTemplate]:
    from buvis.pybase.zettel.infrastructure.persistence.template_loader import discover_templates

    return discover_templates(get_evaluator())


def get_hook_runner(path_projects: Path | None = None) -> HookRunner:
    from buvis.pybase.zettel.infrastructure.persistence.template_loader import run_template_hooks

    return functools.partial(run_template_hooks, path_projects=path_projects)


def get_cache_path() -> str:
    from buvis.pybase.zettel.infrastructure.persistence.markdown_zettel_repository.markdown_zettel_repository import (
        _default_cache_path,
    )

    return _default_cache_path()


def parse_query_file(path: str) -> QuerySpec:
    return query_spec_parser.parse_query_file(path)


def parse_query_spec(raw: dict[str, Any]) -> QuerySpec:
    return query_spec_parser.parse_query_spec(raw)


def parse_query_string(yaml_str: str) -> QuerySpec:
    return query_spec_parser.parse_query_string(yaml_str)


def resolve_query_file(name_or_path: str, *, bundled_dir: Path | None = None) -> Path:
    return query_spec_parser.resolve_query_file(name_or_path, bundled_dir=bundled_dir)


def list_query_files(*, bundled_dir: Path | None = None) -> dict[str, Path]:
    return query_spec_parser.list_query_files(bundled_dir=bundled_dir)


def format_query_csv(rows: list[dict[str, Any]], columns: list[str]) -> str:
    return output_formatter.format_csv(rows, columns)


def format_query_html(rows: list[dict[str, Any]], columns: list[str]) -> str:
    return output_formatter.format_html(rows, columns)


def format_query_json(rows: list[dict[str, Any]], columns: list[str]) -> str:
    return output_formatter.format_json(rows, columns)


def format_query_jsonl(rows: list[dict[str, Any]], columns: list[str]) -> str:
    return output_formatter.format_jsonl(rows, columns)


def format_query_kanban(
    rows: list[dict[str, Any]],
    columns: list[str],
    group_by: str,
) -> None:
    output_formatter.format_kanban(rows, columns, group_by)


def format_query_markdown(rows: list[dict[str, Any]], columns: list[str]) -> str:
    return output_formatter.format_markdown(rows, columns)


def format_query_pdf(rows: list[dict[str, Any]], columns: list[str]) -> bytes:
    return output_formatter.format_pdf(rows, columns)


def format_query_table(rows: list[dict[str, Any]], columns: list[str]) -> None:
    output_formatter.format_table(rows, columns)


# --------- doc subsystem factories ---------
#
# These factories wire the bim doc subsystem. Imports are deferred to keep the
# module loadable without the optional [doc] extra installed; bim show / bim
# query continue to work without ocrmypdf, requests, or pdfminer present.


def get_state_db(settings: DocSettings) -> StateDB:
    from bim.commands.doc.shared.state_db import StateDB as _StateDB

    state_dir = settings.paths.state_dir
    if state_dir is None:
        raise ValueError("DocSettings.paths.state_dir is not set")
    return _StateDB.open(state_dir / "state.db")


class IssuersFileError(Exception):
    """``issuers.yml`` is missing, unreadable or invalid."""


def _load_issuer_registry(issuers_file: Path) -> IssuerRegistry:
    """Load the issuer registry from the resolved ``issuers_file``.

    The path is taken as a direct argument so callers (notably
    ``get_pipeline`` and ``get_issuer_registry``) that have already resolved
    and validated ``settings.paths.issuers_file`` don't have to repeat the
    ``None`` guard.
    """
    import yaml

    from bim.commands.doc.shared.issuers import load_registry

    try:
        return load_registry(issuers_file)
    except FileNotFoundError as exc:
        raise IssuersFileError(f"issuers file not found: {issuers_file}") from exc
    except (OSError, ValueError, TypeError, RuntimeError, yaml.YAMLError) as exc:
        raise IssuersFileError(f"cannot load issuers file {issuers_file}: {exc}") from exc


@dataclass(frozen=True)
class ServicesBundle:
    """Issuer-registry trio returned by ``get_issuer_registry``.

    ``CommandPromote`` needs the loaded registry, the resolved YAML path, and
    the flock path together to register new issuers atomically. Bundling the
    triple in a named dataclass keeps the call site self-documenting and lets
    future fields be added without breaking positional unpacking.
    """

    registry: IssuerRegistry
    registry_path: Path
    lock_path: Path


def get_issuer_registry(settings: DocSettings) -> ServicesBundle:
    """Load the issuer registry into a :class:`ServicesBundle`.

    Used by ``CommandPromote`` which needs all three fields to register new
    issuers under flock and atomically rewrite the registry file.
    """
    issuers_file = settings.paths.issuers_file
    state_dir = settings.paths.state_dir
    if issuers_file is None or state_dir is None:
        raise ValueError("DocSettings.paths.{issuers_file,state_dir} is not set")
    return ServicesBundle(
        registry=_load_issuer_registry(issuers_file),
        registry_path=issuers_file,
        lock_path=state_dir / "issuers.lock",
    )


def get_ocr_runner(settings: DocSettings) -> OCRRunner:
    from bim.commands.doc.shared.ocr import OCRRunner as _OCRRunner

    state_dir = settings.paths.state_dir
    if state_dir is None:
        raise ValueError("DocSettings.paths.state_dir is not set")
    return _OCRRunner(settings=settings, state_dir=state_dir)


def get_classifier(settings: DocSettings, llm: Mapping[str, LLMBackendSettings] | None = None) -> Classifier:
    from bim.commands.doc.shared.classifier import Classifier as _Classifier

    return _Classifier(settings.classifier, llm=llm)


def get_extractor(settings: DocSettings, llm: Mapping[str, LLMBackendSettings] | None = None) -> Extractor:
    from bim.commands.doc.shared.extractor import Extractor as _Extractor

    return _Extractor(settings.classifier, llm=llm)


def get_zettel_writer(settings: DocSettings, repo: ZettelRepository) -> ZettelWriter:
    from bim.commands.doc.shared.zettel_writer import ZettelWriter as _ZettelWriter

    return _ZettelWriter(
        repo=repo,
        vault_root=settings.paths.vault_root,
        vault_documents_subdir=settings.paths.vault_documents_subdir,
    )


def get_health_checker() -> Callable[..., None]:
    from bim.commands.doc.shared.health import check_health

    return check_health


def get_pipeline(
    settings: DocSettings, repo: ZettelRepository, llm: Mapping[str, LLMBackendSettings] | None = None
) -> Pipeline:
    """Wire all doc subsystem services and return a ready-to-run Pipeline.

    The classifier, extractor and pipeline share one resolved LLM route and
    one backend registry, so retry keys and backend lookup cannot diverge.
    """
    from bim.commands.doc.shared.classifier import Classifier as _Classifier
    from bim.commands.doc.shared.extractor import Extractor as _Extractor
    from bim.commands.doc.shared.llm import resolve_doc_route
    from bim.commands.doc.shared.pipeline import Pipeline as _Pipeline, PipelineServices
    from bim.shared.llm import build_registry

    issuers_file = settings.paths.issuers_file
    if issuers_file is None:
        raise ValueError("DocSettings.paths.issuers_file is not set")
    route = resolve_doc_route(settings.classifier, llm or {})
    llm_registry = build_registry(route.backends)
    services = PipelineServices(
        state_db=get_state_db(settings),
        ocr_runner=get_ocr_runner(settings),
        classifier=_Classifier(settings.classifier, route=route, registry=llm_registry),
        extractor=_Extractor(settings.classifier, route=route, registry=llm_registry),
        registry=_load_issuer_registry(issuers_file),
        zettel_writer=get_zettel_writer(settings, repo),
        llm_route=route,
    )
    return _Pipeline(settings, services)


def get_audit_services(settings: DocSettings) -> AuditServices:
    """Bundle adapters for ``bim doc audit``.

    The audit's OCR-quality reader uses pdfminer to detect a text layer; it
    cannot compute a mean confidence (pdfminer exposes no per-page signal),
    so confidence is always ``None``. The check_ocr helper degrades to
    "missing_ocr only" when confidence is None.
    """
    from bim.commands.doc.audit.audit import AuditServices
    from bim.commands.doc.shared.hashing import sha256_file

    state_dir = settings.paths.state_dir
    issuers_file = settings.paths.issuers_file
    if state_dir is None or issuers_file is None:
        raise ValueError("DocSettings.paths.{state_dir,issuers_file} is not set")

    def _ocr_quality_reader(pdf_path: Path) -> tuple[bool, float | None]:
        from pdfminer.high_level import extract_text

        existing_text = extract_text(str(pdf_path))
        return (bool(existing_text.strip()), None)

    return AuditServices(
        state_db=get_state_db(settings),
        business_root=settings.paths.business_root,
        vault_root=settings.paths.vault_root,
        vault_documents_subdir=settings.paths.vault_documents_subdir,
        issuers_path=issuers_file,
        state_dir=state_dir,
        low_confidence_threshold=settings.ocr.low_confidence_threshold,
        ocr_quality_reader=_ocr_quality_reader,
        hash_reader=sha256_file,
    )


def get_migrate_services(settings: DocSettings) -> MigrateServices:
    """Run a fresh, read-only audit and bundle ``legacy_layout_zettels``.

    ``bim doc migrate-layout`` needs the current legacy list; deriving it from
    a fresh audit (rather than trusting a possibly-stale on-disk JSON report)
    keeps the migration plan honest against what is on disk right now. Reuses
    the same ``AuditServices`` wiring as ``bim doc audit``, but runs with
    ``write_report=False`` so merely building the migration plan (including on
    the default dry run) does not mutate ``<state_dir>/audit/``.

    Raises:
        RuntimeError: When the audit itself fails (no report produced). The
            caller surfaces this rather than silently planning an empty
            migration and reporting a misleading "0 moves" success.
    """
    from bim.commands.doc.audit.audit import CommandAudit
    from bim.commands.doc.migrate.migrate_layout import MigrateServices

    audit_result = CommandAudit(services=get_audit_services(settings)).execute(write_report=False)
    report = audit_result.metadata.get("report")
    if not audit_result.success or report is None:
        raise RuntimeError(
            f"migrate-layout could not read the legacy list: audit failed ({audit_result.error or 'no report'})"
        )
    return MigrateServices(
        legacy_zettels=tuple(report.legacy_layout_zettels),
        vault_root=settings.paths.vault_root,
        vault_documents_subdir=settings.paths.vault_documents_subdir,
    )


def get_triage_list_services(settings: DocSettings) -> TriageListServices:
    """Bundle inputs for ``CommandTriageList`` (just the business root)."""
    from bim.commands.doc.triage.triage import TriageListServices

    return TriageListServices(business_root=settings.paths.business_root)


def get_triage_approve_services(settings: DocSettings, repo: ZettelRepository) -> TriageApproveServices:
    """Bundle inputs for ``CommandTriageApprove``.

    Reuses the same ``PromoteServices`` wiring as ``bim doc promote`` so the
    approve path drives the one collision-safe promote implementation.
    """
    from bim.commands.doc.promote.promote import PromoteServices
    from bim.commands.doc.triage.triage import TriageApproveServices

    bundle = get_issuer_registry(settings)
    promote_services = PromoteServices(
        registry=bundle.registry,
        registry_path=bundle.registry_path,
        lock_path=bundle.lock_path,
        state_db=get_state_db(settings),
        ocr_runner=get_ocr_runner(settings),
        zettel_writer=get_zettel_writer(settings, repo),
    )
    return TriageApproveServices(settings=settings, promote_services=promote_services)
