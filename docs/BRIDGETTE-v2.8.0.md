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

# Bridgette v2.8.0

This feature release catches up to upstream Nextcloud MCP Server v0.231.0.

The document viewer now works for files that have not been added to the vector
index. It can focus a document at a requested chunk or text offset, report
whether the current client can save, and provide a Nextcloud deep link when the
server supports one.

The viewer is now built on a general app registration layer. Views declare
their content version, required scopes, and whether each bound action reads,
creates a copy, or changes the source. Actions that change the source require
an explicit confirmation parameter and MCP elicitation before they run.

The merge retains Bridgette's byte-preserving vCard mutation path, mandatory
strong-ETag safeguards, structured-name fidelity, and lossless contact fields.
The focused app registry, document viewer, and server-wiring suites pass
against those stricter contracts.

This source release does not change the deployed Bridgette App, redeploy a
standalone MCP service, or change the designated v1.12.3 standalone LKG. The
v1.12 maintenance line is unchanged because this is a new viewer framework,
not a backportable defect correction.
