"""The SARIF output validates against the official SARIF 2.1.0 schema (D9).

Runs only in the CI job `sarif`, which downloads the schema and sets
SARAND_SARIF_SCHEMA to its path; elsewhere it is skipped. Every golden fixture is
rendered with the real SARIF renderer. A schema violation fails the job, and CI must be
green before a release (docs/PUBLISHING.md).
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

import pytest
from _golden_fixtures import FIXTURES
from test_golden_reports import RENDERERS, _fixture_root

SCHEMA = os.environ.get("SARAND_SARIF_SCHEMA", "")

pytestmark = pytest.mark.skipif(
    not SCHEMA, reason="needs SARAND_SARIF_SCHEMA (CI job `sarif`)"
)


@pytest.mark.parametrize("fixture_name", sorted(FIXTURES))
def test_sarif_output_is_valid_against_the_official_schema(fixture_name: str) -> None:
    jsonschema = pytest.importorskip("jsonschema")
    schema = json.loads(Path(SCHEMA).read_text(encoding="utf-8"))
    validator_class = jsonschema.validators.validator_for(schema)
    validator_class.check_schema(schema)
    with tempfile.TemporaryDirectory() as tmp:
        root = _fixture_root(tmp, fixture_name)
        data = FIXTURES[fixture_name](root)
        rendered = RENDERERS["sarif.json"].render(
            data, include_source=True, full_output=False
        )
    errors = sorted(
        validator_class(schema).iter_errors(json.loads(rendered)),
        key=lambda error: list(error.absolute_path),
    )
    assert errors == [], "; ".join(
        f"{'/'.join(str(part) for part in error.absolute_path)}: {error.message}"
        for error in errors[:5]
    )
