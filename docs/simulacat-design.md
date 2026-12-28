# GitHub API simulator pytest fixture

This document describes a pytest fixture that uses the
`@simulacrum/github-api-simulator` package and the `github3.py` client library
to provide configurable mocking of the GitHub API.

The design has three main goals:

- start a Simulacrum GitHub API simulator on a random local TCP port,
- configure the simulator from Python via a JSON configuration object,
- expose a `github3.GitHub` instance that talks to the simulator and is
  cleaned up after the test.

## Overview

The solution consists of the following pieces:

- a Bun/TypeScript entrypoint (`src/github-sim-server.ts`) that starts the
  Simulacrum GitHub API simulator and prints the bound port as JSON on standard
  output,
- a Python orchestration module (`simulacat/orchestration.py`) that:
  - locates the Bun entrypoint,
  - starts and stops the simulator process,
  - waits for the listening event and extracts the port,
- pytest fixtures:
  - `github_sim_config` for declaring the simulator configuration as a Python
    mapping that can be serialized to JSON (Step 1.2),
  - `github_simulator` for starting the process, constructing a `github3.py`
    client bound to the simulator, and tearing everything down.

This document focuses on the orchestration pattern. The exact configuration
shape expected by the simulator will depend on the version of
`@simulacrum/github-api-simulator` in use.

## Coverage publication

Main owns CodeScene. Pull-request CI measures `simulacat` serially with the
shared `generate-coverage` action, compares the result with the ratchet
baseline written by `main` (`with-ratchet: 'true'`), and uploads no artefact
(`publish-artefact: 'false'`). It does not invoke CodeScene, receive
`CS_ACCESS_TOKEN`, or require full Git history. The step is guarded to the
`pull_request` event, because `generate-coverage` saves its baseline on a push
to `main` and `coverage-main.yml` must be the only workflow writing it. Both
`generate-coverage` steps set `UV_PYTHON: '3.13'`, the interpreter
`setup-python` installs. The action builds its coverage environment with
whatever interpreter uv finds first, and in the pull-request lane an earlier
step leaves a managed Python 3.14 for it to find, so without the pin the lane
and the publisher measured the same selection on different interpreters (89.60%
against 92.49%). The contract requires every generator to carry the publisher's
step `env`.

After each merge, `coverage-main.yml` generates the same ratcheted report and
uploads it with `upload-codescene-coverage` in explicit `mode: upload`. A check
step learns whether the token exists with the one command
`echo "available=${{ secrets.CS_ACCESS_TOKEN != '' }}" >> "$GITHUB_OUTPUT"`,
which binds nothing, and the upload step runs only when that output is `true`
and `github.ref == 'refs/heads/main'`. The token reaches the uploader only as
its `access-token` input, because the uploader is a composite action and a step
`env` would reach every action nested in it. The ref guard means that a
`workflow_dispatch` aimed at a branch cannot publish that branch as `main`. Its
concurrency group never cancels, so no upload or baseline write is abandoned.
The group is keyed on `github.ref` alone, so runs on `main` never overlap, a
newer trigger replaces an older pending run rather than queueing behind it, and
a branch dispatch cannot displace a pending push to `main`. GitHub does not
promise to start runs in trigger order, so this is not a guarantee of commit
order: an older run can still publish last, and its coverage and baseline then
stand until a later successful run supersedes them; that is accepted. A
dispatch on `main` saves no baseline, because the baseline is saved only on a
push, so one that replaces pending pushes leaves the ratchet baseline behind
until the next push. A manual re-run of an older run keeps its SHA and its run
id: it republishes that commit's coverage to CodeScene, but its baseline cache
key already exists, so it replaces no baseline unless the original run saved
none. Merges made by the Dependabot automerge workflow's `GITHUB_TOKEN` fire no
push, so they are published only by a manual dispatch; this is a known
exception until the shared automerge workflow dispatches the publisher itself.
With no `CS_ACCESS_TOKEN` repository secret the upload skips; the ratchet
baseline is still written. The retired `installer-checksum` input, the
`CODESCENE_CLI_SHA256` variable, and the `get-codescene-sha.yml` refresher are
gone; the shared uploader verifies the `cs-coverage` archive from its own
manifest.

