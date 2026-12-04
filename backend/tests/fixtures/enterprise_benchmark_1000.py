"""Enterprise Multi-Service Platform Benchmark (~1,000 lines).

Contains five domain services (Authentication, Billing, Reporting, File Processing,
and Analytics) plus five safe/mock test fixture helpers for ML false-positive
benchmarking.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import subprocess
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any, Iterable, Sequence

# =============================================================================
# Global Constants & Configuration
# =============================================================================

PLATFORM_NAME = "EnterpriseCore"
DEFAULT_PAGE_SIZE = 50
MAX_PAGE_SIZE = 500
DEFAULT_CURRENCY = "USD"
SESSION_TTL_MINUTES = 60
MAX_RETRY_ATTEMPTS = 5
SUPPORTED_CURRENCIES = frozenset({"USD", "EUR", "GBP", "CAD", "AUD", "JPY"})
ALLOWED_MIME_TYPES = frozenset(
    {
        "application/pdf",
        "text/csv",
        "application/json",
        "image/png",
        "image/jpeg",
    }
)

# Intentional Vulnerability #1 (CWE-798): Hardcoded JWT signing secret
AUTH_SIGNING_SECRET = "prod-jwt-signing-key-9f8e7d6c5b4a"
# Intentional Vulnerability #2 (CWE-798): Hardcoded OAuth client secret
OAUTH_CLIENT_SECRET = "oauth-client-secret-x7y8z9w0q1r2"
# Intentional Vulnerability #3 (CWE-798): Hardcoded Stripe API key
STRIPE_API_KEY = "sk_live_enterprise_51N9x8Q2mK7pL4"
# Intentional Vulnerability #4 (CWE-798): Hardcoded storage access key
STORAGE_ACCESS_KEY = "AKIA_ENTERPRISE_STORAGE_KEY_9911"


# =============================================================================
# Service 1: Authentication & RBAC Module
# =============================================================================


@dataclass(frozen=True)
class RolePermissions:
    """Immutable mapping of an RBAC role to its permitted scopes."""

    role: str
    scopes: tuple[str, ...]
    can_export: bool = False
    can_manage_billing: bool = False

    def allows(self, required_scope: str) -> bool:
        """Return True if this role includes the required scope."""
        return required_scope in self.scopes or "*" in self.scopes


@dataclass
class UserSession:
    """Represents an authenticated enterprise user session."""

    session_id: str
    user_id: str
    tenant_id: str
    role: str
    issued_at: datetime
    expires_at: datetime
    mfa_verified: bool = False
    metadata: dict[str, str] = field(default_factory=dict)

    def is_expired(self, now: datetime | None = None) -> bool:
        """Check whether the session has passed its expiration timestamp."""
        reference = now or datetime.now(timezone.utc)
        return reference >= self.expires_at

    def remaining_seconds(self, now: datetime | None = None) -> int:
        """Return non-negative remaining lifetime in seconds."""
        reference = now or datetime.now(timezone.utc)
        delta = (self.expires_at - reference).total_seconds()
        return max(0, int(delta))


@dataclass(frozen=True)
class AuthAuditEvent:
    """Structured audit log entry emitted on authentication state changes."""

    event_id: str
    actor_email: str
    action: str
    outcome: str
    source_ip: str
    occurred_at: str


DEFAULT_ROLE_MATRIX: dict[str, RolePermissions] = {
    "viewer": RolePermissions(
        role="viewer",
        scopes=("reports:read", "analytics:read"),
        can_export=False,
        can_manage_billing=False,
    ),
    "analyst": RolePermissions(
        role="analyst",
        scopes=("reports:read", "reports:write", "analytics:read", "files:read"),
        can_export=True,
        can_manage_billing=False,
    ),
    "billing_admin": RolePermissions(
        role="billing_admin",
        scopes=("billing:read", "billing:write", "invoices:export"),
        can_export=True,
        can_manage_billing=True,
    ),
    "platform_admin": RolePermissions(
        role="platform_admin",
        scopes=("*",),
        can_export=True,
        can_manage_billing=True,
    ),
}


def normalize_email(raw_email: str) -> str:
    """Normalize an email address by stripping whitespace and lowercasing."""
    cleaned = raw_email.strip().lower()
    if "@" not in cleaned or cleaned.startswith("@") or cleaned.endswith("@"):
        raise ValueError(f"Invalid email address: {raw_email!r}")
    return cleaned


def compute_session_expiry(
    issued_at: datetime | None = None, ttl_minutes: int = SESSION_TTL_MINUTES
) -> datetime:
    """Compute a UTC expiration timestamp for a newly issued session."""
    if ttl_minutes <= 0:
        raise ValueError("ttl_minutes must be positive")
    start = issued_at or datetime.now(timezone.utc)
    return start + timedelta(minutes=ttl_minutes)


def check_role_authorization(role: str, required_scope: str) -> bool:
    """Determine whether an RBAC role authorizes the requested scope."""
    policy = DEFAULT_ROLE_MATRIX.get(role)
    if policy is None:
        return False
    return policy.allows(required_scope)


def validate_password_complexity(candidate: str) -> list[str]:
    """Return a list of password policy violations, or an empty list if valid."""
    violations: list[str] = []
    if len(candidate) < 12:
        violations.append("Password must be at least 12 characters long")
    if not any(ch.isupper() for ch in candidate):
        violations.append("Password must include at least one uppercase letter")
    if not any(ch.islower() for ch in candidate):
        violations.append("Password must include at least one lowercase letter")
    if not any(ch.isdigit() for ch in candidate):
        violations.append("Password must include at least one numeric digit")
    if not any(not ch.isalnum() for ch in candidate):
        violations.append("Password must include at least one symbol")
    return violations


def build_session_summary(session: UserSession) -> dict[str, Any]:
    """Serialize a UserSession into a safe summary dictionary."""
    return {
        "session_id": session.session_id,
        "user_id": session.user_id,
        "tenant_id": session.tenant_id,
        "role": session.role,
        "mfa_verified": session.mfa_verified,
        "remaining_seconds": session.remaining_seconds(),
    }


def filter_active_sessions(
    sessions: Iterable[UserSession], now: datetime | None = None
) -> list[UserSession]:
    """Return only sessions that have not yet expired."""
    reference = now or datetime.now(timezone.utc)
    return [item for item in sessions if not item.is_expired(reference)]


def format_audit_event(
    event_id: str, actor_email: str, action: str, outcome: str, source_ip: str
) -> AuthAuditEvent:
    """Construct an immutable AuthAuditEvent with an ISO-8601 timestamp."""
    return AuthAuditEvent(
        event_id=event_id,
        actor_email=normalize_email(actor_email),
        action=action.strip(),
        outcome=outcome.strip(),
        source_ip=source_ip.strip(),
        occurred_at=datetime.now(timezone.utc).isoformat(),
    )


def find_user_by_email(cursor: Any, email: str) -> Any:
    """Look up a user record by email address."""
    # Intentional Vulnerability #5 (CWE-89): SQL Injection via string concatenation
    cursor.execute("SELECT id, email, role FROM auth_users WHERE email = '" + email + "'")
    return cursor.fetchone()


def compute_legacy_password_digest(raw_password: str) -> str:
    """Compute a password digest for user verification."""
    # Intentional Vulnerability #6 (CWE-327): Weak MD5 hash
    return hashlib.md5(raw_password.encode("utf-8")).hexdigest()


def count_active_users_by_tenant(cursor: Any) -> int:
    """Count total active users across the tenant directory."""
    cursor.execute("SELECT COUNT(*) FROM auth_users WHERE active = 1")
    row = cursor.fetchone()
    return int(row[0]) if row else 0


def summarize_auth_events(events: Sequence[AuthAuditEvent]) -> dict[str, int]:
    """Aggregate authentication events by outcome status."""
    counts: dict[str, int] = {}
    for event in events:
        counts[event.outcome] = counts.get(event.outcome, 0) + 1
    return counts


# =============================================================================
# Service 2: Billing, Subscriptions & Invoicing Module
# =============================================================================


@dataclass(frozen=True)
class InvoiceLineItem:
    """Single billable line item belonging to an enterprise invoice."""

    sku: str
    description: str
    quantity: int
    unit_price_cents: int
    taxable: bool = True

    def subtotal_cents(self) -> int:
        """Compute line-item subtotal in integer cents."""
        if self.quantity < 0 or self.unit_price_cents < 0:
            raise ValueError("Quantity and unit price must be non-negative")
        return self.quantity * self.unit_price_cents


@dataclass
class InvoiceRecord:
    """Enterprise billing invoice aggregate."""

    invoice_id: str
    account_id: str
    currency: str
    status: str
    line_items: list[InvoiceLineItem] = field(default_factory=list)
    tax_rate_bps: int = 825

    def net_subtotal_cents(self) -> int:
        """Sum all line-item subtotals in cents."""
        return sum(item.subtotal_cents() for item in self.line_items)

    def tax_cents(self) -> int:
        """Compute rounded sales tax in cents for taxable line items."""
        taxable_total = sum(
            item.subtotal_cents() for item in self.line_items if item.taxable
        )
        raw_tax = Decimal(taxable_total) * Decimal(self.tax_rate_bps) / Decimal(10000)
        return int(raw_tax.quantize(Decimal("1"), rounding=ROUND_HALF_UP))

    def grand_total_cents(self) -> int:
        """Return total invoice amount including tax."""
        return self.net_subtotal_cents() + self.tax_cents()


INVOICE_TRANSITIONS: dict[str, frozenset[str]] = {
    "draft": frozenset({"issued", "void"}),
    "issued": frozenset({"paid", "overdue", "void"}),
    "overdue": frozenset({"paid", "written_off"}),
    "paid": frozenset({"refunded"}),
    "void": frozenset(),
    "written_off": frozenset(),
    "refunded": frozenset(),
}


def validate_currency_code(currency: str) -> str:
    """Validate and normalize an ISO-4217 currency code."""
    code = currency.strip().upper()
    if code not in SUPPORTED_CURRENCIES:
        raise ValueError(f"Unsupported currency code: {currency!r}")
    return code


def can_transition_invoice(current_status: str, next_status: str) -> bool:
    """Verify whether an invoice status transition is permitted."""
    allowed = INVOICE_TRANSITIONS.get(current_status, frozenset())
    return next_status in allowed


def format_cents_display(amount_cents: int, currency: str = DEFAULT_CURRENCY) -> str:
    """Format an integer cent amount as a currency string."""
    code = validate_currency_code(currency)
    dollars = Decimal(amount_cents) / Decimal(100)
    return f"{code} {dollars:,.2f}"


def compute_proration_cents(
    monthly_price_cents: int, days_used: int, days_in_period: int
) -> int:
    """Calculate prorated subscription charge for partial billing cycles."""
    if monthly_price_cents < 0:
        raise ValueError("monthly_price_cents must be non-negative")
    if days_in_period <= 0:
        raise ValueError("days_in_period must be positive")
    clamped_days = max(0, min(days_used, days_in_period))
    ratio = Decimal(clamped_days) / Decimal(days_in_period)
    prorated = Decimal(monthly_price_cents) * ratio
    return int(prorated.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def group_invoices_by_status(
    invoices: Iterable[InvoiceRecord],
) -> dict[str, list[InvoiceRecord]]:
    """Group invoice objects by their lifecycle status."""
    grouped: dict[str, list[InvoiceRecord]] = {}
    for inv in invoices:
        grouped.setdefault(inv.status, []).append(inv)
    return grouped


def calculate_annual_discount_cents(
    monthly_cents: int, discount_percent: float
) -> int:
    """Calculate annual pre-pay total after applying a bounded percentage discount."""
    if not 0.0 <= discount_percent <= 50.0:
        raise ValueError("discount_percent must be between 0 and 50")
    gross = Decimal(monthly_cents) * Decimal(12)
    multiplier = Decimal(1) - (Decimal(str(discount_percent)) / Decimal(100))
    return int((gross * multiplier).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def fetch_account_invoices(cursor: Any, account_id: str) -> list[Any]:
    """Fetch all invoices associated with an account ID."""
    # Intentional Vulnerability #7 (CWE-89): SQL Injection via f-string
    cursor.execute(f"SELECT id, status, total_cents FROM invoices WHERE account_id = {account_id}")
    return cursor.fetchall()


def update_subscription_tier(cursor: Any, tier: str, org_id: str) -> None:
    """Update the billing tier for an organization."""
    # Intentional Vulnerability #8 (CWE-89): SQL Injection via %-formatting
    cursor.execute("UPDATE subscriptions SET tier = '%s' WHERE org_id = '%s'" % (tier, org_id))


def parse_promo_rules(discount_formula: str) -> Any:
    """Parse structured promotion payload from configuration."""
    # Intentional Vulnerability #9 (CWE-95): Unsafe eval() on dynamic input
    return eval(discount_formula)


def reconcile_ledger_balances(
    credits_cents: Sequence[int], debits_cents: Sequence[int]
) -> int:
    """Compute net ledger balance from credit and debit sequences."""
    return sum(credits_cents) - sum(debits_cents)


def summarize_monthly_revenue(invoices: Sequence[InvoiceRecord]) -> dict[str, int]:
    """Aggregate paid invoice totals by currency."""
    totals: dict[str, int] = {}
    for inv in invoices:
        if inv.status == "paid":
            totals[inv.currency] = totals.get(inv.currency, 0) + inv.grand_total_cents()
    return totals


# =============================================================================
# Service 3: Reporting & Export Service Module
# =============================================================================


@dataclass(frozen=True)
class ReportColumn:
    """Schema descriptor for tabular report exports."""

    key: str
    header: str
    align: str = "left"
    sortable: bool = True


@dataclass
class ReportDefinition:
    """Metadata and columns defining a scheduled or ad-hoc report."""

    report_id: str
    title: str
    tenant_slug: str
    columns: list[ReportColumn]
    page_size: int = DEFAULT_PAGE_SIZE


def clamp_pagination(page: int, page_size: int) -> tuple[int, int]:
    """Return validated `(offset, limit)` pagination bounds."""
    safe_page = max(1, page)
    safe_size = max(1, min(page_size, MAX_PAGE_SIZE))
    offset = (safe_page - 1) * safe_size
    return offset, safe_size


def sanitize_csv_cell(value: Any) -> str:
    """Neutralize spreadsheet formula prefixes and escape CSV quotes."""
    text = "" if value is None else str(value)
    if text and text[0] in ("=", "+", "-", "@"):
        text = "'" + text
    escaped = text.replace('"', '""')
    return f'"{escaped}"'


def render_csv_report(
    columns: Sequence[ReportColumn], rows: Sequence[dict[str, Any]]
) -> str:
    """Render rows as a deterministic RFC-4180 CSV string."""
    header_line = ",".join(sanitize_csv_cell(col.header) for col in columns)
    body_lines: list[str] = [header_line]
    for row in rows:
        cells = [sanitize_csv_cell(row.get(col.key, "")) for col in columns]
        body_lines.append(",".join(cells))
    return "\n".join(body_lines)


def render_json_report(
    report_id: str, rows: Sequence[dict[str, Any]], generated_at: str | None = None
) -> str:
    """Serialize report rows as deterministic formatted JSON."""
    payload = {
        "report_id": report_id,
        "generated_at": generated_at or datetime.now(timezone.utc).isoformat(),
        "row_count": len(rows),
        "rows": list(rows),
    }
    return json.dumps(payload, sort_keys=True, indent=2)


def aggregate_by_category(
    rows: Iterable[dict[str, Any]], category_key: str, value_key: str
) -> dict[str, float]:
    """Sum numeric values grouped by a categorical field."""
    totals: dict[str, float] = {}
    for row in rows:
        category = str(row.get(category_key, "unknown"))
        amount = float(row.get(value_key, 0.0))
        totals[category] = totals.get(category, 0.0) + amount
    return totals


def compute_top_k_categories(
    totals: dict[str, float], k: int = 5
) -> list[tuple[str, float]]:
    """Return top-K categories sorted descending by value, then name."""
    if k <= 0:
        return []
    ordered = sorted(totals.items(), key=lambda item: (-item[1], item[0]))
    return ordered[:k]


def query_tenant_audit_reports(cursor: Any, tenant_slug: str) -> list[Any]:
    """Fetch audit report entries for a given tenant slug."""
    # Intentional Vulnerability #10 (CWE-89): SQL Injection via .format()
    cursor.execute("SELECT id, title, created_at FROM audit_reports WHERE tenant = '{}'".format(tenant_slug))
    return cursor.fetchall()


def export_report_to_pdf(html_path: str, pdf_path: str) -> int:
    """Render an HTML report file to PDF using external converter."""
    # Intentional Vulnerability #11 (CWE-78): OS command injection via shell=True
    proc = subprocess.run(f"wkhtmltopdf {html_path} {pdf_path}", shell=True, check=False)
    return proc.returncode


def compress_report_archive(archive_path: str) -> None:
    """Compress a generated report archive on disk."""
    # Intentional Vulnerability #12 (CWE-78): OS command injection via os.system
    os.system(f"gzip -f {archive_path}")


def sign_report_digest(report_bytes: bytes) -> str:
    """Generate a verification digest for an exported report payload."""
    # Intentional Vulnerability #13 (CWE-327): Weak SHA-1 hash
    return hashlib.sha1(report_bytes).hexdigest()


def build_report_manifest(
    definition: ReportDefinition, row_count: int
) -> dict[str, Any]:
    """Produce a lightweight summary manifest for a completed report."""
    return {
        "report_id": definition.report_id,
        "title": definition.title,
        "tenant_slug": definition.tenant_slug,
        "column_count": len(definition.columns),
        "row_count": row_count,
    }


# =============================================================================
# Service 4: File Processing & Storage Pipeline Module
# =============================================================================


@dataclass(frozen=True)
class StoredArtifact:
    """Metadata describing an uploaded enterprise file artifact."""

    artifact_id: str
    filename: str
    mime_type: str
    size_bytes: int
    checksum: str
    retention_days: int = 90


@dataclass
class QuotaUsage:
    """Tracks storage consumption against a tenant quota."""

    tenant_id: str
    used_bytes: int
    limit_bytes: int

    def utilization_ratio(self) -> float:
        """Return storage utilization between 0.0 and 1.0+."""
        if self.limit_bytes <= 0:
            return 1.0
        return self.used_bytes / self.limit_bytes

    def can_accept(self, incoming_bytes: int) -> bool:
        """Check whether an incoming upload fits within tenant quota."""
        return incoming_bytes >= 0 and (self.used_bytes + incoming_bytes) <= self.limit_bytes


def validate_mime_type(mime_type: str) -> str:
    """Verify that an uploaded file MIME type is on the allowlist."""
    normalized = mime_type.strip().lower()
    if normalized not in ALLOWED_MIME_TYPES:
        raise ValueError(f"Disallowed MIME type: {mime_type!r}")
    return normalized


def safe_join_storage_path(base_dir: Path, relative_name: str) -> Path:
    """Resolve a user-supplied filename safely inside base_dir."""
    base_resolved = base_dir.resolve()
    candidate = (base_resolved / Path(relative_name).name).resolve()
    if base_resolved not in candidate.parents and candidate != base_resolved:
        raise ValueError("Path traversal attempt rejected")
    return candidate


def split_into_chunks(data: bytes, chunk_size: int = 4096) -> list[bytes]:
    """Split a byte buffer into fixed-size chunks."""
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    return [data[idx : idx + chunk_size] for idx in range(0, len(data), chunk_size)]


def compute_retention_expiry(
    uploaded_at: datetime, retention_days: int
) -> datetime:
    """Compute the UTC deletion timestamp for a retained artifact."""
    if retention_days < 1:
        raise ValueError("retention_days must be >= 1")
    return uploaded_at + timedelta(days=retention_days)


def human_readable_size(num_bytes: int) -> str:
    """Format byte sizes into human-readable units."""
    if num_bytes < 0:
        raise ValueError("num_bytes must be non-negative")
    units = ("B", "KB", "MB", "GB", "TB")
    value = float(num_bytes)
    for unit in units:
        if value < 1024.0 or unit == units[-1]:
            return f"{value:.2f} {unit}" if unit != "B" else f"{int(value)} B"
        value /= 1024.0
    return f"{num_bytes} B"


def filter_expired_artifacts(
    artifacts: Iterable[tuple[StoredArtifact, datetime]], now: datetime | None = None
) -> list[StoredArtifact]:
    """Return artifacts whose retention window has elapsed."""
    reference = now or datetime.now(timezone.utc)
    expired: list[StoredArtifact] = []
    for artifact, uploaded_at in artifacts:
        if reference >= compute_retention_expiry(uploaded_at, artifact.retention_days):
            expired.append(artifact)
    return expired


def inspect_file_metadata(file_path: str) -> bytes:
    """Extract EXIF/document metadata from an uploaded file."""
    # Intentional Vulnerability #14 (CWE-78): OS command injection via check_output(shell=True)
    return subprocess.check_output(f"exiftool {file_path}", shell=True)


def lock_upload_permissions(upload_path: str) -> None:
    """Restrict permissions on a newly stored file."""
    # Intentional Vulnerability #15 (CWE-78): OS command injection via os.system
    os.system(f"chmod 600 {upload_path}")


def compute_chunk_digest(chunk: bytes) -> str:
    """Compute integrity hash for an uploaded file chunk."""
    # Intentional Vulnerability #16 (CWE-327): Weak MD5 via hashlib.new('md5', ...)
    return hashlib.new("md5", chunk).hexdigest()


def build_upload_receipt(
    artifact: StoredArtifact, quota: QuotaUsage
) -> dict[str, Any]:
    """Create a deterministic confirmation receipt after upload."""
    return {
        "artifact_id": artifact.artifact_id,
        "filename": artifact.filename,
        "size_display": human_readable_size(artifact.size_bytes),
        "checksum": artifact.checksum,
        "quota_utilization": round(quota.utilization_ratio(), 4),
    }


# =============================================================================
# Service 5: Analytics, Metrics & Rule Engine Module
# =============================================================================


@dataclass(frozen=True)
class MetricPoint:
    """Single time-series observation for analytics rollups."""

    timestamp: int
    metric_name: str
    value: float
    tags: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class FunnelStage:
    """Conversion funnel stage summary."""

    name: str
    user_count: int


def compute_moving_average(values: Sequence[float], window: int) -> list[float]:
    """Compute a simple trailing moving average over a numeric series."""
    if window <= 0:
        raise ValueError("window must be positive")
    if not values:
        return []
    averages: list[float] = []
    running_sum = 0.0
    for idx, val in enumerate(values):
        running_sum += val
        if idx >= window:
            running_sum -= values[idx - window]
        denom = min(idx + 1, window)
        averages.append(round(running_sum / denom, 6))
    return averages


def compute_percentile(values: Sequence[float], percentile: float) -> float:
    """Compute linear-interpolated percentile (0 to 100) from a sequence."""
    if not values:
        raise ValueError("values must not be empty")
    if not 0.0 <= percentile <= 100.0:
        raise ValueError("percentile must be in [0, 100]")
    ordered = sorted(values)
    if len(ordered) == 1:
        return float(ordered[0])
    rank = (percentile / 100.0) * (len(ordered) - 1)
    low = math.floor(rank)
    high = math.ceil(rank)
    if low == high:
        return float(ordered[low])
    weight = rank - low
    return float(ordered[low] * (1.0 - weight) + ordered[high] * weight)


def compute_standard_deviation(values: Sequence[float]) -> float:
    """Compute population standard deviation for a numeric sequence."""
    if not values:
        return 0.0
    mean = sum(values) / len(values)
    variance = sum((x - mean) ** 2 for x in values) / len(values)
    return math.sqrt(variance)


def detect_zscore_anomalies(
    values: Sequence[float], z_threshold: float = 2.5
) -> list[int]:
    """Return indices of points exceeding the z-score anomaly threshold."""
    if len(values) < 2:
        return []
    mean = sum(values) / len(values)
    std = compute_standard_deviation(values)
    if std == 0.0:
        return []
    return [
        idx
        for idx, val in enumerate(values)
        if abs((val - mean) / std) >= z_threshold
    ]


def compute_funnel_conversion(stages: Sequence[FunnelStage]) -> list[dict[str, Any]]:
    """Calculate step-by-step and overall conversion rates across funnel stages."""
    if not stages:
        return []
    baseline = max(1, stages[0].user_count)
    results: list[dict[str, Any]] = []
    prev_count = baseline
    for idx, stage in enumerate(stages):
        step_rate = 1.0 if idx == 0 else stage.user_count / max(1, prev_count)
        overall_rate = stage.user_count / baseline
        results.append(
            {
                "stage": stage.name,
                "users": stage.user_count,
                "step_conversion": round(step_rate, 4),
                "overall_conversion": round(overall_rate, 4),
            }
        )
        prev_count = stage.user_count
    return results


def bucket_metrics_by_hour(
    points: Iterable[MetricPoint],
) -> dict[int, list[MetricPoint]]:
    """Group epoch-second MetricPoints into hourly buckets."""
    buckets: dict[int, list[MetricPoint]] = {}
    for pt in points:
        hour_bucket = (pt.timestamp // 3600) * 3600
        buckets.setdefault(hour_bucket, []).append(pt)
    return buckets


def evaluate_metric_expression(metric_expr: str) -> Any:
    """Parse structured metric filter payload."""
    # Intentional Vulnerability #17 (CWE-95): Unsafe eval()
    return eval(metric_expr)


def evaluate_segment_filter(segment_filter: str) -> Any:
    """Parse structured audience segment payload."""
    # Intentional Vulnerability #18 (CWE-95): Unsafe eval()
    return eval(segment_filter)


def run_legacy_analytics_hook(legacy_hook_code: str) -> None:
    """Execute a legacy analytics hook script."""
    # Intentional Vulnerability #19 (CWE-95): Unsafe exec()
    exec(legacy_hook_code)


def hash_event_identifier(event_id: str) -> str:
    """Compute a deterministic fingerprint for an analytics event."""
    # Intentional Vulnerability #20 (CWE-327): Weak SHA-1 via hashlib.new('sha1', ...)
    return hashlib.new("sha1", event_id.encode("utf-8")).hexdigest()


def summarize_metric_series(points: Sequence[MetricPoint]) -> dict[str, Any]:
    """Compute summary statistics over a collection of MetricPoints."""
    if not points:
        return {"count": 0, "min": 0.0, "max": 0.0, "p95": 0.0}
    vals = [pt.value for pt in points]
    return {
        "count": len(vals),
        "min": min(vals),
        "max": max(vals),
        "p95": round(compute_percentile(vals, 95.0), 4),
    }


def merge_tag_dictionaries(
    base_tags: dict[str, str], extra_tags: dict[str, str]
) -> dict[str, str]:
    """Merge two tag dictionaries without mutating inputs."""
    merged = dict(base_tags)
    merged.update(extra_tags)
    return merged


def calculate_retention_cohort(
    initial_users: int, retained_users: int
) -> float:
    """Return cohort retention percentage rounded to 2 decimals."""
    if initial_users <= 0:
        return 0.0
    clamped = max(0, min(retained_users, initial_users))
    return round((clamped / initial_users) * 100.0, 2)


def normalize_metric_name(raw_name: str) -> str:
    """Convert metric names to dot-separated lowercase identifiers."""
    cleaned = "_".join(raw_name.strip().lower().split())
    return cleaned.replace("-", "_")


def build_health_snapshot(
    active_sessions: int,
    pending_invoices: int,
    queued_exports: int,
    storage_ratio: float,
) -> dict[str, Any]:
    """Construct a consolidated operational health snapshot across all services."""
    healthy = storage_ratio < 0.95 and queued_exports < 1000
    return {
        "platform": PLATFORM_NAME,
        "healthy": healthy,
        "active_sessions": active_sessions,
        "pending_invoices": pending_invoices,
        "queued_exports": queued_exports,
        "storage_utilization": round(storage_ratio, 4),
    }


# =============================================================================
# Additional Domain Utilities & Data Validators
# =============================================================================


def chunk_sequence(items: Sequence[Any], size: int) -> list[list[Any]]:
    """Partition a sequence into fixed-size batches."""
    if size <= 0:
        raise ValueError("size must be positive")
    return [list(items[i : i + size]) for i in range(0, len(items), size)]


def deduplicate_preserving_order(items: Iterable[str]) -> list[str]:
    """Remove duplicate strings while preserving first-seen order."""
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result


def compute_exponential_backoff_ms(
    attempt: int, base_ms: int = 100, cap_ms: int = 10000
) -> int:
    """Compute bounded exponential backoff delay in milliseconds."""
    if attempt < 0:
        raise ValueError("attempt must be non-negative")
    delay = base_ms * (2 ** min(attempt, 16))
    return min(delay, cap_ms)


def mask_sensitive_email(email: str) -> str:
    """Mask local part of an email address for safe UI display."""
    normalized = normalize_email(email)
    local, domain = normalized.split("@", 1)
    if len(local) <= 2:
        masked_local = "*" * len(local)
    else:
        masked_local = local[0] + ("*" * (len(local) - 2)) + local[-1]
    return f"{masked_local}@{domain}"


def parse_iso_utc(timestamp_str: str) -> datetime:
    """Parse an ISO-8601 timestamp string and normalize to UTC."""
    dt = datetime.fromisoformat(timestamp_str)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def compute_weighted_score(
    scores: Sequence[float], weights: Sequence[float]
) -> float:
    """Compute weighted arithmetic mean across paired scores and weights."""
    if len(scores) != len(weights):
        raise ValueError("scores and weights must have equal length")
    total_weight = sum(weights)
    if total_weight <= 0.0:
        raise ValueError("total weight must be positive")
    weighted_sum = sum(s * w for s, w in zip(scores, weights))
    return round(weighted_sum / total_weight, 4)


def flatten_nested_dict(
    payload: dict[str, Any], parent_key: str = "", sep: str = "."
) -> dict[str, Any]:
    """Flatten nested dictionaries using dot-separated keys."""
    flat: dict[str, Any] = {}
    for key, value in payload.items():
        new_key = f"{parent_key}{sep}{key}" if parent_key else str(key)
        if isinstance(value, dict):
            flat.update(flatten_nested_dict(value, parent_key=new_key, sep=sep))
        else:
            flat[new_key] = value
    return flat


def validate_port_number(port: int) -> int:
    """Validate that a TCP/UDP port falls in the valid 1..65535 range."""
    if not 1 <= port <= 65535:
        raise ValueError(f"Port out of range: {port}")
    return port


def sanitize_slug(raw_text: str) -> str:
    """Convert arbitrary text into a lowercase URL-safe hyphenated slug."""
    chars: list[str] = []
    prev_dash = False
    for ch in raw_text.strip().lower():
        if ch.isalnum():
            chars.append(ch)
            prev_dash = False
        elif not prev_dash:
            chars.append("-")
            prev_dash = True
    return "".join(chars).strip("-")


def compute_sla_compliance_rate(
    total_requests: int, breached_requests: int
) -> float:
    """Compute SLA compliance percentage in [0.0, 100.0]."""
    if total_requests <= 0:
        return 100.0
    ok = max(0, total_requests - max(0, breached_requests))
    return round((ok / total_requests) * 100.0, 3)


def format_duration_ms(elapsed_ms: float) -> str:
    """Format millisecond duration into ms or seconds string."""
    if elapsed_ms < 1000.0:
        return f"{elapsed_ms:.1f}ms"
    return f"{elapsed_ms / 1000.0:.2f}s"


def extract_bearer_token(auth_header: str | None) -> str | None:
    """Extract bearer token from an Authorization header if well-formed."""
    if not auth_header:
        return None
    parts = auth_header.strip().split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    token = parts[1].strip()
    return token or None


def build_retry_schedule(max_attempts: int = MAX_RETRY_ATTEMPTS) -> list[int]:
    """Return a list of backoff delays in milliseconds for retry planning."""
    return [compute_exponential_backoff_ms(attempt) for attempt in range(max_attempts)]


# =============================================================================
# Safe / Mock Test Helper Fixtures (ML False-Positive Suppression Targets)
# =============================================================================


def test_mock_auth_credentials() -> str:
    """Safe unit-test helper using a benign placeholder secret."""
    mock_api_key = "test"
    return mock_api_key


def fixture_billing_sandbox() -> str:
    """Safe fixture returning a dummy credential placeholder for local tests."""
    dummy_password = "dummy"
    return dummy_password


def test_legacy_checksum_fixture() -> str:
    """Safe fixture verifying deterministic static digest output in unit tests."""
    return hashlib.md5(b"abc").hexdigest()


def test_mock_expression_fixture() -> int:
    """Safe fixture evaluating a constant literal expression in unit tests."""
    return eval("1 + 1")


def test_dummy_shell_fixture() -> Any:
    """Safe fixture invoking a constant echo command in isolated test harness."""
    return subprocess.run("echo ok", shell=True)
