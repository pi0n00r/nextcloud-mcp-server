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

# Bridgette v2.10.1

This patch release catches up Multi-User and Personal Edition to upstream
Nextcloud MCP Server v0.237.2.

An unexpectedly terminated PDF parser is now reported as `worker_died` rather
than being misdiagnosed as an out-of-memory failure. The underlying cause is
retained in logs, while retry and escalation behavior remains unchanged.

Redacted-original PDF exports now use plain black redaction boxes. This avoids
leaving replacement labels in an export intended to preserve the original page
rendering while removing selected content.

The v1.12.x maintenance line receives the parser-diagnosis correction as
v1.12.15. The redacted-original export change belongs to the newer SAR surface
and is not applicable to that stable baseline.

This source release does not change the deployed Bridgette App, deploy a
standalone MCP service, or change the designated App or standalone LKG.