The token lives in the `codescene` GitHub environment, whose deployment branch
policy admits `main` alone, and `coverage-upload` declares
`environment: codescene`. The environment is the boundary: branch code cannot
be given the token, whatever a workflow says, so no other job may declare it
and nothing a pull request can start may declare it either. A consequence is
that a `workflow_dispatch` aimed at a branch is refused for the whole job
rather than running and skipping the upload; dispatch the publisher on `main`.
The check step, the ref guard and `access-token` stay as described above,
because a repository whose token has not yet moved into the environment still
reads it as a repository secret.

`make test-workflow-contracts` holds this shape by running
`cv005-contracts check`, the shared contract library in `leynos/shared-actions`
(`packages/cv005-contracts`), from the full commit named by
`CV005_CONTRACTS_REF` in the Makefile. The library follows local
reusable-workflow calls from every workflow a pull request can start, refuses
the CodeScene host, credential, client and uploader in that closure, and holds
the publisher, the lanes, the environment placement and the lanes' selection
parity to the rules above. A fix to a rule reaches this repository as a pin
bump. The target needs `uv`, which fetches the Python 3.13 the library runs
under. `.github/cv005.toml` holds the repository's parameters, and its
`interpreter = "3.13"` makes the library require every generate-coverage call
to pin `UV_PYTHON` to that version, inside the project's `requires-python`
(`>=3.12`), so both lanes measure on one Python. The decision is recorded in
[ADR 001](adrs/adr-0001-adopt-the-shared-cv005-contract-library.md).
`tests/workflow_contracts/test_cv005_wiring.py` fails if the pin is not a full
commit, the target stops running the pinned checker, the repository parameter
is wrong, `make all` drops the target or CI stops running it.

## Design decisions

### Step 1.1 – Simulator orchestration

The following decisions were made during implementation:

1. **Bun instead of Node.js**: The entrypoint uses Bun (`#!/usr/bin/env bun`)
   rather than Node.js for faster startup and native TypeScript support without
   a build step.

2. **TypeScript over JavaScript**: The entrypoint is written in TypeScript
   (`src/github-sim-server.ts`) for type safety and better IDE support.

3. **Simulator initial state schema**: The `@simulacrum/github-api-simulator`
   package (v0.6.2) requires a specific initial state structure with these
   required arrays:
   - `users`
   - `organizations`
   - `repositories`
   - `branches`
   - `blobs`

   The Python orchestration provides a minimal valid default when required
   arrays are missing from the configuration (including when an empty config is
   passed).

4. **Error event protocol**: The server emits JSON events for both success
   (`{"event":"listening","port":N}`) and error cases (
   `{"event":"error","message":"..."}`), allowing the Python side to
   distinguish startup failures from other issues.

5. **Process management**: The `start_sim_process` function wraps
   `FileNotFoundError` from subprocess into `GitHubSimProcessError` for
   consistent error handling.

6. **Wheel includes Bun sources**: The Python distribution bundles
   `src/github-sim-server.ts` along with `package.json` and `bun.lock` so
   `sim_entrypoint()` can resolve the simulator when installed from PyPI
   without requiring the repository checkout.

### Step 1.2 – pytest fixture and client binding

The following decisions were made during implementation of the
`github_sim_config` fixture:

1. **Empty default configuration**: The `github_sim_config` fixture returns an
   empty dictionary by default. The orchestration layer expands this to a
   minimal valid simulator state when the simulator is started. This keeps the
   fixture simple while ensuring valid configuration at runtime.

2. **TypedDict for configuration**: A `GitHubSimConfig` TypedDict in
   `simulacat/types.py` describes the top-level simulator keys while allowing
   partial configurations. This allows consumers to annotate their override
   fixtures and helper functions with a consistent type that provides IDE
   support for known fields.

3. **JSON serializability validation**: The `is_json_serializable()` helper
   function allows tests to verify that configuration values can be passed to
   the simulator. This catches common mistakes like including `Path` objects or
   functions in configuration dictionaries.

4. **Configuration merging**: The `merge_configs()` helper supports layering
   configurations from package, module, and function scopes. Later
   configurations override earlier ones using shallow dictionary update
   semantics.

