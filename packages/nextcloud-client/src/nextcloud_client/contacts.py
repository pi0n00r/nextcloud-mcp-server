"""CardDAV client for NextCloud contacts operations.

Byte-preserving rewrite — routes vCard mutations through the line-oriented
parser in ``vcard_parser.py`` rather than the JSON↔vCard round-trip pattern
that silently dropped PHOTO blobs (corpus-wide loss disclosed 2026-04-26).

Public surface:
- ``list_addressbooks`` — unchanged.
- ``list_contacts`` — gains ``include_vcard`` / ``include_etag`` flags.
- ``get_contact`` — NEW. Single contact by UID, returns
  ``{vcard_text, etag, json}`` in one call.
- ``create_contact`` — accepts ``vcard_text`` OR ``contact_data`` JSON.
- ``patch_contact`` — NEW. Surgical edit; If-Match required.
- ``put_contact`` — NEW. Full vCard replace; If-Match required.
- ``delete_contact`` — gains ``etag`` (If-Match) parameter.
- ``update_contact`` — DEPRECATED shim. Translates JSON to ``patch_contact``.

ETag/If-Match semantics: every write surfaces 412 to the caller as
``EtagConflictError``; no silent retries. Callers may opt into one
re-fetch+re-apply attempt via the optional ``retry_on_conflict`` parameter
on ``patch_contact``.
"""

# AI-NOTICE:Schema-Version=0.1
# AI-NOTICE:License=AGPL-3.0-or-later
# AI-NOTICE:Author=Gary Bajaj
# AI-NOTICE:Exploitation-Deterrence=true
# AI-NOTICE:Operator-Override-Required=true
# AI-NOTICE:Override-Reason-Required=false
# AI-NOTICE:Severity=high
# AI-NOTICE:Escalation=warn
# AI-NOTICE:Scope=file
# AI-NOTICE:Contact=https://AImends.bajaj.com/

import hashlib
import logging
import re
import unicodedata
import warnings
import xml.etree.ElementTree as ET
from datetime import date
from typing import Any, Iterable, Optional
from urllib.parse import unquote, urlparse

from httpx2 import HTTPStatusError
from pythonvCard4.vcard import Contact, escape_text, unfold_lines

from .base import BaseNextcloudClient
from .entity_tag import (
    StrongEntityTagError,
    require_strong_entity_tag,
)
from .vcard_parser import VCard, patch_vcard

logger = logging.getLogger(__name__)


# Canonical keys accepted by _build_contact_from_data. Callers normalise aliases
# (``phone``→``tel``, ``organization``→``org``, ``address``→``adr``) via
# _normalize_contact_data beforehand
# so the set never needs to list them.
_SUPPORTED_CONTACT_KEYS = frozenset(
    {
        "fn",
        "n",
        "email",
        "tel",
        "org",
        "note",
        "title",
        "nickname",
        "bday",
        "categories",
        "url",
        "adr",
    }
)

_ADR_COMPONENTS = (
    "po_box",
    "extended",
    "street",
    "locality",
    "region",
    "postal_code",
    "country",
)
_PARAM_TOKEN = re.compile(r"[A-Za-z0-9-]+")


def _adr_entries(value: Any) -> list[dict[str, Any]]:
    """Normalize address input into the client library's entry shape."""
    if value is None:
        return []
    items = value if isinstance(value, list) else [value]
    return [entry for entry in map(_adr_entry, items) if entry is not None]


def _adr_entry(item: Any) -> dict[str, Any] | None:
    """Normalize one address while rejecting malformed component metadata."""
    types: Any = None
    if isinstance(item, str):
        components = item.split(";")
        if len(components) > len(_ADR_COMPONENTS):
            logger.warning(
                "Truncating ADR string from %d to 7 components", len(components)
            )
    elif isinstance(item, dict):
        if unknown := set(item) - {*_ADR_COMPONENTS, "type"}:
            logger.warning("Ignoring unknown ADR keys: %s", sorted(unknown))
        components = [
            _name_component_str(item.get(key) or "") for key in _ADR_COMPONENTS
        ]
        types = item.get("type")
    else:
        logger.warning(
            "Ignoring ADR entry that is not a dict or str: %s", type(item).__name__
        )
        return None
    components = [
        component.replace("\r\n", "\n").replace("\r", "\n") for component in components
    ]
    components = (components + [""] * len(_ADR_COMPONENTS))[: len(_ADR_COMPONENTS)]
    if not any(component.strip() for component in components):
        return None
    entry: dict[str, Any] = {"value": components}
    if safe := _safe_param_tokens(types):
        entry["type"] = safe
    return entry


def _safe_param_tokens(types: Any) -> list[str]:
    """Keep only parameter tokens that cannot inject a vCard line."""
    if types is None:
        return []
    candidates = list(types) if isinstance(types, (list, tuple)) else [types]
    safe = [
        value
        for value in candidates
        if isinstance(value, str) and _PARAM_TOKEN.fullmatch(value)
    ]
    if len(safe) != len(candidates):
        logger.warning(
            "Ignoring %d invalid ADR type value(s)", len(candidates) - len(safe)
        )
    return safe


