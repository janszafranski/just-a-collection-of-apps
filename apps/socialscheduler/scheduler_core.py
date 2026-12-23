"""The scheduler without its window: the store, the queue, recurrence, the
due-runner and the keyring.

Everything the background timer needs lives here, so `socialscheduler
--run-due` can post while the window is closed without importing any widget.
Qt is used only for QImage (shrinking a picture a platform would refuse) and
that import is deferred to the one function that needs it.

Where things live:

    $SOCIALSCHEDULER_HOME, else $XDG_DATA_HOME/socialscheduler, else
    ~/.local/share/socialscheduler
        store.json      accounts (no secrets), posts, history, settings
        store.lock      flock, so the timer and the window never write at once
        media/          copies of every picture a post uses, so a temporary
                        export from PAGEdesigner can disappear safely

Secrets — OAuth tokens, app passwords, developer-app client secrets — are
never in store.json. They go to the desktop keyring through `secret-tool`
(libsecret), keyed by `service=socialscheduler account=<id> kind=<what>`.
"""
from __future__ import annotations

import calendar
import contextlib
import datetime as _dt
import fcntl
import json
import os
import shutil
import subprocess
import uuid
from zoneinfo import ZoneInfo

DEFAULT_TZ = 'Europe/London'
WEEKDAYS = ('mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun')
DEFAULT_SLOTS = {d: ['09:00', '12:30', '17:30'] for d in WEEKDAYS[:5]}
DEFAULT_SLOTS.update({'sat': ['10:00'], 'sun': ['10:00']})

#: A post's life. `queued` is a post waiting for a slot that has been given
#: one, so it behaves as `scheduled`; the word is kept so the Queue view can
#: show what came from the queue.
STATUSES = ('draft', 'scheduled', 'queued', 'sending', 'sent', 'failed')
DUE = ('scheduled', 'queued')


# ----------------------------------------------------------------- paths

def home() -> str:
    env = os.environ.get('SOCIALSCHEDULER_HOME')
    if env:
        return env
    base = os.environ.get('XDG_DATA_HOME') or os.path.join(os.path.expanduser('~'), '.local', 'share')
    # Under justapps/, beside the suite's theme and recents, and not in
    # $XDG_DATA_HOME/socialscheduler: that is the installed program's own
    # directory, which install.sh --check compares file by file.
    return os.path.join(base, 'justapps', 'socialscheduler')


def media_dir() -> str:
    return os.path.join(home(), 'media')


def now_utc() -> _dt.datetime:
    return _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0)


