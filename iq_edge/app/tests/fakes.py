"""A FAKE IQ center (contract v2, in memory) and a FAKE Home Assistant (REST API through the 'Supervisor'), each an http.server in a
thread on 127.0.0.1. Nothing here reaches the internet. The fake HA also answers /addons/self/options (the Supervisor) and /rss
(a news feed), so the add-on's whole path runs locally. FakeAgent is the old assistant's webhook (0.2.5, lote J1b)."""
import json
import os
import re
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

TOKEN = 'supervisor-token-for-tests-only'
CONFIG = re.compile(r'/api/config/(automation|script|scene)/config/([^/?]+)')
RSS = b"""<?xml version="1.0"?><rss version="2.0"><channel><title>Feed</title>
<item><title>Prefeitura anuncia obras na avenida</title></item><item><title>Chuva forte prevista para a tarde</title></item></channel></rss>"""


class _Server:
    def start(self, handler):
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), handler)
        self.server.daemon_threads = True
        self.url = f'http://127.0.0.1:{self.server.server_port}'
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def stop(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(3)


class FakeHA(_Server):
    """Home Assistant's REST API as the Supervisor proxy serves it (Bearer = the add-on's token)."""

    def __init__(self):
        self.log, self.options_posts = [], []
        self.config = {'version': '2026.10.4', 'location_name': 'Casa Teste', 'time_zone': 'America/New_York'}
        self.states = [{'entity_id': 'media_player.sala', 'state': 'idle', 'attributes': {'friendly_name': 'Sonos <Sala>'}},
                       {'entity_id': 'tts.google_pt', 'state': 'unknown', 'attributes': {'friendly_name': 'Google PT'}},
                       {'entity_id': 'automation.porta', 'state': 'on', 'attributes': {'friendly_name': 'Porta'}},
                       {'entity_id': 'weather.casa', 'state': 'sunny', 'attributes': {'temperature': 25, 'temperature_unit': '°C'}},
                       {'entity_id': 'person.franco', 'state': 'home', 'attributes': {'friendly_name': 'Franco'}}]
        self.objects = {'automation': {'1': {'id': '1', 'alias': 'Porta'}}, 'script': {}, 'scene': {}}
        # lote A5: the voice cached ahead (tts_get_url + the audio) and the Bom dia's own service calls (tts.speak...)
        self.tts_requests, self.tts_fail, self.service_calls = [], False, []
        # 0.2.2: the events the add-on fired (POST /api/events/<type>): [(type, data)] (iq_briefing, iq_bom_dia_done)
        self.events = []
        # 0.2.5 (lote J1b): the conversation API (POST /api/conversation/process): every body kept; `conversation_answers` maps an
        # agent_id to (status, JSON) or to a function of the body returning that; without an entry the local assistant answers with an
        # error response (no intent matched) and any other agent with a sentence, both keeping the conversation id they were given
        self.conversations, self.conversation_answers, self.conversation_delay = [], {}, 0
        # 0.3.0 (lote V1b): POST /api/services/<domain>/<service> answers (status, JSON) from `service_answers` (by path, a pair or a
        # function of the body); without an entry, 200 and an empty list of changed states, as before
        self.service_answers = {}
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def answer(self, status, data=None, raw=None, content_type='application/json'):
                body = raw if raw is not None else (b'' if data is None else json.dumps(data).encode())
                self.send_response(status)
                self.send_header('Content-Type', content_type)
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def route(self, method):
                body = self.rfile.read(int(self.headers.get('Content-Length') or 0))
                fake.log.append((method, self.path))
                if self.path.split('?', 1)[0] == '/rss':
                    return self.answer(200, raw=RSS, content_type='application/rss+xml')
                if self.headers.get('Authorization') != 'Bearer ' + TOKEN:
                    return self.answer(401, {'message': 'Unauthorized'})
                if self.path == '/addons/self/options' and method == 'POST':
                    fake.options_posts.append(json.loads(body))
                    return self.answer(200, {'result': 'ok'})
                path = self.path[len('/core'):] if self.path.startswith('/core/') else None
                if path is None:
                    return self.answer(404, {})
                match = CONFIG.fullmatch(path)
                if method == 'GET' and path == '/api/config':
                    return self.answer(200, fake.config)
                if method == 'GET' and path == '/api/states':
                    return self.answer(200, fake.states)
                if method == 'GET' and path.startswith('/api/states/'):
                    found = [s for s in fake.states if s['entity_id'] == path.rsplit('/', 1)[1]]
                    return self.answer(200, found[0]) if found else self.answer(404, {'message': 'Entity not found.'})
                if method == 'GET' and path == '/api/services':
                    return self.answer(200, [{'domain': 'light', 'services': {'turn_on': {}}}])
                if match and method == 'GET':
                    found = fake.objects[match[1]].get(match[2])
                    return self.answer(200, found) if found else self.answer(404, {'message': 'Resource not found'})
                if match and method == 'POST':
                    data = json.loads(body)
                    if data.get('bogus'):
                        return self.answer(400, {'message': 'Message malformed: extra keys not allowed'})
                    fake.objects[match[1]][match[2]] = dict(data, id=match[2])
                    return self.answer(200, {'result': 'ok'})
                if match and method == 'DELETE':
                    fake.objects[match[1]].pop(match[2], None)
                    return self.answer(200, {'result': 'ok'})
                if method == 'POST' and path == '/api/config/core/check_config':
                    return self.answer(200, {'result': 'valid', 'errors': None})
                if method == 'POST' and path == '/api/tts_get_url':
                    fake.tts_requests.append(json.loads(body))
                    if fake.tts_fail:
                        return self.answer(500, {'message': 'Error'})
                    return self.answer(200, {'url': 'http://homeassistant.local:8123/api/tts_proxy/abc123.mp3',
                                             'path': '/api/tts_proxy/abc123.mp3'})
                if method == 'GET' and path == '/api/tts_proxy/abc123.mp3':
                    return self.answer(200, raw=b'ID3' + b'\0' * 2048, content_type='audio/mpeg')
                if method == 'POST' and path == '/api/conversation/process':
                    data = json.loads(body)
                    fake.conversations.append(data)
                    if fake.conversation_delay:
                        time.sleep(fake.conversation_delay)
                    given = fake.conversation_answers.get(data.get('agent_id'))
                    given = given(data) if callable(given) else given
                    return self.answer(*(given or fake.default_conversation(data)))
                if method == 'POST' and path.startswith('/api/services/'):
                    data = json.loads(body) if body else None
                    fake.service_calls.append((path, data))
                    given = fake.service_answers.get(path)  # (0.3.0: the brain's calls; the Bom dia's own speech gets the default)
                    given = given(data) if callable(given) else given
                    return self.answer(*(given or (200, [])))  # the relay never comes here
                if method == 'POST' and path.startswith('/api/events/'):
                    fake.events.append((path[len('/api/events/'):], json.loads(body) if body else None))
                    return self.answer(200, {'message': 'Event fired.'})
                return self.answer(404, {'message': 'Not found'})

            def do_GET(self):
                self.route('GET')

            def do_POST(self):
                self.route('POST')

            def do_DELETE(self):
                self.route('DELETE')

        self.start(Handler)

    def requests_to(self, prefix):
        return [(m, p) for m, p in self.log if p.startswith(prefix)]

    def default_conversation(self, data):
        conversation_id = data.get('conversation_id') or f'ha-{len(self.conversations)}'
        if data.get('agent_id') == 'conversation.home_assistant':
            return 200, conversation_response('', 'error', conversation_id, code='no_intent_match')
        return 200, conversation_response('Resposta do assistente.', 'query_answer', conversation_id)

    def done_events(self):
        """The data of every iq_bom_dia_done the add-on fired (the end of the Bom dia's speech)."""
        return [data for kind, data in self.events if kind == 'iq_bom_dia_done']


def conversation_response(speech, response_type='action_done', conversation_id='conv-1', code=None):
    """What Home Assistant's POST /api/conversation/process answers (the speech lives in response.speech.plain.speech)."""
    response = {'response_type': response_type, 'language': 'pt', 'data': {'code': code} if code else {'targets': [], 'success': [], 'failed': []},
                'speech': {'plain': {'speech': speech, 'extra_data': None}}}
    return {'response': response, 'conversation_id': conversation_id}


class FakeCenter(_Server):
    """The IQ center's /api/edge/v1/* (contract v2), in memory: one code, one home; jobs queued by the test."""

    def __init__(self, code='123456'):
        self.code, self.credential, self.previous, self.home_id = code, None, None, 'home-1'
        self.jobs, self.results, self.heartbeats, self.prefs, self.log = [], {}, [], [], []
        self.revoked, self.next_version = False, 7
        # briefing-compose (lote A5): (status, JSON answer or raw bytes, extra headers); every call kept with its headers
        self.compose_answer = (503, {'error': 'no_key', 'message': 'no key'}, {})
        self.composed = []
        # voice-route (lote J1b, 0.2.5): the same shape; `route_delay` seconds before answering; every call kept with its headers
        self.route_answer = (200, {'route': 'agent', 'category': 'unknown', 'sensitive': False, 'confidence': None, 'engine': 'none',
                                   'reason': 'test', 'ms': 3}, {})
        self.routed, self.route_delay = [], 0
        # voice-chat (0.2.7): the general conversation answered by the center's Claude; the real center answers `none / off` until the
        # owner turns it on (the default here too); `chat_delay` seconds before answering; every call kept with its headers
        self.chat_answer = (200, {'answer': 'none', 'reason': 'off', 'ms': 3}, {})
        self.chatted, self.chat_delay = [], 0
        # voice-turn (0.3.0, contract v3: only with X-IQ-Edge-Contract: 3): each call takes the next of `turn_answers` ((status, JSON or
        # raw bytes, extra headers), or a function of the body returning that); none left = `done` with outcome `off` (the switch of the
        # home is off by default in the real center); `turn_delay` seconds before answering; every call kept with its headers
        self.turn_answers, self.turned, self.turn_delay = [], [], 0
        # family-places and family-place-set (0.4.1, lote WC2): `family` = the members as the center answers them ([{id, name, places:
        # [{id, name}], current}]; None = an older center, which answers 404 `route`); every body of the set kept in `family_sets`; a
        # (status, JSON) in `family_read_fail` or `family_set_fail` is answered instead; `family_delay` seconds before answering
        self.family, self.family_sets, self.family_read_fail, self.family_set_fail, self.family_delay = None, [], None, None, 0
        # 0.5.0 (lote AU3): the dashboard's automations. `panel_answers` maps a route (automation-state, -draft, -draft-get, -act, -list) to
        # (status, JSON) or to a function of the body returning that; a route not in it answers 404 `route` (an older center). Every call
        # is kept in `panel_calls` as (route, body). `poll_hold` > 0: GET jobs waits up to that many seconds for a job (a real long-poll:
        # queue() wakes it), so a test can run the add-on's own loop without it spinning.
        self.panel_answers, self.panel_calls, self.poll_hold = {}, [], 0
        self.jobs_changed = threading.Condition()
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def answer(self, status, data=None):
                body = b'' if data is None else json.dumps(data).encode()
                self.send_response(status)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(body)))
                self.send_header('X-IQ-Edge-Contract', '2')
                self.end_headers()
                self.wfile.write(body)

            def authorized(self):
                auth = self.headers.get('Authorization') or ''
                ok = not fake.revoked and self.headers.get('X-IQ-Edge-Home') == fake.home_id and auth in (
                    'Bearer ' + str(fake.credential), 'Bearer ' + str(fake.previous))
                return ok and fake.credential is not None

            def route(self, method):
                body = self.rfile.read(int(self.headers.get('Content-Length') or 0))
                data = json.loads(body) if body else {}
                path = self.path.split('?', 1)[0][len('/api/edge/v1/'):]
                fake.log.append((method, path, data))
                if self.headers.get('X-IQ-Edge-Contract') != ('3' if path == 'voice-turn' else '2'):
                    return self.answer(400, {'error': 'contract'})
                if method == 'POST' and path == 'pair':
                    if data.get('code') != fake.code:
                        return self.answer(403, {'error': 'code'})
                    fake.code, fake.credential = None, 'C' * 43
                    fake.pair_info = data
                    return self.answer(200, {'home_id': fake.home_id, 'home_name': 'Casa <Teste>', 'credential': fake.credential,
                                             'poll_wait': 25, 'heartbeat_every': 300, 'contract': 2})
                if not self.authorized():
                    return self.answer(401, {'error': 'unauthorized'})
                if method == 'GET' and path == 'jobs':
                    with fake.jobs_changed:
                        if not fake.jobs and fake.poll_hold:
                            fake.jobs_changed.wait_for(lambda: fake.jobs, fake.poll_hold)
                        job = fake.jobs.pop(0) if fake.jobs else None
                    return self.answer(200, job) if job else self.answer(204)
                match = re.fullmatch(r'jobs/([\w-]+)/result', path)
                if match:
                    fake.results[match[1]] = data
                    return self.answer(200, {'ok': True})
                if path == 'heartbeat':
                    fake.heartbeats.append(data)
                    return self.answer(200, {'ok': True, 'heartbeat_every': 300})
                if path == 'prefs':
                    fake.prefs.append(data)
                    fake.next_version += 1
                    return self.answer(200, {'ok': True, 'version': fake.next_version})
                if path == 'rotate':
                    fake.previous, fake.credential = fake.credential, 'R' * 43
                    return self.answer(200, {'credential': fake.credential, 'previous_valid_until': '2026-10-28T12:05:00+00:00'})
                if path == 'unpair':
                    fake.revoked = True
                    return self.answer(200, {'ok': True})
                if method == 'POST' and path == 'briefing-compose':
                    fake.composed.append({'body': data, 'headers': dict(self.headers), 'size': len(body)})
                    status, answer, extra = fake.compose_answer
                    raw = answer if isinstance(answer, bytes) else json.dumps(answer).encode()
                    self.send_response(status)
                    self.send_header('Content-Type', 'application/json')
                    self.send_header('Content-Length', str(len(raw)))
                    for name, value in extra.items():
                        self.send_header(name, value)
                    self.end_headers()
                    self.wfile.write(raw)
                    return None
                if method == 'POST' and path == 'voice-route':
                    fake.routed.append({'body': data, 'headers': dict(self.headers)})
                    if fake.route_delay:
                        time.sleep(fake.route_delay)
                    status, answer, extra = fake.route_answer
                    raw = answer if isinstance(answer, bytes) else json.dumps(answer).encode()
                    try:  # a slow answer: the add-on may have given up and closed the connection already
                        self.send_response(status)
                        self.send_header('Content-Type', 'application/json')
                        self.send_header('Content-Length', str(len(raw)))
                        for name, value in extra.items():
                            self.send_header(name, value)
                        self.end_headers()
                        self.wfile.write(raw)
                    except OSError:
                        pass
                    return None
                if method == 'POST' and path == 'voice-chat':
                    fake.chatted.append({'body': data, 'headers': dict(self.headers), 'raw': body})
                    if fake.chat_delay:
                        time.sleep(fake.chat_delay)
                    status, answer, extra = fake.chat_answer
                    raw = answer if isinstance(answer, bytes) else json.dumps(answer).encode()
                    try:  # a slow answer: the add-on may have given up and closed the connection already
                        self.send_response(status)
                        self.send_header('Content-Type', 'application/json')
                        self.send_header('Content-Length', str(len(raw)))
                        for name, value in extra.items():
                            self.send_header(name, value)
                        self.end_headers()
                        self.wfile.write(raw)
                    except OSError:
                        pass
                    return None
                if method == 'POST' and path == 'voice-turn':
                    fake.turned.append({'body': data, 'headers': dict(self.headers), 'raw': body})
                    if fake.turn_delay:
                        time.sleep(fake.turn_delay)
                    given = fake.turn_answers.pop(0) if fake.turn_answers else (200, {
                        'status': 'done', 'turn_id': None, 'outcome': 'off', 'continue_conversation': False, 'ms': 1,
                        'speech': 'O controle por voz ainda não está ligado nesta casa.'}, {})
                    status, answer, extra = given(data) if callable(given) else given
                    raw = answer if isinstance(answer, bytes) else json.dumps(answer).encode()
                    try:  # a slow answer: the add-on may have given up and closed the connection already
                        self.send_response(status)
                        self.send_header('Content-Type', 'application/json')
                        self.send_header('Content-Length', str(len(raw)))
                        for name, value in extra.items():
                            self.send_header(name, value)
                        self.end_headers()
                        self.wfile.write(raw)
                    except OSError:
                        pass
                    return None
                if method == 'POST' and path in ('family-places', 'family-place-set') and fake.family is not None:
                    if fake.family_delay:
                        time.sleep(fake.family_delay)
                    try:  # a slow answer: the add-on may have given up and closed the connection already
                        if path == 'family-places':
                            return self.answer(*(fake.family_read_fail or (200, {'members': fake.family})))
                        fake.family_sets.append(data)
                        if fake.family_set_fail:
                            return self.answer(*fake.family_set_fail)
                        member = next((m for m in fake.family if m['id'] == data.get('member_id')), None)
                        if member is None:
                            return self.answer(422, {'error': 'member', 'message': 'No such member'})
                        place = next((p for p in member['places'] if p['id'] == data.get('place')), None)
                        if place is None:
                            return self.answer(422, {'error': 'place', 'message': 'Not on his list'})
                        member['current'] = place['id']
                        return self.answer(200, {'ok': True, 'current': place})
                    except OSError:
                        return None
                if method == 'POST' and path in fake.panel_answers:  # 0.5.0 (lote AU3)
                    fake.panel_calls.append((path, data))
                    given = fake.panel_answers[path]
                    try:  # a slow answer: the add-on may have given up and closed the connection already
                        return self.answer(*(given(data) if callable(given) else given))
                    except OSError:
                        return None
                return self.answer(404, {'error': 'route'})

            def do_GET(self):
                self.route('GET')

            def do_POST(self):
                self.route('POST')

        self.start(Handler)

    def queue(self, kind, request, job_id='0f0f0f0f-0000-4000-8000-000000000001', deadline='2099-01-01T00:00:00+00:00'):
        with self.jobs_changed:
            self.jobs.append({'id': job_id, 'kind': kind, 'request': request, 'deadline': deadline, 'contract': 2})
            self.jobs_changed.notify_all()
        return job_id


