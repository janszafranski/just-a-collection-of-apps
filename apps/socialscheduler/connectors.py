"""One connector per platform, each through the platform's own official API.

Standard library only (urllib), so the background timer needs nothing that
the window does not.

Which ones work with nothing but an account:

  * **Mastodon** — any instance. The app registers itself with the instance
    (free, automatic) and the person signs in in their own browser (OAuth).
  * **Bluesky** — handle plus an *app password* made in Bluesky's settings,
    typed into this app's own dialog. Never the account password.

Which ones need a developer app the person registers themselves (free, but
theirs to make, and each has a review step for posting permissions):
Facebook Pages, Instagram (business), Threads — one Meta app; LinkedIn;
Pinterest. **X** needs a developer app on a tier that allows posting, which X
charges for. Nothing here pays for anything: the connector is built and the
dialog says what is needed.

Every base URL can be pointed elsewhere with `SOCIALSCHEDULER_API_<PLATFORM>`
(e.g. `SOCIALSCHEDULER_API_FACEBOOK=http://127.0.0.1:9999`) — that is how
the test suite drives the real request shapes against a local mock.
"""
from __future__ import annotations

import base64
import datetime as _dt
import hashlib
import http.server
import json
import mimetypes
import os
import re
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

USER_AGENT = 'just-a-SOCIALscheduler/1.0'
REDIRECT_PORT = 8765
REDIRECT_URI = f'http://127.0.0.1:{REDIRECT_PORT}/callback'


class PostError(RuntimeError):
    pass


# ----------------------------------------------------------------- http

def _base(platform: str, default: str) -> str:
    return os.environ.get(f'SOCIALSCHEDULER_API_{platform.upper()}', default).rstrip('/')


def http(method: str, url: str, *, data=None, json_body=None, headers=None, form=None,
         files=None, raw=None, content_type=None, want_headers=False, timeout=60):
    """One request. Raises PostError carrying the platform's own words."""
    hdrs = {'User-Agent': USER_AGENT, 'Accept': 'application/json'}
    hdrs.update(headers or {})
    body = None
    if json_body is not None:
        body = json.dumps(json_body).encode()
        hdrs['Content-Type'] = 'application/json'
    elif files is not None:
        boundary = uuid.uuid4().hex
        parts = []
        for k, v in (form or {}).items():
            for item in (v if isinstance(v, list) else [v]):
                parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n'
                             f'{item}\r\n'.encode())
        for k, (name, blob, ctype) in files.items():
            parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"; '
                         f'filename="{name}"\r\nContent-Type: {ctype}\r\n\r\n'.encode() + blob + b'\r\n')
        parts.append(f'--{boundary}--\r\n'.encode())
        body = b''.join(parts)
        hdrs['Content-Type'] = f'multipart/form-data; boundary={boundary}'
    elif form is not None:
        body = urllib.parse.urlencode(form, doseq=True).encode()
        hdrs['Content-Type'] = 'application/x-www-form-urlencoded'
    elif raw is not None:
        body = raw
        hdrs['Content-Type'] = content_type or 'application/octet-stream'
    req = urllib.request.Request(url, data=body, method=method, headers=hdrs)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            payload = r.read()
            out = json.loads(payload) if payload.strip() else {}
            return (out, dict(r.headers)) if want_headers else out
    except urllib.error.HTTPError as e:
        text = e.read().decode(errors='replace')
        try:
            j = json.loads(text)
            msg = (j.get('error_description') or j.get('message') or j.get('error')
                   or j.get('detail') or j.get('title') or text)
            if isinstance(msg, dict):
                msg = msg.get('message') or json.dumps(msg)
        except ValueError:
            msg = text[:300]
        raise PostError(f'{e.code} from {urllib.parse.urlsplit(url).netloc}: {msg}') from None
    except urllib.error.URLError as e:
        raise PostError(f'Could not reach {urllib.parse.urlsplit(url).netloc}: {e.reason}') from None


