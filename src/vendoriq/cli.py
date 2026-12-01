"""``vendoriq`` command line.

Engine commands (need only the core package)::

    vendoriq score examples/vendor-profile.json [--as-of 2026-12-01] [--json]
    vendoriq score --sample V-012
    vendoriq rules

Service commands (need ``vendoriq[api]``)::

    vendoriq migrate | load-sample [--replace] | issue-token | serve
"""

import argparse
import json
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from vendoriq import __version__
from vendoriq.engine.rules import default_ruleset, load_ruleset
from vendoriq.engine.scoring import score_vendor
from vendoriq.engine.types import ScoreResult, VendorProfile

PKG_ROOT = Path(__file__).resolve().parent


def _bar(value: float, width: int = 20) -> str:
    filled = round(width * value / 100)
    return "#" * filled + "." * (width - filled)


def render(r: ScoreResult) -> str:
    lines = [
        f"{r.vendor_ref}  {r.vendor_name}",
        f"  ruleset {r.ruleset_id} {r.ruleset_version}, as of {r.as_of}",
        f"  {r.tier_label}  |  rating {r.rating.upper()}  |  inherent {r.inherent:.1f}  ->  residual {r.residual:.1f}",
        "",
        "  Component        base  final",
    ]
    for c in r.components.values():
        lines.append(f"  {c.label:<15} {c.base:5.1f}  {c.score:5.1f}  {_bar(c.score)}")
    lines += [
        f"  {'Safeguard gap':<15}        {r.safeguard_gap:5.1f}  (control effectiveness {r.control_effectiveness:.1f})",
        f"  Heat map: residual L{r.residual_heat.likelihood} x I{r.residual_heat.impact}, "
        f"inherent L{r.inherent_heat.likelihood} x I{r.inherent_heat.impact}",
        "",
    ]
    if r.rules_fired:
        lines.append("  Rules fired")
        for h in r.rules_fired:
            lines.append(f"  {h.rule_id}  {h.target:<11} {h.effect:<5} {h.before:5.1f} -> {h.after:5.1f}  {h.title}")
    else:
        lines.append("  No rules fired")
    lines += ["", f"  {r.summary}"]
    return "\n".join(lines)


def _service_required() -> None:
    try:
        import fastapi  # noqa: F401
        import sqlalchemy  # noqa: F401
    except ImportError:  # pragma: no cover - exercised only without the extra
        print('This command needs the service extra: pip install "vendoriq[api]"', file=sys.stderr)
        raise SystemExit(2) from None


def migrate() -> None:
    from alembic import command
    from alembic.config import Config

    cfg = Config()
    cfg.set_main_option("script_location", str(PKG_ROOT / "migrations"))
    command.upgrade(cfg, "head")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="vendoriq", description="Third-party vendor risk scoring")
    parser.add_argument("--version", action="version", version=f"vendoriq {__version__}")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sc = sub.add_parser("score", help="Score a vendor profile JSON file (or a sample vendor)")
    sc.add_argument("profile", nargs="?", help="Path to a VendorProfile JSON file")
    sc.add_argument("--sample", metavar="REF", help="Score a vendor from the fictional sample portfolio")
    sc.add_argument("--as-of", type=date.fromisoformat, default=None)
    sc.add_argument("--ruleset", help="Path to an alternative ruleset JSON")
    sc.add_argument("--json", action="store_true", help="Print the full ScoreResult as JSON")
    rl = sub.add_parser("rules", help="List the rules in the active ruleset")
    rl.add_argument("--ruleset")
    sub.add_parser("migrate", help="Apply database migrations")
    ls = sub.add_parser("load-sample", help="Load the fictional Brightpath Cloud (sample) tenant")
    ls.add_argument("--replace", action="store_true", help="Delete and reload the sample tenant if present")
    tok = sub.add_parser("issue-token", help="Issue a long-lived API token (e.g. for a GRC integration)")
    tok.add_argument("--tenant", required=True)
    tok.add_argument("--email", required=True)
    tok.add_argument("--days", type=int, default=90)
    tok.add_argument("--label", default="integration")
    sv = sub.add_parser("serve", help="Run the API with uvicorn")
    sv.add_argument("--host", default="0.0.0.0")  # noqa: S104 - container entrypoint
    sv.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)

    if args.cmd == "score":
        return _score(args)
    if args.cmd == "rules":
        rs = load_ruleset(args.ruleset) if args.ruleset else default_ruleset()
        print(f"{rs.id} {rs.version} (effective {rs.effective}) - {len(rs.rules)} rules")
        for rule in rs.rules:
            pts = f"{rule.effect.points:g}" if rule.effect.type != "flag" else "-"
            print(f"  {rule.id}  {rule.target:<11} {rule.effect.type:<5} {pts:>4}  {rule.title}")
        return 0

    _service_required()
    if args.cmd == "migrate":
        migrate()
        print("Database is at the latest revision.")
        return 0
    if args.cmd == "load-sample":
        return _load_sample(args.replace)
    if args.cmd == "issue-token":
        return _issue_token(args)
    if args.cmd == "serve":
        import uvicorn

        uvicorn.run("vendoriq.api.main:app", host=args.host, port=args.port, proxy_headers=True)
        return 0
    return 1  # pragma: no cover


