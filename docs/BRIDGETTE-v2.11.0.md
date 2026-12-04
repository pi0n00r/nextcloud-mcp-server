<!--
AI-NOTICE:Schema-Version=0.1
AI-NOTICE:License=AGPL-3.0-or-later
AI-NOTICE:Author=Gary Bajaj
AI-NOTICE:Scope=file
AI-NOTICE:Contact=https://github.com/pi0n00r/nextcloud-mcp-server/issues
-->

# Bridgette v2.11.0

This release catches up to Nextcloud MCP Server 0.240.0 while preserving the
Multi-User and Personal Edition boundaries.

Clients can request original file bytes through a version-bound MCP resource.
The server checks the caller's current Nextcloud access, excluded tags, file
version and download limit on every read, without placing the binary payload
in the model context.

Notes attachments now preserve arbitrary bytes through MCP. Operators can also
remove individual tools with `MCP_DISABLED_TOOLS`; the filter applies to HTTP
and stdio and runs after Personal Edition dynamic discovery.

The merge also preserves Bridgette's complete-response checks for ordinary
WebDAV reads and adds a regression correction so resource templates use the
authenticated resource-request context for scope errors.

This source release does not change the deployed Bridgette App, deploy a
standalone MCP service, or change the designated App or standalone LKG.
