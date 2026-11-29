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

# Bridgette v2.5.1

This patch release incorporates the ten upstream maintenance commits after
Nextcloud MCP Server v0.227.1 and fixes accumulated address-space pressure in
the isolated PDF parser. The application version remains `0.227.1`.

The maintenance update:

- retries Nextcloud app-store installation and moves the CI-only DNS-pin
  bypass before any app download;
- provisions Playwright Chromium from its official image and cache instead of
  the intermittently stalling browser CDN;
- advances the locked `ty` development dependency from `0.0.112` to
  `0.0.113`;
- advances the pinned MariaDB test image from `12.3.3` to `12.3.4`; and
- advances the pinned Compose CI action from `3.2.0` to `3.2.1` and adds
  `actionlint` as an explicit local-only lint dependency.

The PDF parser now recycles its memory-capped subprocess after every document.
Previously AnyIO retained a worker's native-library high-water state below the
fixed `RLIMIT_AS` ceiling; after hundreds of healthy parses, a later 2 KiB PDF
could be misclassified as out of memory. Per-document recycling preserves the
1536 MiB safety cap and concurrency limiter without carrying address-space
pressure into the next document.

The complete hosted matrix covers Nextcloud 33 and 34, both authentication
modes, and the Personal single-user NC34 release gate. Bridgette's
byte-preserving CardDAV updates, chunked WebDAV writes, Personal discovery,
and Personal/Multi-user support boundaries remain unchanged.

Production remains on Bridgette App v0.4.0 through Context Agent. The
standalone MCP service remains retired. Publishing v2.5.1 does not redeploy
it or change the designated v1.12.3 LKG. The maintained compatibility line
is v1.12.11 on application baseline `0.212.0`.