# ----------------------------------------------------------------- media

def read_media(path: str, max_bytes: int | None = None) -> tuple[bytes, str, tuple[int, int] | None]:
    """The file's bytes, its MIME type and its pixel size — re-encoded as a
    JPEG, smaller each time, until it fits @a max_bytes, because Bluesky
    refuses a picture over 1 MB and a page exported at 1080 px often is."""
    with open(path, 'rb') as fh:
        blob = fh.read()
    ctype = mimetypes.guess_type(path)[0] or 'image/png'
    size = None
    try:
        from PySide6.QtGui import QImage
        from PySide6.QtCore import QBuffer, QByteArray, QIODevice
        img = QImage(path)
        if not img.isNull():
            size = (img.width(), img.height())
            if max_bytes and len(blob) > max_bytes:
                quality, scale = 90, 1.0
                while len(blob) > max_bytes and quality >= 30:
                    work = img if scale == 1.0 else img.scaledToWidth(int(img.width() * scale))
                    if work.hasAlphaChannel():
                        from PySide6.QtGui import QPainter, QColor
                        flat = QImage(work.size(), QImage.Format_RGB32)
                        flat.fill(QColor(255, 255, 255))
                        p = QPainter(flat)
                        p.drawImage(0, 0, work)
                        p.end()
                        work = flat
                    ba = QByteArray()
                    buf = QBuffer(ba)
                    buf.open(QIODevice.WriteOnly)
                    work.save(buf, 'JPEG', quality)
                    blob, ctype, size = bytes(ba), 'image/jpeg', (work.width(), work.height())
                    quality -= 10
                    if quality < 60:
                        scale *= 0.85
    except ImportError:
        pass
    if max_bytes and len(blob) > max_bytes:
        raise PostError(f'{os.path.basename(path)} is {len(blob) // 1024} KB and this platform '
                        f'takes at most {max_bytes // 1024} KB.')
    return blob, ctype, size


# ----------------------------------------------------------------- counting

URL_RE = re.compile(r'https?://[^\s]+')
TAG_RE = re.compile(r'(?<![\w#])#([^\d\s\W][\w]*)', re.UNICODE)


def count(text: str, platform: str) -> int:
    """Characters as the platform counts them. Mastodon and X count every
    link as 23, whatever its length."""
    if platform in ('mastodon', 'x'):
        return len(URL_RE.sub('x' * 23, text))
    return len(text)


# ----------------------------------------------------------------- oauth helpers

def pkce_pair() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(64)[:96]
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode()
    return verifier, challenge


class LoopbackCatcher:
    """A one-shot web server on 127.0.0.1 that catches the browser coming back
    from an OAuth sign-in with `?code=`. Nothing leaves the machine."""

    def __init__(self, port: int = REDIRECT_PORT):
        self.result = None
        catcher = self

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
                catcher.result = {k: v[0] for k, v in q.items()}
                self.send_response(200)
                self.send_header('Content-Type', 'text/html; charset=utf-8')
                self.end_headers()
                ok = 'code' in catcher.result
                self.wfile.write(('<h2>' + ('Signed in. You can close this tab and go back to '
                                            'SOCIALscheduler.' if ok else
                                            'The sign-in did not finish: '
                                            + catcher.result.get('error_description',
                                                                 catcher.result.get('error', '?')))
                                  + '</h2>').encode())

            def log_message(self, *a):
                pass

        self.server = http.server.HTTPServer(('127.0.0.1', port), H)
        self.server.timeout = 1
        self._stop = False
        self.thread = threading.Thread(target=self._serve, daemon=True)
        self.thread.start()

    def _serve(self):
        while self.result is None and not self._stop:
            self.server.handle_request()
        self.server.server_close()

    def stop(self):
        self._stop = True


# ----------------------------------------------------------------- base