def iso(t: _dt.datetime) -> str:
    return t.astimezone(_dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def parse_iso(s: str) -> _dt.datetime:
    t = _dt.datetime.fromisoformat(s.replace('Z', '+00:00'))
    if t.tzinfo is None:
        t = t.replace(tzinfo=_dt.timezone.utc)
    return t


# ----------------------------------------------------------------- keyring

class Keyring:
    """The desktop keyring through `secret-tool`.

    `SOCIALSCHEDULER_TEST_KEYRING=<file>` swaps it for a JSON file — for the
    test suite only, which runs where there is no session bus. The app itself
    never falls back to a file: a token that cannot go to the keyring is not
    stored, and the caller says so."""

    def __init__(self):
        self.test_file = os.environ.get('SOCIALSCHEDULER_TEST_KEYRING')

    def _load_test(self):
        try:
            with open(self.test_file, encoding='utf-8') as fh:
                return json.load(fh)
        except (OSError, ValueError):
            return {}

    def available(self) -> bool:
        return bool(self.test_file) or shutil.which('secret-tool') is not None

    def set(self, account: str, kind: str, value: str):
        if self.test_file:
            d = self._load_test()
            d[f'{account}/{kind}'] = value
            with open(self.test_file, 'w', encoding='utf-8') as fh:
                json.dump(d, fh)
            return
        if not shutil.which('secret-tool'):
            raise RuntimeError('secret-tool is not installed, so there is no keyring to keep '
                               'the login in. Install libsecret (it provides secret-tool).')
        r = subprocess.run(['secret-tool', 'store', f'--label=SOCIALscheduler {kind} ({account})',
                            'service', 'socialscheduler', 'account', account, 'kind', kind],
                           input=value.encode(), capture_output=True, timeout=30)
        if r.returncode != 0:
            raise RuntimeError('The keyring refused the login: '
                               + (r.stderr.decode(errors='replace').strip() or 'is it locked?'))

    def get(self, account: str, kind: str) -> str | None:
        if self.test_file:
            return self._load_test().get(f'{account}/{kind}')
        if not shutil.which('secret-tool'):
            return None
        r = subprocess.run(['secret-tool', 'lookup', 'service', 'socialscheduler',
                            'account', account, 'kind', kind],
                           capture_output=True, timeout=30)
        if r.returncode != 0:
            return None
        return r.stdout.decode()

    def clear(self, account: str, kind: str | None = None):
        if self.test_file:
            d = self._load_test()
            for k in [k for k in d if k == f'{account}/{kind}' or (kind is None and k.startswith(account + '/'))]:
                del d[k]
            with open(self.test_file, 'w', encoding='utf-8') as fh:
                json.dump(d, fh)
            return
        if not shutil.which('secret-tool'):
            return
        args = ['secret-tool', 'clear', 'service', 'socialscheduler', 'account', account]
        if kind:
            args += ['kind', kind]
        subprocess.run(args, capture_output=True, timeout=30)


# ----------------------------------------------------------------- store

def _empty() -> dict:
    return {'version': 1,
            'settings': {'timezone': DEFAULT_TZ, 'slots': DEFAULT_SLOTS,
                         'notify': True, 'apps': {}},
            'accounts': [], 'posts': []}


class Store:
    """store.json, read and written under one flock.

    Use as `with Store.open() as s:` — the lock is held for the block and the
    file is written back when it ends, so a timer run and the window cannot
    interleave their writes."""

    def __init__(self, data: dict):
        self.data = data

    @classmethod
    @contextlib.contextmanager
    def open(cls, write: bool = True):
        os.makedirs(home(), exist_ok=True)
        path = os.path.join(home(), 'store.json')
        with open(os.path.join(home(), 'store.lock'), 'w') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            try:
                with open(path, encoding='utf-8') as fh:
                    data = json.load(fh)
            except FileNotFoundError:
                data = _empty()
            base = _empty()
            for k, v in base.items():
                data.setdefault(k, v)
            for k, v in base['settings'].items():
                data['settings'].setdefault(k, v)
            store = cls(data)
            yield store
            if write:
                tmp = path + '.tmp'
                with open(tmp, 'w', encoding='utf-8') as fh:
                    json.dump(store.data, fh, indent=1, ensure_ascii=False)
                os.replace(tmp, path)

    # -- settings
    @property
    def settings(self) -> dict:
        return self.data['settings']

    def tz(self) -> ZoneInfo:
        try:
            return ZoneInfo(self.settings.get('timezone') or DEFAULT_TZ)
        except Exception:
            return ZoneInfo(DEFAULT_TZ)

    # -- accounts
    @property
    def accounts(self) -> list:
        return self.data['accounts']

    def account(self, account_id: str) -> dict | None:
        return next((a for a in self.accounts if a['id'] == account_id), None)

    def add_account(self, platform: str, name: str, **extra) -> dict:
        acc = {'id': f'{platform}-{uuid.uuid4().hex[:8]}', 'platform': platform,
               'name': name, 'added': iso(now_utc())}
        acc.update(extra)
        self.accounts.append(acc)
        return acc

    def remove_account(self, account_id: str):
        self.data['accounts'] = [a for a in self.accounts if a['id'] != account_id]
        Keyring().clear(account_id)

    # -- posts
    @property
    def posts(self) -> list:
        return self.data['posts']

    def post(self, post_id: str) -> dict | None:
        return next((p for p in self.posts if p['id'] == post_id), None)

    def add_post(self, text: str = '', media=None, accounts=None, status='draft', when=None,
                 per_platform=None, recurrence=None, source='') -> dict:
        post = {'id': uuid.uuid4().hex[:12], 'text': text, 'perPlatform': per_platform or {},
                'media': [], 'accounts': list(accounts or []), 'status': status,
                'when': iso(when) if isinstance(when, _dt.datetime) else when,
                'recurrence': recurrence, 'created': iso(now_utc()), 'source': source,
                'results': {}, 'history': []}
        for m in media or []:
            post['media'].append(keep_media(m['path'], m.get('alt', '')))
        self.posts.append(post)
        return post

    def delete_post(self, post_id: str):
        self.data['posts'] = [p for p in self.posts if p['id'] != post_id]

    def reschedule(self, post_id: str, when: _dt.datetime):
        p = self.post(post_id)
        if not p:
            return
        p['when'] = iso(when)
        if p['status'] in ('draft', 'failed', 'queued'):
            p['status'] = 'scheduled'

    # -- the queue
    def taken_times(self) -> set:
        return {p['when'] for p in self.posts if p['status'] in DUE and p.get('when')}

    def next_free_slot(self, after: _dt.datetime | None = None, days: int = 60) -> _dt.datetime:
        """The first queue slot after @a after that no due post already has."""
        tz = self.tz()
        after = (after or now_utc()).astimezone(tz)
        taken = self.taken_times()
        slots = self.settings.get('slots') or DEFAULT_SLOTS
        for offset in range(days):
            day = (after + _dt.timedelta(days=offset)).date()
            for hm in sorted(slots.get(WEEKDAYS[day.weekday()], [])):
                h, m = (int(x) for x in hm.split(':'))
                t = _dt.datetime(day.year, day.month, day.day, h, m, tzinfo=tz)
                if t > after and iso(t) not in taken:
                    return t.astimezone(_dt.timezone.utc)
        # No slots at all: an hour from now, so a queued post still goes.
        return (after + _dt.timedelta(hours=1)).astimezone(_dt.timezone.utc)

    def add_to_queue(self, post: dict):
        post['when'] = iso(self.next_free_slot())
        post['status'] = 'queued'

    # -- best times, the cheap way: the hours your own sent posts went out
    def best_hours(self, top: int = 3) -> list:
        tz = self.tz()
        counts = {}
        for p in self.posts:
            for h in p.get('history', []):
                if h.get('ok'):
                    hr = parse_iso(h['at']).astimezone(tz).hour
                    counts[hr] = counts.get(hr, 0) + 1
        return [h for h, _ in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:top]]


