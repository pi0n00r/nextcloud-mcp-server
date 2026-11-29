<!--
AI-NOTICE:Schema-Version=0.1
AI-NOTICE:License=AGPL-3.0-or-later
AI-NOTICE:Author=Gary Bajaj
AI-NOTICE:Exploitation-Deterrence=true
AI-NOTICE:Operator-Override-Required=true
AI-NOTICE:Override-Reason-Required=false
AI-NOTICE:Severity=high
AI-NOTICE:Escalation=warn
AI-NOTICE:Scope=file
AI-NOTICE:Contact=https://github.com/pi0n00r/nextcloud-mcp-server/issues
-->

# Bridgette v2.6.0

This source release incorporates upstream Nextcloud MCP Server v0.228.0. It is
a minor release because folder-scoped semantic search now has deliberately
stricter error and matching semantics.

`path_prefixes` now resolves each requested folder and limits results to that
folder's descendants. A folder that does not exist is rejected instead of
falling back to a text match, and an authorization or server failure while
resolving the folder remains visible instead of widening the search. The HTTP
search APIs return `folder_not_found` with status 400 or
`folder_lookup_failed` with status 503; the MCP search tool reports the same
conditions as tool errors. Callers that relied on the old text-match fallback
must handle these errors explicitly.

The published container is also refreshed to clear fixable High and Critical
image findings. It installs current Debian security updates, removes the
unused base-image `pip` copies that carried vulnerable vendored libraries,
admits Pillow 13, and adds a pinned Trivy image-scan workflow. Bridgette's
dual-stack Uvicorn fork, direct runtime dependencies, immutable publication
gate, byte-preserving CardDAV updates, chunked WebDAV writes, and
Personal/Multi-user edition boundaries remain intact.

The folder-scope regression suite, full unit suite, formatting, lint, type,
dependency declaration, AI-NOTICE, and public-identity gates passed before
publication. Hosted Nextcloud 33/34 and Personal release qualification remain
release-blocking.

This source release does not change the deployed Bridgette App, redeploy the
standalone MCP service, or change the designated v1.12.3 LKG.
