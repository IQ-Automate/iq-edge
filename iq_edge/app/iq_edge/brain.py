"""0.3.0 (lote V1b, contract v3): the voice path where the IQ center's brain answers AND may make this home ACT. It runs only when the
option voice_brain is `on` (settings.voice_brain_on); with it off or empty the router is exactly what 0.2.7 was and nothing here runs.

Until 0.2.7 the add-on never called a Home Assistant service for the center. From 0.3.0, with this option on (and the home's switch on in
the center, which holds it and is off by default), a request SPOKEN in this home can make the center's assistant act, under the owner's
four guards. The center checks them; this module checks guards 2 and 3 AGAIN, on its own, before anything reaches Home Assistant:
  1. Only in answer to a request spoken here: a turn starts only from Router.handle (a sentence Home Assistant posted to the router's
     door). The jobs channel (relay.py) is unchanged: reads and configuration only, never /api/services/*.
  2. The closed list (ALLOWED, the same table as the center's business/voice_turn.py): a call runs only when its service is in the list for
     the entity's domain, every entity is one THIS turn sent to the center and is still exposed to the `conversation` assistant (a fresh
     read of Home Assistant's expose list, before each batch), and its data has only the fields allowed for that service, inside their
     limits. Anything else is answered to the center as {"ok": false, "error": "refused"} and nothing is called.
  3. A sensitive call (is_sensitive: opening a cover that is not a shade, curtain, blind, awning or shutter by the device_class THIS add-on
     sent, a cover without a class included; unlocking a lock; disarming an alarm; a switch, input_boolean, scene or script whose id or name
     speaks of a gate, a garage, a lock, an alarm...) runs only when it comes marked `confirmed` AND the center's previous answer in this
     same conversation was `confirm` at most 30 s ago AND the call is exactly one of the calls that answer held (`pending`), and only once.
     The add-on keeps that memory itself (one slot, like the center: any new turn consumes it).
  4. The switch per home lives in the center; this option is the home's own second switch.

The path of one request (handle):
  a. Home Assistant's own local assistant first (conversation.home_assistant, LOCAL_TIMEOUT): exact commands stay fast and work without
     internet. The rule for "Home Assistant understood": response_type `action_done` or `query_answer` = it acted or answered (its sentence
     is spoken); `error` with code `no_intent_match` or `no_valid_targets` = it did not understand, or found no such device (the center's
     brain tries); `error` with any other code (`failed_to_handle`, `unknown`...) = it understood and tried, so its sentence is spoken and
     the center is NOT asked (a second try could act twice); no answer at all (offline, an HTTP error, slower than LOCAL_TIMEOUT, a
     malformed answer) = the center's brain tries.
     The local assistant is SKIPPED (the request goes straight to the center, which asks for the spoken yes) when a confirmation is
     pending in this conversation, or, in a home that exposes at least one device that needs a confirmation to open (or whose exposure
     cannot be read), when the words have an open, raise, unlock or disarm verb (OPEN_VERBS, RAISE_VERBS, UNLOCK_VERBS, DISARM_VERBS),
     a word such as gate, garage, door, window, lock or alarm (AT_RISK_NOUNS), an "all" word with any cover verb (ALL_WORDS,
     OTHER_COVER_VERBS), or the name, an alias or the id of such a device (needs_center). Home Assistant's own assistant has no
     confirmation step: without this, "open the gate" or "raise the garage door" would open it at once.
  b. Otherwise a turn with the center (Center.voice_turn, contract 3): the words, the language, Home Assistant's conversation id, the area
     of the device that heard the request, the speaker's name (both from the integration's request), the home's time zone, the city
     (option voice_city) and the entities exposed to the `conversation` assistant (the integration's own list, which Home Assistant builds
     with the same exposure rule, joined with /api/states for the state and the contract's attributes; at most 400, devices first).
  c. The calls of each `calls` answer are checked (above), run in order (EXEC_WINDOW in all, HA_CALL_TIMEOUT each) and their results sent
     back, until the center answers `done`; its speech is spoken. When it asks to keep the conversation open (continue_conversation, or
     the confirmation question), the speech is made to end with a question mark: that is how Home Assistant (the chat log behind the
     Webhook Conversation integration) decides to listen again. Without that, the next "yes" still works through the conversation id.
  d. The classifier (voice-route), the general chat (voice-chat) and the old agent are never used here. A failure (not paired, offline,
     slow, an error of the contract) is a short spoken sentence at once, with no other agent to try.

Records: numbers and codes only (outcome, times, counts, refusal reasons). The words, the speech, the entity names and states of a turn
are never logged, counted or kept; the only things kept after a turn are the conversation ids (the local assistant's, as in 0.2.7) and,
for 30 s, the held calls' keys (service and entity ids) of a confirmation.

0.4.0 (lote WC1b): a TEXT TURN, only with the option whatsapp_brain `on` or `direct` (settings.whatsapp_brain; empty = off: the job is
refused and nothing runs). A registered member of this home wrote to the IQ business WhatsApp; the center sends a job `text_turn` with a
one-time `origin` (never the words). text_turn opens a voice-turn with {origin, direct, time_zone, city, entities}: no words, no local
assistant, no room, no speaker; the entities are Home Assistant's expose list for the `conversation` assistant. The calls are checked as in
voice (guard 2 the same), with one difference for guard 3: a sensitive call runs only when it comes marked `direct` AND this option is
`direct` (the center marks it only for a member the IQ owner allowed); never by a confirmation, and with `on` never at all. The job's answer
is {"ok": true, "data": {"outcome"}}: the reply to the member never comes to the home. center.py runs each text turn in its own thread."""
import hashlib
import json
import logging
import re
import secrets
import threading
import time
import unicodedata
from collections import Counter, namedtuple

from . import relay, settings
from .center import MAX_TURN_BODY, NoTurn

logger = logging.getLogger('iq_edge.brain')

