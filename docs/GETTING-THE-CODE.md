# Getting healthdash from GitHub (no GitHub experience needed)

The code lives at **https://github.com/zspalding12083/healthdash**. You don't need a GitHub account
or to know git to use it. Pick one of the three ways below; the first is the simplest.

> GitHub words, in plain English: a **repository** ("repo") is the project's folder online. A
> **commit** is one saved change. **Clone** means "download a copy that can update itself";
> **pull** means "get the latest changes". A **release** is a numbered version (like 1.0.0) with
> notes on what changed. You only ever need to download; you never need to upload.

## Way 1: download a ZIP (simplest, nothing to install)

1. Open https://github.com/zspalding12083/healthdash/releases in your browser.
2. Under the top release (marked **Latest**), open **Assets** and click **Source code (zip)**.
3. Open your Downloads folder and double-click the ZIP to unzip it. The folder is named after the
   version, for example `healthdash-1.0.0`.
4. Rename the folder to `healthdash` and move it somewhere it will stay, for example your home
   folder (Finder → Go → Home). The dashboard runs from this folder, so don't delete it or leave it
   in Downloads.
5. Open **Terminal** (Applications → Utilities → Terminal) and go into the folder. Type `cd `
   (with a space), drag the folder from Finder onto the Terminal window, and press Return.
6. Follow **Install on a Mac** in the [README](../README.md#install-on-a-mac):

   ```bash
   brew install poppler tesseract
   python3 -m healthdash check
   python3 -m healthdash service install
   ```

   Then open http://127.0.0.1:9380.

**Updating later (ZIP):** make a backup first (see below), download the newest release's ZIP the
same way, unzip it, rename the old folder (to `healthdash-old`, to keep it until the new one works),
and put the new one in its place with the **same name** (`healthdash`). Then
in Terminal, in that folder, run `python3 -m healthdash service install` again to restart it. Your
records are not in this folder (they are in `~/Library/Application Support/healthdash`), so replacing
it doesn't touch them.

## Way 2: GitHub Desktop (point and click, updates with one button)

1. Install GitHub Desktop from https://desktop.github.com and open it. It asks you to sign in;
   you can skip that (**Skip this step**) for downloading a public project.
2. **File → Clone Repository → URL**, paste `https://github.com/zspalding12083/healthdash`,
   choose where to keep it (for example your home folder), and click **Clone**.
3. In GitHub Desktop, **Repository → Open in Terminal**, then follow step 6 of Way 1.

**Updating later:** make a backup, then in GitHub Desktop click **Fetch origin**, then **Pull
origin**. Then in Terminal, in the folder, run `python3 -m healthdash service install` again.

## Way 3: the git command (if you're comfortable in Terminal)

```bash
cd ~
git clone https://github.com/zspalding12083/healthdash.git
cd healthdash
python3 -m healthdash service install
```

macOS may offer to install the "command line developer tools" the first time you type `git`
or `python3`: click **Install** and run the command again.

**Updating later:**

```bash
cd ~/healthdash
python3 -m healthdash backup --out ~/Documents     # a backup first, just in case
git pull
python3 -m healthdash service install              # restart with the new code
```

## Updating, in full

The short versions above are enough most of the time. [Updating](UPDATING.md) has the whole routine:
checking for an update, a Linux server, what an update does to your records, and going back.

## Before every update: make a backup

Open the dashboard, **⚙ Settings → Backups → Download a backup to this computer**, and keep the file. Or in
Terminal: `python3 -m healthdash backup --out ~/Documents`. See
[Backups and moving to a new computer](BACKUP.md).

## Common snags

| What you see | What to do |
|---|---|
| Which version do I have? | The bottom of the dashboard page says, or run `python3 -m healthdash --version`. [CHANGELOG.md](../CHANGELOG.md) says what each version changed. |
| `No module named healthdash` | Terminal isn't in the project folder. Run `cd ` and drag the folder in again (it is the folder that has `README.md` and a `healthdash` folder in it). |
| `brew: command not found` | Install Homebrew from https://brew.sh first (one command it shows you), then open a new Terminal window. |
| `xcrun: error: invalid active developer path` | Run `xcode-select --install`, click Install, then try again. |
| The page doesn't open after an update | Run `python3 -m healthdash service status`; if it isn't running, `python3 -m healthdash service install`. The log is `~/Library/Logs/healthdash.log`. |
| The folder is called `healthdash-1.0.0` or `healthdash-main` one time and `healthdash` another | Any name works, but keep the same one: the background service remembers the folder it was installed from. If you moved or renamed it, run `service install` from the new place. |

## Found a problem or have an idea?

Open the repository page, click **Issues → New issue**, and describe what happened (this needs a
free GitHub account). **Never paste or attach real health records, screenshots of them, or
backup files**: issues are public. The demo (`python3 -m healthdash demo`) has made-up data you
can use to show a problem.
