# simulacat roadmap

This document describes the development roadmap for `simulacat`, a library that
provides configurable GitHub API simulation for Python test suites using
Simulacrum and `github3.py`.

No specific dates are associated with roadmap items. Items indicate intended
ordering and dependency, not calendar commitments.

## 1. Core simulation and pytest integration

Establish a reliable foundation for running tests against a local GitHub API
simulator with minimal user configuration.

### 1.1. Simulator orchestration

Provide a stable process boundary between Python tests and the Simulacrum
GitHub API simulator.

- [x] 1.1.1. Implement a Bun/TypeScript entry point
      (`src/github-sim-server.ts`) that:
  - reads a JSON configuration file,
  - initializes the GitHub simulator with that configuration,
  - listens on an operating system assigned port,
  - prints a single JSON “listening” event containing the port.

- [x] 1.1.2. Add robust process management in Python
      (`simulacat/orchestration.py`):
  - start the Bun process with captured stdout and stderr,
  - parse the “listening” event and extract the port,
  - fail fast with a detailed error if the simulator does not start.

- [x] 1.1.3. Verify that the simulator shuts down cleanly:
  - `terminate` on fixture teardown,
  - `kill` only when the process does not exit within a short timeout.

### 1.2. pytest fixture and client binding

Expose the simulator through a `github3.py` client with clear fixture
boundaries.

- [x] 1.2.1. Provide a `github_sim_config` fixture that:
  - returns a JSON-serializable mapping,
  - can be overridden at function, module, and package scopes.
- [x] 1.2.2. Provide a `github_simulator` fixture that:
  - writes `github_sim_config` to a temporary JSON file,
  - starts the packaged Bun simulator and waits for the listening event,
  - constructs a `github3.GitHub` client pointing at the simulator base URL,
  - yields the client and guarantees simulator teardown.

- [x] 1.2.3. Confirm compatibility with typical `github3.py` usage patterns:
  - repository listing and lookup,
  - issue and pull request retrieval where supported by the simulator.

## 2. Scenario modelling and ergonomics

Make it straightforward to describe realistic GitHub states and reuse them
across test suites.

### 2.1. Configuration schema and helpers

Define a stable configuration surface that hides simulator internals from test
code.

- [x] 2.1.1. Design a Python-side configuration schema for common GitHub
      concepts:
  - users and organizations,
  - repositories, branches, and default branch metadata,
  - pull requests and issues where supported.

- [x] 2.1.2. Implement helper functions or data classes that:
  - construct valid configuration objects from Python structures,
  - validate configuration before serialization with clear error messages.

- [x] 2.1.3. Document the configuration model with examples:
  - “single repo, single user” smoke test,
  - “multiple repositories with public and private visibility”.

### 2.2. Reusable scenarios and fixtures

Enable reuse of common GitHub layouts across tests without duplication.

- [x] 2.2.1. Introduce named “scenario” factories, for example:
  - `single_repo_scenario(owner, name=...)`,
  - `monorepo_with_apps_scenario(...)` (subject to simulator support).

- [x] 2.2.2. Provide higher-level fixtures that build on `github_sim_config`,
      such as:
  - `simulacat_single_repo`,
  - `simulacat_empty_org`.

- [x] 2.2.3. Ensure scenarios are composable:
  - merging multiple scenario fragments into a single configuration,
  - detecting and reporting conflicting definitions (for example, duplicate
    repository names under the same owner).

## 3. Ecosystem integration and advanced use cases

Support more advanced workflows and integration into real project pipelines.

### 3.1. Authentication and GitHub App workflows

Model authentication flows beyond simple unauthenticated calls where the
simulator supports them.

- [x] 3.1.1. Add optional token support in client construction:
  - configure `Authorization` headers based on the current scenario,
  - model per-token permissions and visibility where available.
  - acceptance: `make check-fmt`, `make typecheck`, `make lint`, and
    `make test` succeed, including the new unit tests in
    `simulacat/unittests/test_auth_tokens.py` and behavioural scenarios in
    `tests/features/github_simulator_auth.feature`.

- [x] 3.1.2. Provide configuration helpers for GitHub Apps or OAuth
      applications if
      the simulator exposes these:

  - app installation metadata,
  - per-installation access to repositories and organizations.

