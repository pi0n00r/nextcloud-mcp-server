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

# Bridgette v2.10.2

This patch release catches up Multi-User and Personal Edition to upstream
Nextcloud MCP Server v0.237.5.

Calendar names containing a literal percent sign now resolve to the correct
CalDAV collection. Bridgette retains its exact-ETag REPORT path while returning
a clear error when a named calendar does not exist.

MCP App record views now render bounded Markdown, including a nesting limit and
linear-time handling for long inline content. The document viewer also shows
indexed text when a file has no visual preview.

The v1.12.x maintenance line receives the calendar-name correction as
v1.12.16. The MCP App rendering changes do not apply to that stable baseline.

This source release does not change the deployed Bridgette App, deploy a
standalone MCP service, or change the designated App or standalone LKG.