5. **Fixture override pattern**: The fixture is designed to be overridden at
   any pytest scope (function, module, or package) using standard pytest
   fixture mechanics. Users define their own `github_sim_config` fixture in
   their `conftest.py` or test module, and pytest's fixture resolution selects
   the most specific definition.

6. **No automatic registration as pytest plugin**: The fixture is defined in
   `simulacat/fixtures.py` and must be imported or the module must be
   registered in `conftest.py`. This avoids implicit behaviour and makes the
   dependency explicit. The following decisions were made during implementation:

7. **Expose fixtures via a pytest plugin**: Fixtures live in
   `simulacat.pytest_plugin` and are registered under the `pytest11` entry
   point. This makes them available to consumers without requiring
   `pytest_plugins` boilerplate.

8. **Function-scoped default fixture**: `github_sim_config` is function scoped
   to keep tests isolated. Consumers may override the fixture with narrower or
   broader scopes as required.

9. **Empty default configuration**: The fixture returns `{}` by default. The
   orchestration layer already expands empty configurations into the minimal
   valid simulator state.

10. **Indirect parametrization support**: The fixture accepts
   `request.param` when parametrized with `indirect=True`, enabling concise
   per-test configuration overrides.

11. **TypedDict schema for type safety**: A `GitHubSimConfig` `TypedDict`
   describes the top-level simulator keys while allowing partial configurations.

#### github_simulator fixture

The following decisions were made during implementation of the
`github_simulator` fixture:

1. **Use `github3.GitHub` with a custom session**: The Simulacrum simulator
   serves the REST API at the server root (for example, `/rate_limit`) rather
   than the GitHub Enterprise `/api/v3` prefix. The fixture constructs
   `github3.GitHub(session=GitHubSession(...))` and sets
   `GitHubSession.base_url` to the simulator base URL to ensure generated URLs
   match simulator routes.

2. **Skip on missing Bun**: If Bun cannot be located (based on the configured
   `BUN` environment variable or the `bun` executable on `PATH`), the fixture
   calls `pytest.skip()` with a clear message rather than failing with a
   subprocess error.

3. **Lifecycle managed via orchestration**: The fixture delegates startup and
   port discovery to `start_sim_process()` and always invokes
   `stop_sim_process()` in a `finally` block so teardown runs even if the test
   body fails.

4. **Compatibility is handled explicitly for common calls**: The Bun entrypoint
   extends the simulator's OpenAPI handlers for a small set of endpoints that
   `github3.py` exercises heavily:

   - repository lookup and listing,
   - issue and pull request retrieval.

   The handlers start from OpenAPI examples and patch response fields that
   `github3.py` expects when sending the `application/vnd.github.v3.full+json`
   accept header (for example, `language`, `body_html`, and `body_text`).

5. **OpenAPI response validation is avoided in these handlers**: The upstream
   GitHub OpenAPI schema includes constructs (notably `nullable`) that can
   trigger Ajv compilation errors when validating responses. The handlers write
   directly to the Express response and return `undefined` to avoid the
   validation hook and prevent connection resets on keep-alive sessions.

### Step 2.1 – Configuration schema and helpers

The following decisions were made during implementation of the scenario
configuration schema:

1. **Dataclass-based scenario schema**: A new scenario layer uses dataclasses
   (`User`, `Organization`, `Repository`, `Branch`, `DefaultBranch`, `Issue`,
   `PullRequest`, and `ScenarioConfig`) to provide a stable, Python-friendly
   surface that hides simulator internals from test code.

2. **Centralized validation with clear errors**: `ScenarioConfig.validate()`
   raises `ConfigValidationError` with explicit messages when owners,
   repositories, branches, or state values are inconsistent. This ensures
   invalid scenarios fail before JSON serialization.

3. **Default branch metadata propagation**: Repositories expose a
   `default_branch` field. When serialized, this metadata is emitted into both
   the repository object (`default_branch`) and the branch list, merging with
   explicit branches when present.

4. **Optional serialization for issues and pull requests**: Issues and pull
   requests are part of the scenario schema, but they are only included in the
   simulator configuration when `include_unsupported=True`, acknowledging that
   simulator support can vary by version.

