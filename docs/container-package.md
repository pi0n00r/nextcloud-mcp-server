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

# Container Package

The published container package has a versioned tag and an immutable index digest:

```bash
ghcr.io/pi0n00r/nextcloud-mcp-server:v2.14.1
```

Index digest: `sha256:0bd4c2c9ec91f8e498d8b333c9cea142d57f6cf6a043bfa6647f41ca35978a7f`.

[Browse published package versions](https://github.com/pi0n00r/nextcloud-mcp-server/pkgs/container/nextcloud-mcp-server).

The image is published as a multi-architecture Docker image for `linux/amd64`
and `linux/arm64`.

## Docker Quick Start

Create an environment file outside the repository:

```bash
mkdir -p ~/.config/nextcloud-mcp
cat > ~/.config/nextcloud-mcp/env <<'EOF'
NEXTCLOUD_HOST=https://your.nextcloud.instance.com
NEXTCLOUD_USERNAME=your_username
NEXTCLOUD_PASSWORD=your_app_password
MCP_DEPLOYMENT_MODE=single_user_basic
EOF
chmod 600 ~/.config/nextcloud-mcp/env
```

Run the MCP server:

```bash
docker run --detach --name nextcloud-mcp \
  --restart unless-stopped \
  --publish 0.0.0.0:8000:8000 \
  --publish '[::]:8000:8000' \
  --env-file ~/.config/nextcloud-mcp/env \
  --health-cmd "curl --globoff -fsS 'http://[::1]:8000/health/live' || exit 1" \
  --health-interval 30s \
  --health-timeout 5s \
  --health-retries 3 \
  --health-start-period 20s \
  ghcr.io/pi0n00r/nextcloud-mcp-server:v2.14.1
```

Then connect the MCP client to:

```text
http://[::1]:8000/mcp
```

Check status and logs:

```bash
docker ps --filter name=nextcloud-mcp
docker logs --follow nextcloud-mcp
```

Check both health endpoints before routing client traffic:

```text
http://[::1]:8000/health/live
http://[::1]:8000/health/ready
```

## Notes

- The image default command starts the streamable HTTP MCP transport on port
  `8000`.
- The image exposes `/health/live` and `/health/ready` for container health
  checks.
- The package uses the exact package tag and does not publish a floating
  `latest` tag.
- Package `v2.14.1` is built from application version `0.268.3` at source
  revision `09d5ca231eae423f2df694cf14aad01d5ca7c2fb`.
