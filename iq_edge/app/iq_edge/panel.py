"""0.5.0 (lote AU3): "Automações pelo painel", the bridge between the home's dashboard card (page "Automações" of the card) and the IQ
center. The card calls /painel/v1/<name> on this add-on through Home Assistant ingress (same origin, the signed-in person's own session);
each call is passed to ONE edge route of the center (Center.panel_call) and the center's answer is mapped to the card's contract (the
center's docs PAINEL_AUTOMACOES.md and EDGE_CONTRACT.md, "Automações pelo painel"):

  GET  state                    → POST automation-state {}                         + csrf; off / not_admin / center when it cannot be used
  POST draft {text, base?}      → POST automation-draft {text, base?, user}
  GET  draft?id=<draft id>      → POST automation-draft-get {id} (then {id, results}): working, ready or failed; NEVER checking
  POST act {id, action, name?}  → POST automation-act {id, action, name?, user}
  GET  list                     → POST automation-list {}

GATES, in this order: only the Supervisor's ingress proxy (web.py's peer check: anyone else gets 403); the option automations_panel `on`
(otherwise `off`, and neither Home Assistant nor the center is asked anything); every POST carries the anti-CSRF token `GET state` gave
(header X-IQ-Csrf, tied to the Home Assistant user id; wrong or missing = 401, so the card opens a new session, reads `state` again and
tries once more); the Home Assistant user (X-Remote-User-Id, set by the Supervisor) is an ADMIN: Home Assistant's own websocket command
`config/auth/list` says so (active, not a system user, and the owner or in the group system-admin), kept ADMIN_TTL seconds. When the check
cannot be made (no user id, no websocket, a refusal, a malformed answer) the answer is `not_admin`: never allowed. `GET state` answers
in every case (on: false with why off / not_admin / center), so the card can show one plain line.

VALIDATION. When the center's draft is `checking`, this add-on runs Home Assistant's own `validate_config` (websocket) on the triggers,
conditions and actions of each configuration the center sent (`main`, and `suggestion` when there is one) and calls the same route again
with {id, results}; that answer is the card's (ready or failed). When Home Assistant cannot be asked now, the card gets `working` and the
next question tries again (the center fails a draft stuck for 120 s). One validation per draft at a time.

`automation.entity_id`: the center sends ''. Before a proposal goes to the card, the add-on looks the automation up in Home Assistant's
states (the `automation.*` row whose attributes.id is the automation's id) and fills it, or leaves ''.

THREADS. Each call runs in the tab server's own request thread (web.Server: one thread per request) and reaches the center through
Center.panel_session: never the poll loop's session or lock. approve, undo and delete make the center wait on `ha` jobs of this same home;
Center.run keeps polling and running them in its own thread meanwhile, and the tab keeps answering (tests/test_panel.py proves both).

PRIVACY. The words of a request live only in memory, for the life of the call (the center keeps them with the record, as the owner
decided). Nothing of a body, a proposal or Home Assistant's answers goes to the log or to a file: the log gets short codes only."""
import hashlib
import hmac
import json
import logging
import re
import secrets
import threading
import time
from urllib.parse import parse_qs

from . import relay, settings
from .brain import ws_command
from .center import PANEL_ACT_TIMEOUT

logger = logging.getLogger('iq_edge.panel')

