"""One-file backups of a whole dashboard, and putting one back, on the same or a new computer.

A backup is a plain tar file (records, documents, accounts and settings for everyone on the
dashboard):

    healthdash-backup/main/health.db            the main person's database (also holds the accounts,
                                                settings and the people list)
    healthdash-backup/main/files/<name>         every stored file of the main person
    healthdash-backup/people/<id>/health.db     everyone else on the people menu
    healthdash-backup/people/<id>/files/<name>
    healthdash-backup/manifest.json             written last: the date, the people, and the size and
                                                sha256 of every file above

Databases are copied with SQLite's online backup, so a backup can be made while the dashboard
runs. A backup that was cut off has no manifest and is refused. Not included: the readable copy of
a chosen files folder (storage.py makes it again) and the records folder on the records machine.

Restoring checks the whole file first, then puts everyone back in the data-folder layout (`--files`
for the main person, <data folder>/people/<id>/ for the rest). A files folder chosen on the old
computer (Settings -> Where records are kept) is forgotten, since it may not exist on this one;
choose it again after. Whatever is in the data folder already is moved to
<data folder>/before-restore-<time>/, never deleted. Stop the dashboard before restoring.

  python3 -m healthdash backup  --db DB --files DIR [--out FILE]
  python3 -m healthdash restore FILE --db DB --files DIR [--check] [--yes]
"""

import contextlib
import hashlib
import json
import os
import re
import shutil
import sqlite3
import sys
import tarfile
import tempfile
import time

from . import __version__
from .store import KINDS, ValidationError

ROOT = 'healthdash-backup'
FORMAT = 1
PID_RE = re.compile(r'^[a-z0-9][a-z0-9-]{0,40}$')
MANIFEST_MAX = 64 * 1024 * 1024


class BackupError(ValidationError):
    pass


def _file_ok(name):
    """May a stored file have this name? (Flat names only: no folders, nothing hidden.)"""
    return bool(name) and len(name) < 256 and '/' not in name and '\\' not in name and '\0' not in name \
        and not name.startswith('.') and not name.endswith('.tmp')


def stored_files(d):
    """The stored files in a person's files folder, by name (the same ones storage.move_files moves)."""
    if not d or not os.path.isdir(d):
        return []
    return sorted(f for f in os.listdir(d) if _file_ok(f) and os.path.isfile(os.path.join(d, f))
                  and not os.path.islink(os.path.join(d, f)))


def sources(db, files):
    """Everyone on the dashboard whose database is at `db` (main files in `files`), for write():
    [{id, name, db (path), files}]. Uses the files folder chosen on the dashboard, if any."""
    from .wipe import targets
    if not os.path.isfile(db):
        raise BackupError(f'no database at {db}')
    names = {}
    with contextlib.suppress(sqlite3.Error), contextlib.closing(sqlite3.connect(f'file:{db}?mode=ro', uri=True)) as con:
        names = dict(con.execute('SELECT id, name FROM people'))
    return [{'id': pid, 'name': names.get(pid, pid), 'db': d, 'files': f} for pid, d, f in targets(db, files)]


def size(people):
    """Roughly how many bytes a backup of these people takes (their stored files; databases added)."""
    n = 0
    for p in people:
        with contextlib.suppress(OSError):
            if isinstance(p['db'], str):
                n += os.path.getsize(p['db'])
        for f in stored_files(p['files']):
            with contextlib.suppress(OSError):
                n += os.path.getsize(os.path.join(p['files'], f))
    return n


def check_sources(people):
    """Refuse before writing anything when a person's files folder is missing (a drive not connected)."""
    for p in people:
        if p.get('files') and not os.path.isdir(p['files']):
            raise BackupError(f"{p.get('name') or p['id']}'s files folder {p['files']} isn't there "
                              "(is its drive connected?); nothing was backed up")


class _Hashing:
    """Reads a file for tarfile while counting and hashing what passes through."""
    def __init__(self, f):
        self.f, self.h, self.n = f, hashlib.sha256(), 0

    def read(self, n=-1):
        b = self.f.read(n)
        self.h.update(b)
        self.n += len(b)
        return b


def _add(tar, rel, path, entries):
    with open(path, 'rb') as f:
        st = os.fstat(f.fileno())
        info = tarfile.TarInfo(f'{ROOT}/{rel}')
        info.size, info.mtime, info.mode = st.st_size, int(st.st_mtime), 0o600
        h = _Hashing(f)
        tar.addfile(info, h)
    entries[rel] = {'size': info.size, 'sha256': h.h.hexdigest()}


def _snapshot(src, dst, lock=None):
    """A consistent copy of a database at dst. src is a path, or an open connection used under `lock`."""
    out = sqlite3.connect(dst)
    try:
        if isinstance(src, str):
            with contextlib.closing(sqlite3.connect(src)) as con:
                con.backup(out)
        else:
            with lock or contextlib.nullcontext():
                src.backup(out)
    finally:
        out.close()