class Connector:
    platform = ''
    label = ''
    limit = 500
    max_images = 4
    max_image_bytes: int | None = None
    needs_image = False
    #: 'oauth' (works with just an account), 'app_password', or 'devapp'.
    auth = 'devapp'
    #: What a person needs before this works, shown in Connect Account.
    needs = ''
    #: Sizes PAGEdesigner offers, best first: (label, width, height).
    sizes = [('Square', 1080, 1080)]

    def post(self, acc: dict, keyring, text: str, media: list) -> str:
        raise NotImplementedError

    def check(self, text: str, media: list) -> list:
        """What is wrong with this post for this platform, as sentences."""
        problems = []
        n = count(text, self.platform)
        if n > self.limit:
            problems.append(f'{self.label}: {n} characters, the limit is {self.limit}.')
        if len(media) > self.max_images:
            problems.append(f'{self.label}: {len(media)} pictures, at most {self.max_images}.')
        if self.needs_image and not media:
            problems.append(f'{self.label} needs a picture.')
        return problems


# ----------------------------------------------------------------- Mastodon

class Mastodon(Connector):
    platform, label, limit, auth = 'mastodon', 'Mastodon', 500, 'oauth'
    max_image_bytes = 16 * 1024 * 1024
    needs = 'An account on any Mastodon server. You sign in in your browser.'
    sizes = [('Landscape', 1200, 675), ('Square', 1080, 1080), ('Portrait', 1080, 1350)]
    SCOPES = 'read:accounts write:media write:statuses'

    @staticmethod
    def instance_url(instance: str) -> str:
        instance = instance.strip().rstrip('/')
        if not re.match(r'^https?://', instance):
            instance = 'https://' + instance
        return instance

    def register(self, instance: str, redirect: str = REDIRECT_URI) -> tuple[str, str]:
        j = http('POST', instance + '/api/v1/apps',
                 form={'client_name': 'just a... SOCIALscheduler', 'redirect_uris': redirect,
                       'scopes': self.SCOPES,
                       'website': 'https://janszafranski.github.io/just-a-collection-of-apps/'})
        return j['client_id'], j['client_secret']

    def authorize_url(self, instance, client_id, redirect=REDIRECT_URI, state=''):
        return instance + '/oauth/authorize?' + urllib.parse.urlencode(
            {'client_id': client_id, 'response_type': 'code', 'redirect_uri': redirect,
             'scope': self.SCOPES, 'state': state})

    def exchange(self, instance, client_id, client_secret, code, redirect=REDIRECT_URI) -> str:
        j = http('POST', instance + '/oauth/token',
                 form={'grant_type': 'authorization_code', 'code': code, 'client_id': client_id,
                       'client_secret': client_secret, 'redirect_uri': redirect,
                       'scope': self.SCOPES})
        return j['access_token']

    def whoami(self, instance, token) -> str:
        j = http('GET', instance + '/api/v1/accounts/verify_credentials',
                 headers={'Authorization': f'Bearer {token}'})
        return '@' + j['acct'] + '@' + urllib.parse.urlsplit(instance).netloc

    def post(self, acc, keyring, text, media):
        token = keyring.get(acc['id'], 'token')
        if not token:
            raise PostError('Not signed in — the keyring has no login for this account. '
                            'Connect it again from Accounts.')
        inst = acc['instance']
        auth = {'Authorization': f'Bearer {token}'}
        ids = []
        for m in media[:self.max_images]:
            blob, ctype, _ = read_media(m['path'], self.max_image_bytes)
            j = http('POST', inst + '/api/v2/media', headers=auth,
                     form={'description': m.get('alt', '')},
                     files={'file': (os.path.basename(m['path']), blob, ctype)})
            # 202: still processing. A status cannot carry it until it has a URL.
            for _ in range(30):
                if j.get('url'):
                    break
                time.sleep(1)
                j = http('GET', inst + f"/api/v1/media/{j['id']}", headers=auth)
            ids.append(j['id'])
        j = http('POST', inst + '/api/v1/statuses',
                 headers={**auth, 'Idempotency-Key': uuid.uuid4().hex},
                 form={'status': text, 'media_ids[]': ids})
        return j.get('url') or j.get('uri', '')


