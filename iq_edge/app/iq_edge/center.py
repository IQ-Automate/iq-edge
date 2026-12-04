"""The add-on's side of contract v2 with the IQ platform (the center's docs/EDGE_CONTRACT.md): pairing with the 6-digit code, the
long-poll for jobs (HTTPS going OUT of the home; nothing comes in), running each job, the heartbeat every 5 min, the credential's
rotation every 30 days, unpairing, the client's Bom dia sent to the center and the Bom dia's text written by the center's AI
(briefing-compose, lote A5: only data goes, the key and the prompt stay in the center). Since 0.2.5 (lote J1b) the voice router asks
voice-route where a spoken request must go (local assistant or the home's agent): one try, about 2 s in all, any failure = NoRoute.
Since 0.2.7 a general conversation can be answered by the center's Claude (voice-chat): one try, 25 s at most, any failure = NoChat.
Since 0.3.0 (lote V1b, contract v3) a spoken request can be a turn of the center's brain (voice-turn, the only call sent with contract 3):
one try per round trip, 35 s at most, any failure = NoTurn; brain.py checks every call the center asks for before anything is done.
Since 0.4.0 (lote WC1b) a job `text_turn` ({origin}, a member's WhatsApp message; never the words) opens such a turn without the local
assistant (brain.text_turn), only with the option whatsapp_brain on or direct (off = refused). It runs in a thread of its own (at most
MAX_TEXT_JOBS at once) so the poll loop never waits for it; the heartbeat says the option to the center.
Since 0.4.1 (lote WC2) the tab's "WhatsApp age em" reads the members of this home who have several places (family-places) and sets where
one member's messages act (family-place-set): one try each, a few seconds, any failure = a plain line in the tab, nothing assumed saved.
Since 0.5.0 (lote AU3) the dashboard card's automations (panel.py) call automation-state, -draft, -draft-get, -act and -list (panel_call):
one try each, from the tab server's request threads with a session of their own. approve, undo and delete make the center wait on `ha`
jobs of this same home, so panel_call never holds the loop's lock or session: the loop (its own thread) keeps polling and running them.
The heartbeat says the option automations_panel.

The credential (32 random bytes from the center, delivered once) lives only in /data/edge.json (mode 600) and in the Authorization
header of each call; never in a log, the tab or an answer. A code the center refused is never sent again by itself (it would spend
the code's 5 attempts): a new code (options or the tab) is needed. After pairing, the code is cleared from the options (Supervisor
API /addons/self/options). Errors back off 1 → 60 s; 401 = the owner (or the tab) unpaired it: the credential is forgotten."""
import hashlib
import json
import logging
import queue
import socket
import threading
import time
from datetime import datetime, timezone

import requests

from . import prefs, relay, settings

CONTRACT = '2'
POLL_WAIT = 25
HEARTBEAT_EVERY = 300
ROTATE_EVERY = 30 * 24 * 3600
BACKOFF = (1, 2, 4, 8, 15, 30, 60)
MAX_RESULT = 5 * 1024 * 1024
COMPOSE_TIMEOUT = 45
COMPOSE_ERRORS = {401: 'revoked', 410: 'home_deleted', 413: 'too_big', 422: 'invalid', 429: 'rate', 502: 'ai_failed', 503: 'no_key'}
ROUTE_BUDGET = 2.0  # seconds, the whole voice-route call (connect + answer): the person is waiting for the house to answer
ROUTE_ERRORS = {401: 'revoked', 410: 'home_deleted', 413: 'too_big', 422: 'invalid', 429: 'rate'}
ROUTE_CATEGORIES = ('simple', 'compound', 'config', 'chat', 'house', 'unknown')  # a category not listed here is read as 'unknown'
CHAT_TIMEOUT = (3.0, 22.0)  # voice-chat: seconds to connect, seconds to wait for the answer (the center's Claude may take a while)
CHAT_BUDGET = 25.0  # seconds, the whole voice-chat call
CHAT_REASONS = ('off', 'no_key', 'limit', 'timeout', 'error', 'empty')  # why the center did not answer (`answer: none`); the rest is read as bad_response
MAX_CHAT_TEXT = 500  # the request's words
MAX_CHAT_TURN = 600  # each text of the history
MAX_CHAT_HISTORY = 6  # items (3 exchanges), oldest first
MAX_CHAT_SPEECH = 800
MAX_CHAT_BODY = 8000  # bytes of the request body (UTF-8, not escaped): the center answers 413 above 8 KiB
# 0.3.0 (lote V1b): voice-turn, contract v3. Only this route is called with X-IQ-Edge-Contract: 3 (the others keep sending 2).
TURN_CONTRACT = '3'
TURN_WAIT = 35.0  # seconds to wait for one voice-turn answer: the center's 30 s budget for the whole turn plus the network
TURN_CONNECT = 3.0
MAX_TURN_BODY = 480 * 1024  # bytes (UTF-8, not escaped): the center answers 413 above 512 KiB; the caller cuts the entity list first
TURN_ERRORS = {400: 'contract', 401: 'revoked', 404: 'turn', 409: 'busy', 410: 'home_deleted', 413: 'too_big', 422: 'invalid', 429: 'rate'}
MAX_TEXT_JOBS = 2  # 0.4.0: text turns at once (each in its own thread); one more is answered `busy` at once
FAMILY_TIMEOUT = (3.0, 6.0)  # 0.4.1: seconds to connect, to wait for the answer; the tab is waiting while the page is drawn
FAMILY_CODES = ('invalid', 'member', 'place')  # the center's refusals of family-place-set (422); anything else is read as `unknown`
MAX_FAMILY = 20  # members and places read from the center
# 0.5.0 (lote AU3): the dashboard card's automations (panel.py), one edge route per /painel/v1 call
PANEL_ROUTES = ('automation-state', 'automation-draft', 'automation-draft-get', 'automation-act', 'automation-list')
PANEL_TIMEOUT = (3.0, 8.0)  # seconds to connect, to wait for the answer: the center answers these at once (the card waits 20 s per call)
PANEL_ACT_TIMEOUT = (3.0, 75.0)  # automation-act: approve, undo, delete (and a rename of one that is on) wait on this home's `ha` jobs
logger = logging.getLogger('iq_edge.center')


