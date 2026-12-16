# RFC 0001: Server fixtures

## Preamble

- **RFC number:** 0001
- **Status:** Proposed
- **Created:** 2026-12-16

## Summary

Expose a pytest fixture that owns one server and lets clients use their normal
HTTP stacks. Add optional request assertions and fault controls when the
installed server advertises them.

## Problem

A library author testing an existing client needs a base URL. Choosing a
different client today can mean writing a launcher, discovering a script inside
another package, managing a port and handling failed teardown.

## Current state

The [users' guide](../users-guide.md) describes the configuration fixture and
the github3.py client. The process layer already starts and stops Bun.
[PR 209](https://github.com/leynos/simulacat/pull/209) proposes support for
caller-supplied scripts. A custom script should remain optional.

## Goals and non-goals

Make ordinary reads work with any HTTP client and preserve existing fixtures.
Keep the Python package independent of client-specific request interception. A
hosted service and a Python implementation of GitHub are outside scope.

## Proposed design

The function-scoped `github_server` fixture validates `github_sim_config` once,
starts one process and yields a handle with a loopback `base_url`. The existing
`github_simulator` fixture depends on it and retains client and token
selection. Requesting both fixtures shares the server. The server fixture owns
shutdown on normal exit, assertion failure and partial startup. A client
supplied by the caller remains the caller's responsibility.

A proposed test using the standard library is shown below.

```python
from urllib.request import urlopen


def test_quota(github_server):
    with urlopen(f"{github_server.base_url}/rate_limit", timeout=2) as response:
        assert response.status == 200
```

### Capability discovery

Resolve the documented executable from the installed package. Use the listening
event to discover its optional control URL. A server advertising only a port
still supports ordinary reads. For controls, negotiate the major version and
feature names once per generation. An unsupported operation raises a
configuration error naming the missing feature and installed version before the
test sends a mutation. Never switch servers silently.

### Request assertions and failures

Extend [step 5.2](../roadmap.md) with method and path matching for REST and
operation names and selected variables for GraphQL. Count calls since the
test's starting cursor. If retention dropped any of that interval, report
incomplete evidence. An empty surviving page cannot prove zero calls. Show
expected and actual counts with bounded, redacted examples.

A one-shot failure might look like this proposed call.

```python
github_server.fail_next("GET", "/repos/acme/tools/issues", status=429, retry_after=2)
```

Validate arguments before registration. The server owns matching, timing and
consumption. A failed registration leaves no local rule. A lost response to a
mutation has an uncertain outcome and must never trigger a blind retry.

## Requirements

### Functional requirements

- Verify one process for two clients, isolation across tests, and cleanup
  after failed startup and failed assertions.
- Test a legacy listening event, unsupported features and a compatible
  packaged server from a directory outside the project.
- Prove that one refusal is followed by success and that an assertion
  explains redacted mismatches and truncated history.

### Technical requirements

- Keep startup, reads, teardown and diagnostic size bounded. Preserve the
  existing missing-Bun policy and permit parallel pytest workers.
- Omit raw credentials, bodies and unselected variables from representations.
  Keep control handles local to the owning fixture generation.

## Compatibility and migration

Deliver [issue 210](https://github.com/leynos/simulacat/issues/210) against the
existing launcher first. Then verify packaged discovery against
[Core tasks 12.1.1 and 12.1.2](https://github.com/leynos/simulacat-core/blob/2f82b8b56078a7af70c4919b65edb6eaf4bc69c7/docs/roadmap.md).
Advertise assertions and failures independently as each capability ships. Keep
the current configuration and github3.py usage valid.

## Alternatives considered

### Option A. A client per fixture

This is convenient for one client library. Additional clients multiply
lifecycle code and make a shared-state test difficult.

### Option B. One server with optional clients

This centralizes ownership and lets a test supply a production client. It
requires explicit documentation of who closes each resource.

## Open questions

- Should a later release offer a context manager outside pytest?
- Which request fields are useful enough to include in mismatch summaries?

## Recommendation

Adopt option B. Use [steps 6.1 and 6.2](../roadmap.md) to prove independent
startup before introducing controls.
