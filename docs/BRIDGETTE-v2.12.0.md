<!--
AI-NOTICE:Schema-Version=0.1
AI-NOTICE:License=AGPL-3.0-or-later
AI-NOTICE:Author=Gary Bajaj
AI-NOTICE:Scope=file
AI-NOTICE:Contact=https://github.com/pi0n00r/nextcloud-mcp-server/issues
-->

# Bridgette v2.12.0

This release catches up to Nextcloud MCP Server 0.244.0 while preserving the
Multi-User and Personal Edition boundaries.

Files gain two bounded read tools: literal grep within one text file and a
comparison between stored versions or the current file. File-tag allowlisting
can now constrain the file surface, including those new reads. Deck gains
board update, delete, and restore tools, and partial board updates retain every
field the caller leaves unchanged.

Browser links now follow each Nextcloud instance's pretty-URL setting. Shared
Deck cards and Notes are checked tenant-wide before embedding so shared content
is not indexed repeatedly for different users.

This source release does not change the deployed Bridgette App, deploy a
standalone MCP service, or change the designated App or standalone LKG.
