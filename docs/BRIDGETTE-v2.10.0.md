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

# Bridgette v2.10.0

This feature release catches up to upstream Nextcloud MCP Server v0.237.0.

The MCP App viewer can now open indexed Notes, Deck cards, News items, and Mail
messages as live text while marking the passage selected by search or a
citation. Document viewing adds bounded text mode and image rendering, and
change previews return only affected pages. The shared browser bridge now
dispatches only its own handlers and answers protocol pings only when they
carry an ID.

Authorization is tighter for viewer tools: each operation publishes its read
scopes, an any-scope tool is hidden unless the caller holds at least one of
those scopes, and scope checks happen before a handler runs.

Redacted PDF exports now remove annotations, forms, outlines, links, actions,
XMP, optional-content metadata, hidden layers, and marked-content alternatives.
Text-layer PDFs retain the original rendering where possible; unmapped glyphs
fall back to text, and failed items discard their spooled originals promptly.

The release also refreshes Docling, Qdrant, test tooling, and pinned build
actions. Bridgette's patched Docling image remains in place so its IPv4/IPv6
listener contract is retained while using the upstream v1.41.0 base image.

This shared release advances both Multi-User and Personal Edition. The viewer,
authorization, protocol, and redacted-export work primarily extends Multi-User
operation. Personal Edition receives the shared fixes and dependency updates
while retaining bounded dynamic discovery, guarded and chunked WebDAV writes,
byte-preserving contact updates, recurring-task fidelity, and its dual-stack
listener.

This source release does not change the deployed Bridgette App, redeploy a
standalone MCP service, or change the designated App or standalone LKG.