### Step 2.2 – Reusable scenarios and fixtures

The following decisions were made during implementation of reusable scenario
factories and fixtures.

1. **Named scenario factories**: Common layouts live in
   `simulacat/scenario_factories.py` and are re-exported from
   `simulacat.scenario` to keep the public API consistent.

2. **Monorepo representation**: `monorepo_with_apps_scenario` models apps as
   branches under `apps/<name>` and sets the default branch to `main` because
   the simulator does not model directory structure.

3. **Scenario composition**: `merge_scenarios` merges fragments left to right,
   deduplicates identical entities by identity key, and raises
   `ConfigValidationError` when conflicting definitions are encountered.

4. **Higher-level fixtures**: `simulacat_single_repo` and `simulacat_empty_org`
   return simulator-ready mappings derived from the factories, so consumers can
   override `github_sim_config` without manual serialization.

### Step 3.1 – Authentication and GitHub App workflows

The following decisions were made during implementation of optional token
support.

1. **Access token modelling**: Access tokens are represented by the
   `AccessToken` dataclass on `ScenarioConfig`. Tokens capture the owner, token
   value, and optional metadata for permissions, repository visibility, and
   repository scoping.

2. **Header-only enforcement**: The simulator does not validate tokens or
   permissions, so tokens are not serialized into the simulator initial state.
   Instead, `github_simulator` reads token metadata and sets the
   `Authorization` header on the `github3.py` session to mimic authenticated
   requests.

3. **Explicit token selection**: When multiple tokens are configured,
   `ScenarioConfig.default_token` selects which token is applied for the client
   header. Attempting to resolve a token without a default selection raises
   `ConfigValidationError` to avoid ambiguous authentication.

#### Step 3.1.2 – GitHub App installation metadata

The following decisions were made during implementation of configuration
helpers for GitHub Apps.

1. **GitHub Apps only; OAuth applications are out of scope**: The simulator
   (v0.6.2) supports neither GitHub App nor OAuth endpoints. GitHub Apps with
   installations are the richer model, and OAuth apps are a simpler, distinct
   flow that can be added in a future step if needed.

2. **Metadata-only models**: `GitHubApp` and `AppInstallation` follow the
   `AccessToken` precedent from Step 3.1.1. They are not serialized into the
   simulator initial state because the simulator does not expose App endpoints.
   The `to_simulator_config()` method omits `apps` and `app_installations` from
   the output.

3. **Installation access token integration**: `AppInstallation` carries an
   optional `access_token` field. When set, the token is folded into the token
   resolution pool alongside `ScenarioConfig.tokens`. The existing
   `_select_auth_token_value()` logic applies: a single token auto-selects;
   multiple tokens require `default_token`. This design is a convenience alias
   and may need revisiting if the simulator adds support for per-request token
   switching or installation token exchange.

4. **Validation ordering**: App and installation validation runs after token
   validation and before branch validation. Installation validation depends on
   the app slug index, user/organization logins, and the repository index. The
   `default_token` validation is deferred to after installation validation so
   that installation access tokens are included in the candidate pool.

5. **Merge support**: `merge_scenarios` merges apps by `app_slug` and
   installations by `installation_id`, following the `_MergeSpec` pattern
   established in Step 2.2.

6. **Factory helper**: `github_app_scenario()` creates a scenario with a
   single `GitHubApp`, one `AppInstallation`, and the account user or
   organization. It returns a `ScenarioConfig` that can be merged with other
   scenarios.

#### Step 3.1.3 – authentication mode limitation documentation

The following decisions were made during documentation of authentication mode
limitations.

1. **Consolidated reference section**: A dedicated "Authentication mode
   limitations" section in the users' guide provides a single reference
   comparing all three modes (unauthenticated, token-based, and GitHub App
   installation) with real GitHub behaviour. Existing inline notes remain for
   discoverability and cross-reference the consolidated section.

2. **Executable limitation scenarios**: BDD scenarios and unit tests serve as
   living documentation of the limitations. If a future simulator version adds
   authentication features (token validation, permission enforcement, or GitHub
   App endpoints), these tests will fail, signalling that the documentation
   needs updating.