# ----------------------------------------------------------------- Bluesky

class Bluesky(Connector):
    platform, label, limit, auth = 'bluesky', 'Bluesky', 300, 'app_password'
    max_image_bytes = 1_000_000
    needs = ('A Bluesky account and an app password: in Bluesky open Settings ▸ Privacy and '
             'security ▸ App passwords ▸ Add. Use that here, never your real password.')
    sizes = [('Landscape', 1200, 675), ('Square', 1080, 1080), ('Portrait', 1080, 1350)]

    @staticmethod
    def pds_url(pds: str) -> str:
        pds = (pds or 'https://bsky.social').strip().rstrip('/')
        if not re.match(r'^https?://', pds):
            pds = 'https://' + pds
        return pds

    def login(self, pds, handle, app_password) -> dict:
        return http('POST', pds + '/xrpc/com.atproto.server.createSession',
                    json_body={'identifier': handle.lstrip('@'), 'password': app_password})

    @staticmethod
    def facets(text: str) -> list:
        """Links and hashtags as rich-text facets — without them Bluesky shows
        both as plain text. Offsets are in UTF-8 bytes, as the lexicon says."""
        out = []

        def span(m, start=None):
            s = m.start() if start is None else start
            return len(text[:s].encode()), len(text[:m.end()].encode())

        for m in URL_RE.finditer(text):
            a, b = span(m)
            out.append({'index': {'byteStart': a, 'byteEnd': b},
                        'features': [{'$type': 'app.bsky.richtext.facet#link', 'uri': m.group(0)}]})
        for m in TAG_RE.finditer(text):
            a, b = span(m)
            out.append({'index': {'byteStart': a, 'byteEnd': b},
                        'features': [{'$type': 'app.bsky.richtext.facet#tag', 'tag': m.group(1)}]})
        return out

    def post(self, acc, keyring, text, media):
        pw = keyring.get(acc['id'], 'app_password')
        if not pw:
            raise PostError('Not signed in — the keyring has no app password for this account.')
        pds = acc['instance']
        s = self.login(pds, acc['handle'], pw)
        auth = {'Authorization': f"Bearer {s['accessJwt']}"}
        record = {'$type': 'app.bsky.feed.post', 'text': text,
                  'createdAt': _dt.datetime.now(_dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%fZ')[:-4] + 'Z',
                  'langs': ['en']}
        f = self.facets(text)
        if f:
            record['facets'] = f
        images = []
        for m in media[:self.max_images]:
            blob, ctype, size = read_media(m['path'], self.max_image_bytes)
            j = http('POST', pds + '/xrpc/com.atproto.repo.uploadBlob', headers=auth,
                     raw=blob, content_type=ctype)
            img = {'alt': m.get('alt', ''), 'image': j['blob']}
            if size:
                img['aspectRatio'] = {'width': size[0], 'height': size[1]}
            images.append(img)
        if images:
            record['embed'] = {'$type': 'app.bsky.embed.images', 'images': images}
        j = http('POST', pds + '/xrpc/com.atproto.repo.createRecord', headers=auth,
                 json_body={'repo': s['did'], 'collection': 'app.bsky.feed.post', 'record': record})
        rkey = j['uri'].rsplit('/', 1)[-1]
        return f"https://bsky.app/profile/{s.get('handle', acc['handle'])}/post/{rkey}"


# ----------------------------------------------------------------- the developer-app platforms

class OAuth2App(Connector):
    """A platform whose sign-in needs a developer app the person registers.

    The client id goes in the store's settings (it is not a secret); the
    client secret goes to the keyring under `app-<platform>`."""
    authorize = token_url = ''
    scopes = ''
    pkce = False
    scope_sep = ' '
    basic_auth_token = False
    devapp_help = ''

    def authorize_url(self, client_id, state, challenge=None, redirect=REDIRECT_URI):
        q = {'response_type': 'code', 'client_id': client_id, 'redirect_uri': redirect,
             'scope': self.scope_sep.join(self.scopes.split()), 'state': state}
        if self.pkce:
            q.update(code_challenge=challenge, code_challenge_method='S256')
        return self.authorize + '?' + urllib.parse.urlencode(q)

    def _token(self, form, client_id, client_secret):
        headers = {}
        if self.basic_auth_token:
            headers['Authorization'] = 'Basic ' + base64.b64encode(
                f'{client_id}:{client_secret}'.encode()).decode()
        else:
            form = {**form, 'client_id': client_id, 'client_secret': client_secret}
        return http('POST', self.token_url, form=form, headers=headers)

    def exchange(self, client_id, client_secret, code, verifier=None, redirect=REDIRECT_URI):
        form = {'grant_type': 'authorization_code', 'code': code, 'redirect_uri': redirect}
        if self.pkce:
            form['code_verifier'] = verifier
        return self._token(form, client_id, client_secret)

    def token(self, acc, keyring, settings_apps=None) -> str:
        """The access token, refreshed first when it has run out and the
        platform gave a refresh token."""
        tok = keyring.get(acc['id'], 'token')
        if not tok:
            raise PostError('Not signed in — the keyring has no login for this account.')
        exp = acc.get('expires')
        refresh = keyring.get(acc['id'], 'refresh')
        if exp and refresh and time.time() > exp - 120:
            cid = acc.get('client_id', '')
            secret = keyring.get(f'app-{self.platform}', 'client_secret') or ''
            j = self._token({'grant_type': 'refresh_token', 'refresh_token': refresh}, cid, secret)
            tok = j['access_token']
            keyring.set(acc['id'], 'token', tok)
            if j.get('refresh_token'):
                keyring.set(acc['id'], 'refresh', j['refresh_token'])
            acc['expires'] = time.time() + int(j.get('expires_in', 3600))
        return tok

    def accounts_after_login(self, tokens: dict) -> list:
        """[(name, extra-dict, secrets-dict)] — one per postable identity."""
        raise NotImplementedError


GRAPH = 'https://graph.facebook.com/v21.0'


class Facebook(OAuth2App):
    platform, label, limit = 'facebook', 'Facebook Page', 63206
    max_images = 1
    needs = ('A Facebook Page you manage, and a free Meta developer app (developers.facebook.com) '
             'with Facebook Login and the pages_manage_posts permission. Posting for real needs '
             'Meta App Review.')
    sizes = [('Landscape', 1200, 630), ('Square', 1080, 1080), ('Portrait', 1080, 1350)]
    scopes = 'pages_show_list pages_read_engagement pages_manage_posts instagram_basic instagram_content_publish'
    scope_sep = ','

    @property
    def authorize(self):
        return _base('facebook_www', 'https://www.facebook.com/v21.0') + '/dialog/oauth'

    @property
    def token_url(self):
        return _base('facebook', GRAPH) + '/oauth/access_token'

    def accounts_after_login(self, tokens):
        g = _base('facebook', GRAPH)
        j = http('GET', g + '/me/accounts?' + urllib.parse.urlencode(
            {'fields': 'id,name,access_token,instagram_business_account{id,username}',
             'access_token': tokens['access_token']}))
        out = []
        for page in j.get('data', []):
            out.append(('facebook', page['name'], {'page_id': page['id']},
                        {'token': page['access_token']}))
            ig = page.get('instagram_business_account')
            if ig:
                out.append(('instagram', '@' + ig.get('username', ig['id']),
                            {'ig_id': ig['id']}, {'token': page['access_token']}))
        return out

    def post(self, acc, keyring, text, media):
        tok = self.token(acc, keyring)
        g = _base('facebook', GRAPH)
        pid = acc['page_id']
        if media:
            blob, ctype, _ = read_media(media[0]['path'], 10 * 1024 * 1024)
            j = http('POST', f'{g}/{pid}/photos', form={'caption': text, 'access_token': tok},
                     files={'source': (os.path.basename(media[0]['path']), blob, ctype)})
            return f"https://www.facebook.com/{j.get('post_id') or j.get('id')}"
        j = http('POST', f'{g}/{pid}/feed', form={'message': text, 'access_token': tok})
        return f"https://www.facebook.com/{j['id']}"


class Instagram(Facebook):
    platform, label, limit = 'instagram', 'Instagram', 2200
    max_images = 10
    needs_image = True
    needs = ('An Instagram business or creator account linked to a Facebook Page, signed in '
             'through the same Meta developer app as Facebook. Instagram only takes pictures from '
             'a public web address, so it also needs SOCIALscheduler ▸ Tools ▸ Settings ▸ '
             '"Public picture folder" (a folder on your own website and the address it is served at).')
    sizes = [('Portrait', 1080, 1350), ('Square', 1080, 1080), ('Landscape', 1080, 566)]

    def post(self, acc, keyring, text, media):
        from scheduler_core import Store
        with Store.open(write=False) as s:
            pub = (s.settings.get('public_folder') or {})
        if not pub.get('path') or not pub.get('url'):
            raise PostError('Instagram only takes pictures from a public web address. Set the '
                            'public picture folder in Tools ▸ Settings first.')
        tok = self.token(acc, keyring)
        g = _base('facebook', GRAPH)
        urls = []
        for m in media[:self.max_images]:
            name = os.path.basename(m['path'])
            import shutil
            shutil.copyfile(m['path'], os.path.join(pub['path'], name))
            urls.append(pub['url'].rstrip('/') + '/' + urllib.parse.quote(name))
        ig = acc['ig_id']
        if len(urls) == 1:
            c = http('POST', f'{g}/{ig}/media', form={'image_url': urls[0], 'caption': text,
                                                      'alt_text': media[0].get('alt', ''),
                                                      'access_token': tok})
        else:
            kids = [http('POST', f'{g}/{ig}/media', form={'image_url': u, 'is_carousel_item': 'true',
                                                          'access_token': tok})['id'] for u in urls]
            c = http('POST', f'{g}/{ig}/media', form={'media_type': 'CAROUSEL', 'caption': text,
                                                      'children': ','.join(kids), 'access_token': tok})
        j = http('POST', f'{g}/{ig}/media_publish', form={'creation_id': c['id'], 'access_token': tok})
        return f"https://www.instagram.com/ (media {j['id']})"


class Threads(OAuth2App):
    platform, label, limit = 'threads', 'Threads', 500
    max_images = 0
    needs = ('A Threads account and a Meta developer app with the Threads API '
             '(threads_basic, threads_content_publish). Text posts only here: Threads, like '
             'Instagram, takes pictures only from a public web address.')
    sizes = [('Portrait', 1080, 1350), ('Square', 1080, 1080)]
    scopes = 'threads_basic threads_content_publish'
    scope_sep = ','

    @property
    def authorize(self):
        return _base('threads_www', 'https://threads.net') + '/oauth/authorize'

    @property
    def token_url(self):
        return _base('threads', 'https://graph.threads.net') + '/oauth/access_token'

    def accounts_after_login(self, tokens):
        g = _base('threads', 'https://graph.threads.net') + '/v1.0'
        me = http('GET', g + '/me?' + urllib.parse.urlencode(
            {'fields': 'id,username', 'access_token': tokens['access_token']}))
        return [('threads', '@' + me.get('username', me['id']), {'user_id': me['id']},
                 {'token': tokens['access_token']})]

    def post(self, acc, keyring, text, media):
        tok = self.token(acc, keyring)
        g = _base('threads', 'https://graph.threads.net') + '/v1.0'
        c = http('POST', f"{g}/{acc['user_id']}/threads",
                 form={'media_type': 'TEXT', 'text': text, 'access_token': tok})
        j = http('POST', f"{g}/{acc['user_id']}/threads_publish",
                 form={'creation_id': c['id'], 'access_token': tok})
        return f"https://www.threads.net/ (post {j['id']})"


class LinkedIn(OAuth2App):
    platform, label, limit = 'linkedin', 'LinkedIn', 3000
    max_images = 9
    needs = ('A free LinkedIn developer app (linkedin.com/developers) with the products '
             '"Sign In with LinkedIn using OpenID Connect" and "Share on LinkedIn".')
    sizes = [('Landscape', 1200, 627), ('Square', 1080, 1080), ('Portrait', 1080, 1350)]
    scopes = 'openid profile w_member_social'
    VERSION = '202501'

    @property
    def authorize(self):
        return _base('linkedin_www', 'https://www.linkedin.com') + '/oauth/v2/authorization'

    @property
    def token_url(self):
        return _base('linkedin_www', 'https://www.linkedin.com') + '/oauth/v2/accessToken'

    def accounts_after_login(self, tokens):
        api = _base('linkedin', 'https://api.linkedin.com')
        me = http('GET', api + '/v2/userinfo',
                  headers={'Authorization': f"Bearer {tokens['access_token']}"})
        return [('linkedin', me.get('name', me['sub']), {'urn': f"urn:li:person:{me['sub']}"},
                 {'token': tokens['access_token'], 'refresh': tokens.get('refresh_token')})]

    def post(self, acc, keyring, text, media):
        tok = self.token(acc, keyring)
        api = _base('linkedin', 'https://api.linkedin.com')
        h = {'Authorization': f'Bearer {tok}', 'LinkedIn-Version': self.VERSION,
             'X-Restli-Protocol-Version': '2.0.0'}
        images = []
        for m in media[:self.max_images]:
            blob, ctype, _ = read_media(m['path'])
            init = http('POST', api + '/rest/images?action=initializeUpload', headers=h,
                        json_body={'initializeUploadRequest': {'owner': acc['urn']}})['value']
            http('PUT', init['uploadUrl'], headers={'Authorization': f'Bearer {tok}'},
                 raw=blob, content_type=ctype)
            images.append({'id': init['image'], 'altText': m.get('alt', '')})
        body = {'author': acc['urn'], 'commentary': text, 'visibility': 'PUBLIC',
                'distribution': {'feedDistribution': 'MAIN_FEED', 'targetEntities': [],
                                 'thirdPartyDistributionChannels': []},
                'lifecycleState': 'PUBLISHED', 'isReshareDisabledByAuthor': False}
        if len(images) == 1:
            body['content'] = {'media': images[0]}
        elif images:
            body['content'] = {'multiImage': {'images': images}}
        _, hdrs = http('POST', api + '/rest/posts', headers=h, json_body=body, want_headers=True)
        urn = {k.lower(): v for k, v in hdrs.items()}.get('x-restli-id', '')
        return f'https://www.linkedin.com/feed/update/{urn}/'


class Pinterest(OAuth2App):
    platform, label, limit = 'pinterest', 'Pinterest', 500
    max_images = 1
    needs_image = True
    basic_auth_token = True
    needs = ('A Pinterest business account and a free Pinterest developer app '
             '(developers.pinterest.com). New apps start on trial access, which only posts to '
             'pins you can see yourself until Pinterest grants standard access.')
    sizes = [('Pin 2:3', 1000, 1500), ('Square', 1000, 1000)]
    scopes = 'boards:read pins:read pins:write user_accounts:read'
    scope_sep = ','

    @property
    def authorize(self):
        return _base('pinterest_www', 'https://www.pinterest.com') + '/oauth/'

    @property
    def token_url(self):
        return _base('pinterest', 'https://api.pinterest.com') + '/v5/oauth/token'

    def accounts_after_login(self, tokens):
        api = _base('pinterest', 'https://api.pinterest.com')
        h = {'Authorization': f"Bearer {tokens['access_token']}"}
        me = http('GET', api + '/v5/user_account', headers=h)
        boards = http('GET', api + '/v5/boards', headers=h).get('items', [])
        out = []
        for b in boards:
            out.append(('pinterest', f"{me.get('username', '?')} ▸ {b['name']}",
                        {'board_id': b['id']},
                        {'token': tokens['access_token'], 'refresh': tokens.get('refresh_token')}))
        return out

    def post(self, acc, keyring, text, media):
        if not media:
            raise PostError('A pin needs a picture.')
        tok = self.token(acc, keyring)
        api = _base('pinterest', 'https://api.pinterest.com')
        blob, ctype, _ = read_media(media[0]['path'], 20 * 1024 * 1024)
        title = text.strip().splitlines()[0][:100] if text.strip() else ''
        j = http('POST', api + '/v5/pins', headers={'Authorization': f'Bearer {tok}'},
                 json_body={'board_id': acc['board_id'], 'title': title, 'description': text[:500],
                            'alt_text': media[0].get('alt', '')[:500],
                            'media_source': {'source_type': 'image_base64', 'content_type': ctype,
                                             'data': base64.b64encode(blob).decode()}})
        return f"https://www.pinterest.com/pin/{j['id']}/"


class X(OAuth2App):
    platform, label, limit = 'x', 'X', 280
    max_images = 4
    max_image_bytes = 5 * 1024 * 1024
    pkce = True
    needs = ('An X developer app (developer.x.com) with OAuth 2.0 and "Read and write". '
             'X charges for API access that can post; SOCIALscheduler does not pay for '
             'anything, so this only works once you have that access yourself.')
    sizes = [('Landscape', 1200, 675), ('Square', 1080, 1080)]
    scopes = 'tweet.read tweet.write users.read media.write offline.access'
    basic_auth_token = True

    @property
    def authorize(self):
        return _base('x_www', 'https://x.com') + '/i/oauth2/authorize'

    @property
    def token_url(self):
        return _base('x', 'https://api.x.com') + '/2/oauth2/token'

    def accounts_after_login(self, tokens):
        api = _base('x', 'https://api.x.com')
        me = http('GET', api + '/2/users/me', headers={'Authorization': f"Bearer {tokens['access_token']}"})
        d = me['data']
        return [('x', '@' + d['username'], {'username': d['username']},
                 {'token': tokens['access_token'], 'refresh': tokens.get('refresh_token')})]

    def post(self, acc, keyring, text, media):
        tok = self.token(acc, keyring)
        api = _base('x', 'https://api.x.com')
        h = {'Authorization': f'Bearer {tok}'}
        ids = []
        for m in media[:self.max_images]:
            blob, ctype, _ = read_media(m['path'], self.max_image_bytes)
            j = http('POST', api + '/2/media/upload', headers=h,
                     form={'media_category': 'tweet_image', 'media_type': ctype},
                     files={'media': (os.path.basename(m['path']), blob, ctype)})
            mid = (j.get('data') or j).get('id')
            if m.get('alt'):
                http('POST', api + '/2/media/metadata', headers=h,
                     json_body={'id': mid, 'metadata': {'alt_text': {'text': m['alt'][:1000]}}})
            ids.append(mid)
        body = {'text': text}
        if ids:
            body['media'] = {'media_ids': ids}
        j = http('POST', api + '/2/tweets', headers=h, json_body=body)
        return f"https://x.com/{acc.get('username', 'i')}/status/{j['data']['id']}"


CONNECTORS = {c.platform: c for c in (Mastodon(), Bluesky(), Facebook(), Instagram(),
                                      Threads(), LinkedIn(), Pinterest(), X())}
#: Which developer app signs a platform in: Instagram comes in through Facebook.
LOGIN_VIA = {'instagram': 'facebook'}


def connector_for(platform: str) -> Connector:
    try:
        return CONNECTORS[platform]
    except KeyError:
        raise PostError(f'No connector for {platform!r}.') from None