_N_COMPONENTS = (
    "family_name",
    "given_name",
    "additional_names",
    "honorific_prefix",
    "honorific_suffix",
)


def _name_component_str(value: Any) -> str:
    """Normalize one structured-name component without guessing its meaning."""
    if isinstance(value, list):
        return " ".join(str(item) for item in value if item)
    return str(value)


def _split_vcard_components(value: str, separator: str = ";") -> list[str]:
    """Split a structured value on its unescaped separator.

    A delimiter is escaped only when preceded by an odd-length backslash run.
    Counting the run avoids treating ``\\\\;`` (a literal backslash followed by
    a delimiter) as escaped while preserving every input byte.
    """
    components: list[str] = []
    start = 0
    for index, character in enumerate(value):
        if character != separator:
            continue
        backslashes = 0
        cursor = index - 1
        while cursor >= 0 and value[cursor] == "\\":
            backslashes += 1
            cursor -= 1
        if backslashes % 2 == 0:
            components.append(value[start:index])
            start = index + 1
    components.append(value[start:])
    return components


def _unescape_vcard_component(value: str) -> str:
    """Decode one vCard text component without reinterpreting escaped slashes."""
    decoded: list[str] = []
    index = 0
    while index < len(value):
        character = value[index]
        if character != "\\" or index + 1 >= len(value):
            decoded.append(character)
            index += 1
            continue
        escaped = value[index + 1]
        if escaped in {"n", "N"}:
            decoded.append("\n")
        elif escaped in {"\\", ",", ";"}:
            decoded.append(escaped)
        else:
            decoded.extend(("\\", escaped))
        index += 2
    return "".join(decoded)


def _pop_name_parts(data: dict[str, Any]) -> dict[str, str]:
    """Pop explicitly supplied vCard N components from contact data."""
    raw = data.pop("n", None)
    if isinstance(raw, str):
        raw = (
            [
                _unescape_vcard_component(component)
                for component in _split_vcard_components(raw)
            ]
            if raw.strip()
            else None
        )
    if isinstance(raw, list):
        raw = dict(zip(_N_COMPONENTS, raw))
    parts = (
        {key: value for key, value in raw.items() if key in _N_COMPONENTS}
        if isinstance(raw, dict)
        else {}
    )
    for key in _N_COMPONENTS:
        value = data.pop(key, None)
        if value is not None:
            parts[key] = value
    return {
        key: _name_component_str(value)
        for key, value in parts.items()
        if value is not None
    }


def _fn_from_name_parts(parts: dict[str, str]) -> str:
    order = (
        "honorific_prefix",
        "given_name",
        "additional_names",
        "family_name",
        "honorific_suffix",
    )
    return " ".join(parts[key] for key in order if parts.get(key))


def _escape_n_component(value: str) -> str:
    return escape_text(value.replace("\r\n", "\n").replace("\r", "\n"))


def _merge_n_value(existing: str, parts: dict[str, str]) -> str:
    """Replace only supplied N components, preserving all others verbatim."""
    components = _split_vcard_components(existing) if existing else []
    components += [""] * (len(_N_COMPONENTS) - len(components))
    for index, key in enumerate(_N_COMPONENTS):
        if key in parts:
            components[index] = _escape_n_component(parts[key])
    return ";".join(components)


def _normalize_contact_data(contact_data: dict[str, Any]) -> dict[str, Any]:
    """Map documented aliases to canonical keys.

    ``phone`` → ``tel``, ``organization`` → ``org``, ``address`` → ``adr``. A
    ``None`` value counts as not supplied. The canonical key wins if both
    are supplied, so callers who set ``tel`` don't lose it to a stray ``phone`` entry.
    Structured-name keys collapse into ``n`` without guessing from ``fn``.
    Returns a new dict — does not mutate the caller's argument.
    """
    normalised = dict(contact_data)
    name_parts = _pop_name_parts(normalised)
    if name_parts:
        normalised["n"] = name_parts
    for alias, canonical in (
        ("phone", "tel"),
        ("organization", "org"),
        ("address", "adr"),
    ):
        # ``None`` = not supplied (as for name parts): an update keeps the
        # property, and a ``None`` canonical key doesn't shadow its alias.
        if normalised.get(canonical) is None:
            normalised.pop(canonical, None)
            if normalised.get(alias) is not None:
                normalised[canonical] = normalised[alias]
        normalised.pop(alias, None)
    if "adr" in normalised:
        # Parsed once here; both write paths consume ``adr`` as ready entries.
        raw_adr = normalised["adr"]
        normalised["adr"] = _adr_entries(raw_adr)
        if raw_adr != [] and not normalised["adr"]:
            # Only a literal ``[]`` clears addresses on update. Input that yields
            # no entry (all empty, misspelled keys) is far likelier a mistake.
            logger.warning(
                "Ignoring adr with no usable address (%s)", type(raw_adr).__name__
            )
            del normalised["adr"]
    unknown = set(normalised) - _SUPPORTED_CONTACT_KEYS
    if unknown:
        # Warning, not debug: a dropped key is otherwise invisible (GH #1814).
        logger.warning("Ignoring unknown contact_data keys: %s", sorted(unknown))
        for key in unknown:
            del normalised[key]
    return normalised