def keep_media(path: str, alt: str = '') -> dict:
    """Copy @a path into the store so the post survives the original moving."""
    os.makedirs(media_dir(), exist_ok=True)
    if os.path.dirname(os.path.abspath(path)) == os.path.abspath(media_dir()):
        return {'path': path, 'alt': alt}
    ext = os.path.splitext(path)[1].lower() or '.png'
    dest = os.path.join(media_dir(), uuid.uuid4().hex[:12] + ext)
    shutil.copyfile(path, dest)
    return {'path': dest, 'alt': alt}


# ----------------------------------------------------------------- recurrence

def next_occurrence(when: _dt.datetime, rec: dict, tz: ZoneInfo) -> _dt.datetime | None:
    """The occurrence after @a when, keeping the local wall-clock time across
    a clock change, or None once past `until`."""
    local = when.astimezone(tz)
    n = max(1, int(rec.get('interval', 1)))
    freq = rec.get('freq')
    naive = local.replace(tzinfo=None)
    if freq == 'daily':
        nxt = naive + _dt.timedelta(days=n)
    elif freq == 'weekly':
        nxt = naive + _dt.timedelta(weeks=n)
    elif freq == 'monthly':
        y, m = divmod(naive.month - 1 + n, 12)
        y += naive.year
        m += 1
        nxt = naive.replace(year=y, month=m, day=min(naive.day, calendar.monthrange(y, m)[1]))
    else:
        return None
    out = nxt.replace(tzinfo=tz).astimezone(_dt.timezone.utc)
    until = rec.get('until')
    if until and out.astimezone(tz).date() > _dt.date.fromisoformat(until):
        return None
    return out


# ----------------------------------------------------------------- posting

def text_for(post: dict, platform: str) -> str:
    return (post.get('perPlatform') or {}).get(platform) or post.get('text', '')


def notify(summary: str, body: str):
    if os.environ.get('SOCIALSCHEDULER_NO_NOTIFY') or not shutil.which('notify-send'):
        return
    with contextlib.suppress(Exception):
        subprocess.run(['notify-send', '-a', 'SOCIALscheduler', '-i', 'socialscheduler',
                        '-u', 'critical', summary, body], timeout=10)