LOCAL_AGENT = 'conversation.home_assistant'
LOCAL_TIMEOUT = 5.0  # seconds: Home Assistant's own assistant answers in well under a second when it understands
LOCAL_NOT_UNDERSTOOD = ('no_intent_match', 'no_valid_targets')  # the only error codes that send the request on to the center
TURN_SECONDS = 45.0  # the whole request in this mode: the center's 30 s turn, the round trips and the home's calls (DOCS: integration timeout 90 s)
MAX_TRIPS = 8  # `calls` answers in one turn (the center stops at 6 model rounds)
EXEC_WINDOW = 12.0  # seconds to run the calls of one answer (the center drops a turn not continued within 15 s)
HA_CALL_TIMEOUT = 10.0  # each call to Home Assistant (contract v3)
PENDING_SECONDS = 30.0  # a confirmation question waits this long for the yes (the center's PENDING_TTL)
AREA_CACHE_SECONDS = 300.0  # Home Assistant's area names (only for the room of the device that heard the request)
CONFIG_CACHE_SECONDS = 3600.0  # the home's time zone, when the heartbeat has not brought it yet
WS_TIMEOUT = 5.0
MAX_TEXT = 500
MAX_ENTITIES = 400
MAX_CALLS = 10
MAX_ACT_IDS = 30
MAX_STATE_IDS = 10
MAX_PENDING = 3
MAX_SPEECH = 2000
TEXT_SECONDS = 50.0  # 0.4.0: a whole text turn (the center waits 60 s for the job's answer)
CUT_STRING, CUT_LIST = 255, 50

# Guard 2: the closed list, the SAME as the center's (business/voice_turn.py ALLOWED; docs/EDGE_CONTRACT.md "A lista fechada"). {domain:
# {service: the data fields it takes}}. Never configuration, automations, events, templates, alarms, buttons, lock.open or cover.toggle.
# A change here is a change of the owner's promise: tests/test_brain.py pins this table.
_ON_OFF = {'turn_on': (), 'turn_off': (), 'toggle': ()}
ALLOWED = {
    'light': {'turn_on': ('brightness_pct', 'color_temp_kelvin', 'rgb_color'), 'turn_off': (), 'toggle': ()},
    'switch': dict(_ON_OFF), 'input_boolean': dict(_ON_OFF), 'humidifier': dict(_ON_OFF),
    'fan': {'turn_on': ('percentage',), 'turn_off': (), 'toggle': (), 'set_percentage': ('percentage',)},
    'climate': {'turn_on': (), 'turn_off': (), 'set_temperature': ('temperature', 'hvac_mode'), 'set_hvac_mode': ('hvac_mode',)},
    'media_player': {'turn_on': (), 'turn_off': (), 'toggle': (), 'volume_up': (), 'volume_down': (), 'volume_set': ('volume_level',),
                     'volume_mute': ('is_volume_muted',), 'media_play': (), 'media_pause': (), 'media_play_pause': (), 'media_stop': (),
                     'media_next_track': (), 'media_previous_track': (), 'select_source': ('source',)},
    'remote': {'turn_on': ('activity',), 'turn_off': (), 'toggle': ()},
    'cover': {'open_cover': (), 'close_cover': (), 'stop_cover': (), 'set_cover_position': ('position',)},
    'lock': {'lock': (), 'unlock': ()},
    'scene': {'turn_on': ()}, 'script': {'turn_on': ()},
}
NEEDS = {'set_temperature': 'temperature', 'set_percentage': 'percentage', 'volume_set': 'volume_level', 'volume_mute': 'is_volume_muted',
         'select_source': 'source', 'set_hvac_mode': 'hvac_mode', 'set_cover_position': 'position'}  # the field a service cannot go without
HVAC_MODES = ('off', 'heat', 'cool', 'heat_cool', 'auto', 'dry', 'fan_only')
# Guard 3, the same rule as the center's (SENSITIVE, SAFE_COVER_CLASSES, NAMED_DOMAINS, SENSITIVE_NAMES).
SENSITIVE = {'cover': ('open_cover', 'set_cover_position'), 'lock': ('unlock',), 'alarm_control_panel': ('alarm_disarm',)}
SAFE_COVER_CLASSES = ('shade', 'curtain', 'blind', 'awning', 'shutter')
NAMED_DOMAINS = ('switch', 'input_boolean', 'scene', 'script')
SENSITIVE_NAMES = re.compile(
    r'\b(?:portao|portoes|porton\w*|gates?|garag\w*|cochera\w*|destranc\w*|destrav\w*|desbloq\w*|unlock\w*|fechadura\w*|cerradura\w*|'
    r'deadbolt\w*|door\s?lock\w*|alarm\w*|desarm\w*|disarm\w*|interfone\w*|intercom\w*|buzzer\w*|'
    r'abr\w*\s+(?:a\s+|o\s+|la\s+|el\s+)?(?:porta|puerta)|open\w*\s+(?:the\s+)?(?:front\s+|back\s+|main\s+|side\s+)?doors?)\b')
# Words that keep a request away from Home Assistant's own assistant (step a), which would open or unlock with no question. Each item is
# one whole word (a regular expression) of the text in lower case without accents; tests/test_brain.py pins these lists.
OPEN_VERBS = (r'abr\w*', r'open\w*')  # abre, abrir, abra, ábrela; open, opens
RAISE_VERBS = (r'sobe', r'sobem', r'subir', r'suba', r'subam', r'sube', r'suben', r'levant\w*', r'ergu\w*', r'alz\w*', r'raise\w*', r'lift\w*',
               r'up')  # opening a cover without the word "open": sobe, levanta, ergue; sube, alza; raise, lift, up
UNLOCK_VERBS = (r'destranc\w*', r'destrav\w*', r'desbloq\w*', r'unlock\w*')
DISARM_VERBS = (r'desarm\w*', r'disarm\w*')
OTHER_COVER_VERBS = (r'fech\w*', r'close\w*', r'shut\w*', r'desc[eia]\w*', r'baix\w*', r'abaix\w*', r'lower\w*', r'down', r'cierr\w*',
                     r'baj\w*', r'lig\w*', r'enciend\w*', r'turn\s+on', r'par[ae]\w*', r'stop\w*')  # with ALL_WORDS: "fecha tudo", "liga tudo"