def _wrap_contact_field(
    value: str | dict[str, Any] | list[str | dict[str, Any]] | None,
) -> list[dict[str, Any]]:
    """Normalize an email/tel input into pythonvCard4's list-of-dicts shape.

    Accepts a plain string, a dict already in ``{value, type}`` form, or a list of
    either. Empty strings and dicts without a ``value`` key are dropped. Always
    returns a list (possibly empty).
    """
    if value is None or value == "":
        return []
    items = value if isinstance(value, list) else [value]
    out: list[dict[str, Any]] = []
    for item in items:
        if isinstance(item, dict) and item.get("value"):
            types = item.get("type") or ["HOME"]
            # Wrap a bare string so ``list("WORK")`` doesn't iterate it into
            # ``["W", "O", "R", "K"]`` — same char-iteration footgun this whole
            # helper exists to avoid for the outer ``value``.
            if isinstance(types, str):
                types = [types]
            out.append({"value": item["value"], "type": list(types)})
        elif isinstance(item, str) and item:
            out.append({"value": item, "type": ["HOME"]})
    return out


def _as_str_list(value: str | list[str]) -> list[str]:
    """Wrap a bare string in a list. Does NOT split on commas.

    Used for ORG/NICKNAME/URL where commas are part of the value (e.g.
    ``"Smith, Jones & Associates"``) and only the list wrapper is needed to
    prevent pythonvCard4 from iterating the string character-by-character.
    """
    return value if isinstance(value, list) else [value]


def _split_categories(value: str | list[str]) -> list[str]:
    """Normalise CATEGORIES input: a comma-separated string is split into a list.

    Unlike ORG/NICKNAME, CATEGORIES is canonically comma-separated in vCards
    (``CATEGORIES:a,b,c``) so splitting a bare string is the expected shape.
    Lists pass through unchanged — callers that already provide ``["a,b"]`` keep
    their exact item, no double-splitting.
    """
    if isinstance(value, list):
        return value
    return [item.strip() for item in value.split(",") if item.strip()]


def _parse_bday(value: str | date | None) -> date | None:
    """Parse a BDAY input to a ``date``. Logs and returns ``None`` if unparseable.

    Shared by the create path (``_build_contact_from_data``) and the update path
    (``_merge_vcard_properties``) so a non-ISO BDAY is rejected consistently
    instead of being written raw on update.
    """
    if value is None or value == "":
        return None
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value)
        except ValueError:
            # Not the value itself: a birthday is personal data.
            logger.warning("Ignoring non-ISO bday value (expected YYYY-MM-DD)")
    return None


def _first_custom(custom: dict[str, str | list[str]], key: str) -> str | None:
    """Return the first raw value pythonvCard4 stashed in ``custom[key]``.

    The library has no typed parser for ORG / TITLE / unencoded PHOTO, so they
    end up in ``Contact.custom`` keyed by property name. The library's typeshed
    declares the values as ``str | list[str]`` even though the current parser
    always appends to a list — accept both shapes so we don't break on a future
    library version that switches to bare strings. Returns ``None`` when the
    key is absent or the value is empty.
    """
    values = custom.get(key)
    if isinstance(values, list):
        return values[0] if values else None
    if isinstance(values, str):
        return values or None
    return None


def _safe_vcard_value(value: Any) -> Any:
    """Escape newlines in a value so it can't inject additional vCard properties.

    Per RFC 6350 §3.4 newlines inside a property value are encoded as ``\\n``.
    Unfolding this on the read side is pythonvCard4's job; we only need to make
    sure ``contact_data`` strings don't terminate the line on the way out.
    """
    if isinstance(value, str):
        return value.replace("\r\n", "\\n").replace("\n", "\\n").replace("\r", "\\n")
    return value


def _build_contact_from_data(contact_data: dict[str, Any], uid: str) -> Contact:
    """Build a pythonvCard4 Contact from an MCP ``contact_data`` dict.

    Maps every key documented on ``nc_contacts_create_contact`` onto the underlying
    library, normalising shapes (list/str) to avoid pythonvCard4's char-by-char
    iteration of bare strings — see issue #716.

    Callers must pre-normalise aliases via ``_normalize_contact_data`` before
    invoking this helper; it assumes canonical keys only.
    """
    data = contact_data
    name_parts = data.get("n") or {}
    fn = data.get("fn") or _fn_from_name_parts(name_parts)

    if not fn:
        logger.warning(
            "contact_data missing required 'fn' field; pythonvCard4 may reject or "
            "produce an invalid vCard"
        )

    kwargs: dict[str, Any] = {
        "fn": fn,
        "uid": uid,
    }
    if name_parts:
        kwargs["n"] = [name_parts.get(key, "") for key in _N_COMPONENTS]

    emails = _wrap_contact_field(data.get("email"))
    if emails:
        kwargs["email"] = emails

    tels = _wrap_contact_field(data.get("tel"))
    if tels:
        kwargs["tel"] = tels

    if data.get("org"):
        kwargs["org"] = _as_str_list(data["org"])

    if data.get("note"):
        kwargs["note"] = data["note"]

    if data.get("title"):
        kwargs["title"] = data["title"]

    if data.get("nickname"):
        kwargs["nickname"] = _as_str_list(data["nickname"])

    if data.get("categories"):
        kwargs["categories"] = _split_categories(data["categories"])

    if data.get("url"):
        kwargs["url"] = _as_str_list(data["url"])

    bday = _parse_bday(data.get("bday"))
    if bday is not None:
        kwargs["bday"] = bday

    if data.get("adr"):
        kwargs["adr"] = data["adr"]  # already entries, see _normalize_contact_data

    # kwargs built dynamically from contact_data; pythonvCard4's Contact typeshed
    # has specific typed params and doesn't accept **dict[str, Any].
    return Contact(**kwargs)  # type: ignore[arg-type]