def write(out, people, progress=None):
    """Write a backup of `people` ([{id, name, db, files, lock?}], main first) to the binary file `out`,
    which may be a stream (a pipe or a web response). Returns the manifest."""
    check_sources(people)
    entries, tmp = {}, tempfile.mkdtemp(prefix='healthdash-backup-')
    try:
        with tarfile.open(fileobj=out, mode='w|', format=tarfile.PAX_FORMAT) as tar:
            for p in people:
                base = 'main' if p['id'] == 'main' else f"people/{p['id']}"
                snap = os.path.join(tmp, 'health.db')
                _snapshot(p['db'], snap, p.get('lock'))
                _add(tar, f'{base}/health.db', snap, entries)
                os.remove(snap)
                for name in stored_files(p['files']):
                    try:
                        _add(tar, f'{base}/files/{name}', os.path.join(p['files'], name), entries)
                    except FileNotFoundError:
                        continue        # deleted on the dashboard while the backup ran
                    if progress:
                        progress(len(entries))
            manifest = {'format': FORMAT, 'program': 'healthdash', 'version': __version__, 'created': time.strftime('%Y-%m-%dT%H:%M:%S%z'),
                        'people': [{'id': p['id'], 'name': p.get('name') or p['id']} for p in people],
                        'files': entries}
            data = json.dumps(manifest, indent=1, sort_keys=True).encode()
            info = tarfile.TarInfo(f'{ROOT}/manifest.json')
            info.size, info.mtime, info.mode = len(data), int(time.time()), 0o600
            import io
            tar.addfile(info, io.BytesIO(data))
        return manifest
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _where(name):
    """What a member of the tar is: 'manifest', or (person id, relative path in the backup, file name
    or None for the database). Anything else (another folder, '..', links) is refused."""
    if not name.startswith(ROOT + '/'):
        raise BackupError(f'not a healthdash backup (it has {name!r})')
    rel = name[len(ROOT) + 1:]
    if rel == 'manifest.json':
        return 'manifest'
    parts = rel.split('/')
    if parts[0] == 'main':
        pid, rest = 'main', parts[1:]
    elif parts[0] == 'people' and len(parts) >= 3 and PID_RE.match(parts[1]) and parts[1] != 'main':
        pid, rest = parts[1], parts[2:]
    else:
        raise BackupError(f'unexpected entry in the backup: {name!r}')
    if rest == ['health.db']:
        return pid, rel, None
    if len(rest) == 2 and rest[0] == 'files' and _file_ok(rest[1]):
        return pid, rel, rest[1]
    raise BackupError(f'unexpected entry in the backup: {name!r}')


