"""Exercise the seeded Core GraphQL launcher through its public Python API.

These tests use a local stub of Core's seeded CLI to check the ``--seed``
argument, loopback endpoint, process teardown on both exit paths, and the
``GitHubSimProcessError`` launch failure from ``simulacat.orchestration``.
"""

from __future__ import annotations

import ast
import sys
import typing as typ
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

import pytest

from simulacat.orchestration import (
    GitHubSimProcessError,
    seeded_graphql,
    start_sim_script,
)


def _stub_listener(tmp_path: Path) -> Path:
    """Write a process that reports a port then waits for teardown."""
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
    return script


if typ.TYPE_CHECKING:
    import collections.abc as cabc
    import subprocess

    from simulacat.orchestration import SimulatorOptions


@contextmanager
def _observe_listener(script: Path) -> typ.Generator[None, None, None]:
    """Capture the actual starter result so even a missing stop cannot leak it."""
    children: list[subprocess.Popen[str]] = []

    def capture(
        config: cabc.Mapping[str, typ.Any],
        tmpdir: Path,
        entrypoint: Path,
        *,
        options: SimulatorOptions | None = None,
    ) -> tuple[subprocess.Popen[str], int]:
        """Observe the real process without changing the start contract."""
        child, port = start_sim_script(config, tmpdir, entrypoint, options=options)
        children.append(child)
        return child, port

    try:
        with (
            mock.patch("simulacat.orchestration.start_sim_script", capture),
            seeded_graphql(
                {"issues": [{"number": 3}]}, script, runtime=sys.executable
            ) as endpoint,
        ):
            assert endpoint == "http://127.0.0.1:12345/graphql"
            [child] = children
            assert child.poll() is None, "listener exited before use"
            yield
    finally:
        for child in children:
            try:
                assert child.poll() is not None, "listener survived context exit"
            finally:
                if child.poll() is None:
                    child.kill()
                    child.wait(timeout=5)
        assert not Path(
            script.with_suffix(".path").read_text(encoding="utf-8")
        ).exists()


def test_seeded_graphql(tmp_path: Path) -> None:
    """Pass the seed to the executable and clean up on consumer failure."""
    msg = "consumer failed"
    with (
        pytest.raises(RuntimeError, match="consumer failed"),
        _observe_listener(_stub_listener(tmp_path)),
    ):
        raise RuntimeError(msg)


def test_seeded_graphql_normal_exit(tmp_path: Path) -> None:
    """A successful consumer also stops its child and removes the seed."""
    with _observe_listener(_stub_listener(tmp_path)):
        pass


def test_seeded_graphql_failure(tmp_path: Path) -> None:
    """A failed Core launch must never yield a live-looking endpoint."""
    with (
        pytest.raises(GitHubSimProcessError),
        seeded_graphql({}, tmp_path / "missing.cjs", runtime=sys.executable),
    ):
        pytest.fail("unexpected startup")


def test_seeded_graphql_missing_runtime(tmp_path: Path) -> None:
    """A missing runtime reports the exact executable to the caller."""
    script = _stub_listener(tmp_path)
    missing_runtime = str(tmp_path / "missing-runtime")
    with (
        pytest.raises(
            GitHubSimProcessError,
            match=f"Simulator executable not found: {missing_runtime}",
        ),
        seeded_graphql({}, script, runtime=missing_runtime),
    ):
        pytest.fail("unexpected startup")


def test_seeded_example() -> None:
    """Check the published example calls the public helper with the documented seed."""
    guide = Path(__file__).resolve().parents[2] / "docs/users-guide.md"
    marker = "<!-- tested-example: seeded-graphql -->\n```python\n"
    _, example = guide.read_text(encoding="utf-8").split(marker)
    source, end, _ = example.partition("\n```")
    assert end, "unterminated Python example"
    tree = ast.parse(source)
    seed, block = tree.body[-2:]
    assert isinstance(seed, ast.Assign)
    assert ast.literal_eval(seed.value) == {"organizations": [{"login": "acme"}]}
    assert isinstance(block, ast.With)
    call = block.items[0].context_expr
    assert isinstance(call, ast.Call)
    assert ast.unparse(call.func) == seeded_graphql.__name__
    assert ast.unparse(call.args[0]) == "seed"
    assert ast.unparse(call.args[1]) == "Path('../simulacat-core/bin/seeded.cjs')"
