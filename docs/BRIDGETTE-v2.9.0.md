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

# Bridgette v2.9.0

This feature release catches up to upstream Nextcloud MCP Server v0.233.0.

The document viewer now pages passage lists and raw document bytes instead of
loading an unbounded result at once. Each byte page is guarded by the file's
ETag, a file that shrinks during a read is reported as a conflict, short reads
fail explicitly, and range requests at or beyond the end of a file return an
empty page. These changes reduce memory pressure while preventing a multi-page
read from silently combining different file versions.

`read_document_bytes` now returns at most 2 MiB from offset zero by default.
Callers continue with the returned offset and size until the document is
complete. Clients can identify the paged contract from the `offset` property in
the tool input schema.

The merge retains Bridgette's guarded and chunked WebDAV write paths alongside
the new ranged-read implementation, as well as its byte-preserving vCard
updates and recurring-task fidelity.

This source release does not change the deployed Bridgette App, redeploy a
standalone MCP service, or change the designated App LKG. The v1.12 maintenance
line is unchanged because this is a new viewer contract rather than a defect
fix for that line.