ALL_WORDS = (r'tud[oa]', r'tod[oa]s?', r'all', r'everything', r'every')
AT_RISK_NOUNS = (r'portao', r'portoes', r'porton\w*', r'gates?', r'garag\w*', r'cochera\w*', r'portas?', r'puertas?', r'doors?', r'janelas?',
                 r'ventanas?', r'windows?', r'fechadura\w*', r'cerradura\w*', r'locks?', r'deadbolt\w*', r'tranc\w*', r'trinco\w*', r'alarm\w*',
                 r'interfone\w*', r'intercom\w*', r'buzzer\w*')


def _words(*groups):
    return re.compile(r'\b(?:' + '|'.join(item for group in groups for item in group) + r')\b')


ACT_WORDS = _words(OPEN_VERBS, RAISE_VERBS, UNLOCK_VERBS, DISARM_VERBS)  # any of these, in a home with something that needs a yes
COVER_WORDS = _words(OPEN_VERBS, RAISE_VERBS, OTHER_COVER_VERBS)
ALL_WORD = _words(ALL_WORDS)
NOUN_WORDS = _words(AT_RISK_NOUNS)
# The attributes the contract takes for an entity (and the only ones a get_state result carries back).
ATTRS = ('brightness', 'color_temp_kelvin', 'temperature', 'current_temperature', 'target_temp_low', 'target_temp_high', 'hvac_modes',
         'hvac_action', 'fan_mode', 'unit_of_measurement', 'temperature_unit', 'device_class', 'volume_level', 'is_volume_muted', 'source',
         'source_list', 'media_title', 'app_name', 'current_position', 'percentage', 'preset_mode', 'entity_id', 'activity_list',
         'current_activity', 'options', 'humidity', 'current_humidity')
OUTCOMES = ('ok', 'confirm', 'confirmed', 'declined', 'off', 'cap', 'busy', 'timeout', 'rounds', 'failed')
WS_READS = ('homeassistant/expose_entity/list', 'config/area_registry/list')  # the only websocket commands sent: reads

ENTITY_ID = re.compile(r'[a-z0-9_]{1,40}\.[a-z0-9_]{1,80}')  # what the center takes
CONVERSATION = re.compile(r'[A-Za-z0-9_.:-]{1,128}')
LANGUAGE = re.compile(r'[A-Za-z]{2,8}(?:[-_][A-Za-z0-9]{1,8}){0,3}')
TIME_ZONE = re.compile(r'[A-Za-z_]{1,30}(?:/[A-Za-z0-9_+-]{1,30}){0,2}')
TURN_ID = re.compile(r'[0-9a-f]{32}')
ORIGIN = re.compile(r'[0-9a-f]{32}')  # 0.4.0: the one-time origin of a text turn
CALL_ID = re.compile(r'[A-Za-z0-9_-]{1,16}')
SERVICE_PATH = re.compile(r'/api/services/[a-z_]{1,40}/[a-z_]{1,40}')
CALL_KEYS = {'act': {'id', 'tool', 'service', 'entity_ids', 'data', 'confirmed'}, 'run_scene': {'id', 'tool', 'entity_id', 'confirmed'},
             'get_state': {'id', 'tool', 'entity_ids', 'confirmed'}}

# The add-on's own sentences (Portuguese, English, Spanish), for what the center cannot say.
SPOKEN = {
    'unavailable': ('Desculpe, o assistente não está disponível agora.', 'Sorry, the assistant is not available right now.',
                    'Perdón, el asistente no está disponible ahora.'),
    'timeout': ('Desculpe, demorei demais. Pode repetir?', 'Sorry, that took too long. Could you say it again?',
                'Perdón, tardé demasiado. ¿Puedes repetirlo?'),
    'rate': ('Muitos pedidos seguidos. Espere um pouco.', 'Too many requests in a row. Please wait a moment.',
             'Demasiadas solicitudes seguidas. Espera un poco.'),
    'too_long': ('Desculpe, o pedido ficou longo demais. Pode dizer de forma mais curta?', 'Sorry, that was too long. Could you say it in fewer words?',
                 'Perdón, fue demasiado largo. ¿Puedes decirlo más corto?'),
    'not_done': ('Não consegui fazer isso agora.', "I couldn't do that right now.", 'No pude hacerlo ahora.'),
    'done': ('Pronto.', 'Done.', 'Listo.'),
}
FAILURE_SENTENCE = {'turn': 'timeout', 'timeout': 'timeout', 'trips': 'timeout', 'rate': 'rate'}  # any other failure: 'unavailable'

# One checked call: `kind` 'service' (POST /api/services/<domain>/<service>) or 'read' (GET /api/states/<id>).
Plan = namedtuple('Plan', 'kind domain service ids data')


def fold(text):
    """Lower case, no accents, single spaces (the center's voice_brain.fold)."""
    text = unicodedata.normalize('NFD', str(text or '').lower())
    return ' '.join(''.join(c for c in text if unicodedata.category(c) != 'Mn').split())


def _lang(language):
    """0 Portuguese, 1 English, 2 Spanish (the center's rule)."""
    tag = str(language or '').split('-')[0].split('_')[0].lower()
    return 1 if tag == 'en' else 2 if tag == 'es' else 0


def sentence(code, language):
    return SPOKEN[code][_lang(language)]


def _short(value, size):
    """A one-line text of at most `size` characters, or None."""
    if not isinstance(value, str):
        return None
    value = ' '.join(value.split())[:size]
    return value or None


def _whole(value, low, high):
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return value if isinstance(value, int) and not isinstance(value, bool) and low <= value <= high else None


def _number(value, low, high):
    ok = isinstance(value, (int, float)) and not isinstance(value, bool) and value == value and low <= value <= high
    return value if ok else None


