"""One-file backups and restoring them (on this or a new computer). Made-up data only."""

import io
import json
import os
import sqlite3
import tarfile
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from unittest import mock

import healthdash
from healthdash import auth as authmod
from healthdash import backup
from healthdash.auth import Auth
from healthdash.people import People
from healthdash.server import make_handler
from healthdash.store import Store


def make_dashboard(d, files_folder=None):
    """A dashboard in folder d: Jane (main) with a lab and a file, Sam with a condition and a file."""
    files = os.path.join(d, 'files')
    os.makedirs(files, exist_ok=True)
    st = Store(os.path.join(d, 'health.db'))
    Auth(st).add_user('ann', 'password1')
    st.upsert_documents([{'id': 'd1', 'path': 'x.pdf', 'title': 'Ankle x-ray', 'text': 'fibula', 'needs_review': False}])
    st.upsert_imported('labs', [{'id': 'l1', 'date': '2020-01-01', 'analyte': 'WBC', 'value': '5', 'docs': ['d1']}])
    with open(os.path.join(files, 'd1.pdf'), 'wb') as f:
        f.write(b'%PDF-1.4 made up')
    with open(os.path.join(files, 'half.pdf.tmp'), 'wb') as f:
        f.write(b'still being written')
    ppl = People(st, files, None, state_dir=d, main_name='Jane')
    ppl.add('Sam')
    ppl.get('sam').store.upsert_imported('conditions', [{'id': 'c1', 'name': 'Asthma'}])
    with open(os.path.join(d, 'people', 'sam', 'files', 'p1.html'), 'w') as f:
        f.write('<p>made up</p>')
    if files_folder:
        st.set_setting('files_folder', files_folder)
    return st, ppl, files


