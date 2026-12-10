"""The Settings window: sections shown, automatic backups, where things are kept. Made-up data only."""

import json
import os
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from http.server import ThreadingHTTPServer
from unittest import mock

from healthdash import auth as authmod
from healthdash import backup
from healthdash.auth import Auth
from healthdash.autobackup import AutoBackup
from healthdash.server import make_handler
from healthdash.store import ValidationError
from tests.test_backup import make_dashboard


class AutoBackupTests(unittest.TestCase):
    def setUp(self):
        self.p = mock.patch.object(authmod, 'ITERATIONS', 1000)
        self.p.start()
        self.tmp = tempfile.TemporaryDirectory()
        self.st, self.ppl, self.files = make_dashboard(self.tmp.name)
        self.ab = AutoBackup(self.ppl, start=False)

    def tearDown(self):
        self.ppl.close(); self.st.close()
        self.p.stop(); self.tmp.cleanup()

    def test_off_by_default_and_never_due(self):
        s = self.ab.settings()
        self.assertEqual((s['every'], s['keep'], s['folder'], s['next']), ('off', 5, '', None))
        self.assertEqual(s['default_folder'], os.path.join(self.tmp.name, 'backups'))
        self.assertFalse(self.ab.due())

    def test_a_backup_is_made_checked_and_only_the_newest_kept(self):
        self.ab.update({'every': 'daily', 'keep': 2})
        self.assertTrue(self.ab.due())                  # never made one yet
        made = []
        for i in range(3):
            with mock.patch('healthdash.autobackup.time.strftime', return_value=f'20260101-00000{i}'):
                made.append(self.ab.run())
        self.assertTrue(all(made))
        kept = [k['name'] for k in self.ab.kept()]
        self.assertEqual(kept, ['healthdash-backup-20260101-000002.tar', 'healthdash-backup-20260101-000001.tar'])
        self.assertFalse(os.path.exists(made[0]))
        info = backup.read(made[-1])
        self.assertEqual([p['id'] for p in info['people']], ['main', 'sam'])
        self.assertEqual(os.stat(made[-1]).st_mode & 0o777, 0o600)
        self.assertEqual(self.ab.status['state'], 'done')
        self.assertFalse(self.ab.due())                 # made just now
        self.st.set_setting('last_auto_backup', (datetime.now() - timedelta(days=2)).isoformat(timespec='minutes'))
        self.assertTrue(self.ab.due())

    def test_settings_are_checked(self):
        for bad in ({'every': 'hourly'}, {'keep': 0}, {'keep': 99}, {'keep': 'x'}, {'folder': 'relative/path'},
                    {'folder': os.path.join(self.tmp.name, 'not-made')}, {'folder': '/etc'},
                    {'folder': self.files}):
            with self.subTest(bad=bad), self.assertRaises(ValidationError):
                self.ab.update(bad)
        usb = os.path.join(self.tmp.name, 'usb')
        os.mkdir(usb)
        self.assertEqual(self.ab.update({'folder': usb})['folder'], os.path.realpath(usb))
        self.assertTrue(self.ab.run().startswith(os.path.realpath(usb)))
        self.assertEqual(self.ab.update({'folder': ''})['folder'], '')

    def test_an_unplugged_folder_is_an_error_not_a_crash(self):
        usb = os.path.join(self.tmp.name, 'usb')
        os.mkdir(usb)
        self.ab.update({'folder': usb})
        os.rmdir(usb)
        self.assertIsNone(self.ab.run())
        self.assertEqual(self.ab.status['state'], 'error')
        self.assertIn("isn't there", self.ab.status['error'])
        self.assertFalse(os.path.exists(usb))           # not made again on the main disk

    def test_only_its_own_backups_can_be_downloaded(self):
        made = self.ab.run()
        self.assertEqual(self.ab.path_of(os.path.basename(made)), made)
        for name in ('../health.db', 'health.db', '', 'healthdash-backup-20260101-000000.tar.part', None):
            self.assertIsNone(self.ab.path_of(name))

    def test_restore_forgets_the_backup_folder(self):
        usb = os.path.join(self.tmp.name, 'usb')
        os.mkdir(usb)
        self.ab.update({'folder': usb})
        made = self.ab.run()
        new = os.path.join(self.tmp.name, 'new')
        backup.restore(made, os.path.join(new, 'health.db'), os.path.join(new, 'files'), out=lambda *_: None)
        from healthdash.store import Store
        st = Store(os.path.join(new, 'health.db'))
        self.assertIsNone(st.get_setting('backup_folder'))
        st.close()


