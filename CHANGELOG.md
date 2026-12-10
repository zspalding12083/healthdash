# What's new in each version

The newest version is at the top. Each one is also a **release** on GitHub
(https://github.com/zspalding12083/healthdash/releases) with a ZIP to download. To see which
version you have, look at the bottom of the dashboard page, or run `python3 -m healthdash --version`.
How to update: [docs/UPDATING.md](docs/UPDATING.md).

Version numbers look like `1.2.3`:

- the **last** number goes up for fixes (`1.0.0` → `1.0.1`);
- the **middle** one for new things you can do (`1.0.1` → `1.1.0`);
- the **first** one only when updating needs something more than the usual steps. The notes for
  that version say what.

Lines marked **Before updating** say anything to do beyond the usual steps (for example a new
package to install).

## 1.1.0 (2026-12-10)

- **⚙ Settings**, a new button at the top, gathers the dashboard's settings in one window:
  - **Sections:** turn tabs on and off (for example, hide Vaccines or Home readings if you don't
    use them). The records are kept and still turn up in search.
  - **Backups:** when the last backup was made, a button to download one, and **automatic backups**
    every day, week or month into a folder you choose, keeping the newest few, each checked once
    written. **Back up now** makes one at once, and the kept ones can be downloaded from the list.
  - **Where things are kept:** the data folder, the database, and the folder for the original
    files (this moved here from Accounts).
  - **About:** the version.
- **Easier to read, and usable with a keyboard and screen readers** (WCAG 2.2 AA):
  - darker grey text, so all text has enough contrast in light and dark mode;
  - slightly larger text;
  - visible borders on fields and buttons;
  - a clear focus outline;
  - every field labelled;
  - entries and rows open with Enter;
  - a "Skip to the records" link.

## 1.0.0 (2026-12-10)

The first numbered version. It holds everything built so far:

- **Records:** visits, tests, imaging, labs with trends, procedures, conditions, medications with
  start and stop dates, allergies, vaccines, doctors, places and life events, all searchable.
- **Reading records in:** PDFs and scans (read with OCR), health summary exports from patient
  portals (MyChart, FollowMyHealth, Oracle Health/Cerner; C-CDA and FHIR), pasted medication lists,
  and photos of paper records taken with a phone.
- **Checking:** a Review tab that points out likely mistakes, shows both sides, and opens the
  source document at the right page. Edits made by hand are never overwritten.
- **Family:** a people menu that keeps each person's records apart, plus separate dashboards.
- **Printouts:** a one-page emergency card, a summary for the doctor, a medicines-and-allergies
  list, and questions for the next visit.
- **Everyday use:** a home readings log, a phone-friendly layout, and a first-run setup.
- **Safety:** optional sign-in, and a choice of where stored files are kept. Nothing is ever sent
  outside your own computers.
- **Backups:** one file with everything, made from the dashboard or the command line, checked when
  written and again before restoring, and used to move to a new computer
  ([docs/BACKUP.md](docs/BACKUP.md)). Backups record which version made them, and a backup from a
  newer version is refused until you update.
- **Guides:** [getting the code](docs/GETTING-THE-CODE.md) without GitHub experience, and
  [updating](docs/UPDATING.md).