class Revoked(Exception):
    """The center does not know this credential any more (unpaired)."""


class CenterError(Exception):
    def __init__(self, status, code=''):
        self.status, self.code = status, code
        super().__init__(f'HTTP {status} {code}'.strip())


class NoAI(Exception):
    """The center did not write the Bom dia (not paired, offline, no key, limit, the model failed...): the home speaks the rule text.
    `reason` is a short code, never data."""

    def __init__(self, reason):
        self.reason = reason
        super().__init__(reason)


class NoRoute(Exception):
    """The center did not say where a spoken request goes (not paired, offline, slow, refused, a malformed answer...): the router
    sends it to the home's agent. `reason` is a short code, never data."""

    def __init__(self, reason):
        self.reason = reason
        super().__init__(reason)


class NoChat(Exception):
    """The center did not answer a general conversation (not paired, offline, slow, off, no key, limit, a malformed answer...): the router
    sends the request to the main agent. `reason` is a short code, never data."""

    def __init__(self, reason):
        self.reason = reason
        super().__init__(reason)


class NoTurn(Exception):
    """A voice-turn call (contract v3, 0.3.0) got no usable answer: not paired, offline, slow, an error status of the contract (`contract`,
    `revoked`, `turn`, `busy`, `home_deleted`, `too_big`, `invalid`, `rate`, `http_<n>`) or a malformed answer. The brain speaks a short
    sentence; there is no other agent to try. `reason` is a short code, never data."""

    def __init__(self, reason):
        self.reason = reason
        super().__init__(reason)


def _now_iso():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


_parse = settings.parse_time


def _digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


