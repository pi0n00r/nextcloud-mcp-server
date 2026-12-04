"""MCP tools for Nextcloud file/folder sharing operations."""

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

from datetime import datetime, timedelta, timezone
from typing import Any

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from nextcloud_client.sharing import PublicLinkRecipientError

from nextcloud_mcp_server.auth import require_scopes
from nextcloud_mcp_server.context import get_client
from nextcloud_mcp_server.models import PublicDownloadLinkResponse
from nextcloud_mcp_server.observability.metrics import instrument_tool
from nextcloud_mcp_server.serialization import compact_json_dumps
from nextcloud_mcp_server.server.tag_exclusion import (
    FileAccessPolicy,
    get_allowed_tag_names,
    get_file_access_policy,
)


async def _allowlist_policy(client: Any) -> FileAccessPolicy | None:
    """The ``ALLOWED_TAGS`` policy, or ``None`` (no request) when it is off.

    The share tools follow the allowlist only: ``EXCLUDED_TAGS`` alone never
    covered them, and that stays so.
    """
    if not get_allowed_tag_names():
        return None
    return await get_file_access_policy(client.webdav)


def _share_permitted(policy: FileAccessPolicy, share: Any) -> bool:
    """Whether the file a share points at is permitted by *policy*."""
    if not isinstance(share, dict):
        return False
    return policy.permits(str(share.get("path") or ""))


async def _check_share_id(client: Any, share_id: int) -> None:
    """Refuse a share id whose file is outside ``ALLOWED_TAGS``.

    The refusal reads like an unknown id and names no path.
    """
    policy = await _allowlist_policy(client)
    if policy is None:
        return
    share = await client.sharing.get_share(share_id)
    if not _share_permitted(policy, share):
        raise ToolError(f"Share {share_id} not found")


def _compute_link_expiry(expires_in_minutes: int, now: datetime) -> tuple[str, str]:
    """Compute ``(expire_date, expires_at)`` for a short-lived public link.

    Nextcloud expires a public link at 00:00:00 on ``expireDate`` in the owner's
    timezone (equivalently, the end of the day *before* ``expireDate``). Rounding
    ``expireDate`` up one day therefore keeps the link valid through the end of
    the target's day, guaranteeing it outlives the requested window for any
    realistic server timezone.

    Args:
        expires_in_minutes: Requested lifetime in minutes; must be positive.
        now: Current time (timezone-aware); injected for deterministic tests.

    Returns:
        A tuple of ``(expireDate as YYYY-MM-DD, expires_at as RFC3339 'Z')``.

    Raises:
        ToolError: If ``expires_in_minutes`` is not positive — this tool only
            creates short-lived links, never a permanent (non-expiring) one —
            or so large the expiry falls past ``datetime.max``.
    """
    if expires_in_minutes <= 0:
        raise ToolError("expires_in_minutes must be a positive number of minutes")
    try:
        target = now + timedelta(minutes=expires_in_minutes)
        expire_date = (target.date() + timedelta(days=1)).isoformat()
    except OverflowError as e:
        raise ToolError("expires_in_minutes is too large") from e
    # Match BaseResponse.serialize_timestamp: only collapse a *trailing* UTC
    # offset to "Z", rather than replacing any "+00:00" occurrence.
    iso = target.isoformat()
    expires_at = iso[:-6] + "Z" if iso.endswith("+00:00") else iso
    return expire_date, expires_at


def _build_link_response(
    path: str, share_data: dict[str, Any], expires_at: str
) -> PublicDownloadLinkResponse:
    """Assemble the tool response from a raw OCS public-link share payload.

    Args:
        path: The shared file path (echoed back to the caller).
        share_data: Raw ``ocs.data`` dict from ``create_public_link``.
        expires_at: Advisory RFC3339 expiry computed by ``_compute_link_expiry``.

    Raises:
        ToolError: If the payload carries no ``url``. OCS always returns one
            for ``shareType=3``; its absence means the response shape changed,
            and a hard error beats handing the caller unusable empty URLs.
            ``ToolError`` rather than a bare exception because mcp 2.x replaces
            an unanticipated exception's message with "Error executing tool
            <name>" -- the model would be told the call failed but not why.
    """
    url = share_data.get("url", "")
    if not url:
        raise ToolError(
            f"Public link share {share_data.get('id')} for {path} returned no "
            "url — unexpected OCS response shape"
        )
    return PublicDownloadLinkResponse(
        path=path,
        share_id=int(share_data["id"]),
        url=url,
        # rstrip guards against a double slash if the url ever ends in "/".
        download_url=f"{url.rstrip('/')}/download",
        token=share_data.get("token"),
        permissions=int(share_data.get("permissions", 1)),
        expires_at=expires_at,
    )


