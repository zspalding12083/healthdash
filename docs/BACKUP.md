# Backups and moving to a new computer

A healthdash backup is **one file** (`healthdash-backup-<date>.tar`) with everything on the
dashboard: every person on the people menu, their records and documents, every stored file
(PDFs, scans, health summaries), the sign-in accounts and the settings. The same file is how you
move the dashboard to a new computer.

What it does **not** hold: your original records folder (if you keep one apart from the
dashboard) and, on a Linux server set up from a second computer, that computer's settings
(`deploy/local.env`, `data/local.json`). Back those up yourself; see "Moving the records
computer" below.

> **Keep backups private.** The file is not encrypted. It holds every record and the accounts'
> password hashes. Keep it on a disk only you can get at (an encrypted USB drive, or a computer
> with disk encryption such as FileVault), never in a public place, an email, or a GitHub issue.

## Making a backup

**From the dashboard (anyone, any computer):** **⚙ Settings → Backups → Download a backup to this computer**. The
browser saves the file to Downloads; keep the page open until it finishes. The Settings window
shows when the last backup was made, and asks for a new one once it is more than 30 days old. When
sign-in is on, only someone signed in can download it.

**Automatically, on a schedule:** **⚙ Settings → Backups → Automatic backups**. Choose how often
(every day, week or month), how many to keep (the oldest beyond that are deleted), and a folder on
the computer the dashboard runs on. Leave the folder empty to use the data folder's `backups/`. A
folder on another disk, such as a USB drive, is better, because a backup on the same disk is lost
with it. **Back up now on the server** makes one at once. Every backup is checked once written, the
ones kept are listed with a **Download** button, and a failed one shows the reason there and is
tried again an hour later. On a Linux server, a folder outside `/var/lib/healthdash` must be allowed
first, the same way as a chosen files folder (see the README). Automatic backups don't replace a
copy kept away from that computer: download one now and then, or use `deploy/sync.sh archive`.

**On a Mac, from Terminal** (in the healthdash folder):

```bash
python3 -m healthdash backup --out ~/Documents
```

**On a Linux server, from the records computer** (where `deploy/local.env` is):

```bash
deploy/sync.sh archive     # one checked file per dashboard in backups/full/, keeps the newest 5
```

**On a Linux server, on the server itself:**

```bash
sudo -u healthdash env PYTHONPATH=/opt/healthdash python3 -m healthdash backup \
    --db /var/lib/healthdash/health.db --files /var/lib/healthdash/files --out /var/lib/healthdash/
```

A backup can be made while the dashboard is running. Every way checks the file once it's written.

**How often:** after adding a batch of records, before every update, and at least monthly. Keep
at least one copy somewhere other than the computer the dashboard runs on (a house fire or a dead
disk takes both otherwise). A good habit is two copies: one on a USB drive at home, one somewhere
else.

### Check a backup

```bash
python3 -m healthdash restore --check healthdash-backup-20261210-1400.tar
```

It reads the whole file and checks every piece against the list written at its end, and each
database with SQLite's own check, without changing anything. A download that was cut off, or a
file damaged while copying, fails this check and is refused by restore.

## Putting a backup back

Restoring **replaces** what the dashboard has with the backup. What was there is moved to a
`before-restore-<time>` folder in the data folder, not deleted; remove that once you're happy.
Restore always checks the whole file before changing anything.

**On a Mac:**

```bash
python3 -m healthdash service uninstall      # stops it (your data is kept)
python3 -m healthdash restore ~/Downloads/healthdash-backup-....tar
python3 -m healthdash service install        # starts it again
```

**On a Linux server, from the records computer:**

```bash
deploy/restore.sh backups/full/healthdash-backup-....tar          # the main dashboard
deploy/restore.sh backups/full/alex/healthdash-backup-....tar alex   # a separate one (add-person.sh)
```

It checks the file, asks you to type RESTORE, copies it over, stops the dashboard, restores it as
the `healthdash` user and starts it again. It asks for the server's sudo password once. The
server needs free space for about twice the size of the backup while it runs.