class BackupTests(unittest.TestCase):
    def setUp(self):
        self.p = mock.patch.object(authmod, 'ITERATIONS', 1000)
        self.p.start()
        self.tmp = tempfile.TemporaryDirectory()
        self.old = os.path.join(self.tmp.name, 'old')
        st, ppl, self.files = make_dashboard(self.old)
        ppl.close(); st.close()
        self.out = []

    def tearDown(self):
        self.p.stop()
        self.tmp.cleanup()

    def make(self):
        path = os.path.join(self.tmp.name, 'b.tar')
        backup.backup_cli(os.path.join(self.old, 'health.db'), self.files, path, out=self.out.append)
        return path

    def test_round_trip_to_a_new_computer(self):
        path = self.make()
        self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
        info = backup.read(path)
        self.assertEqual([(p['id'], p['name'], p['files']) for p in info['people']],
                         [('main', 'Jane', 1), ('sam', 'Sam', 1)])
        with tarfile.open(path) as t:
            self.assertFalse(any(n.endswith('.tmp') for n in t.getnames()))   # half-written files are left out
            self.assertEqual(t.getnames()[-1], 'healthdash-backup/manifest.json')

        new = os.path.join(self.tmp.name, 'new')
        nfiles = os.path.join(new, 'files')
        self.assertEqual(backup.restore(path, os.path.join(new, 'health.db'), nfiles, ask=lambda _: 'x', out=self.out.append), 0)
        st = Store(os.path.join(new, 'health.db'))
        self.assertEqual([r['analyte'] for r in st.list('labs')], ['WBC'])
        self.assertTrue(Auth(st).login('ann', 'password1'))
        with open(os.path.join(nfiles, 'd1.pdf'), 'rb') as f:
            self.assertEqual(f.read(), b'%PDF-1.4 made up')
        ppl = People(st, nfiles, None, state_dir=new)
        self.assertEqual([c['name'] for c in ppl.get('sam').store.list('conditions')], ['Asthma'])
        self.assertTrue(os.path.isfile(os.path.join(new, 'people', 'sam', 'files', 'p1.html')))
        ppl.close(); st.close()
        self.assertFalse([n for n in os.listdir(new) if n.startswith('.restore-')])   # staging cleaned up

    def test_check_only_changes_nothing(self):
        path = self.make()
        self.assertEqual(backup.restore(path, '', '', check=True, out=self.out.append), 0)
        self.assertIn('checks out', self.out[-1])

    def test_restore_over_data_asks_and_keeps_the_old(self):
        path = self.make()
        db = os.path.join(self.old, 'health.db')
        st = Store(db)
        st.upsert_imported('labs', [{'id': 'l2', 'date': '2021-01-01', 'analyte': 'Hgb', 'value': '13'}])
        st.close()
        self.assertEqual(backup.restore(path, db, self.files, ask=lambda _: 'no', out=self.out.append), 1)
        st = Store(db)
        self.assertEqual(len(st.list('labs')), 2)       # nothing changed
        st.close()
        self.assertEqual(backup.restore(path, db, self.files, ask=lambda _: 'RESTORE', out=self.out.append), 0)
        st = Store(db)
        self.assertEqual([r['analyte'] for r in st.list('labs')], ['WBC'])
        st.close()
        aside = [n for n in os.listdir(self.old) if n.startswith('before-restore-')]
        self.assertEqual(len(aside), 1)
        old = sqlite3.connect(os.path.join(self.old, aside[0], 'health.db'))
        self.assertEqual(old.execute('SELECT COUNT(*) FROM labs').fetchone()[0], 2)   # moved, not deleted
        old.close()
        self.assertTrue(os.path.isfile(os.path.join(self.old, aside[0], 'people', 'sam', 'health.db')))

    def test_a_chosen_files_folder_is_backed_up_and_forgotten_on_restore(self):
        folder = os.path.join(self.tmp.name, 'records')
        store = os.path.join(folder, '.healthdash-store')
        os.makedirs(os.path.join(store, 'main')); os.makedirs(os.path.join(store, 'sam'))
        os.replace(os.path.join(self.files, 'd1.pdf'), os.path.join(store, 'main', 'd1.pdf'))
        os.replace(os.path.join(self.old, 'people', 'sam', 'files', 'p1.html'), os.path.join(store, 'sam', 'p1.html'))
        st = Store(os.path.join(self.old, 'health.db')); st.set_setting('files_folder', folder); st.close()
        path = self.make()
        new = os.path.join(self.tmp.name, 'new')
        backup.restore(path, os.path.join(new, 'health.db'), os.path.join(new, 'files'), out=self.out.append)
        self.assertTrue(os.path.isfile(os.path.join(new, 'files', 'd1.pdf')))
        self.assertTrue(os.path.isfile(os.path.join(new, 'people', 'sam', 'files', 'p1.html')))
        st = Store(os.path.join(new, 'health.db'))
        self.assertIsNone(st.get_setting('files_folder'))
        st.close()
        self.assertTrue(any(folder in line for line in self.out))

    def test_a_missing_files_drive_stops_the_backup(self):
        st = Store(os.path.join(self.old, 'health.db'))
        st.set_setting('files_folder', os.path.join(self.tmp.name, 'unplugged'))
        st.close()
        with self.assertRaises(backup.BackupError):
            self.make()
        self.assertFalse(os.path.exists(os.path.join(self.tmp.name, 'b.tar.part')))

    def test_damaged_cut_off_or_foreign_backups_are_refused(self):
        path = self.make()
        with open(path, 'rb') as f:
            data = f.read()
        i = data.index(b'%PDF-1.4 made up')
        for bad in (data[:i] + b'X' + data[i + 1:],      # a changed byte
                    data[:len(data) // 2]):               # cut off
            with self.subTest(len=len(bad)), self.assertRaises(backup.BackupError):
                backup.read(io.BytesIO(bad))
        for name in ('healthdash-backup/main/files/../../evil', 'healthdash-backup/people/sam/x', 'other/health.db',
                     'healthdash-backup/main/files/.hidden'):
            buf = io.BytesIO()
            with tarfile.open(fileobj=buf, mode='w') as t:
                ti = tarfile.TarInfo(name); ti.size = 1
                t.addfile(ti, io.BytesIO(b'x'))
            with self.subTest(name=name), self.assertRaises(backup.BackupError):
                backup.read(io.BytesIO(buf.getvalue()))
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode='w') as t:          # a link instead of a file
            ti = tarfile.TarInfo('healthdash-backup/main/health.db'); ti.type = tarfile.SYMTYPE; ti.linkname = '/etc/passwd'
            t.addfile(ti)
        with self.assertRaises(backup.BackupError):
            backup.read(io.BytesIO(buf.getvalue()))
        new = os.path.join(self.tmp.name, 'new')
        with open(os.path.join(self.tmp.name, 'cut.tar'), 'wb') as f:
            f.write(data[:len(data) // 2])
        with self.assertRaises(backup.BackupError):
            backup.restore(os.path.join(self.tmp.name, 'cut.tar'), os.path.join(new, 'health.db'),
                           os.path.join(new, 'files'), out=self.out.append)
        self.assertFalse(os.path.exists(os.path.join(new, 'health.db')))    # nothing put in place

    def test_a_backup_says_which_version_made_it_and_a_newer_one_is_refused(self):
        path = self.make()
        self.assertEqual(backup.read(path)['version'], healthdash.__version__)
        self.assertIn(f'by healthdash {healthdash.__version__}', backup.describe(backup.read(path))[0])
        new = os.path.join(self.tmp.name, 'new')
        with mock.patch.object(backup, '__version__', '0.9.0'):
            self.assertEqual(backup.restore(path, '', '', check=True, out=self.out.append), 0)
            self.assertIn('newer healthdash', self.out[-1])
            with self.assertRaises(backup.BackupError) as e:
                backup.restore(path, os.path.join(new, 'health.db'), os.path.join(new, 'files'), out=self.out.append)
            self.assertIn('Update healthdash', str(e.exception))
        self.assertFalse(os.path.exists(os.path.join(new, 'health.db')))
        for older in ('1.0', '0.0.1', None, 'dev'):
            self.assertFalse(backup.newer_than_me(older))
        self.assertTrue(backup.newer_than_me('99.0.0'))


class BackupServerTests(unittest.TestCase):
    def setUp(self):
        self.p = mock.patch.object(authmod, 'ITERATIONS', 1000)
        self.p.start()
        self.tmp = tempfile.TemporaryDirectory()
        self.st, self.ppl, files = make_dashboard(self.tmp.name)
        self.auth = Auth(self.st)
        self.auth.set_required(False)
        self.httpd = ThreadingHTTPServer(('127.0.0.1', 0), make_handler(self.st, files, set(), 'Our Health', None,
                                                                         self.auth, self.ppl))
        self.url = f'http://127.0.0.1:{self.httpd.server_address[1]}'
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def tearDown(self):
        self.httpd.shutdown(); self.httpd.server_close()
        self.ppl.close(); self.st.close()
        self.p.stop(); self.tmp.cleanup()

    def test_download_from_the_page_is_a_complete_backup(self):
        with urllib.request.urlopen(self.url + '/api/backup/info') as r:
            self.assertIsNone(json.load(r)['last'])
        with urllib.request.urlopen(self.url + '/api/backup/all') as r:
            self.assertIn('attachment; filename="healthdash-backup-Our-Health-', r.headers['Content-Disposition'])
            data = r.read()
        info = backup.read(io.BytesIO(data))
        self.assertEqual([p['id'] for p in info['people']], ['main', 'sam'])
        self.assertTrue(self.st.get_setting('last_backup'))

    def test_the_page_and_the_command_line_show_the_version(self):
        with urllib.request.urlopen(self.url + '/') as r:
            self.assertIn(f'version {healthdash.__version__}'.encode(), r.read())
        with urllib.request.urlopen(self.url + '/api/backup/info') as r:
            self.assertEqual(json.load(r)['version'], healthdash.__version__)
        from healthdash.__main__ import main
        with mock.patch('sys.stdout', new_callable=io.StringIO) as so, self.assertRaises(SystemExit):
            main(['--version'])
        self.assertEqual(so.getvalue().strip(), f'healthdash {healthdash.__version__}')

    def test_needs_sign_in_when_it_is_on(self):
        self.auth.set_required(True)
        with self.assertRaises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(self.url + '/api/backup/all')
        with e.exception:
            self.assertEqual(e.exception.code, 401)


if __name__ == '__main__':
    unittest.main()
