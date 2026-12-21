"""Veridex CLI — Command-line interface for administration and operations."""

import typer

app = typer.Typer(
    name="veridex",
    help="Veridex — AI Agent Governance CLI",
    no_args_is_help=True,
)


@app.command()
def dev() -> None:
    """Start the development server."""
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",  # noqa: S104
        port=8000,
        reload=True,
        log_level="info",
    )


@app.command()
def seed() -> None:
    """Seed the database with demo data."""
    typer.echo("🌱 Seeding database... (not yet implemented)")


@app.command()
def test() -> None:
    """Run the test suite."""
    import subprocess
    import sys

    result = subprocess.run(
        [sys.executable, "-m", "pytest", "tests/", "-v"],
        cwd=".",
    )
    raise SystemExit(result.returncode)


@app.command(name="verify-audit")
def verify_audit(
    org_id: str | None = typer.Option(
        None,
        "--org-id",
        help="Organization UUID to verify. If omitted, verifies all organizations.",
    ),
    json_output: bool = typer.Option(
        False,
        "--json",
        help="Emit verification results as JSON.",
    ),
) -> None:
    """Verify audit log hash chain integrity."""
    import asyncio
    import json
    import uuid

    from sqlalchemy import select

    from app.audit.service import audit_service
    from app.common.config import get_settings
    from app.database.session import async_session_factory
    from app.users.models import Organization

    settings = get_settings()
    if settings.environment == "production":
        typer.echo("ERROR: Refusing to run verify-audit directly in production without explicit ops wrapper.", err=True)
        raise SystemExit(2)

    target_org_uuid: uuid.UUID | None = None
    if org_id is not None:
        try:
            target_org_uuid = uuid.UUID(org_id)
        except ValueError as exc:
            typer.echo(f"ERROR: Invalid --org-id UUID '{org_id}': {exc}", err=True)
            raise SystemExit(2) from None

    async def _run() -> tuple[bool, list[dict[str, object]]]:
        results: list[dict[str, object]] = []
        all_valid = True
        async with async_session_factory() as db:
            if target_org_uuid is not None:
                org_ids = [target_org_uuid]
            else:
                org_ids = list((await db.execute(select(Organization.id))).scalars().all())

            for oid in org_ids:
                res = await audit_service.verify_chain(db, oid)
                if not res.valid:
                    all_valid = False
                results.append(
                    {
                        "organization_id": str(oid),
                        "valid": res.valid,
                        "checked_count": res.checked_count,
                        "first_broken_sequence": res.first_broken_sequence,
                        "head_hash": res.head_hash,
                        "expected_head_sequence": res.expected_head_sequence,
                        "verified_at": res.verified_at.isoformat(),
                        "detail": res.detail,
                    }
                )
        return all_valid, results

    try:
        all_valid, results = asyncio.run(_run())
    except Exception as exc:
        typer.echo(f"ERROR: Audit verification failed operationally: {exc}", err=True)
        raise SystemExit(1) from None

    if json_output:
        typer.echo(json.dumps({"valid": all_valid, "organizations": results}, indent=2))
    else:
        if not results:
            typer.echo("No organizations found to verify.")
        for item in results:
            status_label = "VALID" if item["valid"] else "BROKEN"
            typer.echo(
                f"[{status_label}] org={item['organization_id']} "
                f"checked={item['checked_count']} head={item['head_hash']} — {item['detail']}"
            )

    if not all_valid:
        raise SystemExit(1)


@app.command(name="simulate-attack")
def simulate_attack() -> None:
    """Run security attack simulations."""
    typer.echo("🛡️ Running attack simulations... (not yet implemented)")


@app.command(name="run-demo")
def run_demo() -> None:
    """Execute the full demonstration scenario."""
    typer.echo("🎬 Running demo... (not yet implemented)")


@app.command(name="eval")
def run_eval() -> None:
    """Run the evaluation framework."""
    typer.echo("📊 Running evaluations... (not yet implemented)")


if __name__ == "__main__":
    app()
