#!/usr/bin/env python3
"""SOCIALscheduler against a local mock of the real Mastodon and Bluesky APIs.

    python3 apps/socialscheduler/test_scheduler.py

The mock answers the same endpoints, with the same request shapes, that a
real instance does — /api/v1/apps, /oauth/token, /api/v2/media,
/api/v1/statuses, com.atproto.server.createSession, uploadBlob, createRecord —
and checks what it is sent: the bearer token, the alt text, the facets, the
1 MB picture cap. A post that "appears" here is one the mock accepted and can
list back. No real account is used and nothing leaves 127.0.0.1.
"""
import datetime as dt
import http.server
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ['SOCIALSCHEDULER_NO_NOTIFY'] = '1'


class Mock(http.server.BaseHTTPRequestHandler):
    statuses, records, media, blobs = [], [], {}, []
    fail_next = False

    def log_message(self, *a):
        pass

    def _json(self, code, obj, headers=None):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(b)

    def _body(self):
        return self.rfile.read(int(self.headers.get('Content-Length', 0)))

    def _form(self, raw):
        ctype = self.headers.get('Content-Type', '')
        if ctype.startswith('application/x-www-form-urlencoded'):
            return urllib.parse.parse_qs(raw.decode()), {}
        if ctype.startswith('multipart/form-data'):
            boundary = ctype.split('boundary=')[1].encode()
            fields, files = {}, {}
            for part in raw.split(b'--' + boundary):
                if b'Content-Disposition' not in part:
                    continue
                head, _, data = part.partition(b'\r\n\r\n')
                data = data[:-2]
                name = head.split(b'name="')[1].split(b'"')[0].decode()
                if b'filename=' in head:
                    files[name] = data
                else:
                    fields.setdefault(name, []).append(data.decode())
            return fields, files
        return {}, {}

    def do_GET(self):  # noqa: N802
        if self.path == '/api/v1/accounts/verify_credentials':
            assert self.headers['Authorization'] == 'Bearer MASTO-TOKEN'
            return self._json(200, {'acct': 'tester'})
        if self.path.startswith('/api/v1/media/'):
            mid = self.path.rsplit('/', 1)[1]
            return self._json(200, {'id': mid, 'url': f'http://x/{mid}.png'})
        self._json(404, {'error': 'not found'})

    def do_POST(self):  # noqa: N802
        raw = self._body()
        p = self.path
        if p == '/api/v1/apps':
            f, _ = self._form(raw)
            assert 'write:statuses' in f['scopes'][0]
            return self._json(200, {'client_id': 'CID', 'client_secret': 'CSECRET'})
        if p == '/oauth/token':
            f, _ = self._form(raw)
            assert f['code'] == ['THE-CODE'] and f['client_secret'] == ['CSECRET']
            return self._json(200, {'access_token': 'MASTO-TOKEN'})
        if p == '/api/v2/media':
            assert self.headers['Authorization'] == 'Bearer MASTO-TOKEN'
            f, files = self._form(raw)
            mid = str(len(Mock.media) + 1)
            Mock.media[mid] = {'alt': f.get('description', [''])[0], 'bytes': len(files['file'])}
            # 202 with no url, the way a real instance answers while it processes
            return self._json(202, {'id': mid, 'url': None})
        if p == '/api/v1/statuses':
            assert self.headers['Authorization'] == 'Bearer MASTO-TOKEN'
            if Mock.fail_next:
                Mock.fail_next = False
                return self._json(503, {'error': 'Service Unavailable'})
            f, _ = self._form(raw)
            sid = str(len(Mock.statuses) + 1)
            Mock.statuses.append({'id': sid, 'status': f['status'][0],
                                  'media_ids': f.get('media_ids[]', [])})
            return self._json(200, {'id': sid, 'url': f'http://masto.test/@tester/{sid}'})
        if p == '/xrpc/com.atproto.server.createSession':
            j = json.loads(raw)
            if j['password'] != 'abcd-efgh-ijkl-mnop':
                return self._json(401, {'error': 'AuthenticationRequired',
                                        'message': 'Invalid identifier or password'})
            return self._json(200, {'accessJwt': 'BSKY-JWT', 'refreshJwt': 'R', 'did': 'did:plc:test',
                                    'handle': j['identifier']})
        if p == '/xrpc/com.atproto.repo.uploadBlob':
            assert self.headers['Authorization'] == 'Bearer BSKY-JWT'
            assert len(raw) <= 1_000_000, f'blob {len(raw)} bytes is over the 1 MB cap'
            Mock.blobs.append((self.headers['Content-Type'], len(raw)))
            return self._json(200, {'blob': {'$type': 'blob', 'ref': {'$link': f'bafy{len(Mock.blobs)}'},
                                             'mimeType': self.headers['Content-Type'], 'size': len(raw)}})
        if p == '/xrpc/com.atproto.repo.createRecord':
            assert self.headers['Authorization'] == 'Bearer BSKY-JWT'
            j = json.loads(raw)
            assert j['repo'] == 'did:plc:test' and j['collection'] == 'app.bsky.feed.post'
            rkey = f'3k{len(Mock.records) + 1}'
            Mock.records.append(j['record'])
            return self._json(200, {'uri': f'at://did:plc:test/app.bsky.feed.post/{rkey}', 'cid': 'c'})
        self._json(404, {'error': 'not found'})