- [x] 3.1.3. Document the limitations of each authentication mode compared with
      real
      GitHub:

  - consolidated "Authentication mode limitations" section in the users'
    guide with comparison tables for unauthenticated, token-based, and
    GitHub App modes,
  - design decisions recorded in `docs/simulacat-design.md`,
  - acceptance: `make check-fmt`, `make typecheck`, `make lint`, and
    `make test` succeed, including the new unit tests in
    `simulacat/unittests/test_auth_mode_limitations.py` and behavioural
    scenarios in `tests/features/auth_mode_limitations.feature`.

### 3.2. Continuous Integration \(CI\) usage and reference examples

Demonstrate reliable use of `simulacat` in continuous integration environments.

- [x] 3.2.1. Supply minimal reference projects that:
  - use `simulacat` in a pytest suite,
  - run under a standard Python + Node.js toolchain in CI.
  - prerequisites:
    - environment requirements are documented and executable (see the
      "Document environment requirements" checklist item below),
    - reference suites include simulator lifecycle coverage by requesting the
      `github_simulator` fixture (startup + teardown contract).
  - measurable finish lines:
    - both `examples/reference-projects/basic-pytest` and
      `examples/reference-projects/authenticated-pytest` pass `pytest -v tests`
      in CI,
    - CI green on Python 3.13 + Node.js 22, with compatibility documented for
      Python 3.12-3.13 and Node.js 20.x-22.x,
    - simulator-related modules (`simulacat/orchestration.py` and
      `simulacat/pytest_plugin.py`) maintain >=90% line coverage in CI,
    - at least one example workflow demonstrates simulator start/stop via
      `github_simulator` fixture execution.

- [x] 3.2.2. Document environment requirements:
  - Node.js version range,
  - expected method for installing Simulacrum dependencies.
  - prerequisites:
    - reference project installation commands are finalized and validated in CI
      logs.
  - measurable finish lines:
    - exact runtime versions are documented: Python 3.12-3.13, Node.js
      20.x-22.x, and Bun runtime available on PATH,
    - verified CI execution target is documented: Linux (`ubuntu-latest`,
      x86_64),
    - install method is listed as concrete steps with commands (for example:
      `python -m pip install ...` then
      `python -m simulacat.install_simulator_deps`).

