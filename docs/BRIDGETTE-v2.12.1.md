<!--
AI-NOTICE:Schema-Version=0.1
AI-NOTICE:License=AGPL-3.0-or-later
AI-NOTICE:Author=Gary Bajaj
AI-NOTICE:Scope=file
AI-NOTICE:Contact=https://github.com/pi0n00r/nextcloud-mcp-server/issues
-->

# Bridgette v2.12.1

This patch release catches up to Nextcloud MCP Server 0.244.1 while preserving
the Multi-User and Personal Edition boundaries.

Moving a Deck card between stacks now refreshes its indexed board, stack, and
due-date metadata without regenerating embeddings when the card text is
unchanged. Existing indexes without the new content hash continue to settle
without losing access metadata.

The file-tag setup documentation now uses Nextcloud's supported public or
restricted access levels. This lets non-admin accounts resolve tags used by
Bridgette's allowed- and excluded-tag policies.

This source release does not change the deployed Bridgette App, deploy a
standalone MCP service, or change the designated App or standalone LKG.