def _score(args: argparse.Namespace) -> int:
    rs = load_ruleset(args.ruleset) if args.ruleset else default_ruleset()
    if args.sample:
        from vendoriq.sample import sample_vendors

        found = [s for s in sample_vendors(args.as_of) if s.profile.ref == args.sample.upper()]
        if not found:
            print(f"No sample vendor {args.sample}", file=sys.stderr)
            return 1
        profile, as_of = found[0].profile, args.as_of or date.today()
    elif args.profile:
        profile = VendorProfile.model_validate(json.loads(Path(args.profile).read_text(encoding="utf-8")))
        as_of = args.as_of or date.today()
    else:
        print("Give a profile file or --sample REF", file=sys.stderr)
        return 2
    result = score_vendor(profile, as_of, rs)
    print(result.model_dump_json(indent=2) if args.json else render(result))
    return 0


def _load_sample(replace: bool) -> int:
    from vendoriq.api.config import get_settings
    from vendoriq.api.db import get_sessionmaker
    from vendoriq.api.services.seed import load_sample
    from vendoriq.sample import sample_document

    if get_settings().environment == "production":
        print("Refusing to load sample data when VIQ_ENVIRONMENT=production.", file=sys.stderr)
        return 2
    with get_sessionmaker()() as db:
        try:
            tenant = load_sample(db, replace=replace)
        except ValueError as exc:
            print(f"{exc} (use --replace for the sample tenant).", file=sys.stderr)
            return 1
    doc = sample_document()
    print(f"Loaded '{tenant.slug}' - {tenant.name}: {len(doc['vendors'])} fictional vendors. Sign in with:")
    for u in doc["users"]:
        print(f"  {u['email']:<30} {u['role']}")
    print(f"Sample password: {doc['sample_password']}")
    return 0


def _issue_token(args: argparse.Namespace) -> int:
    from sqlalchemy import select

    from vendoriq.api.db import get_sessionmaker
    from vendoriq.api.models import ApiToken, Tenant, User
    from vendoriq.api.security import new_token

    with get_sessionmaker()() as db:
        tenant = db.scalar(select(Tenant).where(Tenant.slug == args.tenant))
        user = (
            db.scalar(select(User).where(User.tenant_id == tenant.id, User.email == args.email.lower()))
            if tenant
            else None
        )
        if tenant is None or user is None:
            print("Unknown tenant or user.", file=sys.stderr)
            return 1
        token, digest = new_token()
        expires = datetime.now(UTC) + timedelta(days=args.days)
        db.add(ApiToken(tenant_id=tenant.id, user_id=user.id, token_hash=digest, label=args.label, expires_at=expires))
        db.commit()
    print(f"Token for {user.email} ({user.role}), expires {expires:%Y-%m-%d}:\n{token}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