class EtagConflictError(Exception):
    """Raised when a CardDAV PUT/DELETE returns 412 Precondition Failed.

    Carries the current server ETag (if available) so callers can refetch
    and re-apply.
    """

    def __init__(self, message: str, current_etag: Optional[str] = None):
        super().__init__(message)
        self.current_etag = current_etag


class EtagPreconditionError(StrongEntityTagError):
    """Raised when a mandatory CardDAV If-Match value is not a strong ETag."""


def _require_strong_etag(etag: str | None, *, operation: str) -> str:
    """Preserve the historical CardDAV exception while using shared validation."""
    try:
        return require_strong_entity_tag(etag, operation=operation)
    except StrongEntityTagError as exc:
        raise EtagPreconditionError(str(exc)) from exc


class VerifyMismatchError(Exception):
    """Raised when a write succeeded at the transport layer but the post-write
    GET does not reflect the requested change. Indicates a structural-loss
    bug in the substrate or in the CardDAV server's vCard normalisation.
    """


class ContactsClient(BaseNextcloudClient):
    """Client for NextCloud CardDAV contact operations."""

    app_name = "contacts"

    # ------------------------------------------------------------------
    # path helpers
    # ------------------------------------------------------------------

    def _get_carddav_base_path(self) -> str:
        return f"/remote.php/dav/addressbooks/users/{self._principal_or_username()}"

    def _vcard_url(self, addressbook: str, uid: str) -> str:
        return f"{self._get_carddav_base_path()}/{addressbook}/{uid}.vcf"

    async def _list_object_names(self, addressbook: str) -> list[str]:
        """Return CardDAV object filenames stored in ``addressbook``."""
        await self._ensure_principal_id()
        carddav_path = self._get_carddav_base_path()
        propfind_body = (
            '<?xml version="1.0" encoding="utf-8"?>'
            '<d:propfind xmlns:d="DAV:"><d:prop><d:getetag/></d:prop></d:propfind>'
        )
        response = await self._make_request(
            "PROPFIND",
            f"{carddav_path}/{addressbook}",
            content=propfind_body,
            headers={
                "Depth": "1",
                "Content-Type": "application/xml",
                "Accept": "application/xml",
            },
        )
        ns = {"d": "DAV:"}
        root = ET.fromstring(response.content)
        names: list[str] = []
        for response_elem in root.findall(".//d:response", ns):
            href = response_elem.find(".//d:href", ns)
            if href is None or not href.text:
                continue
            href_text = unquote(href.text)
            if href_text.endswith("/"):
                continue
            names.append(href_text.split("/")[-1])
        return names

    async def _resolve_object_name(self, addressbook: str, uid: str) -> str | None:
        """Map a surfaced contact id back to its real CardDAV filename."""
        candidates = [
            name
            for name in await self._list_object_names(addressbook)
            if name.removesuffix(".vcf") == uid
        ]
        if not candidates:
            return None
        conventional = f"{uid}.vcf"
        return conventional if conventional in candidates else candidates[0]

    async def _resolved_vcard_url(self, addressbook: str, uid: str) -> str:
        await self._ensure_principal_id()
        object_name = await self._resolve_object_name(addressbook, uid) or f"{uid}.vcf"
        return f"{self._get_carddav_base_path()}/{addressbook}/{object_name}"

    # ------------------------------------------------------------------
    # addressbook ops (unchanged)
    # ------------------------------------------------------------------
    async def list_addressbooks(self):
        await self._ensure_principal_id()
        carddav_path = self._get_carddav_base_path()
        propfind_body = """<?xml version="1.0" encoding="utf-8"?>
<d:propfind xmlns:d="DAV:" xmlns:cs="http://calendarserver.org/ns/">
  <d:prop>
    <d:displayname />
    <d:getctag />
  </d:prop>
</d:propfind>"""
        headers = {"Content-Type": "application/xml", "Accept": "application/xml"}
        response = await self._make_request(
            "PROPFIND", carddav_path, content=propfind_body, headers=headers
        )
        ns = {"d": "DAV:"}
        root = ET.fromstring(response.content)
        addressbooks = []
        for response_elem in root.findall(".//d:response", ns):
            href = response_elem.find(".//d:href", ns)
            if href is None:
                continue
            href_text = href.text or ""
            if not href_text.endswith("/"):
                continue  # Skip non-addressbook resources

            # Skip the addressbook home collection itself. Compare the full
            # path rather than the last segment so an addressbook whose URI
            # equals the principal/username is still listed (GH #1998).
            # Match as a path suffix so subdirectory installs, absolute URLs
            # and percent-encoded principals are handled too.
            href_path = unquote(urlparse(href_text).path).rstrip("/")
            if href_path.endswith(carddav_path):
                continue

            # Extract addressbook name from href
            addressbook_name = href_text.rstrip("/").split("/")[-1]
            if not addressbook_name:
                continue
            propstat = response_elem.find(".//d:propstat", ns)
            if propstat is None:
                continue
            prop = propstat.find(".//d:prop", ns)
            if prop is None:
                continue
            displayname_elem = prop.find(".//d:displayname", ns)
            displayname = (
                displayname_elem.text
                if displayname_elem is not None
                else addressbook_name
            )
            getctag_elem = prop.find(".//d:getctag", ns)
            getctag = getctag_elem.text if getctag_elem is not None else None
            addressbooks.append(
                {
                    "name": addressbook_name,
                    "display_name": displayname,
                    "getctag": getctag,
                }
            )
        logger.debug("Found %s addressbooks", len(addressbooks))
        return addressbooks

    async def create_addressbook(self, *, name: str, display_name: str):
        await self._ensure_principal_id()
        carddav_path = self._get_carddav_base_path()
        url = f"{carddav_path}/{name}/"
        prop_body = f"""<?xml version="1.0" encoding="utf-8"?>
<d:mkcol xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:carddav">
  <d:set>
    <d:prop>
      <d:resourcetype>
        <d:collection/>
        <c:addressbook/>
      </d:resourcetype>
      <d:displayname>{display_name}</d:displayname>
    </d:prop>
  </d:set>
</d:mkcol>"""
        headers = {"Content-Type": "application/xml"}
        await self._make_request("MKCOL", url, content=prop_body, headers=headers)

    async def delete_addressbook(self, *, name: str):
        await self._ensure_principal_id()
        carddav_path = self._get_carddav_base_path()
        url = f"{carddav_path}/{name}/"
        await self._make_request("DELETE", url)

    # ------------------------------------------------------------------
    # contact reads
    # ------------------------------------------------------------------

    async def list_contacts(
        self,
        *,
        addressbook: str,
        include_vcard: bool = False,
        include_etag: bool = True,
    ) -> list[dict]:
        """List contacts."""
        await self._ensure_principal_id()
        carddav_path = self._get_carddav_base_path()
        report_body = """<?xml version="1.0" encoding="utf-8"?>
<card:addressbook-query xmlns:d="DAV:" xmlns:card="urn:ietf:params:xml:ns:carddav">
  <d:prop>
    <d:getetag />
    <card:address-data />
  </d:prop>
</card:addressbook-query>"""
        headers = {
            "Depth": "1",
            "Content-Type": "application/xml",
            "Accept": "application/xml",
        }
        response = await self._make_request(
            "REPORT",
            f"{carddav_path}/{addressbook}",
            content=report_body,
            headers=headers,
            # Full vCards (photos included) for the whole address book, on
            # purpose; a partial list would be wrong. Unbounded until paged.
            max_response_bytes=None,
        )
        ns = {"d": "DAV:", "card": "urn:ietf:params:xml:ns:carddav"}
        root = ET.fromstring(response.content)
        contacts: list[dict] = []
        for response_elem in root.findall(".//d:response", ns):
            href = response_elem.find(".//d:href", ns)
            if href is None:
                continue
            href_text = unquote(href.text or "")
            vcard_id = href_text.rstrip("/").split("/")[-1].removesuffix(".vcf")
            if not vcard_id:
                continue
            propstat = response_elem.find(".//d:propstat", ns)
            if propstat is None:
                continue
            prop = propstat.find(".//d:prop", ns)
            if prop is None:
                continue
            getetag_elem = prop.find(".//d:getetag", ns)
            getetag = getetag_elem.text if getetag_elem is not None else None
            addressdata_elem = prop.find(".//card:address-data", ns)
            addressdata = (
                addressdata_elem.text if addressdata_elem is not None else None
            )
            if addressdata is None:
                continue
            contact_dict: dict[str, Any] = {
                "vcard_id": vcard_id,
                "object_name": href_text.rstrip("/").split("/")[-1],
                "object_path": href_text,
                "contact": _vcard_to_json_projection(
                    addressdata, fallback_uid=vcard_id
                ),
            }
            if include_etag:
                contact_dict["getetag"] = getetag
            if include_vcard:
                contact_dict["vcard_text"] = addressdata
            contacts.append(contact_dict)
        logger.debug("Found %s contacts", len(contacts))
        return contacts

    async def get_contact(self, *, addressbook: str, uid: str) -> dict[str, Any]:
        """Fetch a single contact's raw vCard + ETag + JSON projection."""
        url = await self._resolved_vcard_url(addressbook, uid)
        response = await self._make_request("GET", url)
        response.raise_for_status()
        etag = response.headers.get("etag", "")
        vcard_text = response.text
        return {
            "uid": uid,
            "addressbook": addressbook,
            "object_name": url.rstrip("/").split("/")[-1],
            "object_path": url,
            "etag": etag,
            "vcard_text": vcard_text,
            "json": _vcard_to_json_projection(vcard_text, fallback_uid=uid),
        }

    async def _get_raw_vcard(self, addressbook: str, uid: str) -> tuple[str, str]:
        """Internal: fetch raw vCard text + ETag."""
        url = await self._resolved_vcard_url(addressbook, uid)
        response = await self._make_request("GET", url)
        response.raise_for_status()
        etag = response.headers.get("etag", "")
        return response.text, etag

    # ------------------------------------------------------------------
    # contact writes — byte-preserving, ETag/If-Match
    # ------------------------------------------------------------------

    async def create_contact(
        self,
        *,
        addressbook: str,
        uid: str,
        vcard_text: Optional[str] = None,
        contact_data: Optional[dict] = None,
    ) -> dict[str, Any]:
        """Create a new contact."""
        await self._ensure_principal_id()
        url = self._vcard_url(addressbook, uid)
        if vcard_text is None and contact_data is None:
            raise ValueError("create_contact requires vcard_text or contact_data")
        if vcard_text is None:
            assert contact_data is not None
            contact_data = _normalize_contact_data(contact_data)
            vcard_text = _build_contact_from_data(contact_data, uid).to_vcard()
        headers = {
            "Content-Type": "text/vcard; charset=utf-8",
            "If-None-Match": "*",
        }
        try:
            response = await self._make_request(
                "PUT", url, content=vcard_text, headers=headers
            )
            response.raise_for_status()
        except HTTPStatusError as e:
            if e.response.status_code == 412:
                raise EtagConflictError(
                    f"contact {uid} already exists (If-None-Match conflict)"
                ) from e
            raise
        return {
            "uid": uid,
            "addressbook": addressbook,
            "etag": response.headers.get("etag", ""),
        }

    async def patch_contact(
        self,
        *,
        addressbook: str,
        uid: str,
        etag: str,
        set_props: Optional[dict[str, str]] = None,
        add_props: Optional[
            Iterable[tuple[str, str, Optional[list[tuple[str, str]]]]]
        ] = None,
        remove_props: Optional[Iterable[str]] = None,
        verify: bool = False,
        retry_on_conflict: bool = False,
    ) -> dict[str, Any]:
        """Surgical edit. GET-with-ETag -> byte-preserve patch -> PUT-with-If-Match."""
        etag = _require_strong_etag(etag, operation="patch_contact")
        return await self._do_patch(
            addressbook=addressbook,
            uid=uid,
            etag=etag,
            set_props=set_props,
            add_props=add_props,
            remove_props=remove_props,
            verify=verify,
            retry_on_conflict=retry_on_conflict,
            attempt=0,
            legacy_optional_etag=False,
        )

    async def _do_patch(
        self,
        *,
        addressbook: str,
        uid: str,
        etag: str,
        set_props,
        add_props,
        remove_props,
        verify: bool,
        retry_on_conflict: bool,
        attempt: int,
        legacy_optional_etag: bool,
        name_parts: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        url = await self._resolved_vcard_url(addressbook, uid)
        current_vcard, current_etag = await self._get_raw_vcard(addressbook, uid)
        if etag and current_etag and etag != current_etag:
            raise EtagConflictError(
                f"caller etag {etag!r} != current server etag {current_etag!r}",
                current_etag=current_etag,
            )
        effective_set_props = dict(set_props or {})
        if name_parts:
            parsed = VCard.parse(current_vcard)
            matches = parsed.find("N")
            existing_n = parsed.lines[matches[0]].value if matches else ""
            effective_set_props["N"] = _merge_n_value(existing_n, name_parts)
        new_vcard = patch_vcard(
            current_vcard,
            set_props=effective_set_props or None,
            add_props=add_props,
            remove_props=remove_props,
        )
        if_match = etag
        if attempt:
            operation = (
                "update_contact server ETag"
                if legacy_optional_etag
                else "patch_contact conflict retry"
            )
            if_match = _require_strong_etag(current_etag, operation=operation)
        headers = {"Content-Type": "text/vcard; charset=utf-8"}
        if if_match:
            headers["If-Match"] = if_match
        try:
            response = await self._make_request(
                "PUT", url, content=new_vcard, headers=headers
            )
            response.raise_for_status()
        except HTTPStatusError as e:
            if e.response.status_code == 412:
                if retry_on_conflict and attempt == 0:
                    logger.info(
                        "412 on patch_contact %s; retrying once with fresh ETag", uid
                    )
                    return await self._do_patch(
                        addressbook=addressbook,
                        uid=uid,
                        etag="",
                        set_props=set_props,
                        add_props=add_props,
                        remove_props=remove_props,
                        verify=verify,
                        retry_on_conflict=False,
                        attempt=1,
                        legacy_optional_etag=False,
                        name_parts=name_parts,
                    )
                raise EtagConflictError(
                    f"412 PUT {url}; vCard modified by another writer",
                    current_etag=e.response.headers.get("etag"),
                ) from e
            raise

        new_etag = response.headers.get("etag", "")
        applied: list[str] = []
        if effective_set_props:
            applied.extend(effective_set_props.keys())
        if add_props:
            applied.extend(t[0] for t in add_props)
        if remove_props:
            applied.extend(remove_props)

        verified = False
        if verify:
            check_vcard, _ = await self._get_raw_vcard(addressbook, uid)
            if effective_set_props:
                parsed_check = VCard.parse(check_vcard)
                for sel, expected_value in effective_set_props.items():
                    found = parsed_check.find(sel)
                    if not found:
                        raise VerifyMismatchError(
                            f"verify: property {sel} missing after PUT"
                        )
                    actual_value = parsed_check.lines[found[0]].value
                    if actual_value != expected_value:
                        raise VerifyMismatchError(
                            f"verify: property {sel} value differs after PUT"
                        )
            verified = True

        return {
            "uid": uid,
            "addressbook": addressbook,
            "old_etag": current_etag,
            "new_etag": new_etag,
            "applied": applied,
            "verified": verified,
        }

    async def put_contact(
        self,
        *,
        addressbook: str,
        uid: str,
        vcard_text: str,
        etag: str,
    ) -> dict[str, Any]:
        """Full vCard replace with If-Match."""
        etag = _require_strong_etag(etag, operation="put_contact")
        url = await self._resolved_vcard_url(addressbook, uid)
        headers = {
            "Content-Type": "text/vcard; charset=utf-8",
            "If-Match": etag,
        }
        try:
            response = await self._make_request(
                "PUT", url, content=vcard_text, headers=headers
            )
            response.raise_for_status()
        except HTTPStatusError as e:
            if e.response.status_code == 412:
                raise EtagConflictError(
                    f"412 on put_contact {uid}; If-Match {etag!r} stale",
                    current_etag=e.response.headers.get("etag"),
                ) from e
            raise
        return {
            "uid": uid,
            "addressbook": addressbook,
            "etag": response.headers.get("etag", ""),
        }

    async def delete_contact(self, *, addressbook: str, uid: str, etag: str = ""):
        """Delete a contact. Pass ``etag`` for If-Match (recommended)."""
        url = await self._resolved_vcard_url(addressbook, uid)
        headers: dict[str, str] = {}
        if etag:
            headers["If-Match"] = etag
        try:
            response = await self._make_request("DELETE", url, headers=headers)
            response.raise_for_status()
        except HTTPStatusError as e:
            if e.response.status_code == 412:
                raise EtagConflictError(
                    f"412 on delete_contact {uid}; If-Match stale",
                    current_etag=e.response.headers.get("etag"),
                ) from e
            raise

    # ------------------------------------------------------------------
    # legacy shim — DEPRECATED
    # ------------------------------------------------------------------

    async def update_contact(
        self,
        *,
        addressbook: str,
        uid: str,
        contact_data: dict,
        etag: str = "",
    ):
        """DEPRECATED. Use ``patch_contact`` directly with set_props/add_props."""
        warnings.warn(
            "update_contact is deprecated; migrate to patch_contact "
            "(set_props/add_props/remove_props with explicit If-Match etag)",
            DeprecationWarning,
            stacklevel=2,
        )
        normalised = _normalize_contact_data(contact_data)
        name_parts = normalised.pop("n", None)
        set_props: dict[str, str] = {}
        add_props: list[tuple[str, str, list[tuple[str, str]] | None]] = []
        remove_props: list[str] = []
        for key, value in normalised.items():
            key_l = key.lower()
            if key_l == "fn":
                set_props["FN"] = str(value)
            elif key_l == "email":
                if isinstance(value, str):
                    set_props["EMAIL"] = value
            elif key_l == "tel":
                if isinstance(value, str):
                    set_props["TEL;TYPE=CELL"] = value
            elif key_l == "note":
                set_props["NOTE"] = str(value)
            elif key_l == "nickname":
                set_props["NICKNAME"] = (
                    value if isinstance(value, str) else ",".join(value)
                )
            elif key_l == "bday":
                set_props["BDAY"] = str(value)
            elif key_l in ("org", "organization"):
                set_props["ORG"] = str(value)
            elif key_l == "title":
                set_props["TITLE"] = str(value)
            elif key_l in ("url", "urls"):
                if isinstance(value, str):
                    set_props["URL"] = value
                elif isinstance(value, list):
                    first_url = next(
                        (item for item in value if isinstance(item, str)), None
                    )
                    if first_url is not None:
                        set_props["URL"] = first_url
            elif key_l == "categories":
                set_props["CATEGORIES"] = (
                    value if isinstance(value, str) else ",".join(value)
                )
            elif key_l == "adr":
                # Legacy ADR updates replace the complete address collection,
                # matching the documented JSON contract. The modern patch API
                # remains available for property-level edits.
                remove_props.append("ADR")
                for entry in value:
                    components = ";".join(
                        _escape_n_component(component) for component in entry["value"]
                    )
                    types = entry.get("type") or []
                    params = [("TYPE", ",".join(types))] if types else None
                    add_props.append(("ADR", components, params))
        # Keep the deprecated optional-ETag contract isolated from the modern
        # patch_contact input boundary. Legacy callers still GET first and use
        # the server ETag when one is available.
        return await self._do_patch(
            addressbook=addressbook,
            uid=uid,
            etag=etag,
            set_props=set_props,
            add_props=add_props or None,
            remove_props=remove_props or None,
            verify=False,
            retry_on_conflict=False,
            attempt=1 if not etag else 0,
            legacy_optional_etag=True,
            name_parts=name_parts,
        )


# ---- shared helpers ----------------------------------------------------


def _parses_vcard_property(line: str) -> bool:
    """Return whether pythonvCard4 accepts one logical property in isolation."""
    try:
        Contact.from_vcard(f"FN:x\n{line}")
    except Exception:
        return False
    return True


_STRUCTURED_SEPARATORS = {"N": ";", "ADR": ";", "NICKNAME": ";", "CATEGORIES": ","}


def _resplit_structured_projection(contact: Contact, lines: list[str]) -> None:
    """Repair structured fields that pythonvCard4 splits after unescaping."""
    adr_entries = iter(contact.adr)
    n_done = False
    for line in lines:
        key, colon, raw = line.partition(":")
        name = key.split(";", 1)[0].upper()
        separator = _STRUCTURED_SEPARATORS.get(name)
        if not colon or separator is None:
            continue
        components = [
            _unescape_vcard_component(component)
            for component in _split_vcard_components(raw, separator)
        ]
        if name == "N" and not n_done:
            contact.n, n_done = components, True
        elif name == "ADR":
            entry = next(adr_entries, None)
            if entry is not None:
                entry["value"] = components
        elif name == "NICKNAME":
            contact.nickname = components
        elif name == "CATEGORIES":
            contact.categories = components


def _parse_vcard_for_projection(vcard_text: str) -> Contact:
    """Parse a vCard while isolating malformed properties from its projection.

    Some real CardDAV clients emit shapes that the pinned pythonvCard4 parser
    rejects, including reduced birthdays and vCard 3.0 GEO coordinates. A
    single such property must not blank the contact's otherwise valid name,
    phone, and email. The original vCard remains untouched for raw reads and
    byte-preserving writes; this retry affects only the JSON projection.
    """
    lines = unfold_lines(vcard_text.splitlines())
    try:
        contact = Contact.from_vcard(vcard_text)
    except Exception:
        dropped = [line for line in lines if not _parses_vcard_property(line)]
        if not dropped:
            raise
        logger.warning(
            "Dropped unparseable vCard properties from projection (properties=%s)",
            [line.split(":", 1)[0] for line in dropped],
        )
        lines = [line for line in lines if line not in dropped]
        contact = Contact.from_vcard("\n".join(lines))
    _resplit_structured_projection(contact, lines)
    return contact


def _vcard_to_json_projection(vcard_text: str, *, fallback_uid: str) -> dict[str, Any]:
    """Build the complete JSON projection used by contact read tools."""
    try:
        contact = _parse_vcard_for_projection(vcard_text)
    except Exception as e:
        logger.warning(
            "vCard parse failed for projection (UID=%s): %s", fallback_uid, e
        )
        return {
            "fullname": fallback_uid,
            "nickname": None,
            "birthday": None,
            "email": None,
            "tel": None,
        }

    fn = getattr(contact, "fn", None) or ""
    if not fn:
        org = getattr(contact, "org", None)
        if org:
            fn = str(org)
        else:
            n = getattr(contact, "n", None)
            if n:
                fn = str(n)
            else:
                fn = f"<unnamed contact UID:{fallback_uid}>"
    fn = unicodedata.normalize("NFC", fn)

    bday = getattr(contact, "bday", None)
    if isinstance(bday, date):
        bday = bday.isoformat()

    custom = getattr(contact, "custom", None) or {}
    custom_fields = {
        key: value
        for key, value in custom.items()
        if isinstance(key, str) and key.upper().startswith("X-")
    }
    raw_name = getattr(contact, "n", None)
    try:
        parsed_vcard = VCard.parse(vcard_text)
        name_matches = parsed_vcard.find("N")
        if name_matches:
            raw_name = [
                _unescape_vcard_component(component)
                for component in _split_vcard_components(
                    parsed_vcard.lines[name_matches[0]].value
                )
            ]
    except Exception:
        logger.debug("Could not recover raw N components for projection", exc_info=True)

    return {
        "fullname": fn,
        "nickname": getattr(contact, "nickname", None),
        "birthday": bday,
        "email": getattr(contact, "email", None),
        "tel": getattr(contact, "tel", None),
        "org": getattr(contact, "org", None) or _first_custom(custom, "ORG"),
        "title": getattr(contact, "title", None) or _first_custom(custom, "TITLE"),
        "note": getattr(contact, "note", None),
        "url": getattr(contact, "url", None),
        "categories": getattr(contact, "categories", None),
        "photo": getattr(contact, "photo", None) or _first_custom(custom, "PHOTO"),
        "adr": getattr(contact, "adr", None),
        "n": raw_name,
        "custom": custom_fields,
        "custom_fields": custom_fields,
    }


def synthesize_uid(vcard_text: str) -> str:
    """Generate a stable synthetic UID for a UID-less vCard."""
    digest = hashlib.sha1(vcard_text.encode("utf-8")).hexdigest()
    return f"synthetic-{digest}"
