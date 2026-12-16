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
AI-NOTICE:Contact=https://AImends.bajaj.com/
-->

# Errata

## Collectives page tags are not enforced across file access

**Status:** Open in the Bridgette 1.12.x maintenance line. The upstream
correction has not been adapted to this line or released in a 1.12.x package.

**Affected builds:** Bridgette 1.12.x builds through `v1.12.22` that expose
Collectives tools and use `EXCLUDED_TAGS` to hide Collectives pages.

A tag applied to a Collectives page through the Collectives app is distinct
from a Nextcloud file system tag. In affected builds, the page tag may not
exclude the backing file from WebDAV and search results. Do not treat the
Collectives page tag alone as an access boundary for an MCP client.

### Operator action

Until a corrected 1.12.x build is available, restrict access to sensitive
Collectives content with Nextcloud permissions or withhold the affected
files from MCP access. Check both direct file reads and search results when
validating an exclusion. No data is changed by this defect.

## Calendar Task creation can duplicate after an ambiguous retry

Sorry bro, my bad.

**Status:** Corrected on `master`. Bridgette `v1.12.0` (application
`0.212.0`) is the first public release exposing the corrected caller
contract and package.

**Affected releases and packages:** every Bridgette release through and
including `v1.11.1` that exposes `nc_calendar_create_todo`.

Affected builds generate a fresh iCalendar UID for every Task-create call. If
a caller loses the response after Nextcloud has accepted the write, a retry
creates a second independent Task instead of recovering the first result. The
failure requires a retry after an ambiguous outcome, such as a transport
timeout or lost acknowledgement. Existing Tasks are not modified, deleted, or
merged by this defect.

### Operator action

Do not blindly retry an uncertain `nc_calendar_create_todo` result on an
affected build. First inspect the target calendar for the intended Task and
reconcile the original result. Upgrade to `v1.12.0` or later when its package
is available, and have the owning caller provide one stable `creation_uid` for
all attempts at the same logical Task creation.

Calls that omit `creation_uid` intentionally retain ordinary create-new
semantics and therefore remain unsuitable for blind retry after an unknown
outcome.

### Correction

The corrected operation accepts an owner-supplied stable `creation_uid`, uses
CalDAV conditional creation (`If-None-Match: *`), and verifies the authoritative
Task by exact UID and ETag. It reports whether the Task was created, reused, or
recovered after an uncertain result; collisions and unverifiable outcomes fail
closed rather than overwriting or blindly retrying. Optional source and action
identity fields let an owning agent derive the stable UID without changing the
Task's user-visible content.

## Nextcloud Mail listings can omit newly arrived messages

**Status:** Corrected in Bridgette `v1.10.2.3` (application `0.202.3`).

**Affected releases and packages:** all earlier Bridgette source releases and
container packages that expose `nc_mail_list_messages`.

Nextcloud Mail's messages endpoint lists its local envelope cache. Its web UI
synchronizes the selected mailbox before reading that endpoint. Earlier
Bridgette builds synchronized only when Mail explicitly reported that a
mailbox had never been cached. A previously initialized folder, especially a
nested folder, could therefore report an accurate unread count through
`nc_mail_list_mailboxes` while `nc_mail_list_messages` returned an empty or
stale result. The underlying IMAP message was not lost or changed.

### Operator action

Upgrade to `v1.10.2.3` or later before relying on Nextcloud Mail listings for
new-message detection. On an affected build, use the Nextcloud Mail web UI or
the authoritative mail source to confirm mailbox contents; do not interpret an
empty Bridgette listing as proof that the mailbox is empty.

### Correction

Bridgette now performs Nextcloud Mail's bounded incremental envelope
synchronization before the first listing page. Uncached folders fall back to
bounded initial synchronization. Cursor pages are not resynchronized, keeping
pagination stable. The refresh does not mark messages read, move or delete
mail, or fetch message bodies.

## Login Flow v2 grant ownership

**BasicAuth is *not* affected.**

**Status:** Corrected on `master` in application version `0.185.1`. A
corrected container package has not yet been published.

**Affected releases and packages:** builds containing application version
`0.185.0` or earlier when configured for OAuth with Nextcloud Login Flow v2.
These affected builds expose the vulnerable provisioning path only when that
optional mode is enabled.

In affected Login Flow v2 deployments, an authenticated caller can start a
provisioning flow and give its approval URL to another Nextcloud user. If that
user grants access, the resulting app password can be stored for the caller
who started the flow rather than the account that approved it. This is the
cross-user credential-confusion issue tracked as
[GHSA-84qv-22q6-x82r](https://github.com/cbcoutinho/nextcloud-mcp-server/security/advisories/GHSA-84qv-22q6-x82r).

### Operator action

Do not enable or resume Login Flow v2 on an affected build. Upgrade to a build
containing application version `0.185.1` or later. Existing grants created by
an affected build cannot be attributed retroactively, so operators should
purge stored Login Flow app-password records, revoke the corresponding device
tokens in Nextcloud, and re-provision users after upgrading.

The correction resolves the approving account through Nextcloud and compares
its canonical UID with the authenticated caller before storing the credential.
A mismatch or unverifiable grant is rejected and the newly issued app password
is revoked.

## WebDAV SEARCH with an empty predicate

**Status:** Corrected on `master`. A corrected release and container package
have not yet been published.

**Affected releases:** `v1.0-release`, `v1.1-release`,
`v1.1.7-experimental`, `v1.1.8`, `v1.2.6`, `v1.3.0`, `v1.3.1`,
`v1.4.0`, `v1.4.4`, `v1.5.0`, `v1.5.1.1`, and `v1.6.2`.

**Affected packages:** every `ghcr.io/pi0n00r/nextcloud-mcp-server` image
built from an affected release above, including the current stable package.
Changing only the container tag does not avoid the defect unless that tag
points to a later release that explicitly marks this erratum resolved.

`nc_webdav_search_files` documents `scope` and `name_pattern`. In affected
builds, MCP clients may send intuitive but unsupported aliases such as `path`
and `query` without receiving an argument-validation error. Those fields are
discarded, so the server can issue a WebDAV SEARCH with an empty `<d:where>`
element. Nextcloud 34 rejects that request with an internal type error and HTTP
500. A gateway may return HTTP 502 on a subsequent attempt. Directory listing,
direct reads, and other WebDAV operations are not implicated by this erratum.

### Workaround

Supply the canonical arguments and at least one search predicate:

```json
{
  "scope": "/Documents",
  "name_pattern": "%activity%",
  "limit": 50
}
```

Do not use `path` or `query` with affected builds. Avoid an unfiltered
`nc_webdav_search_files` call.

### Correction

The corrected source accepts `path` and `query` as compatibility aliases,
rejects conflicting canonical and alias values, and generates a valid
match-all predicate when no filter is supplied. Regression coverage includes
the exact alias call shape and direct unfiltered SEARCH construction. Continue
using the workaround above until a release and package explicitly mark this
erratum resolved.