def configure_sharing_tools(mcp: MCPServer):
    """Configure sharing-related MCP tools.

    Args:
        mcp: MCPServer server instance
    """

    @mcp.tool(
        title="Create Share",
        annotations=ToolAnnotations(idempotent_hint=False, open_world_hint=True),
    )
    @require_scopes("sharing.write")
    @instrument_tool
    async def nc_share_create(
        path: str,
        ctx: Context,
        share_with: str | None = None,
        share_type: int = 0,
        permissions: int = 1,
    ) -> str:
        """Create a share for a file or folder in Nextcloud.

        Share a file or folder with a recipient, or explicitly create a public
        link with ``share_type=3`` and no ``share_with``. The authenticated user
        must own the file/folder being shared.

        Args:
            path: Path to file/folder to share (relative to your files, e.g., "/document.txt")
            share_with: Optional recipient identifier, interpreted according to
                share_type: user id, group id, email address, federated
                "user@remote", circle id, Talk conversation token, or Deck card
                id. Required and nonblank for recipient share types. Omit for
                share_type 3.
            share_type: OCS share type:
                - 0 = user (default)
                - 1 = group
                - 3 = public link — allowed only when share_with is omitted.
                  permissions remain configurable on this generic tool
                - 4 = email
                - 6 = federated (server-to-server)
                - 7 = circle
                - 10 = Talk conversation
                - 12 = Deck card
                Types 4/6/7/10/12 require the corresponding app to be enabled
                on the server.
            permissions: Share permissions (default: 1 for read-only):
                - 1 = read
                - 2 = update
                - 4 = create
                - 8 = delete
                - 16 = share
                - 31 = all permissions
                Common: 1 (read-only), 3 (read+update), 15 (read+update+create+delete)

        Returns:
            JSON string with share information including share ID

        Raises:
            ValueError: If share_type is 3 (public link) with a share_with
                recipient, or a recipient-typed share omits share_with.
        """
        client = await get_client(ctx)
        policy = await _allowlist_policy(client)
        if policy is not None:
            policy.check(path)
        try:
            share_data = await client.sharing.create_share(
                path=path,
                share_with=share_with,
                share_type=share_type,
                permissions=permissions,
            )
        except PublicLinkRecipientError as e:
            raise ToolError(
                f"{e} For a public download link, use nc_share_create_public_link."
            ) from e
        except ValueError as e:
            raise ToolError(str(e)) from e
        return compact_json_dumps(share_data)

    @mcp.tool(
        title="Create Public Download Link",
        annotations=ToolAnnotations(idempotent_hint=False, open_world_hint=True),
    )
    @require_scopes("sharing.write")
    @instrument_tool
    async def nc_share_create_public_link(
        path: str,
        ctx: Context,
        expires_in_minutes: int = 30,
    ) -> PublicDownloadLinkResponse:
        """Create a short-lived, read-only public download link for a file.

        Use this for binary files (especially images) the client needs as bytes
        rather than as text: ``nc_webdav_read_file`` base64s anything it cannot
        extract text from, which can exceed the MCP client response budget and get
        truncated, leaving the file undecodable. (For documents -- PDF, DOCX --
        prefer reading them: that tool returns their text or markdown.)
        A public link keeps the MCP response small and lets the client download
        the exact original bytes from ``download_url``.

        The link is always **read-only** (``permissions=1``): a public,
        anonymously-accessible link with write access would be a security
        footgun, so it is intentionally not configurable. Use ``nc_share_create``
        (shareType=3) if you genuinely need a writable public link.

        Args:
            path: Path to the file to share (relative to your files, e.g.
                "/Receipts/receipt.jpg")
            expires_in_minutes: How long the link should remain valid, in
                minutes (default: 30). Must be positive — this tool only
                creates short-lived links, never a permanent one. See the
                expiry caveat below.

        Expiry caveat:
            Nextcloud enforces public-link expiry at **date granularity**, not
            minute precision: a link expires at 00:00:00 on ``expireDate`` in
            the owner's timezone (i.e. the end of the day before ``expireDate``).
            The requested window is rounded up so the link stays valid at least
            that long. ``expires_at`` reports the precise requested instant, but
            the link may remain valid until the end of that day server-side. To
            revoke earlier, call ``nc_share_delete`` with the returned
            ``share_id``.

        Returns:
            PublicDownloadLinkResponse with the share URL, download URL, and
            advisory expiry.

        Raises:
            ToolError: If ``expires_in_minutes`` is not positive, or if the OCS
                response carries no share url.
        """
        expire_date, expires_at = _compute_link_expiry(
            expires_in_minutes, datetime.now(timezone.utc)
        )

        client = await get_client(ctx)
        policy = await _allowlist_policy(client)
        if policy is not None:
            policy.check(path)
        share_data = await client.sharing.create_public_link(
            path=path,
            permissions=1,
            expire_date=expire_date,
        )
        return _build_link_response(path, share_data, expires_at)

    @mcp.tool(
        title="Delete Share",
        annotations=ToolAnnotations(
            destructive_hint=True, idempotent_hint=True, open_world_hint=True
        ),
    )
    @require_scopes("sharing.write")
    @instrument_tool
    async def nc_share_delete(share_id: int, ctx: Context) -> str:
        """Delete a share by its ID.

        Remove a share that you created. You must be the owner of the share.

        Args:
            share_id: The ID of the share to delete

        Returns:
            JSON string confirming deletion
        """
        client = await get_client(ctx)
        await _check_share_id(client, share_id)
        await client.sharing.delete_share(share_id)
        return compact_json_dumps(
            {"success": True, "message": f"Share {share_id} deleted"}
        )

    @mcp.tool(
        title="Get Share Details",
        annotations=ToolAnnotations(read_only_hint=True, open_world_hint=True),
    )
    @require_scopes("sharing.write")
    @instrument_tool
    async def nc_share_get(share_id: int, ctx: Context) -> str:
        """Get information about a specific share.

        Retrieve details about a share by its ID. You must have access to the share
        (either as owner or recipient).

        Args:
            share_id: The ID of the share

        Returns:
            JSON string with share information
        """
        client = await get_client(ctx)
        share_data = await client.sharing.get_share(share_id)
        policy = await _allowlist_policy(client)
        if policy is not None and not _share_permitted(policy, share_data):
            raise ToolError(f"Share {share_id} not found")
        return compact_json_dumps(share_data)

    @mcp.tool(
        title="List Shares",
        annotations=ToolAnnotations(read_only_hint=True, open_world_hint=True),
    )
    @require_scopes("sharing.write")
    @instrument_tool
    async def nc_share_list(
        ctx: Context, path: str | None = None, shared_with_me: bool = False
    ) -> str:
        """List shares created by you or shared with you.

        Args:
            path: Optional path to filter shares for a specific file/folder
            shared_with_me: If True, list shares that others shared with you.
                          If False (default), list shares you created.

        Returns:
            JSON string with list of shares
        """
        client = await get_client(ctx)
        policy = await _allowlist_policy(client)
        if policy is not None and path:
            policy.check(path)
        shares = await client.sharing.list_shares(
            path=path, shared_with_me=shared_with_me
        )
        if policy is not None:
            shares = [sh for sh in shares if _share_permitted(policy, sh)]
        return compact_json_dumps(shares)

    @mcp.tool(
        title="Update Share",
        annotations=ToolAnnotations(idempotent_hint=False, open_world_hint=True),
    )
    @require_scopes("sharing.write")
    @instrument_tool
    async def nc_share_update(share_id: int, permissions: int, ctx: Context) -> str:
        """Update the permissions of an existing share.

        Modify the permissions for a share you created. You must be the owner.

        Args:
            share_id: The ID of the share to update
            permissions: New permissions value:
                - 1 = read
                - 2 = update
                - 4 = create
                - 8 = delete
                - 16 = share
                - 31 = all permissions
                Common: 1 (read-only), 3 (read+update), 15 (read+update+create+delete)

        Returns:
            JSON string with updated share information
        """
        client = await get_client(ctx)
        await _check_share_id(client, share_id)
        share_data = await client.sharing.update_share(
            share_id=share_id, permissions=permissions
        )
        return compact_json_dumps(share_data)
