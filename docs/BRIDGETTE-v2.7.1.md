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

# Bridgette v2.7.1

This patch release catches up to upstream Nextcloud MCP Server v0.229.1 and
its subsequent dependency-lock maintenance.

The user-visible fix corrects CardDAV address-book discovery. An address book
whose URI is the same as the current username is now listed instead of being
mistaken for the CardDAV home collection. Home discovery now compares the
decoded URL path as a suffix, which also handles subdirectory installations,
absolute URLs, and percent-encoded principals.

The NC34 release gate also exposed a Deck API compatibility difference: ACL
creation can return the participant as either a username or a full user object.
Bridgette now accepts both response shapes while preserving the richer object
when Nextcloud supplies it.

The merge retains Bridgette's byte-preserving vCard mutation path, mandatory
strong-ETag safeguards, structured-name fidelity, and lossless contact fields.
The upstream regression cases run against those stricter contracts.

This source release does not change the deployed Bridgette App, redeploy the
standalone MCP service, or change the designated v1.12.3 standalone LKG.
