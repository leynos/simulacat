"""Exercise Core's command contract without a network install."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from simulacat.orchestration import GitHubSimProcessError, seeded_graphql


def test_seeded_graphql(tmp_path: Path) -> None:
    """Pass the seed to the executable and clean up on consumer failure."""
    script = tmp_path / "listener.py"
    script.write_text(
        """import json, sys, time
from pathlib import Path
assert sys.argv[1] == "--seed"
seed = Path(sys.argv[2])
assert json.loads(seed.read_text())["issues"] == [{"number": 3}]
Path(__file__).with_suffix(".path").write_text(str(seed))
print(json.dumps({"event": "listening", "port": 12345}), flush=True)
time.sleep(30)
""",
        encoding="utf-8",
    )

    def consume() -> None:
        """Fail while the listener is running."""
        with seeded_graphql(
            {"issues": [{"number": 3}]}, script, runtime=sys.executable
        ) as endpoint:
            assert endpoint == "http://127.0.0.1:12345/graphql"
            msg = "consumer failed"
            raise RuntimeError(msg)

    with pytest.raises(RuntimeError, match="consumer failed"):
        consume()
    assert not Path(script.with_suffix(".path").read_text(encoding="utf-8")).exists()


def test_seeded_graphql_failure(tmp_path: Path) -> None:
    """A failed Core launch must never yield a live-looking endpoint."""
    with (
        pytest.raises(GitHubSimProcessError),
        seeded_graphql({}, tmp_path / "missing.cjs", runtime=sys.executable),
    ):
        pytest.fail("unexpected startup")
