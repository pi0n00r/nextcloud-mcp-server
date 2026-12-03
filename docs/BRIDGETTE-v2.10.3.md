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

# Bridgette v2.10.3

This corrective release addresses both findings from the bounded CodeRabbit
review of the v2.10.2 catch-up range.

Cross-calendar reads now recognize Bridgette's public calendar-not-found error
when a calendar is deleted after the initial listing. A fresh calendar listing
confirms that disappearance before the read is treated as complete; an
unconfirmed failure remains visible to the caller.

MCP App Markdown views now close a fenced code block only when the closing run
uses the same marker, is at least as long as the opener, and has no trailing
content. Shorter runs, the other marker, and runs with trailing text remain in
the code block.

The v1.12.x maintenance line receives the calendar correction as v1.12.17.
The MCP App Markdown renderer is not present on that stable baseline.

This source release does not change the deployed Bridgette App, deploy a
standalone MCP service, or change the designated App or standalone LKG.
