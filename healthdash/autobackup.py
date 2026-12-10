"""Automatic backups made by the dashboard itself, on a schedule set in Settings.

Each one is the same one-file backup as Settings -> Download a backup (backup.py), written to a folder
on the server (the data folder's `backups/` unless another is chosen), checked once written, and
only the newest few are kept. A thread looks every few minutes whether one is due; "Back up now"
makes one at once. Settings (in the main person's database):

    backup_every    off | daily | weekly | monthly     (default off)
    backup_keep     how many to keep, 1-50              (default 5)
    backup_folder   the folder; empty = <data folder>/backups
    last_auto_backup  when the last one was made (ISO time)
"""

import contextlib
import os
import re
import threading
import time
from datetime import datetime, timedelta

from . import backup
from .store import ValidationError

EVERY = {'off': None, 'daily': timedelta(days=1), 'weekly': timedelta(days=7), 'monthly': timedelta(days=30)}
NAME_RE = re.compile(r'^healthdash-backup-\d{8}-\d{6}\.tar$')
DEFAULT_KEEP = 5
CHECK_EVERY = 600          # seconds between looks at whether one is due


def people_sources(people):
    """The backup.write() list for a running dashboard's People."""
    return [{'id': p.id, 'name': p.name, 'db': p.store.db, 'lock': p.store.lock, 'files': p.files_dir}
            for p in people.by_id.values()]