3. **Simulator version pinning**: All limitation documentation is explicit
   about `@simulacrum/github-api-simulator` v0.6.2 to make it clear when
   documentation needs revision after a simulator upgrade.

4. **OAuth applications remain out of scope**: Following the Step 3.1.2
   decision, OAuth applications are documented as an explicit scope boundary
   rather than a limitation of the current implementation.

### Step 3.2 – Continuous integration (CI) usage and reference examples

The following decisions were made during implementation of CI reference
projects.

1. **Two minimal reference projects**: Step 3.2 ships two copyable reference
   projects under `examples/reference-projects/`:
   - `basic-pytest` for baseline fixture usage,
   - `authenticated-pytest` for token metadata and header behaviour.

2. **Standard CI scaffolding**: Each reference project includes a GitHub
   Actions workflow that uses:
   - `actions/setup-python` for Python runtime setup,
   - `actions/setup-node` for Node.js toolchain setup,
   - Bun for executing the simulator entrypoint.

3. **Explicit Simulacrum dependency installation**: Reference workflows and
   docs run `python -m simulacat.install_simulator_deps`, which resolves the
   JavaScript dependency root and executes `bun install --cwd <resolved-dir>`.
   This avoids hard-coding source or wheel installation paths and removes
   duplicated shell snippets.

4. **Executable validation for examples**: Step 3.2 adds both unit tests and
   pytest-bdd behavioural tests that validate:
   - reference project structure,
   - workflow semantics (Python + Node.js setup actions),
   - successful execution of each reference pytest suite.

5. **Consumer-facing troubleshooting signatures**: The users' guide now
   includes concrete failure signatures for simulator startup, configuration
   serialization, and `github3.py`/simulator coverage mismatches, so CI
   failures can be triaged quickly.

### Step 4.1 – Compatibility test matrix

The following decisions were made during implementation of the compatibility
matrix.

1. **Policy as code**: Compatibility ranges are defined in
   `simulacat/compatibility_policy.py` so tests and docs read from a canonical
   source rather than duplicating constants across files.

2. **Relevant github3.py major tracks are 3.x and 4.x**: No 5.x release is
   currently published, so compatibility coverage targets `>=3.2.0,<4.0.0` and
   `>=4.0.0,<5.0.0`.

3. **Reference-suite matrix in CI**: A dedicated workflow
   (`.github/workflows/compatibility-matrix.yml`) runs compatibility tests for
   each Python and `github3.py` major combination while reusing the existing
   reference-suite smoke tests.

4. **Simulator version policy moved to 0.6.x range**: The project now tracks
   `@simulacrum/github-api-simulator` in the `0.6.x` line with a minimum of
   `0.6.2` and a recommended version of `0.6.3`.

5. **Compatibility job installs pytest-bdd explicitly**: Repository-level
   test configuration in `tests/conftest.py` registers the `pytest_bdd` plugin,
   so the compatibility workflow installs `pytest-bdd` even when it runs only
   non-BDD test modules.

### Step 4.2 – API stability and deprecation policy

The following decisions were made during implementation of the API stability
and deprecation policy.

1. **Stability registry as code**: A dedicated `simulacat/api_stability.py`
   module defines the canonical public API registry (`PUBLIC_API`) as a
   `MappingProxyType`, following the immutable-mapping pattern established by
   `compatibility_policy.py`. Tests enforce that every `__all__` symbol and
   every registered fixture appears in the registry, so drift is caught by CI.

2. **StrEnum for stability tiers**: `ApiStability` is a `StrEnum` with values
   `stable`, `provisional`, and `deprecated`. `StrEnum` provides type safety,
   IDE support, and exhaustive matching while remaining human-readable when
   serialized. The project baseline of Python 3.12 guarantees `StrEnum`
   availability.

3. **Custom deprecation warning subclass**:
   `SimulacatDeprecationWarning(DeprecationWarning)` allows consumers to filter
   simulacat-specific deprecation warnings independently of other library
   warnings using standard `warnings` module filters.

