#!/usr/bin/env bash
# Put a full backup (deploy/sync.sh archive, or "Download a backup" on the dashboard) on the server:
# to undo a mistake, or to fill a new server after deploy/install.sh --no-ingest.
#
#   deploy/restore.sh BACKUP.tar          the main dashboard
#   deploy/restore.sh BACKUP.tar NAME     a separate dashboard made with deploy/add-person.sh
#
# Checks the file here first, copies it to the server, stops the dashboard, restores it as the
# healthdash user, and starts it again. What the dashboard had is moved to
# /var/lib/<dashboard>/before-restore-<time>/ on the server, not deleted (remove it once all is well).
# Asks for the server's sudo password once. The server needs free space for about twice the backup.
set -euo pipefail

FILE=${1:?usage: deploy/restore.sh BACKUP.tar [NAME]}
NAME=${2:-}
HERE=$(cd "$(dirname "$0")/.." && pwd)
[ -f "$FILE" ] || { echo "no file $FILE"; exit 1; }
[ -f "$HERE/deploy/local.env" ] || { echo "copy deploy/local.env.example to deploy/local.env and fill it in"; exit 1; }
# shellcheck disable=SC1091
. "$HERE/deploy/local.env"
: "${PI:?}"
if [ -n "$NAME" ]; then
    [[ "$NAME" =~ ^[a-z0-9][a-z0-9-]{0,30}$ ]] || { echo "NAME: lowercase letters, numbers and - only"; exit 1; }
    UNIT="healthdash-$NAME"
else
    UNIT=healthdash
fi
STATE=/var/lib/$UNIT

(cd "$HERE" && python3 -m healthdash restore --check "$FILE")
echo
echo "This replaces everything on the $UNIT dashboard ($PI) with this backup."
echo "What it has now is moved to $STATE/before-restore-<time>/ on the server."
read -r -p "Type RESTORE to go ahead: " ok
[ "$ok" = RESTORE ] || { echo "nothing changed"; exit 1; }

REMOTE=healthdash-restore-$$.tar
echo "copying to the server..."
rsync -a --partial --chmod=F600 "$FILE" "$PI:$REMOTE"
ssh -t "$PI" "set -e
    trap 'rm -f ~/$REMOTE' EXIT
    test -d /opt/healthdash/healthdash || { echo 'run deploy/install.sh first'; exit 1; }
    sudo systemctl stop $UNIT
    sudo -u healthdash env PYTHONPATH=/opt/healthdash python3 -m healthdash restore - --yes \
        --db $STATE/health.db --files $STATE/files < ~/$REMOTE || { sudo systemctl start $UNIT; exit 1; }
    sudo systemctl start $UNIT
    sleep 2 && systemctl is-active $UNIT"
echo "restored. Open the dashboard and check it; then you can delete $STATE/before-restore-* on the server."