PREFIX = '/painel/v1/'
METHODS = {'state': ('GET',), 'draft': ('GET', 'POST'), 'act': ('POST',), 'list': ('GET',)}
ACTIONS = ('approve', 'discard', 'include', 'rename', 'undo', 'delete')  # all with PANEL_ACT_TIMEOUT: approve, undo, delete and the
# rename of an automation that is on read and write the home through this home's own `ha` jobs before the center answers
CODES = ('off', 'not_admin', 'center', 'cap', 'busy', 'invalid', 'gone', 'changed', 'failed')  # the card's contract; anything else = center
REASONS = ('off', 'unpaired', 'offline', 'old_addon', 'option_off')  # why the center says it is off (only for this add-on's log)
PANEL_READS = ('config/auth/list', 'validate_config')  # the only websocket commands sent here: both only read
ADMIN_GROUP = 'system-admin'
ADMIN_TTL = 60.0  # seconds an admin check is kept (a user who stops being admin keeps access at most this long)
MAX_CACHED = 50
WS_TIMEOUT = 5.0
MAX_BODY = 8 * 1024  # a POST's body (the request's words are at most 600 characters)
MIN_TEXT, MAX_TEXT, MAX_NAME = 3, 600, 60
MAX_ITEMS = 50
MAX_MESSAGE = 300
MAX_ERROR = 200  # characters of Home Assistant's validation error sent to the center
MAX_CHANGE_NAME, MAX_CHANGE_TEXT = 120, 200  # 0.5.1 (lote AU6): the limits of P.change's name (1 to) and text (0 to), as the card takes them
ID = re.compile(r'[A-Za-z0-9_.:-]{1,100}')  # a draft or proposal id, as the card takes it
ENTITY = re.compile(r'automation\.[a-z0-9_]+')
P_KEYS = ('id', 'state', 'name', 'when', 'if', 'then', 'sensitive', 'suggestion', 'request', 'automation', 'created_at', 'can', 'change')
ENTITY_WAITS = (0.5, 0.5)  # after approve or undo: Home Assistant creates the automation's entity a moment after the write
SAY = {  # one plain sentence in Portuguese per refusal the card shows (the center's own sentence wins when it sends one)
    'option_off': 'A opção automations_panel do add-on IQ está desligada.',
    'not_admin': 'Só um administrador do Home Assistant pode criar automações por aqui.',
    'admin_unknown': 'Não consegui confirmar no Home Assistant que você é administrador. Tente de novo em instantes.',
    'csrf': 'A sessão com o add-on acabou. Abra a página de novo.',
    'unpaired': 'O add-on IQ desta casa não está pareado com a central.',
    'center': 'A central da IQ não respondeu. Nada mudou na casa.',
    'unsure': 'A central da IQ não respondeu a tempo. Confira a lista antes de tentar de novo.',
    'old_center': 'A central da IQ ainda não tem as automações pelo painel. Nada mudou na casa.',
    'rate': 'A central da IQ pediu uma pausa. Tente de novo em instantes.',
    'bad_check': 'Não deu para conferir a automação no Home Assistant. Nada mudou na casa.',
    'no_trigger': 'A automação precisa de um gatilho e de uma ação.',
    'invalid': 'Pedido inválido.',
    'text': 'Escreva o pedido com 3 a 600 caracteres.',
    'name': 'O nome precisa ter de 1 a 60 caracteres.',
    'off': 'As automações pelo painel estão desligadas nesta casa.',
    'cap': 'O limite de uso de hoje acabou. Tente de novo amanhã.',
    'busy': 'Já há um pedido sendo montado nesta casa. Espere ele terminar.',
    'gone': 'Essa automação não existe mais ou já terminou.',
    'changed': 'A automação mudou na casa depois da proposta. Nada foi feito.',
    'failed': 'A casa não guardou a mudança. Nada mudou.',
}


def refusal(code, message=None):
    return {'ok': False, 'error': code, 'message': message or SAY.get(code) or SAY['center']}


def _message(value):
    return ' '.join(value.split())[:MAX_MESSAGE] if isinstance(value, str) else ''


def _who(user):
    """The Home Assistant user as the center takes it: its id and display name (the author: `painel: <name>`)."""
    return {'id': str(user.get('id') or '')[:80], 'name': str(user.get('name') or '')[:60]}