def clean_value(key, value):
    """The value of a data field when voice may send it (the center's limits), else None."""
    if key in ('brightness_pct', 'percentage', 'position'):
        return _whole(value, 0, 100)
    if key == 'color_temp_kelvin':
        return _whole(value, 1000, 12000)
    if key == 'rgb_color':
        parts = [_whole(v, 0, 255) for v in value] if isinstance(value, list) and len(value) == 3 else [None]
        return parts if None not in parts else None
    if key == 'temperature':
        return _number(value, -40, 130)
    if key == 'hvac_mode':
        return value if value in HVAC_MODES else None
    if key == 'volume_level':
        return _number(value, 0, 1)
    if key == 'is_volume_muted':
        return value if isinstance(value, bool) else None
    if key in ('source', 'activity'):
        return value.strip() if isinstance(value, str) and 1 <= len(value.strip()) <= 100 else None
    return None


def _label(entity):
    return fold(entity['id'].replace('_', ' ').replace('.', ' ') + ' ' + (entity.get('name') or ''))


def is_sensitive(domain, service, entity, data):
    """Guard 3 on this add-on's own data: True when the call needs the person's spoken yes. `entity` is the record this turn sent."""
    if service in SENSITIVE.get(domain, ()):
        if domain != 'cover':
            return True
        if service == 'set_cover_position' and data.get('position') == 0:
            return False  # closing
        return (entity.get('attrs') or {}).get('device_class') not in SAFE_COVER_CLASSES  # no class, or any other class: held
    return domain in NAMED_DOMAINS and bool(SENSITIVE_NAMES.search(_label(entity)))


def _at_risk(entity):
    """An exposed device that opening (or running) would need a confirmation for: a cover that is not a curtain or shade, a lock, an
    alarm, a relay, scene or script with a sensitive name."""
    domain = entity['id'].split('.', 1)[0]
    if domain == 'cover':
        return (entity.get('attrs') or {}).get('device_class') not in SAFE_COVER_CLASSES
    if domain in ('lock', 'alarm_control_panel'):
        return True
    return domain in NAMED_DOMAINS and bool(SENSITIVE_NAMES.search(_label(entity)))


def needs_center(text, entities, known=True):
    """True when Home Assistant's own assistant must not get this request (step a). Only a home that exposes at least one device that
    needs a confirmation to open (_at_risk) is at stake; `known` False (the exposure or the states could not be read) counts as such a
    home. There, the request goes to the center when it has an open, raise, unlock or disarm verb (ACT_WORDS), a word such as gate,
    garage, door, window, lock or alarm (AT_RISK_NOUNS), an "all" word with any cover verb ("fecha tudo", "liga tudo"), or the name, an
    alias or the id of such a device. A home with none of them: the local assistant may take everything."""
    folded = fold(text)
    risky = [entity for entity in entities.values() if _at_risk(entity)]
    if known and not risky:
        return False
    if ACT_WORDS.search(folded) or NOUN_WORDS.search(folded) or (ALL_WORD.search(folded) and COVER_WORDS.search(folded)):
        return True
    for entity in risky:
        names = [entity.get('name'), entity['id'].split('.', 1)[1].replace('_', ' ')] + list(entity.get('aliases') or ())
        for name in names:
            name = fold(name)
            if len(name) >= 3 and re.search(r'(?<![a-z0-9])' + re.escape(name) + r'(?![a-z0-9])', folded):
                return True
    return False


def call_key(call):
    """A call without its id and its `confirmed` mark, as one string: a released call must be exactly one the confirmation held."""
    return json.dumps({k: v for k, v in call.items() if k not in ('id', 'confirmed')}, sort_keys=True, ensure_ascii=False)


def _scalar(value):
    if value is None or isinstance(value, bool):
        return True, value
    if isinstance(value, (int, float)):
        return value == value and abs(value) != float('inf'), value
    if isinstance(value, str):
        return True, value[:CUT_STRING]
    return False, None


def attributes(domain, raw):
    """The contract's attributes of one entity, in the contract's shape (texts cut to 255, lists to 50 values, nothing nested). Every
    cover carries its device_class: None when Home Assistant gives it none (the center then holds opening it)."""
    raw = raw if isinstance(raw, dict) else {}
    out = {}
    for key in ATTRS:
        if key not in raw:
            continue
        value = raw[key]
        if isinstance(value, (list, tuple)):
            items = [_scalar(v) for v in value if v is not None]
            if all(ok for ok, _ in items):
                out[key] = [v for _, v in items][:CUT_LIST]
            continue
        ok, value = _scalar(value)
        if ok:
            out[key] = value
    if domain == 'cover':
        out.setdefault('device_class', None)
    return out


def _with_question(speech):
    """Home Assistant keeps listening only when the answer ends with a question mark (its chat log's continue_conversation)."""
    if speech.endswith(('?', '？', ';')):
        return speech
    return (speech[:-1] if speech.endswith(('.', '!')) else speech) + '?'


def ws_command(message, timeout=WS_TIMEOUT, reads=WS_READS):
    """One READ command (WS_READS, or the caller's own list of reads: 0.5.0, panel.PANEL_READS) on Home Assistant's websocket API, through
    the Supervisor with the add-on's token -> its result. Any failure raises (the caller treats it as "could not verify")."""
    from .events import WebSocket, WebSocketError, ws_url  # (the Bom dia's listener module: imported only when the brain needs it)
    if message.get('type') not in reads:
        raise ValueError('not a read')
    ws = WebSocket(ws_url(), timeout=timeout)
    try:
        hello = ws.recv_json(timeout)
        if not hello or hello.get('type') != 'auth_required':
            raise WebSocketError('auth_required')
        ws.send_json({'type': 'auth', 'access_token': settings.ha_token()})
        answer = ws.recv_json(timeout)
        if not answer or answer.get('type') != 'auth_ok':
            raise WebSocketError('auth')
        ws.send_json(dict(message, id=1))
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            answer = ws.recv_json(max(0.1, deadline - time.monotonic()))
            if answer is None:
                break
            if answer.get('id') == 1 and answer.get('type') == 'result':
                if answer.get('success') is True:
                    return answer.get('result')
                raise WebSocketError('refused')
        raise WebSocketError('timeout')
    finally:
        ws.close()