def read(archive, dest=None):
    """Read a backup (a path, or a binary stream such as stdin) and check every file in it against
    its manifest, and every database with SQLite's integrity check. With `dest`, also unpack it as
    dest/<person id>/health.db and dest/<person id>/files/<name>. Returns a summary:
    {created, people: [{id, name, files, bytes, documents}], files, bytes}. BackupError if anything is off."""
    seen, manifest = {}, None
    work = dest or tempfile.mkdtemp(prefix='healthdash-check-')
    try:
        try:
            tar = tarfile.open(archive, mode='r|*') if isinstance(archive, str) else \
                tarfile.open(fileobj=archive, mode='r|*')
        except (tarfile.TarError, OSError) as e:
            raise BackupError(f"can't read the backup: {e}") from e
        try:
            with tar:
                for m in tar:
                    if m.isdir():
                        continue
                    if not m.isfile():
                        raise BackupError(f'unexpected entry in the backup (not a plain file): {m.name!r}')
                    what = _where(m.name)
                    f = tar.extractfile(m)
                    if what == 'manifest':
                        if m.size > MANIFEST_MAX:
                            raise BackupError('the backup list is too big')
                        try:
                            manifest = json.loads(f.read())
                        except ValueError as e:
                            raise BackupError('the backup list is damaged') from e
                        continue
                    if manifest is not None:
                        raise BackupError('the backup has files after its list')
                    pid, rel, name = what
                    if rel in seen:
                        raise BackupError(f'the backup has {rel} twice')
                    keep = dest is not None or name is None     # databases are always checked
                    path = os.path.join(work, pid, 'health.db' if name is None else os.path.join('files', name))
                    h, n = hashlib.sha256(), 0
                    if keep:
                        os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
                    with open(path, 'xb') if keep else contextlib.nullcontext() as out:
                        os.chmod(path, 0o600) if keep else None
                        while True:
                            b = f.read(1024 * 1024)
                            if not b:
                                break
                            h.update(b)
                            n += len(b)
                            if keep:
                                out.write(b)
                    seen[rel] = {'size': n, 'sha256': h.hexdigest()}
        except (tarfile.TarError, EOFError, OSError) as e:
            raise BackupError(f'the backup is damaged or cut off: {e}') from e
        if manifest is None:
            raise BackupError('the backup is incomplete (it has no list of its files at the end); '
                              'it was probably cut off while it was made or copied')
        if not isinstance(manifest, dict) or manifest.get('program') != 'healthdash' \
                or not isinstance(manifest.get('files'), dict) or not isinstance(manifest.get('people'), list):
            raise BackupError('the backup list is not one healthdash wrote')
        if not isinstance(manifest.get('format'), int) or manifest['format'] > FORMAT:
            raise BackupError('this backup was made by a newer version of healthdash; update this one first')
        want = manifest['files']
        missing = sorted(set(want) - set(seen))
        extra = sorted(set(seen) - set(want))
        bad = sorted(k for k in set(want) & set(seen) if want[k] != seen[k])
        if missing or extra or bad:
            parts = [f'{len(missing)} missing'] if missing else []
            parts += [f'{len(bad)} changed or damaged'] if bad else []
            parts += [f'{len(extra)} not on its list'] if extra else []
            first = (missing + bad + extra)[0]
            raise BackupError(f"the backup doesn't match its list: {', '.join(parts)} (for example {first})")
        if 'main/health.db' not in seen:
            raise BackupError('the backup has no main database')
        names = {p.get('id'): p.get('name') for p in manifest['people'] if isinstance(p, dict)}
        people = []
        for pid in sorted({k.split('/')[0] if k.startswith('main/') else k.split('/')[1] for k in seen},
                          key=lambda x: (x != 'main', x)):
            base = 'main' if pid == 'main' else f'people/{pid}'
            if f'{base}/health.db' not in seen:
                raise BackupError(f'the backup has files for {pid} but no database')
            dbp = os.path.join(work, pid, 'health.db')
            try:
                with contextlib.closing(sqlite3.connect(f'file:{dbp}?mode=ro', uri=True)) as con:
                    ok = con.execute('PRAGMA integrity_check').fetchone()[0]
                    docs = con.execute('SELECT COUNT(*) FROM documents').fetchone()[0]
            except sqlite3.Error as e:
                raise BackupError(f"{pid}'s database in the backup can't be read: {e}") from e
            if ok != 'ok':
                raise BackupError(f"{pid}'s database in the backup is damaged: {ok}")
            mine = [v for k, v in seen.items() if k.startswith(base + '/files/')]
            people.append({'id': pid, 'name': names.get(pid) or pid, 'files': len(mine),
                           'bytes': sum(v['size'] for v in mine), 'documents': docs})
        version = manifest.get('version') if isinstance(manifest.get('version'), str) else None
        return {'created': manifest.get('created'), 'version': version, 'people': people, 'files': sum(p['files'] for p in people),
                'bytes': sum(v['size'] for v in seen.values())}
    finally:
        if dest is None:
            shutil.rmtree(work, ignore_errors=True)


def _vkey(v):
    """'1.2.10' -> (1, 2, 10), for comparing versions; None if it isn't one."""
    try:
        return tuple(int(x) for x in v.split('.'))
    except (AttributeError, ValueError):
        return None


def newer_than_me(version):
    """Was a backup made by a newer healthdash than this one?"""
    theirs, mine = _vkey(version), _vkey(__version__)
    return bool(theirs and mine and theirs > mine)


def human(n):
    for unit in ('bytes', 'KB', 'MB', 'GB'):
        if n < 1024 or unit == 'GB':
            return f'{n:.0f} {unit}' if unit == 'bytes' else f'{n:.1f} {unit}'
        n /= 1024


def describe(info):
    """Lines saying what a backup holds."""
    made = f" by healthdash {info['version']}" if info.get('version') else ''
    out = [f"Backup made {info['created'] or '(date unknown)'}{made}: {info['files']} files, {human(info['bytes'])} in all."]
    for p in info['people']:
        out.append(f"  {p['name']} ({p['id']}): {p['documents']} documents, {p['files']} stored files ({human(p['bytes'])})")
    return out


def _has_data(db, files, state):
    """Does the dashboard at `db` hold anything worth asking about (records, documents, accounts, people)?"""
    if os.path.isdir(os.path.join(state, 'people')) and os.listdir(os.path.join(state, 'people')):
        return True
    if stored_files(files):
        return True
    if not os.path.isfile(db):
        return False
    try:
        with contextlib.closing(sqlite3.connect(f'file:{db}?mode=ro', uri=True)) as con:
            tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            return any(con.execute(f'SELECT 1 FROM {t} LIMIT 1').fetchone()
                       for t in ['documents', 'users', *KINDS] if t in tables)
    except sqlite3.Error:
        return True     # can't tell: ask