4. **Three-phase deprecation lifecycle**: the deprecation process requires
   three explicit steps: (a) introduce the replacement API alongside the old
   one, (b) emit `SimulacatDeprecationWarning` with clear migration guidance,
   (c) remove the deprecated API only after a documented transition period.
   This lifecycle is documented in the users' guide and enforced by the
   `DeprecatedApi` data class and `emit_deprecation_warning` helper.

5. **All current symbols classified as stable**: the existing API has been
   stable through Phases 1–4.1. Marking everything `ApiStability.STABLE`
   formalizes the implicit contract and provides a baseline for future
   deprecation. No symbols are currently deprecated; the `DEPRECATED_APIS`
   mapping is empty, but the infrastructure is tested and ready.

6. **Changelog at `docs/changelog.md`**: the changelog lives in the `docs/`
   directory alongside the other documentation files. It links roadmap phases
   and steps to shipped capabilities and describes behavioural changes at the
   step level, providing a consumer-facing record of evolution.

### Phase 5 – core-backed labels and diagnostics

Phase 5 deliberately separates backend simulation responsibilities from
Python-side ergonomics. Simulacat Core owns stateful GitHub behaviour:
repository label entities, mutable label REST handlers, request-derived REST
URLs, `github3.py` payload contract tests, simulator state inspection, request
logs, fault injection, pagination, token scenarios, and schema conformance.
This project owns the pytest-facing surface that makes those capabilities easy
to consume.

The design depends on the following Simulacat Core roadmap and architecture
items:

- roadmap step 1.4, which moves common `github3.py` payload compatibility into
  core and documents API-root behaviour;
- roadmap step 1.5, which adds mutable repository labels as an early vertical
  slice;
- roadmap step 9.3, which adds simulator state, request log, and
  fault-control APIs;
- roadmap step 9.5, which hardens pagination, optional token scenarios, and
  schema conformance for supported surfaces;
- architecture sections "GitHub client compatibility", "Repository label
  slice", and "Simulator control APIs".

#### Step 5.1 – repository label scenarios

Python label support should be a thin scenario layer over Simulacat Core state,
not a replacement backend. The scenario schema will add a label model with
`name`, `color`, and optional `description`, then serialize labels to the core
`initialState.labels` shape once that shape is published.

Design rules:

1. **Repository-scoped labels**: Labels belong to a repository identified by
   owner and name. Validation fails if a label references an unknown repository.

2. **Core owns mutation semantics**: `repo.create_label(...)`,
   `repo.label(...)`, and label update calls run through the real simulator.
   simulacat must not reintroduce a Betamax cassette or Python HTTP handler for
   the happy path once the core label slice is available.

3. **Client contract is executable**: Behavioural tests use the public
   `github_simulator` fixture and a real `github3.py` client to prove missing
   lookup, create, lookup after create, and update flows across the supported
   `github3.py` 3.x and 4.x tracks.

4. **Token defaults stay local-test friendly**: The label suite uses
   token-bearing requests to verify that core's default mutable-route mode
   accepts ordinary local Authorization headers without returning
   `401 Bad credentials`.

#### Step 5.2 – diagnostics and fault fixtures

The current `github_simulator` fixture yields a configured `github3.GitHub`
client. Phase 5 may add a diagnostic companion fixture or context object, but
the public design must avoid forcing existing tests to change.

The diagnostic surface should expose only stable, test-useful data:

- simulator base URL;
- lifecycle metadata safe for assertions;
- request log reads when Simulacat Core exposes them;
- state inspection and reset helpers when Simulacat Core exposes them;
- error-injection helpers with automatic teardown cleanup.

The process handle itself is implementation detail unless a concrete user
workflow requires it. Prefer a structured context object over returning a raw
tuple from `github_simulator`, because changing that fixture's return type
would break existing tests.

#### Step 5.3 – client recipes and compatibility tracking

The supported `github3.py` setup remains
`github3.GitHub(session=GitHubSession(...))` with `GitHubSession.base_url`
pointed at the simulator root. A `github3.GitHubEnterprise(..., token=...)`
setup remains a documented limitation unless Simulacat Core ships and tests
Enterprise-compatible `/api/v3` pathing.