class Center:
    def __init__(self, session=None, clock=time.time):
        self.session = session or requests.Session()
        self.session.trust_env = False  # the credential never goes through a proxy from the environment
        self.clock = clock
        self.lock = threading.RLock()
        self.stop = threading.Event()
        self.refused = set()  # digests of codes the center refused
        self.status = {'state': 'unpaired', 'problem': '', 'last_contact': None, 'last_job': None}
        self.last_heartbeat = 0.0
        self.failures = 0
        self.retry_after = 0.0
        self.time_zone = ''
        self.ai_session = requests.Session()  # the Bom dia asks from other threads while the loop holds a long-poll
        self.ai_session.trust_env = False
        self.ai = {'ok': None, 'at': None, 'reason': ''}  # the last briefing-compose (the tab shows it)
        self.route_session = requests.Session()  # voice-route: its own, called from the voice router's threads
        self.route_session.trust_env = False
        self.chat_session = requests.Session()  # voice-chat: its own too (a slow answer must not hold the others)
        self.chat_session.trust_env = False
        self.turn_session = requests.Session()  # voice-turn (0.3.0): its own too
        self.turn_session.trust_env = False
        self.text_session = requests.Session()  # 0.4.0: the answer of a text turn's job, from its own thread
        self.text_session.trust_env = False
        self.family_session = requests.Session()  # 0.4.1: the tab's "WhatsApp age em", called from the tab's threads
        self.family_session.trust_env = False
        self.panel_session = requests.Session()  # 0.5.0: the dashboard's automations, from the tab's request threads (never the loop's)
        self.panel_session.trust_env = False
        self.text_brain = None  # 0.4.0: the Brain that runs a text turn (__main__ sets it when whatsapp_brain is on or direct)
        self.text_jobs = 0
        self._local = threading.local()  # a preview job's deadline (the center gives up on it after that)

    # ---- the credential file ----

    def path(self):
        return settings.data_dir() / 'edge.json'

    def credential(self):
        data = settings.read_json(self.path(), {}) or {}
        return data if isinstance(data, dict) and data.get('credential') and data.get('home_id') else {}

    def paired(self):
        return bool(self.credential())

    def public(self):
        """What the tab shows: never the credential."""
        data = self.credential()
        with self.lock:
            out = dict(self.status)
            ai = dict(self.ai)
        out.update(paired=bool(data), home_name=data.get('home_name', ''), paired_at=data.get('paired_at'), center=settings.center_url(),
                   version=settings.VERSION, arch=settings.arch(), ai_ok=ai['ok'], ai_at=ai['at'])
        if data and out['state'] in ('unpaired', 'code_refused'):
            out['state'] = 'paired'
        return out

    def _set(self, **values):
        with self.lock:
            self.status.update(values)

    def forget(self, state='unpaired', problem=''):
        try:
            self.path().unlink()
        except OSError:
            pass
        self._set(state=state, problem=problem)

    # ---- HTTP to the center ----

    def _request(self, method, route, body=None, timeout=20, credential=None, auth=True, session=None, raw=None, contract=None):
        """(status, data, headers). Revoked on 401 of an authenticated call; requests' errors go up (the loop backs off). `raw`: the
        JSON body already encoded (bytes), sent as it is instead of `body` (voice-chat measures its size, so it must know the bytes).
        `contract`: the version header of this call; only voice-turn sends '3' (0.3.0), every other call keeps CONTRACT."""
        headers = {'X-IQ-Edge-Contract': contract or CONTRACT, 'Accept': 'application/json'}
        if auth:
            data = self.credential()
            if not data:
                raise Revoked()
            headers.update({'Authorization': 'Bearer ' + (credential or data['credential']), 'X-IQ-Edge-Home': data['home_id']})
        if raw is not None:
            headers['Content-Type'] = 'application/json; charset=utf-8'
        sent = {'data': raw} if raw is not None else {'json': body}
        answer = (session or self.session).request(method, settings.center_url() + '/api/edge/v1/' + route, headers=headers,
                                                   timeout=timeout, allow_redirects=False, **sent)
        try:
            data = answer.json() if answer.content else None
        except ValueError:
            data = None
        if answer.status_code == 401 and auth:
            raise Revoked()
        return answer.status_code, data, answer.headers

    # ---- pairing ----

    def pair(self, code):
        """(ok, reason): ok · format (not 6 digits) · code (refused: wrong, expired or used) · rate · offline."""
        code = settings.normalize_code(code)
        if not code:
            return False, 'format'
        ha_version = relay.home_snapshot()[0]
        hostname = socket.gethostname()[:80]
        try:
            status, data, _ = self._request('POST', 'pair', {'code': code, 'hostname': hostname, 'addon_version': settings.VERSION,
                                                             'arch': settings.arch(), 'ha_version': ha_version}, auth=False)
        except requests.RequestException:
            self._set(problem='offline')
            return False, 'offline'
        if status == 200 and isinstance(data, dict) and data.get('credential') and data.get('home_id'):
            now = _now_iso()
            settings.write_json(self.path(), {'home_id': data['home_id'], 'home_name': str(data.get('home_name') or '')[:120],
                                              'credential': data['credential'], 'paired_at': now, 'rotated_at': now,
                                              'center': settings.center_url()})
            self.refused.discard(_digest(code))
            self._set(state='paired', problem='', last_contact=now)
            logger.info('Pareado com a plataforma (casa %s).', str(data.get('home_name') or '')[:60])
            self.clear_option_code()
            return True, ''
        if status in (400, 403):
            self.refused.add(_digest(code))
            self._set(state='code_refused', problem='code')
            logger.warning('A plataforma recusou o código de pareamento (inválido, vencido ou já usado).')
            return False, 'code'
        if status == 429:
            self._set(problem='rate')
            return False, 'rate'
        self._set(problem='offline')
        return False, 'offline'

    def clear_option_code(self):
        """After pairing, the code leaves the add-on's options (Supervisor API; only inside Home Assistant)."""
        token = settings.ha_token()
        if not token:
            return
        stored = settings.file_options()  # the Supervisor replaces ALL the options: the others (Bom dia's) go back as they are
        if stored is None:  # without them, a write would erase every option: the (used) code stays there instead
            logger.warning('Não consegui ler as opções do add-on; o código de pareamento fica nelas (ele já não vale).')
            return
        center = str(settings.options().get('center_url') or settings.DEFAULT_CENTER)
        body = {'options': dict(stored, center_url=center, pairing_code='')}
        try:
            self.session.post(settings.supervisor_url() + '/addons/self/options', json=body, timeout=10, allow_redirects=False,
                              headers={'Authorization': 'Bearer ' + token})
        except requests.RequestException:
            logger.info('Não consegui limpar o código nas opções (ele já não vale).')

    # ---- jobs ----

    def poll_once(self, wait=POLL_WAIT):
        """A job (dict) or None; the center holds the call up to `wait` seconds."""
        status, data, headers = self._request('GET', f'jobs?wait={int(wait)}', timeout=wait + 20)
        self._set(last_contact=_now_iso(), problem='')
        try:
            self.retry_after = float(headers.get('Retry-After') or 0)
        except ValueError:
            self.retry_after = 0.0
        if status == 200 and isinstance(data, dict) and data.get('id'):
            return data
        if status in (204, 429):
            return None
        raise CenterError(status, (data or {}).get('error', '') if isinstance(data, dict) else '')

    def run_job(self, job):
        """The job's result. A job past its deadline is never run (the center gave up on it)."""
        deadline = _parse(job.get('deadline'))
        if deadline and datetime.now(timezone.utc) > deadline:
            return None
        kind, request = job.get('kind'), job.get('request')
        self._set(last_job=_now_iso())
        if kind == 'ha':
            return relay.execute(request)
        if kind == 'prefs':
            try:
                return {'ok': True, 'status': 200, 'data': prefs.apply_from_center((request or {}).get('version'), (request or {}).get('prefs'))}
            except ValueError as error:
                return {'ok': False, 'error': 'refused', 'detail': f'invalid: {error}'}
            except OSError:
                return {'ok': False, 'error': 'error', 'detail': 'could not write the preferences file'}
        if kind == 'preview':
            self._local.deadline = deadline  # the AI's answer must come before the center gives up on the job
            try:
                return {'ok': True, 'status': 200, 'data': prefs.preview((request or {}).get('prefs'), (request or {}).get('language'))}
            except ValueError as error:
                return {'ok': False, 'error': 'refused', 'detail': f'invalid: {error}'}
            finally:
                self._local.deadline = None
        if kind == 'ping':
            return {'ok': True, 'status': 200, 'data': {'pong': True, 'addon_version': settings.VERSION}}
        if kind == 'text_turn':  # 0.4.0 (lote WC1b): only with whatsapp_brain on or direct; refused otherwise, nothing runs
            if self.text_brain is None or settings.whatsapp_brain() == 'off':
                return {'ok': False, 'error': 'refused', 'detail': 'whatsapp_brain off'}
            return self.text_brain.text_turn(request if isinstance(request, dict) else {})
        return {'ok': False, 'error': 'invalid', 'detail': 'kind'}

    def answer(self, job, result, session=None):
        if result is None:
            return
        import json
        if len(json.dumps(result, ensure_ascii=False)) > MAX_RESULT:
            result = {'ok': False, 'error': 'too_big', 'detail': 'answer of Home Assistant too large'}
        status, _, _ = self._request('POST', f'jobs/{job["id"]}/result', result, timeout=30, session=session)
        if status not in (200, 409):
            raise CenterError(status)

    def text_job(self, job):
        """0.4.0: a `text_turn` job in a thread of its own (it waits for the center's brain and runs calls), so the poll loop never waits
        for it. At most MAX_TEXT_JOBS at once: one more is answered `busy` at once. Nothing of the job is logged (codes only)."""
        with self.lock:
            busy = self.text_jobs >= MAX_TEXT_JOBS
            if not busy:
                self.text_jobs += 1
        if busy:
            self._answer_text(job, {'ok': False, 'error': 'busy', 'detail': 'text turns'})
            return None

        def run():
            try:
                try:
                    result = self.run_job(job)
                except Exception as error:  # never data in the log
                    logger.warning('Tarefa de mensagem falhou (%s).', error.__class__.__name__)
                    result = {'ok': False, 'error': 'error', 'detail': 'unexpected'}
                self._answer_text(job, result)
            finally:
                with self.lock:
                    self.text_jobs -= 1
        thread = threading.Thread(target=run, name='iq-edge-text', daemon=True)
        thread.start()
        return thread

    def _answer_text(self, job, result):
        try:
            self.answer(job, result, session=self.text_session)
        except (Revoked, requests.RequestException, CenterError) as error:
            logger.info('Não consegui responder uma tarefa de mensagem (%s).', error.__class__.__name__)

    # ---- the Bom dia's text by the center's AI (briefing-compose) ----

    def compose(self, payload):
        """POST briefing-compose (contract v2, lote A5) → {"text", "picks", "model", "words"}. One try, 45 s at most (less inside a
        preview job, so the answer beats the job's deadline). Any failure → NoAI(reason); the body (names, headlines) is never logged.
        401/410 are not handled here (the loop forgets a revoked credential, as for the other calls): here they only mean "no AI"."""
        if not self.paired():
            raise NoAI('unpaired')
        timeout = COMPOSE_TIMEOUT
        deadline = getattr(self._local, 'deadline', None)
        if deadline:
            left = (deadline - datetime.now(timezone.utc)).total_seconds() - 5
            if left < 3:
                raise NoAI('deadline')
            timeout = min(timeout, left)
        try:
            status, data, _ = self._request('POST', 'briefing-compose', payload, timeout=timeout, session=self.ai_session)
        except Revoked:
            status, data = 401, None
        except requests.Timeout:
            status, data = 'timeout', None
        except requests.RequestException:
            status, data = 'offline', None
        if status == 200 and isinstance(data, dict) and isinstance(data.get('text'), str) and data['text'].strip():
            self._ai_status(True)
            return data
        reason = 'bad_response' if status == 200 else status if isinstance(status, str) else COMPOSE_ERRORS.get(status, f'http_{status}')
        self._ai_status(False, reason)
        raise NoAI(reason)

    def _ai_status(self, ok, reason=''):
        with self.lock:
            self.ai = {'ok': ok, 'at': _now_iso(), 'reason': reason}

    # ---- where a spoken request goes (voice-route, lote J1b) ----

    def voice_route(self, text, language, budget=None):
        """POST voice-route (contract v2) -> {"route": "local"|"agent", "category", "sensitive", "confidence", "engine", "reason", "ms"}.
        One try and `budget` seconds in all (the person is waiting): the call runs in its own thread and is left behind when it is
        late (its own connect/read timeouts end it). Any failure -> NoRoute(reason): the router sends the request to the agent.
        The text goes only in the body of this call: never in a log, a counter or an error. Not for text over 500 characters
        (the caller checks). A `sensitive` answer never stays local."""
        if not self.paired():
            raise NoRoute('unpaired')
        budget = ROUTE_BUDGET if budget is None else budget
        body = {'text': str(text), 'language': str(language or 'pt')[:16]}
        done = queue.Queue(maxsize=1)

        def ask():
            try:
                done.put(self._request('POST', 'voice-route', body, timeout=(min(1.0, budget), budget), session=self.route_session))
            except Revoked:
                done.put((401, None, None))
            except requests.Timeout:
                done.put(('timeout', None, None))
            except Exception:  # offline, and anything unexpected: the request still goes to the agent
                done.put(('offline', None, None))
        threading.Thread(target=ask, name='iq-edge-route', daemon=True).start()
        try:
            status, data, _ = done.get(timeout=budget)
        except queue.Empty:
            raise NoRoute('timeout') from None
        if status != 200:
            raise NoRoute(status if isinstance(status, str) else ROUTE_ERRORS.get(status, f'http_{status}'))
        route = data.get('route') if isinstance(data, dict) else None
        if route not in ('local', 'agent'):
            raise NoRoute('bad_response')
        sensitive = data.get('sensitive') is True
        category = data.get('category') if data.get('category') in ROUTE_CATEGORIES else 'unknown'
        engine = data.get('engine') if data.get('engine') in ('jev', 'simulated', 'none') else 'none'
        return {'route': 'agent' if sensitive else route, 'category': category, 'sensitive': sensitive, 'engine': engine,
                'reason': str(data.get('reason') or '')[:40]}

    # ---- a general conversation answered by the center's Claude (voice-chat, 0.2.7) ----

    @staticmethod
    def _chat_history(history):
        """The history as the center takes it: [{"role": "user"|"assistant", "text": 1 to 600 characters}], the newest 6, oldest first,
        always starting with a `user` turn (the center drops a first turn of the assistant)."""
        items = []
        for item in history or ():
            role, text = (item.get('role'), item.get('text')) if isinstance(item, dict) else (None, None)
            if role in ('user', 'assistant') and isinstance(text, str) and text.strip():
                items.append({'role': role, 'text': text.strip()[:MAX_CHAT_TURN]})
        items = items[-MAX_CHAT_HISTORY:]
        while items and items[0]['role'] != 'user':
            items.pop(0)
        return items

    @staticmethod
    def _chat_body(text, language, history):
        """The voice-chat request body as bytes: JSON in UTF-8 without escapes, at most MAX_CHAT_BODY bytes. When it is bigger, history
        goes from the oldest on (what is left still starts with a `user` turn), and with none if need be: the text (500 characters at
        most) always fits."""
        body = {'text': text, 'language': language}
        items = list(history)
        while True:
            if items:
                body['history'] = items
            else:
                body.pop('history', None)
            raw = json.dumps(body, ensure_ascii=False).encode('utf-8')
            if len(raw) <= MAX_CHAT_BODY or not items:
                return raw
            items = items[1:]
            while items and items[0]['role'] != 'user':
                items = items[1:]

    def voice_chat(self, text, language, history=(), budget=None):
        """POST voice-chat (contract v2) {"text", "language", "history"} -> {"answer": "ok", "speech", "engine", "ms"} or {"answer": "none",
        "reason", "ms"}. Returns the speech (a str, 1 to 800 characters). One try and `budget` seconds in all (the person is waiting): the
        call runs in its own thread and is left behind when it is late. Anything but a 200 with `answer: ok` and a speech -> NoChat(reason):
        the router sends the request to the main agent. The words (text, history, speech) go only in the body of this call and in the
        return value: never in a log, a counter or an error. Not for text over 500 characters (the caller checks). `history` is a list of
        {"role", "text"} (at most 6 are sent, starting with a `user` turn; the oldest go first when the body would pass 8,000 bytes)."""
        if not self.paired():
            raise NoChat('unpaired')
        text = str(text).strip()
        if not text or len(text) > MAX_CHAT_TEXT:
            raise NoChat('invalid')
        budget = CHAT_BUDGET if budget is None else budget
        body = self._chat_body(text, str(language or 'pt')[:16], self._chat_history(history))
        done = queue.Queue(maxsize=1)
        timeout = (min(CHAT_TIMEOUT[0], budget), min(CHAT_TIMEOUT[1], budget))

        def ask():
            try:
                done.put(self._request('POST', 'voice-chat', timeout=timeout, session=self.chat_session, raw=body))
            except Revoked:
                done.put((401, None, None))
            except requests.Timeout:
                done.put(('timeout', None, None))
            except Exception:  # offline, and anything unexpected: the request still goes to the main agent
                done.put(('offline', None, None))
        threading.Thread(target=ask, name='iq-edge-chat', daemon=True).start()
        try:
            status, data, _ = done.get(timeout=budget)
        except queue.Empty:
            raise NoChat('timeout') from None
        if status != 200:
            raise NoChat(status if isinstance(status, str) else ROUTE_ERRORS.get(status, f'http_{status}'))
        if not isinstance(data, dict):
            raise NoChat('bad_response')
        if data.get('answer') == 'ok':
            speech = data.get('speech')
            if isinstance(speech, str) and speech.strip():
                return speech.strip()[:MAX_CHAT_SPEECH]
            raise NoChat('empty')
        if data.get('answer') == 'none':
            reason = data.get('reason')
            raise NoChat(reason if reason in CHAT_REASONS else 'bad_response')
        raise NoChat('bad_response')

    # ---- one round trip of a spoken turn answered by the center's brain (voice-turn, contract v3, 0.3.0) ----

    def voice_turn(self, body, budget=TURN_WAIT):
        """POST voice-turn with X-IQ-Edge-Contract: 3: `body` is a start ({text, language, conversation_id, room, speaker, time_zone, city,
        entities}) or a continue ({turn_id, results}). Returns the center's answer, a dict whose `status` is "calls" or "done" (brain.py
        checks the rest: it never trusts the center). One try and `budget` seconds in all (at most TURN_WAIT): the call runs in its own
        thread and is left behind when it is late. Anything else -> NoTurn(reason). The words and the home data go only in the body of
        this call: never in a log, a counter or an error."""
        if not self.paired():
            raise NoTurn('unpaired')
        budget = min(TURN_WAIT, budget)
        if budget <= 0.5:
            raise NoTurn('timeout')
        raw = json.dumps(body, ensure_ascii=False).encode('utf-8')
        if len(raw) > MAX_TURN_BODY:
            raise NoTurn('too_big')
        done = queue.Queue(maxsize=1)
        timeout = (min(TURN_CONNECT, budget), budget)

        def ask():
            try:
                done.put(self._request('POST', 'voice-turn', timeout=timeout, session=self.turn_session, raw=raw, contract=TURN_CONTRACT))
            except Revoked:
                done.put((401, None, None))
            except requests.Timeout:
                done.put(('timeout', None, None))
            except Exception:  # offline, and anything unexpected: a short spoken failure, never another agent
                done.put(('offline', None, None))
        threading.Thread(target=ask, name='iq-edge-turn', daemon=True).start()
        try:
            status, data, _ = done.get(timeout=budget)
        except queue.Empty:
            raise NoTurn('timeout') from None
        if status != 200:
            raise NoTurn(status if isinstance(status, str) else TURN_ERRORS.get(status, f'http_{status}'))
        if not isinstance(data, dict) or data.get('status') not in ('calls', 'done'):
            raise NoTurn('bad_response')
        return data

    # ---- 0.4.1: where the family's WhatsApp messages act (the tab's "WhatsApp age em") ----

    @staticmethod
    def _family_member(item):
        """One member as the center answers it → {id, name, places: [{id, name}], current}, or None when anything is off (the whole answer is
        then not used: the tab never shows a half-read list). `current` must be one of the places. (The center lists only members with more
        than one place; the tab checks it again, so a member with one is never offered a choice.)"""
        if not isinstance(item, dict) or not isinstance(item.get('places'), list) or len(item['places']) > MAX_FAMILY:
            return None
        ident, name, current = item.get('id'), item.get('name'), item.get('current')
        places = [{'id': p['id'], 'name': p['name']} for p in item['places']
                  if isinstance(p, dict) and isinstance(p.get('id'), str) and p['id'] and isinstance(p.get('name'), str) and p['name'].strip()]
        if not (isinstance(ident, str) and ident and isinstance(name, str) and name.strip()) or len(places) != len(item['places']) or not places:
            return None
        if current not in [p['id'] for p in places]:
            return None
        return {'id': ident, 'name': name, 'places': places, 'current': current}

    def family_places(self):
        """POST family-places → the members of this home with more than one place, [{id, name, places: [{id, name}], current}], read from the
        center each time; None when the center did not answer well (not paired, offline, slow, an older center that does not know the route,
        a refusal, a malformed answer): the tab then says so, in one line, and shows no form. No phone comes from the center and nothing is logged."""
        if not self.paired():
            return None
        try:
            status, data, _ = self._request('POST', 'family-places', {}, timeout=FAMILY_TIMEOUT, session=self.family_session)
        except (Revoked, requests.RequestException):
            return None
        members = data.get('members') if status == 200 and isinstance(data, dict) else None
        if not isinstance(members, list) or len(members) > MAX_FAMILY:
            return None
        found = [self._family_member(item) for item in members]
        return None if None in found else found

    def family_set(self, member_id, place_id):
        """POST family-place-set → ('', {id, name}) when the center now has `place_id` as the member's place, else (code, None) and nothing is
        assumed saved: the center's 422 code (`invalid`, `member`, `place`), `offline` (no answer in time) or `unknown` (an older center, a
        malformed answer, anything else)."""
        if not self.paired():
            return 'offline', None
        try:
            status, data, _ = self._request('POST', 'family-place-set', {'member_id': str(member_id), 'place': str(place_id)},
                                            timeout=FAMILY_TIMEOUT, session=self.family_session)
        except (Revoked, requests.RequestException):
            return 'offline', None
        if status == 200 and isinstance(data, dict) and data.get('ok') is True and isinstance(data.get('current'), dict):
            current = data['current']
            if isinstance(current.get('id'), str) and isinstance(current.get('name'), str):
                return '', {'id': current['id'], 'name': current['name']}
        code = data.get('error') if status == 422 and isinstance(data, dict) else ''
        return (code if code in FAMILY_CODES else 'unknown'), None

    # ---- 0.5.0: the dashboard card's automations (panel.py) ----

    def panel_call(self, route, body, timeout=PANEL_TIMEOUT):
        """POST one of PANEL_ROUTES → (status, data): the HTTP status and the JSON answer, or a code instead of the status when there is no
        answer: 'unpaired', 'timeout', 'offline' (a 401 comes back as 401: the poll loop decides whether to forget the credential). One try.
        THREADS: called from the tab server's request threads (web.Server, a thread per request), with panel_session, never the loop's
        session nor self.lock: while an approve, undo or delete waits here (the center holds its answer until this home's `ha` jobs ran),
        Center.run keeps polling and running those jobs in its own thread. Nothing of the body (the words of a request) is logged."""
        if route not in PANEL_ROUTES:
            raise ValueError('route')
        if not self.paired():
            return 'unpaired', None
        try:
            status, data, _ = self._request('POST', route, body, timeout=timeout, session=self.panel_session)
        except Revoked:
            return 401, None
        except requests.Timeout:
            return 'timeout', None
        except requests.RequestException:
            return 'offline', None
        return status, data

    # ---- heartbeat, rotation, the client's Bom dia, unpair ----

    def heartbeat(self):
        version, health, programs, time_zone = relay.home_snapshot()
        if time_zone:
            self.time_zone = time_zone
        body = {'ha_version': version, 'addon_version': settings.VERSION, 'health': health,
                'whatsapp_brain': settings.whatsapp_brain(),  # 0.4.0: the center checks it before it sends a text turn
                'automations_panel': settings.automations_panel()}  # 0.5.0: the center checks it before the dashboard's automations
        if programs:
            body['programs'] = programs
        status, _, _ = self._request('POST', 'heartbeat', body)
        if status != 200:
            raise CenterError(status)
        self.last_heartbeat = self.clock()

    def rotate_if_due(self):
        data = self.credential()
        rotated = _parse(data.get('rotated_at') or data.get('paired_at'))
        if not data or (rotated and (datetime.now(timezone.utc) - rotated).total_seconds() < ROTATE_EVERY):
            return False
        status, answer, _ = self._request('POST', 'rotate', {})
        if status != 200 or not isinstance(answer, dict) or not answer.get('credential'):
            raise CenterError(status)
        settings.write_json(self.path(), dict(data, credential=answer['credential'], rotated_at=_now_iso()))  # the old one works 5 min more
        logger.info('Credencial trocada (rotina de 30 dias).')
        return True

    def send_prefs(self, values, user=None):
        """The client's Bom dia to the center → the version number there, or None (no connection: sent later by the loop)."""
        if not self.paired():
            return None
        body = {'prefs': values}
        if user and user.get('name'):
            body['user'] = {'id': str(user.get('id') or '')[:80], 'name': str(user['name'])[:60]}
        try:
            status, answer, _ = self._request('POST', 'prefs', body)
        except (requests.RequestException, Revoked):
            return None
        if status == 200 and isinstance(answer, dict) and isinstance(answer.get('version'), int):
            return answer['version']
        if status == 422:
            raise ValueError((answer or {}).get('message', 'prefs') if isinstance(answer, dict) else 'prefs')
        return None

    def sync_pending(self):
        pending = prefs.pending()
        if not pending:
            return
        version = self.send_prefs(prefs.load()[1], pending.get('user'))
        if version:
            prefs.mark_synced(version)

    def unpair(self, user=None):
        """"Desparear" in the tab: the center revokes it; locally the credential is forgotten. False = no connection (nothing changed)."""
        body = {'user': {'name': str((user or {}).get('name') or '')[:60]}} if user else {}
        try:
            status, _, _ = self._request('POST', 'unpair', body)
        except Revoked:
            status = 401
        except requests.RequestException:
            return False
        if status in (200, 401):
            self.forget('unpaired')
            logger.info('Despareado pela aba IQ.')
            return True
        return False

    # ---- the loop ----

    def step(self):
        """One turn of the loop (tests call it directly): pair from the options, or heartbeat/rotate/sync when due, then one poll and its
        job. Returns the seconds to wait before the next turn."""
        if not self.paired():
            code = settings.pairing_code()
            if code and _digest(code) not in self.refused:
                ok, reason = self.pair(code)
                return 0 if ok else 5 if reason != 'offline' else self._backoff()
            return 5
        try:
            if self.clock() - self.last_heartbeat >= HEARTBEAT_EVERY:
                self.heartbeat()
                self.rotate_if_due()
                self.sync_pending()
            job = self.poll_once()
            self.failures = 0
            if job and job.get('kind') == 'text_turn':  # 0.4.0: never blocks the poll loop
                self.text_job(job)
                return 0
            if job:
                self.answer(job, self.run_job(job))
                return 0
            return self.retry_after
        except Revoked:
            self.forget('revoked', 'revoked')
            logger.warning('A plataforma não reconhece mais esta casa (despareada): gere um novo código.')
            return 5
        except (requests.RequestException, CenterError) as error:
            self._set(problem='offline')
            logger.info('Sem contato com a plataforma (%s); tentando de novo.', error.__class__.__name__)
            return self._backoff()

    def _backoff(self):
        self.failures += 1
        return BACKOFF[min(self.failures - 1, len(BACKOFF) - 1)]

    def run(self):
        while not self.stop.is_set():
            try:
                wait = self.step()
            except Exception:  # never stop the add-on; never the credential in the log
                logger.exception('Erro inesperado no ciclo da plataforma.')
                wait = self._backoff()
            if wait:
                self.stop.wait(wait)
