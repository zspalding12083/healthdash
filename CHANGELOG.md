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