def send_post(store: Store, post: dict, keyring: Keyring | None = None) -> bool:
    """Send @a post to every one of its accounts that has not already taken it.

    True when every account now has it. The result of each attempt goes into
    the post's history, so a retry sends only to the ones that failed."""
    from connectors import connector_for
    keyring = keyring or Keyring()
    post['status'] = 'sending'
    all_ok = True
    for acc_id in post['accounts']:
        if (post['results'].get(acc_id) or {}).get('ok'):
            continue
        acc = store.account(acc_id)
        entry = {'at': iso(now_utc()), 'account': acc_id,
                 'accountName': acc['name'] if acc else acc_id}
        try:
            if not acc:
                raise RuntimeError('That account has been removed.')
            conn = connector_for(acc['platform'])
            url = conn.post(acc, keyring, text_for(post, acc['platform']), post.get('media', []))
            entry.update(ok=True, url=url)
        except Exception as e:                                   # noqa: BLE001 -- reported, not hidden
            entry.update(ok=False, error=str(e) or e.__class__.__name__)
            all_ok = False
        post['results'][acc_id] = {k: entry.get(k) for k in ('ok', 'url', 'error', 'at')}
        post['history'].append(entry)
    post['status'] = 'sent' if all_ok else 'failed'
    return all_ok


def run_due(now: _dt.datetime | None = None, keyring: Keyring | None = None) -> list:
    """Post everything that is due. What the background timer runs.

    Returns one line per post for the log. A failure raises a desktop
    notification, and a sent recurring post books its next occurrence."""
    now = now or now_utc()
    report = []
    with Store.open() as store:
        due = [p for p in store.posts
               if p['status'] in DUE and p.get('when') and parse_iso(p['when']) <= now]
        for post in sorted(due, key=lambda p: p['when']):
            ok = send_post(store, post, keyring)
            report.append(f"{post['id']}: {'sent' if ok else 'FAILED'}")
            rec = post.get('recurrence')
            if ok and rec:
                nxt = next_occurrence(parse_iso(post['when']), rec, store.tz())
                if nxt:
                    copy = store.add_post(text=post['text'], accounts=post['accounts'],
                                          status='scheduled', when=nxt,
                                          per_platform=post.get('perPlatform'),
                                          recurrence=rec, source=post.get('source', ''))
                    copy['media'] = [dict(m) for m in post['media']]
                    copy['series'] = post.get('series') or post['id']
            if not ok:
                errs = '; '.join(f"{h['accountName']}: {h.get('error')}"
                                 for h in post['history'][-len(post['accounts']):] if not h.get('ok'))
                if store.settings.get('notify', True):
                    notify('A scheduled post failed', (post['text'][:80] + '\n' + errs).strip())
    return report


def retry(post_id: str, keyring: Keyring | None = None) -> bool:
    with Store.open() as store:
        p = store.post(post_id)
        if not p:
            return False
        return send_post(store, p, keyring)


# ----------------------------------------------------------------- jobs from PAGEdesigner

def submit_job(job: dict, keyring: Keyring | None = None) -> dict:
    """Take a job — the JSON PAGEdesigner's Publish to Social Media writes —
    into the store. `when` is "now", "queue", "draft" or an ISO time.

    "now" sends at once and returns the per-account results."""
    text = job.get('text', '')
    tags = [t.strip().lstrip('#') for t in job.get('hashtags', []) if t.strip()]
    if tags:
        text = (text.rstrip() + '\n\n' + ' '.join('#' + t for t in tags)).strip()
    when = job.get('when', 'draft')
    with Store.open() as store:
        accounts = [a for a in job.get('accounts', []) if store.account(a)]
        post = store.add_post(text=text, media=job.get('media', []), accounts=accounts,
                              per_platform=job.get('perPlatform') or {},
                              source=job.get('source', ''))
        if when == 'now':
            post['when'] = iso(now_utc())
            send_post(store, post, keyring)
        elif when == 'queue':
            store.add_to_queue(post)
        elif when == 'draft':
            post['status'] = 'draft'
        else:
            post['when'] = iso(parse_iso(when))
            post['status'] = 'scheduled'
        return {'id': post['id'], 'status': post['status'], 'when': post.get('when'),
                'results': post['results']}


# ----------------------------------------------------------------- the background timer

TIMER_NAME = 'socialscheduler-due'