class FakeAgent(_Server):
    """An old assistant's webhook, as the integration "webhook-conversation" talks to it: every POST kept (path, the headers as sent,
    the RAW body bytes), then answered with `answer` = (status, content type or None, body bytes), or a function of the kept request
    returning that, after `delay` seconds."""

    def __init__(self):
        self.requests, self.delay = [], 0
        self.answer = (200, 'application/json', b'{"output": "Resposta do agente antigo."}')
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                body = self.rfile.read(int(self.headers.get('Content-Length') or 0))
                kept = {'path': self.path, 'headers': dict(self.headers), 'body': body}
                fake.requests.append(kept)
                if fake.delay:
                    time.sleep(fake.delay)
                status, content_type, data = fake.answer(kept) if callable(fake.answer) else fake.answer
                try:  # a slow answer: the add-on may have given up and closed the connection already
                    self.send_response(status)
                    if content_type:
                        self.send_header('Content-Type', content_type)
                    self.send_header('Content-Length', str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                except OSError:
                    pass

        self.start(Handler)

    @property
    def address(self):
        return self.url + '/hook'


class EdgeCase(unittest.TestCase):
    """A data folder, a fake HA (the Supervisor) and a fake center; the add-on's settings point at them through the environment."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ha, self.center = FakeHA(), FakeCenter()
        self.addCleanup(self.ha.stop)
        self.addCleanup(self.center.stop)
        env = mock.patch.dict(os.environ, {'HA_URL': self.ha.url + '/core', 'HA_TOKEN': TOKEN, 'IQ_CENTER_URL': self.center.url,
                                           'IQ_DATA_DIR': self.tmp.name, 'IQ_SUPERVISOR_URL': self.ha.url, 'IQ_PAIRING_CODE': '',
                                           'IQ_BRIEFING_PREFS_FILE': os.path.join(self.tmp.name, 'briefing-prefs.json'), 'IQ_EDGE_ARCH': 'amd64',
                                           # 0.2.6: Home Assistant's media folder (the last Bom dia's audio): absent unless a test makes it
                                           'IQ_MEDIA_DIR': os.path.join(self.tmp.name, 'media'),
                                           # 0.2.3: unset = no names; these tests cover the text WITH names (the written value `true`)
                                           'IQ_BRIEFING_GREET_NAMES': 'true'})
        env.start()
        self.addCleanup(env.stop)
        from iq_edge import briefing
        patches = mock.patch.multiple(briefing, HA_URL=self.ha.url + '/core', HA_TOKEN=TOKEN)
        patches.start()
        self.addCleanup(patches.stop)
        # 0.2.2: the Bom dia's end event reaches the fake HA while the test runs. A speech thread that outlives its test (it waits
        # for the estimated end of the speech) must not call a fake that is already stopped: after the test it does nothing.
        self.fake_ha_alive = True
        self.addCleanup(setattr, self, 'fake_ha_alive', False)
        publish_done = briefing.publish_done
        done = mock.patch.object(briefing, 'publish_done', lambda spoken, language: self.fake_ha_alive and publish_done(spoken, language))
        done.start()
        self.addCleanup(done.stop)

    def prefs(self, **extra):
        values = {'house_state': True, 'weather': False, 'sources': [{'name': 'Cidade', 'url': self.ha.url + '/rss'}], 'picks': {'Cidade': 2},
                  'total_min': 1, 'total_max': 2, 'max_words': 120, 'rules': '', 'speaker': 'media_player.sala', 'volume': 40,
                  'tts_engine': 'tts.google_pt', 'language': 'pt', 'temp_unit': 'language'}
        values.update(extra)
        return values
