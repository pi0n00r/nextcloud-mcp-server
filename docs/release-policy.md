<!--
AI-NOTICE:Schema-Version=0.1
AI-NOTICE:License=AGPL-3.0-or-later
AI-NOTICE:Author=Gary Bajaj
AI-NOTICE:Scope=file
AI-NOTICE:Contact=https://github.com/pi0n00r/nextcloud-mcp-server/issues
-->

# Release and Package Policy

Bridgette keeps source synchronization, source releases, and container packages
as separate decisions. This lets maintainers absorb upstream changes while they
are small without turning every upstream tag or merge commit into another
public artifact.

## Parity checkpoints

A completed upstream catch-up is a **parity checkpoint**. The maintainer merges
the current upstream range, resolves fork boundaries, and runs the tests that
cover the affected editions and behavior.

- A checkpoint containing only merges, CI, documentation, dependency metadata,
  or version bookkeeping is recorded without a Bridgette release.
- A runtime-changing checkpoint becomes a release candidate. It does not compel
  immediate publication.
- Several checkpoints may accumulate into one source release. Candidate version
  numbers may be superseded or skipped; the published sequence need not expose
  every internal candidate.

## Burst state

Publication is event-driven rather than scheduled. Before publishing a runtime
candidate, inspect upstream's current state. Enter or remain in burst state when
one or more of these signals is present:

- an active sequence of runtime pull requests from the same issue or agent-card
  batch;
- a non-draft runtime pull request that is in current review or has completed
  checks and is waiting to merge;
- an upstream release or version-bump workflow still running for the current
  merge sequence; or
- a just-merged capability already has a follow-up fix or review correction in
  flight.

While burst state is active, continue merging and testing parity checkpoints,
but retain their user-facing changes in the changelog without publishing a new
Bridgette tag. Exit burst state when the active merge sequence and its follow-up
queue are resolved. Publish only if the accumulated delta then forms a coherent
upgrade that a standalone user can understand and use.

Security corrections, regressions in the latest Bridgette release, and required
compatibility fixes may publish immediately without waiting for burst state to
clear.

## Container packages

Container packages are intentionally less frequent than source releases. A
source release does not imply a matching image. Publish a new immutable package
only when at least one additional package reason exists:

- container, Compose, operating-system, architecture, or runtime behavior
  changed;
- a dependency or compatibility change must be delivered in the image;
- a security or corrective release affects the packaged runtime; or
- a standalone consumer needs an installable image for a qualified deployment.

Package publication remains an explicit action through
`docker-build-publish.yml`. Do not publish a floating `latest` tag, and do not
use package publication as evidence that a service was deployed.

## Bridgette App boundary

The Bridgette App has its own source, App Store, and release lifecycle. A
standalone parity checkpoint does not change the App. Port and release only the
standalone changes that apply to the App's Nextcloud-native design.