def big_png(path, w=1600, h=1600):
    """A picture of noise, which PNG cannot squeeze under 1 MB."""
    from PySide6.QtGui import QImage
    data = os.urandom(w * h * 3)
    QImage(data, w, h, w * 3, QImage.Format_RGB888).copy().save(path, 'PNG')


class SchedulerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Mock)
        cls.url = f'http://127.0.0.1:{cls.server.server_address[1]}'
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.tmp = tempfile.mkdtemp(prefix='socialscheduler-test-')
        os.environ['SOCIALSCHEDULER_HOME'] = os.path.join(cls.tmp, 'home')
        os.environ['SOCIALSCHEDULER_TEST_KEYRING'] = os.path.join(cls.tmp, 'keyring.json')
        os.environ['SOCIALSCHEDULER_UNIT_DIR'] = os.path.join(cls.tmp, 'units')
        cls.small = os.path.join(cls.tmp, 'page-1.png')
        from PySide6.QtGui import QImage, QColor
        img = QImage(1080, 1080, QImage.Format_RGB32)
        img.fill(QColor(30, 90, 160))
        img.save(cls.small)
        cls.big = os.path.join(cls.tmp, 'noise.png')
        big_png(cls.big)

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def setUp(self):
        import scheduler_core as core
        import connectors as conn
        self.core, self.conn = core, conn
        Mock.statuses.clear(); Mock.records.clear(); Mock.media.clear(); Mock.blobs.clear()
        p = os.path.join(os.environ['SOCIALSCHEDULER_HOME'], 'store.json')
        if os.path.exists(p):
            os.remove(p)
        self.kr = core.Keyring()

    def connect_both(self):
        """Connect a Mastodon account the way the dialog does — register,
        authorise, exchange, whoami — and a Bluesky one by app password."""
        core, conn, kr = self.core, self.conn, self.kr
        m = conn.CONNECTORS['mastodon']
        cid, csec = m.register(self.url)
        self.assertIn('client_id=CID', m.authorize_url(self.url, cid))
        token = m.exchange(self.url, cid, csec, 'THE-CODE')
        name = m.whoami(self.url, token)
        b = conn.CONNECTORS['bluesky']
        sess = b.login(self.url, 'tester.bsky.social', 'abcd-efgh-ijkl-mnop')
        with core.Store.open() as s:
            ma = s.add_account('mastodon', name, instance=self.url, client_id=cid)
            kr.set(ma['id'], 'token', token)
            ba = s.add_account('bluesky', '@' + sess['handle'], instance=self.url,
                               handle=sess['handle'], did=sess['did'])
            kr.set(ba['id'], 'app_password', 'abcd-efgh-ijkl-mnop')
        with open(os.path.join(os.environ['SOCIALSCHEDULER_HOME'], 'store.json')) as fh:
            text = fh.read()
        # No secret ever reaches the store file.
        for secret in ('MASTO-TOKEN', 'abcd-efgh-ijkl-mnop', 'CSECRET'):
            self.assertNotIn(secret, text)
        return ma['id'], ba['id']

    def test_a_scheduled_post_appears_on_both_when_the_timer_runs(self):
        ma, ba = self.connect_both()
        core = self.core
        when = core.now_utc() + dt.timedelta(minutes=5)
        with core.Store.open() as s:
            p = s.add_post(text='Our winter fair is on Saturday #fair https://example.org/fair',
                           media=[{'path': self.small, 'alt': 'Poster: Winter Fair, Saturday 10am'}],
                           accounts=[ma, ba], status='scheduled', when=when)
            pid = p['id']
        # Not yet due: nothing goes.
        self.assertEqual(core.run_due(), [])
        self.assertEqual(Mock.statuses, [])
        # Due: the timer's own command, as a separate process, the way systemd runs it.
        env = dict(os.environ)
        r = subprocess.run([sys.executable, os.path.join(HERE, 'socialscheduler.py'), '--run-due',
                            '--now', core.iso(when + dt.timedelta(seconds=1))],
                           capture_output=True, text=True, env=env, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(f'{pid}: sent', r.stdout)
        self.assertEqual(len(Mock.statuses), 1)
        self.assertTrue(Mock.statuses[0]['status'].startswith('Our winter fair'))
        self.assertEqual(Mock.statuses[0]['media_ids'], ['1'])
        self.assertEqual(Mock.media['1']['alt'], 'Poster: Winter Fair, Saturday 10am')
        self.assertEqual(len(Mock.records), 1)
        rec = Mock.records[0]
        self.assertEqual(rec['embed']['images'][0]['alt'], 'Poster: Winter Fair, Saturday 10am')
        self.assertEqual(rec['embed']['images'][0]['aspectRatio'], {'width': 1080, 'height': 1080})
        kinds = sorted(f['features'][0]['$type'].split('#')[1] for f in rec['facets'])
        self.assertEqual(kinds, ['link', 'tag'])
        tag = next(f for f in rec['facets'] if f['features'][0]['$type'].endswith('#tag'))
        self.assertEqual(rec['text'].encode()[tag['index']['byteStart']:tag['index']['byteEnd']],
                         b'#fair')
        with core.Store.open(write=False) as s:
            p = s.post(pid)
            self.assertEqual(p['status'], 'sent')
            self.assertTrue(p['results'][ba]['url'].startswith('https://bsky.app/profile/'))
            self.assertEqual(p['results'][ma]['url'], 'http://masto.test/@tester/1')

    def test_a_failure_is_recorded_and_retry_sends_only_what_failed(self):
        ma, ba = self.connect_both()
        core = self.core
        Mock.fail_next = True
        with core.Store.open() as s:
            pid = s.add_post(text='retry me', accounts=[ma, ba], status='scheduled',
                             when=core.now_utc() - dt.timedelta(minutes=1))['id']
        self.assertEqual(core.run_due(), [f'{pid}: FAILED'])
        with core.Store.open(write=False) as s:
            p = s.post(pid)
            self.assertEqual(p['status'], 'failed')
            self.assertFalse(p['results'][ma]['ok'])
            self.assertIn('503', p['results'][ma]['error'])
            self.assertTrue(p['results'][ba]['ok'])
        self.assertTrue(core.retry(pid))
        self.assertEqual(len(Mock.statuses), 1)
        self.assertEqual(len(Mock.records), 1, 'Bluesky had it already and must not get it twice')
        with core.Store.open(write=False) as s:
            self.assertEqual(s.post(pid)['status'], 'sent')
            self.assertEqual(len(s.post(pid)['history']), 3)

    def test_a_wrong_app_password_says_so(self):
        _, ba = self.connect_both()
        self.kr.set(ba, 'app_password', 'wrong')
        core = self.core
        with core.Store.open() as s:
            pid = s.add_post(text='x', accounts=[ba], status='scheduled',
                             when=core.now_utc())['id']
        core.run_due(core.now_utc() + dt.timedelta(seconds=5))
        with core.Store.open(write=False) as s:
            self.assertIn('Invalid identifier or password', s.post(pid)['results'][ba]['error'])

    def test_a_picture_over_a_megabyte_is_shrunk_for_bluesky(self):
        _, ba = self.connect_both()
        self.assertGreater(os.path.getsize(self.big), 1_000_000)
        core = self.core
        with core.Store.open() as s:
            pid = s.add_post(text='big', media=[{'path': self.big, 'alt': 'noise'}],
                             accounts=[ba], status='scheduled', when=core.now_utc())['id']
        core.run_due(core.now_utc() + dt.timedelta(seconds=5))
        with core.Store.open(write=False) as s:
            self.assertEqual(s.post(pid)['status'], 'sent', s.post(pid)['results'])
        self.assertEqual(Mock.blobs[0][0], 'image/jpeg')
        self.assertLessEqual(Mock.blobs[0][1], 1_000_000)

    def test_the_queue_fills_slots_in_order_in_london_time(self):
        core = self.core
        with core.Store.open() as s:
            s.settings['slots'] = {d: ['09:00', '17:30'] for d in core.WEEKDAYS}
            # 08:00 London on a winter Monday is 08:00 UTC
            start = dt.datetime(2027, 1, 4, 8, 0, tzinfo=dt.timezone.utc)
            a = s.next_free_slot(start)
            s.add_post(status='queued', when=a)
            b = s.next_free_slot(start)
            s.add_post(status='queued', when=b)
            c = s.next_free_slot(start)
        self.assertEqual(core.iso(a), '2027-01-04T09:00:00Z')
        self.assertEqual(core.iso(b), '2027-01-04T17:30:00Z')
        self.assertEqual(core.iso(c), '2027-01-05T09:00:00Z')
        # Summer: 09:00 London is 08:00 UTC.
        with core.Store.open() as s:
            self.assertEqual(core.iso(s.next_free_slot(dt.datetime(2027, 7, 5, 6, 0, tzinfo=dt.timezone.utc))),
                             '2027-07-05T08:00:00Z')

    def test_a_recurring_post_books_its_next_one_and_keeps_wall_clock_time(self):
        ma, _ = self.connect_both()
        core = self.core
        when = dt.datetime(2027, 3, 22, 9, 0, tzinfo=dt.timezone.utc)   # 09:00 GMT, a Monday
        with core.Store.open() as s:
            pid = s.add_post(text='weekly', accounts=[ma], status='scheduled', when=when,
                             recurrence={'freq': 'weekly', 'interval': 1, 'until': '2027-04-30'})['id']
        core.run_due(when + dt.timedelta(seconds=1))
        with core.Store.open(write=False) as s:
            nxt = [p for p in s.posts if p.get('series') == pid]
        self.assertEqual(len(nxt), 1)
        # Clocks went forward on 28 March: 09:00 BST is 08:00 UTC.
        self.assertEqual(nxt[0]['when'], '2027-03-29T08:00:00Z')
        self.assertEqual(nxt[0]['status'], 'scheduled')
        rec = {'freq': 'monthly', 'interval': 1}
        tz = core.ZoneInfo('Europe/London')
        self.assertEqual(core.iso(core.next_occurrence(dt.datetime(2027, 1, 31, 12, tzinfo=dt.timezone.utc), rec, tz)),
                         '2027-02-28T12:00:00Z')
        self.assertIsNone(core.next_occurrence(when, {'freq': 'daily', 'until': '2027-03-22'}, tz))

    def test_a_job_from_pagedesigner_posts_now_or_goes_to_the_queue(self):
        ma, ba = self.connect_both()
        job = os.path.join(self.tmp, 'job.json')
        with open(job, 'w') as fh:
            json.dump({'version': 1, 'source': 'PAGEdesigner', 'text': 'From the page',
                       'hashtags': ['design', '#print'], 'accounts': [ma, ba],
                       'media': [{'path': self.small, 'alt': 'the page'}], 'when': 'now'}, fh)
        r = subprocess.run([sys.executable, os.path.join(HERE, 'socialscheduler.py'), '--submit', job],
                           capture_output=True, text=True, env=dict(os.environ), timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)
        self.assertEqual(out['status'], 'sent')
        self.assertEqual(Mock.statuses[0]['status'], 'From the page\n\n#design #print')
        # And to the queue: no posting, a slot booked.
        with open(job, 'w') as fh:
            json.dump({'text': 'later', 'accounts': [ma], 'media': [], 'when': 'queue'}, fh)
        r = subprocess.run([sys.executable, os.path.join(HERE, 'socialscheduler.py'), '--submit', job],
                           capture_output=True, text=True, env=dict(os.environ), timeout=120)
        out = json.loads(r.stdout)
        self.assertEqual(out['status'], 'queued')
        self.assertEqual(len(Mock.statuses), 1)
        # The account list PAGEdesigner reads.
        r = subprocess.run([sys.executable, os.path.join(HERE, 'socialscheduler.py'), '--accounts-json'],
                           capture_output=True, text=True, env=dict(os.environ), timeout=120)
        accs = json.loads(r.stdout)
        self.assertEqual({a['platform'] for a in accs['accounts']}, {'mastodon', 'bluesky'})
        self.assertEqual(accs['platforms']['bluesky']['limit'], 300)
        self.assertNotIn('token', r.stdout.lower().replace('"token"', ''))

    def test_the_timer_units_are_user_level_and_run_due(self):
        units = self.core.timer_units('/home/someone/.local/bin/socialscheduler')
        self.assertIn('ExecStart=/home/someone/.local/bin/socialscheduler --run-due',
                      units['socialscheduler-due.service'])
        self.assertIn('OnCalendar=*-*-* *:*:00', units['socialscheduler-due.timer'])
        self.assertIn('Persistent=true', units['socialscheduler-due.timer'])
        self.assertEqual(self.core.install_timer('/x/socialscheduler', enable=False), 'written')
        self.assertTrue(os.path.exists(os.path.join(os.environ['SOCIALSCHEDULER_UNIT_DIR'],
                                                    'socialscheduler-due.timer')))
        self.assertIn(f'Environment="SOCIALSCHEDULER_HOME={os.environ["SOCIALSCHEDULER_HOME"]}"',
                      units['socialscheduler-due.service'])

    def test_limits_are_counted_the_platforms_way(self):
        c = self.conn
        long_link = 'https://example.org/' + 'a' * 200
        self.assertEqual(c.count(long_link, 'mastodon'), 23)
        self.assertEqual(c.count(long_link, 'bluesky'), len(long_link))
        self.assertTrue(c.CONNECTORS['bluesky'].check('x' * 301, []))
        self.assertFalse(c.CONNECTORS['bluesky'].check('x' * 300, []))
        self.assertTrue(c.CONNECTORS['pinterest'].check('no picture', []))

    def test_the_window_builds_and_shows_every_view(self):
        self.connect_both()
        import socialscheduler as app
        from PySide6.QtWidgets import QApplication
        qa = QApplication.instance() or QApplication([])
        w = app.MainWindow()
        with self.core.Store.open() as s:
            s.add_post(text='on the calendar', status='scheduled',
                       when=self.core.now_utc() + dt.timedelta(days=1))
        w.refresh()
        for i in range(w.tabs.count()):
            w.tabs.setCurrentIndex(i)
            qa.processEvents()
        self.assertGreaterEqual(w.month.chip_count(), 1)
        w.close()


if __name__ == '__main__':
    unittest.main(verbosity=2)
