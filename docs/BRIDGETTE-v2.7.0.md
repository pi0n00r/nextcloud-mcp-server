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

# Bridgette v2.7.0

This source release incorporates upstream Nextcloud MCP Server v0.229.0. It is
a minor release because calendar todos can now be created and updated with
RFC 5545 recurrence rules through the ordinary MCP tools.

`nc_calendar_create_todo` accepts `recurrence_rule` and
`recurrence_end_date`, requires `dtstart` as the series anchor, and writes an
inclusive `UNTIL` using the anchor's value type. `nc_calendar_update_todo` can
replace or remove a rule, or re-bound the stored rule without rebuilding the
todo. The semicolon fix keeps recurrence syntax out of generated tool
descriptions while preserving it in the actual iCalendar value.

The merge retains Bridgette's mandatory strong ETag on todo updates,
create-or-reuse identity, native source/action ownership, date and timezone
fidelity, alarms, and unknown-property preservation. Recurrence tests now run
through those stricter contracts rather than weakening them to upstream's
optional ETag behavior.

The focused recurrence/ETag suite, full unit suite, formatting, lint, scoped
type check, dependency declaration, AI-NOTICE, and public-identity gates passed
before publication. Hosted Nextcloud 33/34 and Personal release qualification
remain release-blocking.

This source release does not change the deployed Bridgette App, redeploy the
standalone MCP service, or change the designated v1.12.3 LKG.
