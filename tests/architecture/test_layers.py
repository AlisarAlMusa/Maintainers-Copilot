from pathlib import Path

FORBIDDEN_ROUTER_IMPORTS = (
    "sqlalchemy",
    "redis",
    "minio",
    "azure",
    "openai",
    "asyncpg",
)


def test_api_routes_do_not_import_infrastructure_clients_directly() -> None:
    route_files = list(Path("backend/app/api").rglob("*.py"))
    assert route_files

    offenders: list[str] = []
    for path in route_files:
        text = path.read_text(encoding="utf-8")
        for forbidden in FORBIDDEN_ROUTER_IMPORTS:
            if f"import {forbidden}" in text or f"from {forbidden}" in text:
                offenders.append(f"{path}: {forbidden}")

    assert offenders == []


def test_required_project_docs_exist() -> None:
    for path in [
        "PLAN.md",
        "ARCH.md",
        "DECISIONS.md",
        "SECURITY.md",
        "EVALS.md",
        "RUNBOOK.md",
        "README.md",
    ]:
        assert Path(path).exists()