def user_unit_dir() -> str:
    """Where `systemd --user` really looks for units.

    Not $XDG_CONFIG_HOME/systemd/user: Jan's session runs with
    XDG_CONFIG_HOME=~/.config-ii, while the user manager's search path is
    fixed at login to ~/.config/systemd/user, so a unit written by the XDG
    rule is never seen (tools/xdg-session-paths.sh says the same). The
    manager's own UnitPath is the ground truth; install.sh resolves it and
    passes it in as SOCIALSCHEDULER_UNIT_DIR."""
    env = os.environ.get('SOCIALSCHEDULER_UNIT_DIR')
    if env:
        return env
    home_dir = os.path.expanduser('~')
    if shutil.which('systemctl'):
        with contextlib.suppress(Exception):
            r = subprocess.run(['systemctl', '--user', 'show', '-p', 'UnitPath', '--value'],
                               capture_output=True, text=True, timeout=10)
            for entry in r.stdout.split():
                if entry.startswith(home_dir + '/') and entry.endswith('/systemd/user') \
                        and '/.config' in entry:
                    return entry
    return os.path.join(home_dir, '.config', 'systemd', 'user')


def timer_units(command: str) -> dict:
    """A user service that runs the due posts, and a timer that starts it
    every minute. User-level: no root, nothing outside the home directory."""
    # The store is pinned, so the timer and the window cannot disagree about
    # where the posts are, whatever XDG_DATA_HOME the manager was started with.
    service = ('[Unit]\nDescription=just a... SOCIALscheduler: send the posts that are due\n\n'
               '[Service]\nType=oneshot\n'
               f'Environment="SOCIALSCHEDULER_HOME={home()}"\n'
               f'ExecStart={command} --run-due\n')
    timer = ('[Unit]\nDescription=just a... SOCIALscheduler: check for due posts every minute\n\n'
             '[Timer]\nOnCalendar=*-*-* *:*:00\nPersistent=true\nAccuracySec=15s\n\n'
             '[Install]\nWantedBy=timers.target\n')
    return {f'{TIMER_NAME}.service': service, f'{TIMER_NAME}.timer': timer}


def install_timer(command: str, enable: bool = True) -> str:
    d = user_unit_dir()
    os.makedirs(d, exist_ok=True)
    for name, body in timer_units(command).items():
        with open(os.path.join(d, name), 'w', encoding='utf-8') as fh:
            fh.write(body)
    if not enable:
        return 'written'
    if not shutil.which('systemctl'):
        return 'written; systemctl not found, so it is not running'
    subprocess.run(['systemctl', '--user', 'daemon-reload'], capture_output=True, timeout=30)
    r = subprocess.run(['systemctl', '--user', 'enable', '--now', f'{TIMER_NAME}.timer'],
                       capture_output=True, timeout=30)
    return 'running' if r.returncode == 0 else ('written; systemctl said: '
                                                + r.stderr.decode(errors='replace').strip())


def remove_timer() -> str:
    if shutil.which('systemctl'):
        subprocess.run(['systemctl', '--user', 'disable', '--now', f'{TIMER_NAME}.timer'],
                       capture_output=True, timeout=30)
    for name in timer_units('x'):
        with contextlib.suppress(FileNotFoundError):
            os.remove(os.path.join(user_unit_dir(), name))
    if shutil.which('systemctl'):
        subprocess.run(['systemctl', '--user', 'daemon-reload'], capture_output=True, timeout=30)
    return 'removed'


def timer_state() -> str:
    if not os.path.exists(os.path.join(user_unit_dir(), f'{TIMER_NAME}.timer')):
        return 'off'
    if not shutil.which('systemctl'):
        return 'installed'
    r = subprocess.run(['systemctl', '--user', 'is-active', f'{TIMER_NAME}.timer'],
                       capture_output=True, timeout=10)
    return r.stdout.decode().strip() or 'installed'


if __name__ == '__main__':
    # What the background timer runs: this file alone, so a check every minute
    # costs a Python start and a JSON read, not a Qt import (0.36 s of CPU
    # through socialscheduler.py, measured). `--now ISO` is for the tests.
    import argparse
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    ap = argparse.ArgumentParser()
    ap.add_argument('--run-due', action='store_true', required=True)
    ap.add_argument('--now')
    a = ap.parse_args()
    for line in run_due(parse_iso(a.now) if a.now else None):
        print(line)
