# Updating healthdash

Updating means replacing the program with a newer copy from GitHub and restarting it. **Your records
are not part of the program**: they stay where they are (on a Mac in
`~/Library/Application Support/healthdash`, on a Linux server in `/var/lib/healthdash`) and the new
version keeps using them.

Every update takes the same four steps:

1. **Make a backup** (so you can always go back).
2. **Get the new code.**
3. **Restart the dashboard** with it.
4. **Check it**, and reload the page in your browser.

## Is there an update?

Open https://github.com/zspalding12083/healthdash. The line above the file list shows the latest
change and its date; click **commits** (the clock icon) for the list of changes, newest first. There
are no version numbers: the newest copy is the one to use. Nothing in the dashboard checks for updates
by itself (it never contacts the internet).

To see which copy you have: with git or GitHub Desktop, `git log -1 --format='%h %cd'` in the folder
(or the **History** tab in GitHub Desktop). With a ZIP, the folder's date is when you downloaded it.

## Step 1: make a backup

On the dashboard: **👤 Accounts → Backup → Download a backup**, and keep the file until you've checked
the new version. Or from Terminal, in the healthdash folder:

```bash
python3 -m healthdash backup --out ~/Documents          # Mac
deploy/sync.sh archive                                   # Linux server, from the records computer
```

See [Backups and moving](BACKUP.md) for more.

## Steps 2 and 3 on a Mac

How you get the new code depends on how you got it the first time
([Getting the code](GETTING-THE-CODE.md)).

**Downloaded a ZIP:**

1. On the GitHub page: green **Code** button → **Download ZIP**, and unzip it.
2. Replace the old folder with the new one, keeping the **same name and place** (for example, drag the
   old `healthdash-main` to the Trash, then move the new `healthdash-main` where the old one was).
   If you made your own files inside the old folder (such as `data/local.json`), copy them into the
   new one first.
3. In Terminal, in that folder: `python3 -m healthdash service install` (this restarts it on the new code).

**GitHub Desktop:** click **Fetch origin**, then **Pull origin**. Then **Repository → Open in
Terminal** and run `python3 -m healthdash service install`.

**git:**

```bash
cd ~/healthdash                      # wherever you cloned it
git pull
python3 -m healthdash service install
```

## Steps 2 and 3 on a Linux server (a Raspberry Pi)

The server is updated from the computer you set it up from (the one with `deploy/local.env`), not on
the server itself.

**With git (recommended):**

```bash
cd healthdash                        # the folder you ran deploy/install.sh from
git pull
deploy/sync.sh push
```

`deploy/sync.sh push` runs the tests on your computer first and stops if any fail, then copies the code
to the server, restarts every dashboard there (separate ones from `deploy/add-person.sh` too), checks
the server has what it needs, and prints `dashboard is up` for each.

**With a ZIP:** download and unzip the new one, then copy these from your old folder into the new one
before running `deploy/sync.sh push` from it. They are your settings and are never in a download:

- `deploy/local.env`
- the whole `data/` folder
- the whole `backups/` folder

If the update notes mention new tools (for example a new package for reading files), run
`deploy/install.sh --no-ingest` instead of `push` once: it installs them and restarts, keeping the data.

## Step 4: check it

- **Reload the dashboard page** in every browser that has it open (a page left open keeps the old
  buttons until reloaded).
- Look at the people menu, a few records, and open a document.
- If anything was added that reads records differently, the dashboard may tidy existing records once
  when it starts (for example merging two spellings of the same lab test). That happens by itself, once.
- Mac: `python3 -m healthdash service status`. Linux: `deploy/sync.sh push` already checked it.
  Either: `python3 -m healthdash check` lists anything missing and how to install it.

## What an update does to your records

- **The database upgrades itself** the first time the new version opens it (new kinds of records, new
  fields). You don't run anything for that.
- **Edits you made by hand are kept.** Re-reading records never overwrites an entry someone changed on
  the dashboard.
- **Upgrades only go forward.** An older copy of the program isn't guaranteed to read a database a newer
  one has upgraded. To go back, use the backup from step 1 (below).

## If something goes wrong

**The dashboard doesn't start or the page won't open:**

- Mac: read the end of `~/Library/Logs/healthdash.log`.
- Linux server: `ssh <server> journalctl -u healthdash -n 50`.

**To go back to the version you had:**

1. Put the old code back. With git: `git log --oneline` to find the commit you were on, then
   `git checkout <that commit>` (later, `git checkout main` returns to the newest). With a ZIP: put
   the old folder back, if you kept it.
2. Restart: `python3 -m healthdash service install` (Mac) or `deploy/sync.sh push` (Linux).
3. Put back the backup from step 1, since the new version may have upgraded the database:
   [Putting a backup back](BACKUP.md#putting-a-backup-back).

If a problem comes from the update itself, please report it: **Issues → New issue** on the GitHub
page, saying what you did and what you saw. Never attach real records, screenshots of them, or backup
files; issues are public. The demo (`python3 -m healthdash demo`) has made-up data to show a problem with.