- [x] 3.2.3. Provide troubleshooting guidance with concrete failure signatures:
  - simulator startup failures,
  - configuration serialization errors,
  - mismatches between `github3.py` calls and simulator coverage.
  - prerequisites:
    - complete environment setup first (see "Document environment
      requirements"),
    - run the reference project suites first (see "Supply minimal reference
      projects") before classifying failures as troubleshooting items.
  - measurable finish lines:
    - troubleshooting docs include exact signatures for startup failures (for
      example `GitHubSimProcessError: Bun executable not found` and simulator
      listening-event startup failures),
    - serialization guidance includes exact errors (for example
      `TypeError: github_sim_config must be a mapping` and JSON serialization
      type errors),
    - coverage-mismatch guidance includes
      `github3.exceptions.IncompleteResponse`
      and a startup latency threshold (`>30s` treated as startup failure),
    - uncovered `github3.py` compatibility-call rate is tracked with a target
      of <=10% uncovered calls in the documented reference suite.

## 4. Hardening and compatibility

Increase confidence in `simulacat` as a long-term dependency.

### 4.1. Compatibility test matrix

Ensure the library remains stable across supported dependency versions.

- [x] 4.1.1. Define a minimum-to-recommended version range for:
  - Python,
  - `github3.py`,
  - Node.js,
  - `@simulacrum/github-api-simulator`.

- [x] 4.1.2. Add a test matrix that runs the reference suites across:
  - multiple Python versions,
  - at least two `github3.py` major versions where relevant.

- [x] 4.1.3. Track and document known incompatibilities and workarounds.

### 4.2. API stability and deprecation policy

Provide a predictable public surface for downstream users.

- [x] 4.2.1. Mark public modules, fixtures, and configuration helpers as part
      of the
      supported API.
- [x] 4.2.2. Document the deprecation process for any API changes:
  - introduce new APIs alongside old ones,
  - emit warnings with clear migration guidance,
  - remove deprecated APIs only after a documented transition period.

- [x] 4.2.3. Maintain a short changelog that links roadmap items to released
      capabilities and describes behavioural changes at the level of phases and
      steps.

## 5. Core-backed GitHub label workflows and diagnostics

Adopt the Simulacat Core slices needed for mutable repository labels,
client-library payload compatibility, and simulator-side diagnostics. This
phase depends on Simulacat Core roadmap steps 1.4, 1.5, 9.3, and 9.5, plus the
Simulacat Core architecture sections "GitHub client compatibility", "Repository
label slice", and "Simulator control APIs".

### 5.1. Repository label scenarios for github3.py

Replace downstream Betamax or handwritten GitHub-shaped HTTP handlers for label
create, lookup, and update tests with real simulacat-backed workflows.

- [ ] 5.1.1. Add Python-side label models and builders:
  - Depends on SimulacatCore 1.5.1.
  - `Label` or equivalent scenario object with `name`, `color`, and optional
    `description`,
  - repository and scenario helpers that serialize labels to the
    Simulacat Core `initialState.labels` shape,
  - validation that rejects labels attached to unknown repositories.
  - prerequisites:
    - Simulacat Core roadmap task 1.5.1 is complete and published.
  - measurable finish lines:
    - unit tests cover valid label serialization and unknown-repository
      validation,
    - users can construct a repository with labels without raw nested
      dictionaries.

- [ ] 5.1.2. Add a github3.py repository-label behavioural suite:
  - Depends on SimulacatCore 1.4.2, 1.5.2 and 1.5.3.
  - missing label lookup returns the expected `github3.py` not-found error,
  - `repo.create_label(...)` returns the created label, not an OpenAPI example,
  - `repo.label(...)` returns the created label by name,
  - label update persists colour and description changes,
  - token-bearing write requests do not fail with `401 Bad credentials` under
    the default local simulator mode.
  - prerequisites:
    - Simulacat Core roadmap tasks 1.5.2 and 1.5.3 are complete and published,
    - Simulacat Core roadmap task 1.4.2 has moved common github3.py payload
      compatibility out of simulacat route-local patches.
  - measurable finish lines:
    - the behavioural suite runs against the packaged simulator without
      Betamax,
    - the existing compatibility matrix covers the label workflow for
      `github3.py` 3.x and 4.x.

- [ ] 5.1.3. Publish label-focused scenario fixtures and examples:
  - Requires 5.1.2.
  - a reusable single-repository-with-labels scenario,
  - an example test that performs create, lookup, and update through
    `github_simulator`,
  - migration notes for projects replacing custom HTTP handlers.
  - prerequisites:
    - the label behavioural suite is green.
  - measurable finish lines:
    - the users' guide includes a copyable label-sync example,
    - reference-project documentation names the required Simulacat Core
      version.

### 5.2. Simulator state, request log, and fault fixtures

Expose the simulator-control features from Simulacat Core in pytest-friendly
forms, so tests can assert effects without replacing the backend.

- [ ] 5.2.1. Add optional fixture access to simulator diagnostics:
  - Depends on SimulacatCore 9.3.1 and 9.3.2.
  - base URL,
  - process handle or lifecycle metadata safe for assertions,
  - request log access once core exposes it,
  - state inspection and reset helpers once core exposes them.
  - prerequisites:
    - Simulacat Core roadmap tasks 9.3.1 and 9.3.2 are complete and published.
  - measurable finish lines:
    - tests can assert that a `POST` or `PATCH` label request occurred without
      handwritten handlers,
    - documentation clearly distinguishes public fixture API from lower-level
      diagnostic metadata.

- [ ] 5.2.2. Add pytest-facing error-injection helpers:
  - Depends on SimulacatCore 9.3.3.
  - configure the next matching request to return a chosen status and payload,
  - support malformed-payload cases for client validation tests,
  - reset injected faults during fixture teardown.
  - prerequisites:
    - Simulacat Core roadmap task 9.3.3 is complete and published.
  - measurable finish lines:
    - users can test retry and error paths without Betamax or custom
      `BaseHTTPRequestHandler` code,
    - injected faults are isolated to the intended test.

### 5.3. Client compatibility recipes and coverage tracking

Keep simulacat's public guidance aligned with the client contracts that
Simulacat Core supports.

- [ ] 5.3.1. Document supported client setup recipes:
  - Depends on SimulacatCore 1.4.3 and 9.1.1.
  - the supported `github3.GitHub` plus `GitHubSession.base_url` setup,
  - the current `github3.GitHubEnterprise(..., token=...)` limitation unless
    Simulacat Core ships `/api/v3` Enterprise compatibility,
  - raw request usage for endpoints outside the `github3.py` contract,
  - PyGithub and Octokit notes where the core capability matrix supports them.
  - prerequisites:
    - Simulacat Core roadmap task 1.4.3 is complete and published,
    - Simulacat Core roadmap task 9.1.1 has a capability matrix precise enough
      to cite.
  - measurable finish lines:
    - the users' guide includes exact setup snippets and known limits,
    - compatibility troubleshooting points readers at the core capability
      matrix before suggesting custom handlers.

- [ ] 5.3.2. Track protocol-edge compatibility surfaced by core:
  - Depends on SimulacatCore 9.5.1, 9.5.2 and 9.5.3.
  - pagination for supported list endpoints,
  - optional permission and token scenarios,
  - OpenAPI/schema conformance failures that affect client libraries.
  - prerequisites:
    - Simulacat Core roadmap tasks 9.5.1, 9.5.2, and 9.5.3 are complete as
      applicable.
  - measurable finish lines:
    - simulacat tests cover the core behaviours it exposes through public
      fixtures,
    - unsupported or not-yet-surfaced core enhancements are listed in
      troubleshooting or compatibility guidance rather than hidden.

## 6. Client-independent integration tests

[SimulacatCore](https://github.com/leynos/simulacat-core/blob/main/docs/roadmap.md)
identifies the upstream project in dependency clauses throughout this roadmap.
Use its main branch for integration checks and a tagged release containing all
required capabilities before promising support in a Python release.

### 6.1. Start a server and discover available operations

See [RFC 0001](rfcs/rfc-0001-server-fixtures.md) for lifecycle and diagnostics.

- [ ] 6.1.1. Share one pytest server between clients.

  - Requires 1.2.1.
  - Deliver [issue 210](https://github.com/leynos/simulacat/issues/210).
  - Success: a standard library client and github3.py read the same seed.
- [ ] 6.1.2. Resolve the packaged Core launcher and negotiate capabilities.

  - Requires 6.1.1 and depends on SimulacatCore 12.1.1 and 12.1.2.
  - Success: a clean install works outside the checkout and a legacy server
    continues to serve ordinary requests without optional operations.
- [ ] 6.1.3. Diagnose local setup before startup.

  - Deliver [issue 211](https://github.com/leynos/simulacat/issues/211).
  - Success: an offline check identifies a missing runtime and its remedy.
- [ ] 6.1.4. Identify invalid scenario fields before startup.

  - Deliver [issue 212](https://github.com/leynos/simulacat/issues/212).
  - Success: a broken seed names the offending field without exposing tokens.

### 6.2. Assert interactions and introduce failures

Build on step 5.2 using [RFC 0001](rfcs/rfc-0001-server-fixtures.md).

- [ ] 6.2.1. Match requests by method, path and GraphQL operation.

  - Requires 6.1.2 and 5.2.1 and depends on SimulacatCore 12.1.3.
  - Success: a failed count shows a redacted difference and incomplete
    history cannot prove that a request never occurred.
- [ ] 6.2.2. Expose one-shot fault and delay helpers.

  - Requires 6.1.2 and 5.2.2 and depends on SimulacatCore 12.1.4.
  - Success: a client observes a rate limit, then a successful retry.
    Unused rules cannot escape a test.

### 6.3. Build reusable repository and app scenarios

See [RFC 0002](rfcs/rfc-0002-live-scenarios.md) for examples and migration.

- [ ] 6.3.1. Compose repository snapshots with existing scenario factories.

  - Requires 2.2.3 and depends on SimulacatCore 12.2.1.
  - Success: deterministic file identifiers survive repeated builds and
    conflicting seeds fail before the server starts.
- [ ] 6.3.2. Advance a branch and publish a release from Python.

  - Requires 6.3.1 and 6.1.2 and depends on SimulacatCore 12.2.2 and 12.2.3.
  - Success: a release checker reads two versions of the same path while a
    separate client observes a single push.
- [ ] 6.3.3. Turn installation metadata into an optional live scenario.

  - Requires 3.1.2 and 6.1.2 and depends on SimulacatCore 12.3.1.
  - Success: a two-owner test discovers the expected installation and
    access to an unselected repository is denied.
- [ ] 6.3.4. Exercise expiry, renewal and repository removal.

  - Requires 6.3.3 and depends on SimulacatCore 12.3.2.
  - Success: time advances without sleeping and one client can renew while
    the other retains its original access.