def _json(body):
    """A POST's JSON object, or None (missing, over MAX_BODY, not UTF-8, not JSON, not an object)."""
    if body is None:
        return None
    try:
        data = json.loads(body.decode('utf-8'))
    except (UnicodeDecodeError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _change(value):
    """0.5.1 (lote AU6): P.change as the card takes it: {name, text} (the name 1 to MAX_CHANGE_NAME characters, the text 0 to MAX_CHANGE_TEXT),
    or None (a proposal that creates a new automation, or anything that does not fit)."""
    if not isinstance(value, dict):
        return None
    name, text = value.get('name'), value.get('text')
    if not isinstance(name, str) or not 1 <= len(name) <= MAX_CHANGE_NAME or not isinstance(text, str) or len(text) > MAX_CHANGE_TEXT:
        return None
    return {'name': name, 'text': text}


def clean(item):
    """One proposal P as the card takes it: only the contract's keys; `automation` = {id, entity_id} or None; `change` ({name, text} or None)
    only when the center sent it. None when it has no id."""
    if not isinstance(item, dict) or not isinstance(item.get('id'), str) or not ID.fullmatch(item['id']):
        return None
    out = {key: item[key] for key in P_KEYS if key in item}
    if 'change' in out:
        out['change'] = _change(out['change'])
    automation = item.get('automation')
    if isinstance(automation, dict) and isinstance(automation.get('id'), str) and automation['id']:
        entity = automation.get('entity_id')
        out['automation'] = {'id': automation['id'], 'entity_id': entity if isinstance(entity, str) and ENTITY.fullmatch(entity) else ''}
    else:
        out['automation'] = None
    return out


class Panel:
    """The /painel/v1 calls. `token(user_id)` makes the anti-CSRF token (web.App gives its own); `ws(message)` runs one websocket read on
    Home Assistant (config/auth/list, validate_config); `call_ha` is relay.call_ha (the states, for entity_id). Tests give fakes."""

    def __init__(self, center, token=None, ws=None, call_ha=None, clock=time.monotonic, sleep=time.sleep):
        self.center = center
        secret = secrets.token_bytes(32)
        self.token = token or (lambda user_id: hmac.new(secret, b'painel\0' + (user_id or '-').encode(), hashlib.sha256).hexdigest()[:40])
        self.ws = ws or (lambda message: ws_command(message, WS_TIMEOUT, reads=PANEL_READS))
        self.call_ha = call_ha or relay.call_ha
        self.clock, self.sleep = clock, sleep
        self.lock = threading.Lock()
        self.admins = {}  # user id → (expires, True | False)
        self.checking = set()  # draft ids being validated now
        self.reason = None  # the center's last `reason` (logged when it changes)
        self.admin_failing = False

    # ---- one call ----

    def serve(self, method, path, user, csrf='', body=None):
        """One /painel/v1 call → (HTTP status, JSON object). `path` with its query string; `user` = {id, name} from the Supervisor's
        headers; `csrf` = the header X-IQ-Csrf; `body` = the POST's bytes (None: missing or over MAX_BODY)."""
        name, _, query = path[len(PREFIX):].partition('?')
        allowed = METHODS.get(name)
        if allowed is None:
            return 404, {'ok': False, 'error': 'not_found'}
        if method not in allowed:
            return 405, {'ok': False, 'error': 'method'}
        if name == 'state':
            return 200, self.state(user)
        if settings.automations_panel() != 'on':
            return 200, refusal('off', SAY['option_off'])
        if method == 'POST' and not self.csrf_ok(user, csrf):
            return 401, {'ok': False, 'error': 'csrf', 'message': SAY['csrf']}
        admin = self.is_admin(user.get('id'))
        if admin is not True:
            return 200, refusal('not_admin', SAY['not_admin'] if admin is False else SAY['admin_unknown'])
        if method == 'GET':
            if name == 'list':
                return 200, self.listing()
            try:
                ident = (parse_qs(query, max_num_fields=5).get('id') or [''])[0] if len(query) <= 400 else ''
            except ValueError:  # more fields than that: not the card
                ident = ''
            return 200, self.draft_get(user, ident)
        data = _json(body)
        if data is None:
            return 200, refusal('invalid', SAY['invalid'])
        return 200, (self.draft(user, data) if name == 'draft' else self.act(user, data))

    def csrf_ok(self, user, sent):
        expected = self.token(str(user.get('id') or ''))
        return isinstance(sent, str) and bool(sent) and hmac.compare_digest(sent.encode('utf-8', 'replace'), expected.encode())

    # ---- who may: the option and the admin check ----

    def is_admin(self, user_id):
        """True when Home Assistant says this user is an admin (active, not a system user, owner or in system-admin); False when it says
        not (or does not know the user); None when it cannot be asked now (never allowed: the caller refuses)."""
        user_id = str(user_id or '')
        if not user_id:
            return None
        now = self.clock()
        with self.lock:
            cached = self.admins.get(user_id)
        if cached and cached[0] > now:
            return cached[1]
        try:
            users = self.ws({'type': 'config/auth/list'})
            if not isinstance(users, list):
                raise ValueError('bad_response')
        except Exception as error:  # offline, refused, malformed: could not check
            with self.lock:
                first, self.admin_failing = not self.admin_failing, True
            if first:
                logger.warning('Automações pelo painel: não consegui conferir no Home Assistant se o usuário é administrador (%s); recusado.',
                               error.__class__.__name__)
            return None
        found = [u for u in users if isinstance(u, dict) and u.get('id') == user_id]
        user = found[0] if len(found) == 1 else {}
        groups = user.get('group_ids') if isinstance(user.get('group_ids'), list) else []
        answer = (user.get('is_active') is True and user.get('system_generated') is not True
                  and (user.get('is_owner') is True or ADMIN_GROUP in groups))
        with self.lock:
            self.admin_failing = False
            if len(self.admins) >= MAX_CACHED:
                self.admins = {key: value for key, value in self.admins.items() if value[0] > now}
                if len(self.admins) >= MAX_CACHED:
                    self.admins.clear()
            self.admins[user_id] = (now + ADMIN_TTL, answer)
        return answer

    # ---- the five calls ----

    def state(self, user):
        """`GET state`: on (with the center's cap, today's spending and whether a draft runs) or on: false with why off · not_admin · center.
        Always with the user's csrf token. With the option off nothing is asked of Home Assistant or the center."""
        out = {'ok': True, 'on': False, 'why': 'off', 'csrf': self.token(str(user.get('id') or ''))}
        if settings.automations_panel() != 'on':
            return out
        if self.is_admin(user.get('id')) is not True:
            return dict(out, why='not_admin')
        status, data = self.center.panel_call('automation-state', {})
        if status == 'unpaired':
            self._note_reason('unpaired')
            return out
        if status != 200 or not isinstance(data, dict) or data.get('ok') is not True or not isinstance(data.get('on'), bool):
            self._center_failed('automation-state', status, data)
            return dict(out, why='center')
        if not data['on']:
            self._note_reason(data.get('reason'))
            return out
        self._note_reason('')
        out.update(on=True, why='', busy=data.get('busy') is True)
        for key in ('cap_usd', 'spent_today_usd'):
            if isinstance(data.get(key), str) and len(data[key]) <= 16:
                out[key] = data[key]
        return out

    def draft(self, user, data):
        """`POST draft` {text, base?} → {ok, draft}. The words go only to the center, in this call's body."""
        text = data.get('text')
        text = ' '.join(text.split()) if isinstance(text, str) else ''
        if not MIN_TEXT <= len(text) <= MAX_TEXT:
            return refusal('invalid', SAY['text'])
        base = data.get('base')
        if base in (None, ''):
            base = None
        elif not isinstance(base, str) or not ID.fullmatch(base):
            return refusal('invalid', SAY['invalid'])
        body = {'text': text, 'user': _who(user)}
        if base:
            body['base'] = base
        status, answer = self.center.panel_call('automation-draft', body)
        if status == 200 and isinstance(answer, dict) and answer.get('ok') is True:
            draft = answer.get('draft')
            if isinstance(draft, str) and ID.fullmatch(draft):
                return {'ok': True, 'draft': draft}
        return self._refused('automation-draft', status, answer)

    def draft_get(self, user, ident):
        """`GET draft?id=` → working · ready (P) · failed. A `checking` draft is validated here in Home Assistant and its results sent back
        at once (the answer to that is the card's); the card never sees `checking`."""
        if not ID.fullmatch(ident or ''):
            return refusal('gone', SAY['gone'])
        status, data = self.center.panel_call('automation-draft-get', {'id': ident})
        if status == 200 and isinstance(data, dict) and data.get('ok') is True and data.get('status') == 'checking':
            with self.lock:
                if ident in self.checking:  # another question is validating it now
                    return {'ok': True, 'status': 'working'}
                self.checking.add(ident)
            try:
                try:
                    results = self.validate(data.get('check'))
                except ValueError:
                    logger.info('Automações pelo painel: a central pediu uma validação fora do formato; rascunho descartado.')
                    self.center.panel_call('automation-act', {'id': ident, 'action': 'discard', 'user': _who(user)})
                    return {'ok': True, 'status': 'failed', 'error': 'center', 'message': SAY['bad_check']}
                if results is None:  # Home Assistant cannot be asked now: the next question tries again
                    return {'ok': True, 'status': 'working'}
                status, data = self.center.panel_call('automation-draft-get', {'id': ident, 'results': results})
            finally:
                with self.lock:
                    self.checking.discard(ident)
        if status == 200 and isinstance(data, dict) and data.get('ok') is True:
            kind = data.get('status')
            if kind in ('working', 'checking'):
                return {'ok': True, 'status': 'working'}
            if kind == 'ready':
                found = self._proposals([data.get('proposal')])
                if found:
                    return {'ok': True, 'status': 'ready', 'proposal': found[0]}
            if kind == 'failed':
                code = data.get('error') if data.get('error') in CODES else 'failed'
                return {'ok': True, 'status': 'failed', 'error': code, 'message': _message(data.get('message')) or SAY.get(code)}
            self._center_failed('automation-draft-get', 'bad_response', None)
            return refusal('center', SAY['center'])
        return self._refused('automation-draft-get', status, data)

    def act(self, user, data):
        """`POST act` {id, action, name?} → {ok} or {ok, proposal}. approve, undo, delete and the rename of an automation that is on wait
        (PANEL_ACT_TIMEOUT) while the center runs this home's `ha` jobs through the poll loop, which never waits for this call. `discard` also
        takes a running DRAFT's id. Without an answer the action may still have happened: the sentence says to check the list."""
        action = data.get('action')
        if action not in ACTIONS:
            return refusal('invalid', SAY['invalid'])
        ident = data.get('id')
        if not isinstance(ident, str) or not ID.fullmatch(ident):
            return refusal('gone', SAY['gone'])
        body = {'id': ident, 'action': action, 'user': _who(user)}
        if action == 'rename':
            name = data.get('name')
            name = ' '.join(name.split()) if isinstance(name, str) else ''
            if not 1 <= len(name) <= MAX_NAME:
                return refusal('invalid', SAY['name'])
            body['name'] = name
        status, answer = self.center.panel_call('automation-act', body, timeout=PANEL_ACT_TIMEOUT)
        if status == 200 and isinstance(answer, dict) and answer.get('ok') is True:
            found = self._proposals([answer['proposal']], wait=True) if answer.get('proposal') is not None else []
            return {'ok': True, 'proposal': found[0]} if found else {'ok': True}
        return self._refused('automation-act', status, answer, unsure=True)

    def listing(self):
        """`GET list` → {ok, items: [P, ...]} (at most MAX_ITEMS, newest first as the center sends them), entity ids filled."""
        status, data = self.center.panel_call('automation-list', {})
        if status == 200 and isinstance(data, dict) and data.get('ok') is True and isinstance(data.get('items'), list):
            return {'ok': True, 'items': self._proposals(data['items'][:MAX_ITEMS])}
        return self._refused('automation-list', status, data)

    # ---- Home Assistant: validate_config and the automation's entity ----

    def validate(self, check):
        """The center's `check` ([{key: main | suggestion, config}]) → {key: {valid, error?}}, one per item; None when Home Assistant cannot
        be asked now; ValueError when `check` is not in the contract's shape."""
        if not isinstance(check, list) or not 1 <= len(check) <= 2 or not all(isinstance(item, dict) for item in check):
            raise ValueError('check')
        keys = [item.get('key') for item in check]
        if 'main' not in keys or len(set(keys)) != len(keys) or not set(keys) <= {'main', 'suggestion'} \
                or not all(isinstance(item.get('config'), dict) for item in check):
            raise ValueError('check')
        results = {}
        for item in check:
            try:
                results[item['key']] = self._validate_one(item['config'])
            except Exception as error:  # no websocket, refused, malformed answer: not now
                logger.info('Automações pelo painel: não deu para validar no Home Assistant agora (%s); tento de novo na próxima pergunta.',
                            error.__class__.__name__)
                return None
        return results

    def _validate_one(self, config):
        """Home Assistant's validate_config on one automation's triggers, conditions and actions → {valid: true} or {valid: false, error}."""
        message = {'type': 'validate_config'}
        for plural, single in (('triggers', 'trigger'), ('conditions', 'condition'), ('actions', 'action')):
            value = config.get(plural, config.get(single))
            if value is not None:
                message[plural] = value
        if 'triggers' not in message or 'actions' not in message:
            return {'valid': False, 'error': SAY['no_trigger']}
        answer = self.ws(message)
        if not isinstance(answer, dict):
            raise ValueError('bad_response')
        errors = []
        for key in ('triggers', 'conditions', 'actions'):
            if key not in message:
                continue
            item = answer.get(key)
            if not isinstance(item, dict) or not isinstance(item.get('valid'), bool):
                raise ValueError('bad_response')
            if not item['valid']:
                errors.append(' '.join(str(item.get('error') or key).split())[:MAX_ERROR])
        return {'valid': False, 'error': errors[0]} if errors else {'valid': True}

    def _proposals(self, items, wait=False):
        """The proposals in the card's shape, with automation.entity_id filled from Home Assistant's states. `wait`: after approve or undo,
        an automation that is on but not in the states yet is looked for again (ENTITY_WAITS)."""
        out = [p for p in (clean(item) for item in items) if p]

        def missing():
            return [p for p in out if p['automation'] and not p['automation']['entity_id']]
        if missing():
            self._fill(missing())
            for pause in ENTITY_WAITS if wait else ():
                if not [p for p in missing() if p.get('state') == 'on']:
                    break
                self.sleep(pause)
                self._fill(missing())
        return out

    def _fill(self, proposals):
        """automation.entity_id = the `automation.*` state whose attributes.id is the automation's id ('' when Home Assistant has none)."""
        try:
            status, rows = self.call_ha('GET', '/api/states')
        except relay.RelayError:
            return
        if status != 200 or not isinstance(rows, list):
            return
        found = {}
        for row in rows:
            entity = row.get('entity_id') if isinstance(row, dict) else None
            attrs = row.get('attributes') if isinstance(row, dict) else None
            if isinstance(entity, str) and ENTITY.fullmatch(entity) and isinstance(attrs, dict) and isinstance(attrs.get('id'), str):
                found.setdefault(attrs['id'], entity)
        for proposal in proposals:
            proposal['automation']['entity_id'] = found.get(proposal['automation']['id'], '')

    # ---- the center's refusals and silences ----

    def _refused(self, route, status, data, unsure=False):
        """A refusal of the center as it came (a code of the contract and its sentence), or `center` when it did not answer well. `unsure`:
        an action without an answer may still have happened: the sentence says to check the list."""
        if status == 'unpaired':
            return refusal('off', SAY['unpaired'])
        if status == 200 and isinstance(data, dict) and data.get('ok') is False:
            code = data.get('error') if data.get('error') in CODES else 'center'
            return refusal(code, _message(data.get('message')) or SAY.get(code))
        self._center_failed(route, status, data)
        if status == 404:
            return refusal('center', SAY['old_center'])
        if status == 429:
            return refusal('center', SAY['rate'])
        return refusal('center', SAY['unsure'] if unsure and status in ('timeout', 'offline') else SAY['center'])

    @staticmethod
    def _center_failed(route, status, data):
        code = status if isinstance(status, str) else 'bad_response' if status == 200 else f'http_{status}'
        logger.info('Automações pelo painel: a central não respondeu bem a %s (%s).', route, code)

    def _note_reason(self, reason):
        """The center's reason for `off` goes to the log when it changes (a code of REASONS; never data)."""
        reason = '' if not reason else reason if reason in REASONS else 'other'
        with self.lock:
            changed, self.reason = reason != self.reason, reason
        if changed:
            if reason:
                logger.info('Automações pelo painel: a central diz que estão desligadas nesta casa (%s).', reason)
            else:
                logger.info('Automações pelo painel: a central diz que estão ligadas nesta casa.')