**Anywhere else:** stop the dashboard, then
`python3 -m healthdash restore FILE --db <data folder>/health.db --files <data folder>/files`, then
start it. Other people on the people menu go in `<data folder>/people/<id>/`.

If the old computer kept files in a chosen folder (**⚙ Settings → Where things are kept**), they come
back into the data folder, since that folder may not exist on the new computer. Choose it again
in Accounts if you want them there; restore tells you what the old folder was.

## Moving to a new computer

### Mac to Mac (or the same Mac after a reinstall)

1. **Old Mac:** **⚙ Settings → Download a backup** (or `python3 -m healthdash backup --out ~/Documents`).
   Copy the file to the new Mac (USB drive, AirDrop).
2. **New Mac:** get the code ([Getting the code](GETTING-THE-CODE.md)), then in Terminal, in that
   folder:

   ```bash
   brew install poppler tesseract
   python3 -m healthdash restore ~/Downloads/healthdash-backup-....tar
   python3 -m healthdash service install
   ```

3. Open http://127.0.0.1:9380 and check: the people menu, a few records, open a document, sign in
   with your usual account.
4. When everything is there, stop the old one: `python3 -m healthdash service uninstall`. Its
   data stays in `~/Library/Application Support/healthdash` until you delete it; erase the old
   Mac properly before giving it away.

### Linux server to a new Linux server (for example a new Raspberry Pi)

From the records computer, in this folder:

1. **Back up the old server:** `deploy/sync.sh archive`.
2. **Point at the new server:** edit `deploy/local.env` (`PI=` login, `URL=` address). Keep the old
   values somewhere until you're done.
3. **Set up the new server without reading records:** `deploy/install.sh --no-ingest`.
4. **Restore:** `deploy/restore.sh backups/full/healthdash-backup-....tar`.
5. **Separate dashboards** (`OTHERS` in `deploy/local.env`): on the new server run
   `deploy/add-person.sh NAME PORT "Title"` for each (first remove its entry from `OTHERS`, or
   it says it already exists), then `deploy/restore.sh backups/full/NAME/healthdash-backup-....tar NAME`.
6. **Check it:** open the new address, sign in, look through the people and records, open a file.
   `deploy/sync.sh push` and `deploy/sync.sh backup` should both work against the new server.
7. **Retire the old server:** `sudo systemctl disable --now healthdash` there. Its data stays in
   `/var/lib/healthdash` until you delete it (wipe the SD card or disk before reusing it).

If the files were kept in a chosen folder with `ReadWritePaths=` allowed (see the README), do that
step again on the new server before choosing the folder in Accounts.

### Between a Mac and a Linux server

The backup file is the same on both. Make it on one (dashboard button or `healthdash backup`),
install on the other, and restore it there with the steps above for that kind of computer.

### Moving the records computer

The computer that runs `deploy/sync.sh` (the "ingest" computer) keeps a few settings that are
**not** in the dashboard backup. Copy these to the new computer along with your records folder:

- `deploy/local.env` (server address and login, the ingest address)
- `data/local.json` (where the records folder is, names)
- `data/private_terms.txt`, `data/catalog.json`, `data/records.json` if you use them
- `backups/` (your backup history)
- an SSH key the server accepts (`ssh-copy-id` from the new computer)

The server only accepts bulk imports and backup downloads from the ingest computer's address
(`IMPORT_FROM`). If the new computer has a different address, set it in `deploy/local.env` and run
`deploy/install.sh --no-ingest` again (it rewrites the service with the new address and keeps the
data), or give the new computer the old one's address on your router.

## What's inside the file

A plain tar file you can open with any archive tool:

```
healthdash-backup/main/health.db            the main person's database (accounts, settings, people list)
healthdash-backup/main/files/...            their stored files
healthdash-backup/people/<id>/health.db     each other person on the people menu
healthdash-backup/people/<id>/files/...
healthdash-backup/manifest.json             date, people, and the size and SHA-256 of every file above
```

The list is written last, so a file that was cut off has none and is refused. Restore accepts only
these paths (no links, no `..`, nothing outside the data folder).