Client recipes should cite the Simulacat Core capability matrix rather than
implying that every GitHub API method is supported. When core adds pagination,
permission scenarios, or schema conformance checks, simulacat should surface
only the behaviours that its public fixtures configure or assert.

## Bun entrypoint

The Bun entrypoint is responsible for:

- reading the simulator configuration from a JSON file path passed on the
  command line,
- instantiating the Simulacrum GitHub API simulator with that configuration,
- listening on an operating system assigned random port,
- printing a single JSON line when listening, so that the Python side can
  discover the port,
- shutting down cleanly on process signals.

The entrypoint is located at `src/github-sim-server.ts`:

```typescript
#!/usr/bin/env bun
import { simulation } from "@simulacrum/github-api-simulator";
import { existsSync, readFileSync } from "node:fs";

// ... reads config, starts simulator, emits listening event
```

### Simulator API

The `@simulacrum/github-api-simulator` exports a `simulation()` function that:

- accepts an options object with an `initialState` property,
- returns a `FoundationSimulator` with an async `listen()` method,
- the `listen()` method returns a promise resolving to an object with `port`
  and `ensureClose()` for cleanup.

## Python orchestration

The Python orchestration module (`simulacat/orchestration.py`) provides:

- `GitHubSimProcessError` – exception raised when the simulator fails to start
- `sim_entrypoint()` – returns the path to the TypeScript entry point
- `start_sim_process()` – starts the simulator and waits for the listening
  event
- `start_sim_script()` – launches a caller-selected trusted script through
  the same spawn and port-discovery path
- `seeded_graphql()` – starts a built Core seeded CLI and yields its loopback
  GraphQL URL for the duration of a context
- `stop_sim_process()` – terminates the simulator process gracefully

`SimulatorOptions.script_args` defaults to `()` and places extra arguments
between the script entry point and generated configuration path. The
`seeded_graphql(config, entrypoint, *, runtime="node", startup_timeout=30.0)`
helper passes `("--seed",)` through that option, then yields
`http://127.0.0.1:<port>/graphql`. Its `finally` branch stops the child on
normal exit and when the consumer raises, while its private temporary directory
removes the generated seed file.

The caller supplies a trusted, pinned and built `simulacat-core` checkout.
Simulacat does not fetch or build it; the shared process launcher starts the
caller-selected Core CLI and reads its listening event. The bundled Bun
simulator remains the default for existing pytest fixtures.

### Usage example

```python
from pathlib import Path
from simulacat.orchestration import start_sim_process, stop_sim_process

config = {
    "users": [{"login": "alice", "organizations": []}],
    "organizations": [],
    "repositories": [],
    "branches": [],
    "blobs": [],
}

proc, port = start_sim_process(config, Path("/tmp"))
try:
    # Use the simulator at http://127.0.0.1:{port}
    pass
finally:
    stop_sim_process(proc)
```

## Capabilities

This design provides the following capabilities.

- Random port allocation.

  The simulator binds to port `0` and receives a free port from the operating
  system. The Bun entrypoint reports this port back to Python as a JSON event.
  Tests do not rely on a fixed port and avoid collisions.

- Clean process lifecycle.

  The orchestration records the process handle, terminates the simulator on
  teardown, and escalates to `kill()` if the process does not exit within a
  short timeout (5 seconds by default). If startup fails, the orchestration
  raises a `GitHubSimProcessError` that includes captured output from the
  simulator process.

- Minimal default configuration.

  When an empty configuration is passed, the orchestration provides a minimal
  valid initial state with empty arrays for all required fields.

## Limitations

The design has several limitations and assumptions.

- Simulator configuration schema.

  The `@simulacrum/github-api-simulator` requires specific fields in the
  initial state. The Python side must provide a compatible configuration.

- Coverage of the GitHub API.

  The simulator implements only a subset of the GitHub REST API. Calls to
  unimplemented endpoints will behave according to the simulator (for example,
  return `404` or `501`).

- Process overhead.

  A fresh Bun process is started for each simulator instance. For large test
  suites this may be more expensive than desired. Future work may introduce
  simulator reset hooks for reuse.

These limitations do not affect the core pattern of serializing configuration
in Python, passing it into a Simulacrum-based simulator, and talking to that
simulator through a client bound to a random local port.