class SettingsServerTests(unittest.TestCase):
    def setUp(self):
        self.p = mock.patch.object(authmod, 'ITERATIONS', 1000)
        self.p.start()
        self.tmp = tempfile.TemporaryDirectory()
        self.st, self.ppl, files = make_dashboard(self.tmp.name)
        self.ab = AutoBackup(self.ppl, start=False)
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

    def call(self, path, method='GET', body=None):
        req = urllib.request.Request(self.url + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                     headers={'Content-Type': 'application/json'})
        with urllib.request.urlopen(req) as r:
            return json.load(r)

    def test_sections_can_be_hidden_but_not_the_timeline_or_review(self):
        s = self.call('/api/settings')
        self.assertEqual(s['hidden_tabs'], [])
        self.assertEqual(s['data']['database'], os.path.join(self.tmp.name, 'health.db'))
        s = self.call('/api/settings', 'PUT', {'hidden_tabs': ['vaccines', 'timeline', 'readings', 'review']})
        self.assertEqual(s['hidden_tabs'], ['readings', 'vaccines'])
        for bad in ({'hidden_tabs': 'vaccines'}, {'hidden_tabs': ['<script>']}, {'backup': {'every': 'hourly'}}):
            with self.subTest(bad=bad), self.assertRaises(urllib.error.HTTPError) as e:
                self.call('/api/settings', 'PUT', bad)
            with e.exception:
                self.assertEqual(e.exception.code, 400)

    def test_backups_from_the_settings_window(self):
        s = self.call('/api/settings', 'PUT', {'backup': {'every': 'weekly', 'keep': 3}})
        self.assertEqual((s['backup']['every'], s['backup']['keep']), ('weekly', 3))
        self.assertIsNone(s['backup']['last_auto'])
        self.assertGreater(s['backup']['bytes'], 0)
        self.call('/api/settings/backup-now', 'POST', {})
        for _ in range(100):
            s = self.call('/api/settings')
            if s['backup']['status']['state'] in ('done', 'error'):
                break
            time.sleep(0.05)
        self.assertEqual(s['backup']['status']['state'], 'done', s['backup']['status'])
        self.assertTrue(s['backup']['last_auto'])
        name = s['backup']['kept'][0]['name']
        with urllib.request.urlopen(f'{self.url}/api/settings/backups/{name}') as r:
            self.assertIn(name, r.headers['Content-Disposition'])
            import io
            self.assertEqual(len(backup.read(io.BytesIO(r.read()))['people']), 2)
        for bad in ('..%2Fhealth.db', 'health.db'):
            with self.subTest(bad=bad), self.assertRaises(urllib.error.HTTPError) as e:
                urllib.request.urlopen(f'{self.url}/api/settings/backups/{bad}')
            with e.exception:
                self.assertEqual(e.exception.code, 404)

    def test_needs_sign_in_when_it_is_on(self):
        self.auth.set_required(True)
        for path in ('/api/settings', '/api/settings/backups/healthdash-backup-20260101-000000.tar'):
            with self.subTest(path=path), self.assertRaises(urllib.error.HTTPError) as e:
                urllib.request.urlopen(self.url + path)
            with e.exception:
                self.assertEqual(e.exception.code, 401)

    def test_the_page_has_the_settings_button(self):
        with urllib.request.urlopen(self.url + '/') as r:
            page = r.read().decode()
        self.assertIn('id="settings"', page)
        self.assertIn('class="skip"', page)


if __name__ == '__main__':
    unittest.main()
