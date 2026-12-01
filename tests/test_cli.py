import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from vendoriq.cli import main

ROOT = Path(__file__).resolve().parent.parent


def test_score_file_text(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["score", str(ROOT / "examples" / "vendor-profile.json"), "--as-of", "2026-12-01"]) == 0
    out = capsys.readouterr().out
    assert "Tier 2 - High" in out and "residual 33.7" in out and "CNT-002" in out


def test_score_json_and_sample(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["score", "--sample", "v-012", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["rating"] == "critical" and data["vendor_name"] == "Drovask Dev Studio"
    assert main(["score", "--sample", "V-999"]) == 1
    assert main(["score"]) == 2


def test_rules_listing(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["rules"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("vendoriq-core 2026.1") and "RES-003" in out


def _run(*args: str, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "vendoriq.cli", *args], capture_output=True, text=True, env=env, check=False, timeout=120
    )


def test_migrate_load_sample_and_production_guard(tmp_path: Path) -> None:
    env = {**os.environ, "VIQ_DATABASE_URL": f"sqlite:///{tmp_path / 'cli.db'}", "VIQ_ENVIRONMENT": "development"}
    assert _run("migrate", env=env).returncode == 0
    first = _run("load-sample", env=env)
    assert first.returncode == 0 and "14 fictional vendors" in first.stdout
    assert _run("load-sample", env=env).returncode == 1
    assert _run("load-sample", "--replace", env=env).returncode == 0
    tok = _run("issue-token", "--tenant", "brightpath", "--email", "exec@brightpath.example", env=env)
    assert tok.returncode == 0 and "viq_" in tok.stdout
    prod = _run("load-sample", "--replace", env={**env, "VIQ_ENVIRONMENT": "production"})
    assert prod.returncode == 2 and "Refusing" in prod.stderr
