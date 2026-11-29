#!/bin/bash
set -euox pipefail
echo "Disabling bruteforce protection and rate limiting for dev/CI..."
php /var/www/html/occ config:system:set auth.bruteforce.protection.enabled --value=false --type=boolean
php /var/www/html/occ config:system:set ratelimit.protection.enabled --value=false --type=boolean
echo "Bruteforce protection and rate limiting disabled."

# Must be set before the 10-install-* hooks download apps from the app store.
# Without it, Nextcloud's HTTP client resolves every host through
# DnsPinMiddleware: a single raw dns_get_record() attempt with negative caching,
# which intermittently fails behind Docker's embedded DNS with "No DNS record
# found for release-assets.githubusercontent.com". With it, curl's normal
# resolver is used. The stack also needs it at runtime to reach Keycloak and the
# other compose services.
php /var/www/html/occ config:system:set allow_local_remote_servers --value=true --type=boolean