class Brain:
    """The voice_brain path of the router. `memory` is the router's conversation-id memory (the local assistant's ids live there, under
    their own kind); `ws` runs one websocket read (tests give a fake)."""

    def __init__(self, center, call_ha=None, clock=time.monotonic, memory=None, ws=None):
        self.center = center
        self.call_ha = call_ha or relay.call_ha
        self.clock = clock
        self.memory = memory
        self.ws = ws or ws_command
        self.lock = threading.Lock()
        self.pending = None  # the held calls of the last `confirm`: {conversation, keys, entities, expires}; one slot, like the center
        self.areas = (0.0, {})  # (expires, {area_id: name})
        self.zone = (0.0, '')
        self.counts = dict.fromkeys(('local', 'turns', 'executed', 'refused', 'failed', 'turn_ms', 'text', 'text_failed'), 0)
        self.outcomes, self.refusals = Counter(), Counter()
        self.last, self.text_last = '', ''

    # ---- the tab's numbers and the log line (codes and numbers only) ----

    def stats(self):
        with self.lock:
            out = dict(self.counts, outcomes=dict(self.outcomes), refusals=dict(self.refusals), last=self.last, text_last=self.text_last)
        out['avg_ms'] = round(out['turn_ms'] / out['turns']) if out['turns'] else None
        return out

    def _record(self, code, started, trips=0, executed=0, refused=0, turn=False, channel='voice'):
        ms = max(0, round((self.clock() - started) * 1000))
        if channel == 'text':  # 0.4.0: a text turn (the family's WhatsApp): its own numbers and its own log line
            with self.lock:
                self.text_last = code
                self.counts['text'] += 1
                if code.startswith('error:'):
                    self.counts['text_failed'] += 1
            logger.info('WhatsApp (whatsapp_brain): %s em %d ms; %d ida(s) e volta(s) ao centro, %d chamada(s) feita(s), %d recusada(s).',
                        code, ms, trips, executed, refused)
            return
        with self.lock:
            self.last = code
            self.outcomes[code] += 1
            if turn:
                self.counts['turns'] += 1
                self.counts['turn_ms'] += ms
            if code.startswith('error:'):
                self.counts['failed'] += 1
        logger.info('Voz (voice_brain): %s em %d ms; %d ida(s) e volta(s) ao centro, %d chamada(s) feita(s), %d recusada(s).',
                    code, ms, trips, executed, refused)

    # ---- what Home Assistant says about the home ----

    def _states(self):
        """{entity_id: state row} from /api/states, or {} when it cannot be read."""
        try:
            status, rows = self.call_ha('GET', '/api/states')
        except relay.RelayError:
            return {}
        if status != 200 or not isinstance(rows, list):
            return {}
        return {row['entity_id']: row for row in rows if isinstance(row, dict) and isinstance(row.get('entity_id'), str)}

    def exposed_now(self):
        """The entity ids exposed to the `conversation` assistant right now (Home Assistant's expose list, read fresh), or None when it
        cannot be read (then nothing is run: guard 2 cannot be checked)."""
        try:
            result = self.ws({'type': 'homeassistant/expose_entity/list'})
        except Exception:  # offline, refused, too big, a broken frame: could not verify
            return None
        items = result.get('exposed_entities') if isinstance(result, dict) else None
        if not isinstance(items, dict):
            return None
        return {ident for ident, kinds in items.items() if isinstance(kinds, dict) and kinds.get('conversation') is True}

    def _area_names(self):
        now = self.clock()
        with self.lock:
            expires, names = self.areas
        if now < expires:
            return names
        try:
            rows = self.ws({'type': 'config/area_registry/list'})
            names = {r['area_id']: r['name'] for r in rows if isinstance(r, dict) and isinstance(r.get('area_id'), str)
                     and isinstance(r.get('name'), str)} if isinstance(rows, list) else {}
        except Exception:
            names = {}
        with self.lock:
            self.areas = (now + AREA_CACHE_SECONDS, names)
        return names

    def _time_zone(self):
        zone = getattr(self.center, 'time_zone', '') or ''
        if not zone:
            now = self.clock()
            with self.lock:
                expires, zone = self.zone
            if now >= expires:
                try:
                    status, config = self.call_ha('GET', '/api/config')
                    zone = str(config.get('time_zone') or '') if status == 200 and isinstance(config, dict) else ''
                except relay.RelayError:
                    zone = ''
                with self.lock:
                    self.zone = (now + CONFIG_CACHE_SECONDS, zone)
        zone = zone.strip()[:64]
        return zone if TIME_ZONE.fullmatch(zone) else None

    def entities(self, request, states):
        """{entity_id: record} of the entities exposed to voice that this turn sends: the integration's exposed_entities (Home
        Assistant's own exposure to the `conversation` assistant, with the area it computed from the entity, device and area
        registries); without that list in the request, Home Assistant's expose list (no areas then). State and the contract's
        attributes come from /api/states; an entity Home Assistant no longer has is left out. At most MAX_ENTITIES, devices of the closed
        list first."""
        return self._records(self._listed(request) or [], states)

    def _listed(self, request):
        """The exposed entities as listed items: the integration's list, else Home Assistant's expose list; None = neither could be read."""
        listed = request.get('exposed_entities')
        if isinstance(listed, str):
            try:
                listed = json.loads(listed)
            except ValueError:
                listed = None
        if isinstance(listed, list):
            return listed
        exposed = self.exposed_now()
        return None if exposed is None else [{'entity_id': ident} for ident in sorted(exposed)]

    def _records(self, listed, states):
        records = {}
        for item in listed:
            ident = item.get('entity_id') if isinstance(item, dict) else None
            row = states.get(ident) if isinstance(ident, str) else None
            if row is None or not ENTITY_ID.fullmatch(ident) or ident in records:
                continue
            raw = row.get('attributes') if isinstance(row.get('attributes'), dict) else {}
            aliases = [a for a in item.get('aliases') or () if isinstance(a, str)] if isinstance(item.get('aliases'), list) else []
            records[ident] = {'id': ident, 'name': _short(item.get('name'), 120) or _short(raw.get('friendly_name'), 120),
                              'area': _short(item.get('area_name'), 80), 'area_id': item.get('area_id'),
                              'state': str(row.get('state') if row.get('state') is not None else '')[:CUT_STRING],
                              'attrs': attributes(ident.split('.', 1)[0], raw), 'aliases': aliases[:20]}
        ordered = sorted(records.values(), key=lambda e: e['id'].split('.', 1)[0] not in ALLOWED)  # stable: devices first
        return {e['id']: e for e in ordered[:MAX_ENTITIES]}

    def _room(self, request, entities):
        """The area of the device that heard the request (the integration's device_info.area_id), as a name."""
        device = request.get('device_info')
        area_id = device.get('area_id') if isinstance(device, dict) else None
        if not isinstance(area_id, str) or not area_id:
            return None
        for entity in entities.values():  # the exposed list already names most areas
            if entity.get('area_id') == area_id and entity.get('area'):
                return entity['area']
        return _short(self._area_names().get(area_id), 80)

    # ---- step a: Home Assistant's own assistant ----

    def _local(self, text, language, incoming):
        """(code, speech) when Home Assistant's own assistant understood (see the module's rule), else None (the center's brain tries)."""
        key = ('brain_local', incoming) if incoming and self.memory is not None else None
        body = {'text': text, 'agent_id': LOCAL_AGENT}
        if language:
            body['language'] = language
        known = self.memory.get(key) if key else ''
        if known:
            body['conversation_id'] = known
        try:
            status, data = self.call_ha('POST', '/api/conversation/process', body, timeout=LOCAL_TIMEOUT)
        except relay.RelayError:
            return None
        response = data.get('response') if status == 200 and isinstance(data, dict) else None
        if not isinstance(response, dict):
            return None
        new_id = data.get('conversation_id')
        if key and isinstance(new_id, str) and 0 < len(new_id) <= 200:
            self.memory.put(key, new_id)
        block = response.get('speech')
        plain = block.get('plain') if isinstance(block, dict) else None
        speech = plain.get('speech') if isinstance(plain, dict) else ''
        speech = speech.strip() if isinstance(speech, str) else ''
        kind = response.get('response_type')
        if kind == 'error':
            code = (response.get('data') or {}).get('code') if isinstance(response.get('data'), dict) else None
            if code in LOCAL_NOT_UNDERSTOOD:
                return None
            return 'local_error', speech or sentence('not_done', language)
        if kind in ('action_done', 'query_answer'):
            return 'local', speech or sentence('done', language)
        return ('local', speech) if speech else None

    # ---- the flow ----

    def handle(self, text, language='', conversation_id='', raw=None):
        """The sentence to speak for one request (always a str)."""
        started = self.clock()
        try:
            request = json.loads(raw) if isinstance(raw, (bytes, str)) and raw else {}
        except ValueError:
            request = {}
        request = request if isinstance(request, dict) else {}
        conversation = self._conversation(conversation_id)
        states = self._states()
        listed = self._listed(request)
        entities = self._records(listed or [], states)
        known = bool(states) and listed is not None  # unknown exposure: treated as a home with a device that needs a yes
        with self.lock:
            held = self.pending
        waiting = bool(held and held['conversation'] == conversation and self.clock() < held['expires'])
        if not waiting and not needs_center(text, entities, known):
            local = self._local(text, language, conversation_id)
            if local:
                with self.lock:
                    self.counts['local'] += 1
                self._record(local[0], started)
                return local[1]
        if not 1 <= len(text) <= MAX_TEXT:
            self._record('too_long', started)
            return sentence('too_long', language)
        return self._turn(text, language, conversation, request, entities, started)

    @staticmethod
    def _conversation(conversation_id):
        """Home Assistant's conversation id in the contract's shape: as it is when it fits; another shape becomes a fixed digest of it (a
        follow-up still matches); none = a new random id (no follow-up possible)."""
        value = str(conversation_id or '')
        if CONVERSATION.fullmatch(value):
            return value
        if value:
            return 'ha-' + hashlib.sha256(value.encode('utf-8')).hexdigest()[:40]
        return secrets.token_hex(16)

    def _start_body(self, text, language, conversation, request, entities):
        body = {'text': text, 'conversation_id': conversation}
        if language and LANGUAGE.fullmatch(language):
            body['language'] = language
        for key, value in (('room', self._room(request, entities)), ('speaker', _short(request.get('user_name'), 80)),
                           ('time_zone', self._time_zone()), ('city', _short(settings.voice_city(), 80))):
            if value:
                body[key] = value
        return self._with_entities(body, entities)

    def _text_body(self, origin, direct, entities):
        """0.4.0: the start of a text turn: the origin and this option's `direct`, never words, a room or a speaker."""
        body = {'origin': origin, 'direct': direct}
        for key, value in (('time_zone', self._time_zone()), ('city', _short(settings.voice_city(), 80))):
            if value:
                body[key] = value
        return self._with_entities(body, entities)

    @staticmethod
    def _with_entities(body, entities):
        rows = [{k: v for k, v in (('id', e['id']), ('name', e['name']), ('area', e['area']), ('state', e['state']),
                                   ('attrs', e['attrs'])) if v is not None and v != {}} for e in entities.values()]
        body['entities'] = rows
        while rows and len(json.dumps(body, ensure_ascii=False).encode('utf-8')) > MAX_TURN_BODY:
            del rows[max(1, len(rows) * 9 // 10):]  # too big for the center (512 KiB): the last tenth goes (sensors before devices)
            if len(rows) == 1 and len(json.dumps(body, ensure_ascii=False).encode('utf-8')) > MAX_TURN_BODY:
                rows.clear()
        return body, {row['id'] for row in rows}

    def _turn(self, text, language, conversation, request, entities, started):
        with self.lock:
            held, self.pending = self.pending, None  # any new turn consumes the held calls (the center does the same)
        if held and (held['conversation'] != conversation or self.clock() >= held['expires']):
            held = None
        body, sent = self._start_body(text, language, conversation, request, entities)
        entities = {ident: entities[ident] for ident in sent}  # this turn's list: only what the center got
        deadline = started + TURN_SECONDS
        tally = {'trips': 0, 'executed': 0, 'refused': 0}
        try:
            answer = self.center.voice_turn(body, deadline - self.clock())
            for _ in range(MAX_TRIPS):
                if answer['status'] == 'done':
                    return self._done(answer, conversation, entities, language, started, tally)
                results = self.run_calls(answer, entities, held, conversation, tally)
                tally['trips'] += 1
                answer = self.center.voice_turn({'turn_id': answer['turn_id'], 'results': results}, deadline - self.clock())
            raise NoTurn('trips')
        except NoTurn as error:
            reason = str(error.reason)[:40]
            self._record('error:' + reason, started, turn=True, **tally)
            return sentence(FAILURE_SENTENCE.get(reason, 'unavailable'), language)

    def _done(self, answer, conversation, entities, language, started, tally):
        outcome = answer.get('outcome') if answer.get('outcome') in OUTCOMES else 'other'
        speech = answer.get('speech')
        speech = ' '.join(speech.split())[:MAX_SPEECH] if isinstance(speech, str) else ''
        if outcome == 'confirm':
            items = answer.get('pending') if isinstance(answer.get('pending'), list) else []
            keys = [call_key(call) for call in items[:MAX_PENDING] if isinstance(call, dict)]
            with self.lock:
                self.pending = {'conversation': conversation, 'keys': keys, 'entities': set(entities),
                                'expires': self.clock() + PENDING_SECONDS}
        if not speech:
            speech = sentence('unavailable', language)
        if answer.get('continue_conversation') is True or outcome == 'confirm':
            speech = _with_question(speech)
        self._record(outcome, started, turn=True, **tally)
        return speech

    # ---- 0.4.0 (lote WC1b): a text turn, for a `text_turn` job of the center (a member's WhatsApp message) ----

    def text_turn(self, request):
        """The job's result: {"ok": true, "status": 200, "data": {"outcome"}}, or {"ok": false, "error": refused | invalid | error, "detail":
        a short code}. With the option off nothing runs. The words never come here (the center opens the turn from the origin) and the
        reply never comes back (the center sends it to the member)."""
        mode = settings.whatsapp_brain()
        if mode == 'off':
            return {'ok': False, 'error': 'refused', 'detail': 'whatsapp_brain off'}
        origin = request.get('origin') if isinstance(request, dict) else None
        if not isinstance(origin, str) or not ORIGIN.fullmatch(origin):
            return {'ok': False, 'error': 'invalid', 'detail': 'origin'}
        started, direct = self.clock(), mode == 'direct'
        entities = self._records(self._listed({}) or [], self._states())  # Home Assistant's expose list (no integration request here)
        body, sent = self._text_body(origin, direct, entities)
        entities = {ident: entities[ident] for ident in sent}
        deadline = started + TEXT_SECONDS
        tally = {'trips': 0, 'executed': 0, 'refused': 0}
        try:
            answer = self.center.voice_turn(body, deadline - self.clock())
            for _ in range(MAX_TRIPS):
                if answer['status'] == 'done':
                    outcome = answer.get('outcome') if answer.get('outcome') in OUTCOMES else 'other'
                    self._record(outcome, started, turn=True, channel='text', **tally)
                    return {'ok': True, 'status': 200, 'data': {'outcome': outcome}}
                results = self.run_calls(answer, entities, None, None, tally, channel='text', direct=direct)
                tally['trips'] += 1
                answer = self.center.voice_turn({'turn_id': answer['turn_id'], 'results': results}, deadline - self.clock())
            raise NoTurn('trips')
        except NoTurn as error:
            reason = str(error.reason)[:40]
            self._record('error:' + reason, started, turn=True, channel='text', **tally)
            return {'ok': False, 'error': 'error', 'detail': reason}

    # ---- guards 2 and 3, then Home Assistant ----

    def run_calls(self, answer, entities, held, conversation, tally=None, channel='voice', direct=False):
        """The results of one `calls` answer, in the contract's shape, one per call. Every call is checked (check_call) and the fresh
        exposure read once for the batch BEFORE any call runs; a refused call is {"ok": false, "error": "refused"} and nothing is called
        for it. A malformed answer (no turn id, no calls, more than 10, ids missing or repeated) raises NoTurn: nothing runs. 0.4.0:
        `channel` 'text' = a text turn (`direct` = this option was `direct` when the turn started)."""
        tally = tally if tally is not None else {'trips': 0, 'executed': 0, 'refused': 0}
        calls = answer.get('calls')
        if not TURN_ID.fullmatch(str(answer.get('turn_id'))) or not isinstance(calls, list) or not 1 <= len(calls) <= MAX_CALLS:
            raise NoTurn('bad_response')
        ids = [call.get('id') if isinstance(call, dict) else None for call in calls]
        if any(not isinstance(i, str) or not CALL_ID.fullmatch(i) for i in ids) or len(set(ids)) != len(ids):
            raise NoTurn('bad_response')
        received = self.clock()
        plans = [self.check_call(call, entities, held, conversation, channel, direct) for call in calls]
        wanted = {ident for plan in plans if isinstance(plan, Plan) for ident in plan.ids}
        if wanted:
            exposed = self.exposed_now()
            plans = [plan if not isinstance(plan, Plan) else 'unverified' if exposed is None else
                     plan if set(plan.ids) <= exposed else 'not_exposed' for plan in plans]
        results = []
        for ident, plan in zip(ids, plans):
            if not isinstance(plan, Plan):
                tally['refused'] += 1
                with self.lock:
                    self.counts['refused'] += 1
                    self.refusals[plan] += 1
                results.append({'id': ident, 'ok': False, 'error': 'refused'})
                continue
            left = EXEC_WINDOW - (self.clock() - received)
            if left <= 0.5:
                results.append({'id': ident, 'ok': False, 'error': 'timeout'})
                continue
            result = self._execute(plan, min(HA_CALL_TIMEOUT, left))
            if result.get('ok') and plan.kind == 'service':
                tally['executed'] += 1
                with self.lock:
                    self.counts['executed'] += 1
            results.append(dict({'id': ident}, **result))
        return results

    def check_call(self, call, entities, held, conversation, channel='voice', direct=False):
        """A Plan when the call may run, else the reason it is refused (a short code). `entities` = this turn's list; `held` = the
        confirmation this turn may release (or None). A sensitive call that matches is taken out of `held`: it runs once. 0.4.0, a text
        turn (`channel` 'text'): the option whatsapp_brain instead of voice_brain, and a sensitive call only marked `direct` with the
        option `direct` (now and when the turn started); never by a confirmation."""
        text = channel == 'text'
        if (settings.whatsapp_brain() == 'off') if text else not settings.voice_brain_on():
            return 'off'  # with the option off the add-on executes nothing, whatever the center says
        tool = call.get('tool')
        keys = CALL_KEYS.get(tool, set()) | ({'direct'} if text else set())
        if tool not in CALL_KEYS or set(call) - keys or not isinstance(call.get('confirmed', False), bool) \
                or not isinstance(call.get('direct', False), bool):
            return 'bad_call'
        if tool == 'get_state':
            ids = call.get('entity_ids')
            if not isinstance(ids, list) or not 1 <= len(ids) <= MAX_STATE_IDS or len(set(map(str, ids))) != len(ids):
                return 'bad_call'
            if not all(isinstance(i, str) and i in entities for i in ids):
                return 'not_sent'
            return Plan('read', '', '', list(ids), {})
        if tool == 'run_scene':
            entity = call.get('entity_id')
            if not isinstance(entity, str) or entity.split('.', 1)[0] not in ('scene', 'script'):
                return 'not_allowed'
            if entity not in entities:
                return 'not_sent'
            plan = Plan('service', entity.split('.', 1)[0], 'turn_on', [entity], {})
        else:
            service, ids, data = call.get('service'), call.get('entity_ids'), call.get('data', {})
            if not isinstance(service, str) or service.count('.') != 1 or not isinstance(ids, list) or not 1 <= len(ids) <= MAX_ACT_IDS \
                    or len(set(map(str, ids))) != len(ids) or not isinstance(data, dict):
                return 'bad_call'
            if not all(isinstance(i, str) and i in entities for i in ids):
                return 'not_sent'
            domain, name = service.split('.')
            if any(i.split('.', 1)[0] != domain for i in ids) or name not in ALLOWED.get(domain, {}):
                return 'not_allowed'
            fields, clean = ALLOWED[domain][name], {}
            for key, value in data.items():
                clean[key] = clean_value(key, value) if key in fields else None
                if clean[key] is None:
                    return 'bad_data'
            if NEEDS.get(name) and NEEDS[name] not in clean:
                return 'bad_data'
            plan = Plan('service', domain, name, list(ids), clean)
        if any(is_sensitive(plan.domain, plan.service, entities[i], plan.data) for i in plan.ids):
            if text:  # the same rule as the voice's, decided without a question
                if call.get('direct') is not True or not direct or settings.whatsapp_brain() != 'direct':
                    return 'not_direct'
                return plan
            key = call_key(call)
            if call.get('confirmed') is not True or not held or held['conversation'] != conversation or key not in held['keys'] \
                    or not set(plan.ids) <= held['entities']:
                return 'not_confirmed'
            held['keys'].remove(key)  # released once
        return plan

    def _execute(self, plan, timeout):
        """{"ok": true, ...} or {"ok": false, "error": not_found | failed | timeout | offline}. Only POST /api/services/<domain>/<service>
        of the closed list (the path is built from ALLOWED's own keys and checked again) or GET /api/states/<id>."""
        try:
            if plan.kind == 'read':
                found, missing = [], 0
                for ident in plan.ids:
                    status, row = self.call_ha('GET', '/api/states/' + ident, timeout=timeout)
                    if status == 200 and isinstance(row, dict):
                        found.append({'entity_id': ident, 'state': str(row.get('state') if row.get('state') is not None else '')[:CUT_STRING],
                                      'attributes': attributes(ident.split('.', 1)[0], row.get('attributes'))})
                    elif status == 404:
                        missing += 1
                    else:
                        return {'ok': False, 'error': 'failed'}
                return {'ok': True, 'entities': found} if found or not missing else {'ok': False, 'error': 'not_found'}
            service = next((s for s in ALLOWED.get(plan.domain, {}) if s == plan.service), None)
            path = f'/api/services/{plan.domain}/{service}'
            if service is None or not SERVICE_PATH.fullmatch(path):
                return {'ok': False, 'error': 'failed'}  # never reached: check_call allows only the closed list
            status, data = self.call_ha('POST', path, dict(plan.data, entity_id=list(plan.ids)), timeout=timeout)
        except relay.RelayError as error:
            return {'ok': False, 'error': 'timeout' if 'Timeout' in str(error.detail) else 'offline' if error.code == 'offline' else 'failed'}
        if status == 404:
            return {'ok': False, 'error': 'not_found'}
        if status != 200:
            return {'ok': False, 'error': 'failed'}
        states = [{'entity_id': row['entity_id'], 'state': str(row.get('state') if row.get('state') is not None else '')[:CUT_STRING]}
                  for row in (data if isinstance(data, list) else []) if isinstance(row, dict) and row.get('entity_id') in plan.ids]
        return {'ok': True, 'states': states[:MAX_ACT_IDS]} if states else {'ok': True}
