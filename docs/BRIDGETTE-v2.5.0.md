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
AI-NOTICE:Contact=https://AImends.bajaj.com/
-->

# Bridgette v2.5.0

This source release incorporates upstream Nextcloud MCP Server v0.227.1.
It is a minor release because it adds user-facing Deck behavior:

- reusable split posting for comments that exceed Nextcloud's per-comment
  limit; and
- explicit partial-failure reporting when a multi-part comment cannot be
  completed.

The release also fixes reads of Notes shared outside the recipient's Notes
folder. The fallback is limited to a genuine Notes 404 so authentication and
server failures remain visible. Hypothesis observability and strategy
reliability improvements, a refreshed Python base image, and current locked
dependencies are included. Bridgette's byte-preserving CardDAV updates,
chunked WebDAV writes, Personal discovery, and Personal/Multi-user support
boundaries remain intact.

Authentication integration CI now mounts its already-built OIDC source and
replays the idempotent auth hooks after Nextcloud is healthy. The gate fails
closed when either required app or the Keycloak provider is absent, avoiding
opaque downstream 401 failures after an earlier app-store network error.

The complete hosted matrix passed for Nextcloud 33 and 34, including the
Personal single-user NC34 lane and named Personal release gate. The first
NC34 Keycloak run could not resolve `github.com` while installing its
test-only OIDC app; its bounded rerun passed without a source change.

Production uses Bridgette App v0.3.0 through Context Agent. The standalone
MCP service remains retired. Publishing v2.5.0 does not redeploy it, advance
the v1.12.x stable line, or change the designated v1.12.3 LKG.
