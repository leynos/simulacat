# RFC 0002: Live scenarios

## Preamble

- **RFC number:** 0002
- **Status:** Proposed
- **Created:** 2026-12-16

## Summary

Extend existing Python scenarios with immutable repository snapshots and
optional live actions. A release checker can compare a tag with a branch while
another client observes changes on the same server.

## Problem

Handwritten histories force tests to invent object identifiers and coordinate
separate responses for events and file reads. Installation metadata alone
cannot exercise discovery, renewal or loss of repository access.

## Current state

[Scenario factories](../users-guide.md) compose initial data and validate
relationships. App metadata contributes to token selection. The existing
configuration contract remains useful for tests that never mutate state.

## Goals and non-goals

Support release tooling and multi-owner integrations from one generic API. Keep
repository names, file paths and client behaviour under test control. Exclude
real credentials, Git network operations and arbitrary server code from the
scenario format.

## Proposed design

A builder extends a single repository seed with a branch and an ordered list of
immutable snapshots. Compute deterministic identifiers from a canonical
encoding of the parent and sorted path and content entries. Accept explicit
fixture identifiers after validating format and uniqueness. Copy input data
when building. Reject conflicting owners, duplicate revisions with different
content and unknown release targets before starting a process.

After startup the [server fixture](rfc-0001-server-fixtures.md) resolves a
repository handle within its generation. This proposed example uses a seed with
two snapshots on a branch called `trunk`.

```python
repo = github_server.repository("acme/library")
first = repo.head()
repo.release("v1", commit=first)
second = repo.push_next(expected_head=first)
assert second != first
assert repo.resolve("refs/tags/v1") == first
```

A push asks Core to publish the next staged commit. Rejection leaves the local
handle unchanged. After a lost reply, read the authoritative head before
choosing whether to continue. A stale handle fails explicitly after reset. The
wrapper never constructs a synthetic event or maintains a second copy of the
live branch.

### Installation lifecycle

Opt in through the seed and use existing installation identifiers, repository
selections and permissions. Issue synthetic grants through the simulated API. A
test may advance the simulation clock or remove repository access. Its own
client performs renewal. Distinguish an unsupported operation from a refusal
returned by the simulated API. Keep grant values out of fixture diagnostics.

## Requirements

### Functional requirements

- Compare a tagged file with the updated branch using two distinct clients.
  Check one push event and an unchanged conditional follow-up.
- Verify that two owners with repositories of the same name stay isolated.
  Revoke one installation and check that the other can still read.
- Cover invalid seeds, missing capabilities, stale writes and reset.

### Technical requirements

- Reuse the existing validation and composition path. Preserve the input
  mappings and produce identical seeds for equivalent file orderings.
- Use bounded control requests. Never retry a publication automatically or
  sleep to trigger expiry.

## Compatibility and migration

Keep metadata-only scenarios as the default. Introduce immutable builders
before live writes. Gate pushes, releases, installation discovery and clock
changes separately against the corresponding
[Core roadmap](https://github.com/leynos/simulacat-core/blob/2f82b8b56078a7af70c4919b65edb6eaf4bc69c7/docs/roadmap.md)
tasks in steps 12.2 and 12.3. Run examples against a tagged Core package
before documenting a minimum supported version.

## Alternatives considered

### Option A. Python response scripts

Scripts are quick to author but require each test to synchronize the event
feed, release mapping and branch state.

### Option B. Typed operations on shared server state

A typed wrapper needs version negotiation but lets unrelated clients observe
one consistent repository and installation state.

## Open questions

- Should a later builder accept incremental file changes as well as complete
  snapshots?
- Which explicit identifiers should be preserved when composing seeds?

## Recommendation

Adopt option B in [step 6.3](../roadmap.md). Use a release checker and a
multi-owner issue client as separate acceptance examples.
