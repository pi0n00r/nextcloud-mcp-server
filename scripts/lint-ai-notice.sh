#!/usr/bin/env bash
# AI-NOTICE lint — enforce presence of the full 10-field block on every
# Python source file added or substantially modified by this fork.
#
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
#
# Adapted for Python globs from the FreePBX repo's reference linter:
# https://github.com/pi0n00r/freepbx/blob/main/auto-restore/scripts/lint-ai-notice.sh
#
# Files NOT touched by this fork (i.e. inherited from upstream cbcoutinho)
# are exempt; the linter only checks files listed in fork-touched.txt
# (or, by default, the union of staged + recently-modified files).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

mapfile -t REQUIRED_FIELDS < <(grep '^AI-NOTICE:' AI-NOTICE.txt)
if (( ${#REQUIRED_FIELDS[@]} != 10 )); then
    echo "AI-NOTICE.txt must contain exactly 10 template fields" >&2
    exit 1
fi

# Files this fork added or substantially modified. The list is maintained
# here rather than scanning the whole tree so upstream-inherited files (no
# fork ownership) aren't penalized.
FORK_TOUCHED=(
    ".github/workflows/test.yml"
    "docker-compose.yml"
    "docs/ADR-023-oauth-as-proxy.md"
    "docs/configuration.md"
    "packages/nextcloud-client/src/nextcloud_client/webdav.py"
    "nextcloud_mcp_server/api/visualization.py"
    "nextcloud_mcp_server/auth/elicitation.py"
    "nextcloud_mcp_server/auth/client_registry.py"
    "nextcloud_mcp_server/auth/oauth_routes.py"
    "nextcloud_mcp_server/auth/scope_authorization.py"
    "nextcloud_mcp_server/client/base.py"
    "nextcloud_mcp_server/client/calendar.py"
    "nextcloud_mcp_server/client/contacts.py"
    "nextcloud_mcp_server/client/dav_errors.py"
    "nextcloud_mcp_server/client/entity_tag.py"
    "nextcloud_mcp_server/client/mail.py"
    "nextcloud_mcp_server/client/ocs.py"
    "nextcloud_mcp_server/client/sharing.py"
    "nextcloud_mcp_server/client/vcard_parser.py"
    "nextcloud_mcp_server/client/webdav.py"
    "nextcloud_mcp_server/chunk_links.py"
    "nextcloud_mcp_server/config.py"
    "nextcloud_mcp_server/errors.py"
    "nextcloud_mcp_server/links.py"
    "nextcloud_mcp_server/models/__init__.py"
    "nextcloud_mcp_server/models/calendar.py"
    "nextcloud_mcp_server/models/contacts.py"
    "nextcloud_mcp_server/models/sharing.py"
    "nextcloud_mcp_server/observability/metrics.py"
    "nextcloud_mcp_server/providers/rerank.py"
    "nextcloud_mcp_server/vector/payload_keys.py"
    "nextcloud_mcp_server/vector/placeholder.py"
    "nextcloud_mcp_server/vector/processor.py"
    "nextcloud_mcp_server/vector/scanner.py"
    "nextcloud_mcp_server/vector/text_content.py"
    "nextcloud_mcp_server/sar_plugin.py"
    "nextcloud_mcp_server/serialization.py"
    "nextcloud_mcp_server/server/calendar.py"
    "nextcloud_mcp_server/server/contacts.py"
    "nextcloud_mcp_server/server/deck.py"
    "nextcloud_mcp_server/server/mail.py"
    "nextcloud_mcp_server/server/sharing.py"
    "nextcloud_mcp_server/server/semantic.py"
    "nextcloud_mcp_server/server/tag_exclusion.py"
    "nextcloud_mcp_server/server/webdav.py"
    "nextcloud_mcp_server/server/webdav_image.py"
    "nextcloud_mcp_server/utils/image_view.py"
    "nextcloud_mcp_server/utils/text_edit.py"
    "scripts/check_publication_identity.py"
    "tests/client/calendar/test_calendar_operations.py"
    "tests/client/calendar/test_field_preservation.py"
    "tests/client/calendar/test_task_operations.py"
    "tests/client/contacts/test_byte_preserving.py"
    "tests/client/mail/test_mail_api.py"
    "tests/conftest.py"
    "tests/server/login_flow/test_group_scope_ceiling.py"
    "tests/client/webdav/test_size_limit.py"
    "tests/contract/test_gateway_rerank_consumer.py"
    "tests/server/test_calendar_todos_mcp.py"
    "tests/server/test_mcp.py"
    "tests/server/test_webdav_edit_mcp.py"
    "tests/server/test_webdav_view_image_mcp.py"
    "tests/unit/test_friendly_errors.py"
    "tests/unit/test_dav_health_probe.py"
    "tests/unit/test_local_prerequisite_probe.py"
    "tests/test_tool_description_metacharacters.py"
    "tests/unit/api/test_search_rerank_api.py"
    "tests/unit/api/test_search_usage_metering.py"
    "tests/unit/client/test_calendar_etag_concurrency.py"
    "tests/unit/client/test_contacts.py"
    "tests/unit/client/test_dav_errors.py"
    "tests/unit/client/test_ocs.py"
    "tests/unit/client/test_share_types.py"
    "tests/unit/client/test_webdav.py"
    "tests/unit/test_client_registry.py"
    "tests/unit/test_cimd.py"
    "tests/unit/test_dcr_proxy.py"
    "tests/unit/test_oauth_proxy_resource.py"
    "tests/unit/providers/test_rerank_client.py"
    "tests/unit/client/test_webdav_write_conflicts.py"
    "tests/unit/test_app_starlette_wiring.py"
    "tests/unit/test_calendar_tools.py"
    "tests/unit/test_astrolabe_links.py"
    "tests/unit/test_compact_tool_results.py"
    "tests/unit/test_compose_network_policy.py"
    "tests/unit/test_elicitation.py"
    "tests/unit/test_image_view.py"
    "tests/unit/test_links.py"
    "tests/unit/test_mail_draft_scope.py"
    "tests/unit/test_mail_view_attachment.py"
    "tests/unit/test_publication_identity.py"
    "tests/unit/test_resource_scopes.py"
    "tests/unit/test_tag_exclusion.py"
    "tests/unit/test_plugins.py"
    "tests/unit/test_tool_call_logging.py"
    "tests/unit/test_text_edit.py"
    "tests/unit/test_unified_verifier.py"
    "tests/unit/test_webdav_edit_file.py"
    "tests/unit/test_webdav_tools_exclusion.py"
    "tests/unit/test_webdav_view_image.py"
    "tests/unit/test_webhook_endpoint.py"
    "tests/unit/vector/test_deck_content_refresh.py"
)

failures=0
for f in "${FORK_TOUCHED[@]}"; do
    if [[ ! -f "$f" ]]; then
        echo "MISSING $f" >&2
        ((failures++)) || true
        continue
    fi
    missing_fields=()
    for field in "${REQUIRED_FIELDS[@]}"; do
        if ! grep -Fq "$field" "$f"; then
            missing_fields+=("$field")
        fi
    done
    if (( ${#missing_fields[@]} > 0 )); then
        echo "FAIL $f" >&2
        for mf in "${missing_fields[@]}"; do
            echo "  missing: $mf" >&2
        done
        ((failures++)) || true
    else
        echo "ok $f"
    fi
done

if (( failures > 0 )); then
    echo >&2
    echo "AI-NOTICE lint: $failures file(s) failed" >&2
    exit 1
fi
echo "AI-NOTICE lint: all ${#FORK_TOUCHED[@]} fork-touched files pass"

# Public source lint checks every tracked AI-NOTICE author. The private operator
# identity is deliberately absent here; publication workflows add that
# comparison and fail closed if their repository secret is unavailable.
python3 scripts/check_publication_identity.py --git-tree "$ROOT"