def restore(archive, db, files, yes=False, ask=input, check=False, out=print):
    """Put a backup back as the dashboard at `db` (main files in `files`; other people under the
    database's folder). With check=True only read and check it. Asks before replacing a dashboard
    that has data (unless yes=True); what was there is moved aside, not deleted. Returns 0 or 1."""
    if archive != '-' and not os.path.isfile(archive):
        raise BackupError(f'no backup file at {archive}')
    src = sys.stdin.buffer if archive == '-' else archive
    if check:
        info = read(src)
        for line in describe(info):
            out(line)
        out('The backup is complete and every file in it checks out.')
        if newer_than_me(info.get('version')):
            out(f"It was made by a newer healthdash ({info['version']}) than this one ({__version__}): "
                'update this copy before restoring it.')
        return 0
    db, files = os.path.abspath(db), os.path.abspath(files)
    state = os.path.dirname(db)
    os.makedirs(state, mode=0o700, exist_ok=True)
    stamp = time.strftime('%Y%m%d-%H%M%S')
    stage = os.path.join(state, f'.restore-{stamp}')
    try:
        out('Reading and checking the backup...')
        info = read(src, stage)
        for line in describe(info):
            out(line)
        if newer_than_me(info.get('version')):
            raise BackupError(f"This backup was made by healthdash {info['version']}, newer than this copy "
                              f"({__version__}), and this copy may not be able to read it. Update healthdash "
                              'first (docs/UPDATING.md), then restore. Nothing was changed.')
        if _has_data(db, files, state):
            out(f'The dashboard at {state} already has records. They will be moved to '
                f'{os.path.join(state, "before-restore-" + stamp)} (not deleted).')
            if not yes and ask('Type RESTORE to replace them with the backup: ').strip() != 'RESTORE':
                out('nothing changed')
                return 1
        aside = os.path.join(state, f'before-restore-{stamp}')
        for name, path in (('health.db', db), ('health.db-wal', db + '-wal'), ('health.db-shm', db + '-shm'),
                           ('files', files), ('people', os.path.join(state, 'people'))):
            if os.path.lexists(path) and not (name == 'files' and os.path.isdir(path) and not os.listdir(path)):
                os.makedirs(aside, mode=0o700, exist_ok=True)
                shutil.move(path, os.path.join(aside, name))
        os.makedirs(files, mode=0o700, exist_ok=True)
        for p in info['people']:
            here = os.path.join(stage, p['id'])
            if p['id'] == 'main':
                os.replace(os.path.join(here, 'health.db'), db)
                fdir = files
            else:
                pdir = os.path.join(state, 'people', p['id'])
                os.makedirs(pdir, mode=0o700, exist_ok=True)
                os.replace(os.path.join(here, 'health.db'), os.path.join(pdir, 'health.db'))
                fdir = os.path.join(pdir, 'files')
                os.makedirs(fdir, mode=0o700, exist_ok=True)
            got = os.path.join(here, 'files')
            for name in (os.listdir(got) if os.path.isdir(got) else []):
                shutil.move(os.path.join(got, name), os.path.join(fdir, name))
        with contextlib.closing(sqlite3.connect(db)) as con:
            had = None
            with contextlib.suppress(sqlite3.Error):
                row = con.execute("SELECT value FROM setting WHERE key='files_folder'").fetchone()
                had = row[0] if row and row[0] else None
                con.execute("DELETE FROM setting WHERE key IN ('files_folder', 'backup_folder')")
                con.commit()
        out(f'Restored into {state}.' + (f' Before: {aside}' if os.path.isdir(aside) else ''))
        if had:
            out(f'On the old computer the files were kept in {had}. They are in the data folder now; to '
                'keep them elsewhere again, use Settings -> Where records are kept.')
        out('Start the dashboard again.')
        return 0
    finally:
        shutil.rmtree(stage, ignore_errors=True)


def backup_cli(db, files, out_path=None, out=print):
    """`healthdash backup`: write a backup file of the dashboard at `db` and check it."""
    people = sources(db, files)
    if not out_path or os.path.isdir(out_path):
        out_path = os.path.join(out_path or '.', f"healthdash-backup-{time.strftime('%Y%m%d-%H%M')}.tar")
    if os.path.exists(out_path):
        raise BackupError(f'{out_path} already exists')
    out(f"Backing up {', '.join(p['name'] for p in people)} (about {human(size(people))})...")
    tmp = out_path + '.part'
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, 'wb') as f:
            write(f, people)
        info = read(tmp)
    except BaseException:
        with contextlib.suppress(OSError):
            os.remove(tmp)
        raise
    os.replace(tmp, out_path)
    for line in describe(info):
        out(line)
    out(f'Saved and checked: {out_path}')
    out('It is not encrypted: keep it on a disk only you can get at, and keep one copy away from this computer.')
    return 0