class AutoBackup:
    def __init__(self, people, start=True):
        self.people = people
        self.home = people.home
        self.default = os.path.join(people.state or '.', 'backups')
        self.status = {'state': 'idle'}
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._closed = False
        people.autobackup = self
        if start:
            threading.Thread(target=self._loop, daemon=True, name='auto-backup').start()

    # ---- settings ------------------------------------------------------------------

    def every(self):
        v = self.home.get_setting('backup_every') or 'off'
        return v if v in EVERY else 'off'

    def keep(self):
        try:
            return min(50, max(1, int(self.home.get_setting('backup_keep') or DEFAULT_KEEP)))
        except ValueError:
            return DEFAULT_KEEP

    def folder(self):
        return self.home.get_setting('backup_folder') or self.default

    def settings(self):
        last = self.home.get_setting('last_auto_backup')
        return {'every': self.every(), 'keep': self.keep(), 'folder': self.home.get_setting('backup_folder') or '',
                'default_folder': self.default, 'available': os.path.isdir(self.folder()) or not self.home.get_setting('backup_folder'),
                'last_auto': last, 'next': self._next(last), 'status': dict(self.status), 'kept': self.kept()}

    def update(self, body):
        """Change any of every / keep / folder (body is the PUT from Settings)."""
        from .storage import StorageError, check_folder
        if 'every' in body:
            if body['every'] not in EVERY:
                raise ValidationError('how often must be off, daily, weekly or monthly')
            self.home.set_setting('backup_every', body['every'])
        if 'keep' in body:
            try:
                keep = int(body['keep'])
            except (TypeError, ValueError):
                keep = 0
            if not 1 <= keep <= 50:
                raise ValidationError('keep between 1 and 50 backups')
            self.home.set_setting('backup_keep', str(keep))
        if 'folder' in body:
            folder = (body['folder'] or '').strip()
            if folder:
                try:
                    folder = check_folder(folder)
                except StorageError as e:
                    raise ValidationError(str(e)) from None
                for p in self.people.by_id.values():
                    cur = os.path.realpath(p.files_dir)
                    if folder == cur or folder.startswith(cur + os.sep):
                        raise ValidationError("choose a folder outside the records' own files folder")
            self.home.set_setting('backup_folder', folder)
        if self.every() != 'off':
            self._wake.set()
        return self.settings()

    # ---- the backups ---------------------------------------------------------------

    def kept(self):
        """The backups in the folder, newest first: [{name, bytes, made}]."""
        d = self.folder()
        try:
            names = [n for n in os.listdir(d) if NAME_RE.match(n)]
        except OSError:
            return []
        out = []
        for n in sorted(names, reverse=True):
            with contextlib.suppress(OSError):
                st = os.stat(os.path.join(d, n))
                out.append({'name': n, 'bytes': st.st_size,
                            'made': datetime.fromtimestamp(st.st_mtime).isoformat(timespec='minutes')})
        return out

    def path_of(self, name):
        """The full path of a kept backup, or None (only our own file names, only in the folder)."""
        if not NAME_RE.match(name or ''):
            return None
        p = os.path.join(self.folder(), name)
        return p if os.path.isfile(p) else None

    def _next(self, last):
        step = EVERY[self.every()]
        if not step:
            return None
        if not last:
            return datetime.now().isoformat(timespec='minutes')
        try:
            return (datetime.fromisoformat(last) + step).isoformat(timespec='minutes')
        except ValueError:
            return datetime.now().isoformat(timespec='minutes')

    def due(self):
        nxt = self._next(self.home.get_setting('last_auto_backup'))
        return bool(nxt) and datetime.fromisoformat(nxt) <= datetime.now()

    def start_now(self):
        """Back up now, in the background (see status)."""
        if self.status.get('state') == 'running':
            raise ValidationError('a backup is being made already')
        self.status = {'state': 'running', 'started': datetime.now().isoformat(timespec='seconds'), 'files': 0}
        threading.Thread(target=self.run, daemon=True, name='backup-now').start()
        return self.settings()

    def run(self):
        """Make one backup into the folder, check it, and remove the oldest beyond `keep`."""
        if not self._lock.acquire(blocking=False):
            return None
        tmp = None
        try:
            self.status = {'state': 'running', 'started': datetime.now().isoformat(timespec='seconds'), 'files': 0}
            st = getattr(self.people, 'storage', None)
            if st and st.status.get('state') == 'moving':
                raise backup.BackupError('files are being moved to another folder; the backup will be made when that is done')
            d = self.folder()
            if self.home.get_setting('backup_folder') and not os.path.isdir(d):
                raise backup.BackupError(f"the backup folder {d} isn't there (is its drive connected?)")
            os.makedirs(d, mode=0o700, exist_ok=True)
            name = f"healthdash-backup-{time.strftime('%Y%m%d-%H%M%S')}.tar"
            final = os.path.join(d, name)
            tmp = final + '.part'
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)

            def progress(n):
                self.status['files'] = n
            with os.fdopen(fd, 'wb') as f:
                backup.write(f, people_sources(self.people), progress)
            self.status['state'] = 'checking'
            info = backup.read(tmp)
            os.replace(tmp, final)
            tmp = None
            now = datetime.now().isoformat(timespec='minutes')
            self.home.set_setting('last_auto_backup', now)
            self._prune(d)
            self.status = {'state': 'done', 'name': name, 'bytes': os.path.getsize(final), 'files': info['files'], 'at': now}
            return final
        except Exception as e:  # noqa: BLE001 - shown in Settings; the schedule tries again later
            self.status = {'state': 'error', 'error': str(e), 'at': datetime.now().isoformat(timespec='minutes')}
            return None
        finally:
            if tmp:
                with contextlib.suppress(OSError):
                    os.remove(tmp)
            self._lock.release()

    def _prune(self, d):
        for old in self.kept()[self.keep():]:
            with contextlib.suppress(OSError):
                os.remove(os.path.join(d, old['name']))

    def _loop(self):
        while not self._closed:
            self._wake.wait(CHECK_EVERY)
            self._wake.clear()
            if self._closed:
                return
            with contextlib.suppress(Exception):
                if self.due() and self.status.get('state') != 'error' or \
                        (self.status.get('state') == 'error' and self.due() and self._retry_ok()):
                    self.run()

    def _retry_ok(self):
        """After a failed try, wait an hour before the next one."""
        try:
            return datetime.now() - datetime.fromisoformat(self.status.get('at')) > timedelta(hours=1)
        except (TypeError, ValueError):
            return True

    def close(self):
        self._closed = True
        self._wake.set()
