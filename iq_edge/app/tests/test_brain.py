"""0.3.0 (lote V1b, contract v3): the option voice_brain. Off = the router of 0.2.7, and the add-on executes nothing for the center. On =
Home Assistant's local assistant first, then a turn of the center's brain (voice-turn, contract 3) whose calls the add-on checks AGAIN on
its own side (guard 2: the closed list, the entities sent this turn and still exposed, the data fields; guard 3: a sensitive call only
with the confirmation this add-on remembers, once) before anything reaches Home Assistant. Every error of the contract is a short
spoken sentence, nothing of a request goes to the log, and the jobs channel still cannot act. FAKE center, Home Assistant and websocket."""
import json
import logging
import os
import unittest
from http.client import HTTPConnection
from unittest import mock

from iq_edge import brain, center as center_module, relay, settings, voice, voice_http
from iq_edge.center import Center, NoTurn
from tests.fake_ws import FakeWebSocketHA
from tests.fakes import EdgeCase, conversation_response

CONV = '01JTESTCONVERSA'
TURN = 'a' * 32
TEXT = 'deixa a sala do jeito de sempre'
STATES = [
    {'entity_id': 'light.sala', 'state': 'off', 'attributes': {'friendly_name': 'Luz da Sala', 'brightness': None,
                                                                'supported_color_modes': ['brightness']}},
    {'entity_id': 'light.escondida', 'state': 'off', 'attributes': {'friendly_name': 'Luz Escondida'}},
    {'entity_id': 'cover.cortina', 'state': 'closed', 'attributes': {'friendly_name': 'Cortina da Sala', 'device_class': 'shade',
                                                                      'current_position': 0}},
    {'entity_id': 'cover.garagem', 'state': 'closed', 'attributes': {'friendly_name': 'Porta da Garagem', 'device_class': 'garage'}},
    {'entity_id': 'cover.janela', 'state': 'closed', 'attributes': {'friendly_name': 'Janela do Quarto'}},
    {'entity_id': 'cover.entrada', 'state': 'closed', 'attributes': {'friendly_name': 'Entrada', 'device_class': 'gate'}},
    {'entity_id': 'lock.social', 'state': 'locked', 'attributes': {'friendly_name': 'Social'}},
    {'entity_id': 'switch.portao_social', 'state': 'off', 'attributes': {'friendly_name': 'Relé Social'}},
    {'entity_id': 'switch.cafeteira', 'state': 'off', 'attributes': {'friendly_name': 'Cafeteira'}},
    {'entity_id': 'scene.noite', 'state': 'scening', 'attributes': {'friendly_name': 'Noite'}},
    {'entity_id': 'sensor.temperatura', 'state': '23.5', 'attributes': {'friendly_name': 'Temperatura', 'unit_of_measurement': '°C',
                                                                         'device_class': 'temperature', 'access_token': 'tok-secreto'}},
    {'entity_id': 'media_player.sala', 'state': 'playing', 'attributes': {'friendly_name': 'Som da Sala', 'volume_level': 0.3,
                                                                           'source_list': ['TV', 'Spotify', None, {'x': 1}],
                                                                           'entity_picture': '/api/media_player_proxy/x?token=tok-secreto'}},
]
EXPOSED = ['light.sala', 'cover.cortina', 'cover.garagem', 'cover.janela', 'cover.entrada', 'lock.social', 'switch.portao_social',
           'switch.cafeteira', 'scene.noite', 'sensor.temperatura', 'media_player.sala']
AREAS = {'light.sala': ('sala', 'Sala'), 'cover.cortina': ('sala', 'Sala'), 'media_player.sala': ('sala', 'Sala'),
         'cover.garagem': ('garagem', 'Garagem')}


def exposed_entities(ids=EXPOSED, aliases=None):
    """The integration's exposed_entities (Home Assistant's own list for the `conversation` assistant)."""
    rows = []
    for state in STATES:
        if state['entity_id'] in ids:
            area_id, area_name = AREAS.get(state['entity_id'], (None, None))
            rows.append({'entity_id': state['entity_id'], 'name': state['attributes']['friendly_name'], 'state': state['state'],
                         'aliases': (aliases or {}).get(state['entity_id'], []), 'area_id': area_id, 'area_name': area_name})
    return rows


def request(text=TEXT, conversation=CONV, area='sala', user='Pessoa Teste', exposed=None, **extra):
    """A request as the integration "webhook-conversation" posts it."""
    body = {'conversation_id': conversation, 'user_id': 'u-1', 'user_name': user, 'language': 'pt-BR', 'agent_id': 'conversation.iq_router',
            'device_id': 'dev-1', 'device_info': {'name': 'Satélite', 'area_id': area} if area else None,
            'messages': [{'role': 'user', 'content': text}], 'query': text, 'system_prompt': 'x', 'stream': False,
            'exposed_entities': json.dumps(exposed_entities() if exposed is None else exposed)}
    body.update(extra)
    return body


def calls(*items, turn=TURN):
    return (200, {'status': 'calls', 'turn_id': turn, 'calls': [dict(item, id=item.get('id', f'c{n}')) for n, item in enumerate(items, 1)],
                  'left_ms': 20000, 'ms': 4}, {})


def done(speech='Pronto, feito.', outcome='ok', keep=False, **extra):
    return (200, dict({'status': 'done', 'turn_id': TURN, 'outcome': outcome, 'speech': speech, 'continue_conversation': keep, 'ms': 4},
                      **extra), {})


def act(service, *ids, **data):
    call = {'tool': 'act', 'service': service, 'entity_ids': list(ids)}
    if data:
        call['data'] = data
    return call


class Records(logging.Handler):
    def __init__(self):
        super().__init__(logging.DEBUG)
        self.lines = []

    def emit(self, record):
        self.lines.append(record.getMessage() + ' ' + str(record.exc_text or '') + ' ' + str(record.args))


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class BrainCase(EdgeCase):
    def setUp(self):
        super().setUp()
        os.environ['IQ_VOICE_BRAIN'] = 'on'
        os.environ['IQ_VOICE_CITY'] = 'Cidade Teste'
        self.ws = FakeWebSocketHA()
        self.addCleanup(self.ws.stop)
        os.environ['IQ_HA_WS_URL'] = self.ws.url
        self.expose(EXPOSED)
        self.ws.results['config/area_registry/list'] = [{'area_id': 'sala', 'name': 'Sala'}, {'area_id': 'cozinha', 'name': 'Cozinha'}]
        self.ha.states = [dict(state) for state in STATES]
        self.edge = Center()
        self.assertEqual(self.edge.pair('123456'), (True, ''))
        self.clock = Clock()
        self.router = voice.Router(self.edge, clock=self.clock)
        self.records = Records()
        root = logging.getLogger()
        level = root.level
        root.setLevel(logging.DEBUG)
        root.addHandler(self.records)
        self.addCleanup(root.setLevel, level)
        self.addCleanup(root.removeHandler, self.records)

    def expose(self, ids):
        """Home Assistant's expose list (websocket) now: these ids exposed to `conversation`, light.escondida not."""
        items = {ident: {'conversation': True, 'cloud.alexa': False} for ident in ids}
        items['light.escondida'] = {'conversation': False}
        self.ws.results['homeassistant/expose_entity/list'] = {'exposed_entities': items}

    def say(self, text=TEXT, conversation=CONV, language='pt-BR', **fields):
        return self.router.handle(text, language, conversation, 'conversation.iq_router', json.dumps(request(text, conversation, **fields)).encode())

    def local(self, speech, kind='action_done', code=None):
        self.ha.conversation_answers['conversation.home_assistant'] = (200, conversation_response(speech, kind, 'loc-1', code=code))

    def starts(self):
        return [t['body'] for t in self.center.turned if 'text' in t['body']]

    def continues(self):
        return [t['body'] for t in self.center.turned if 'turn_id' in t['body']]

    def services(self):
        return [(path, body) for path, body in self.ha.service_calls]


class OptionOffTests(BrainCase):
    """Off (or empty): the router of 0.2.7, and nothing is ever executed for the center."""

    def test_off_is_the_router_of_0_2_7(self):
        for value in (None, 'off', 'OFF', 'yes', ''):
            if value is None:
                os.environ.pop('IQ_VOICE_BRAIN', None)
            else:
                os.environ['IQ_VOICE_BRAIN'] = value
            self.assertFalse(settings.voice_brain_on(), value)
        os.environ['IQ_VOICE_AGENT'] = 'conversation.iq_assistant'
        self.assertEqual(self.say(), 'Resposta do assistente.')
        self.assertEqual((len(self.center.routed), self.center.turned, self.services()), (1, [], []))  # voice-route asked; no turn
        self.assertEqual([body['agent_id'] for body in self.ha.conversations], ['conversation.iq_assistant'])
        os.environ.pop('IQ_VOICE_AGENT')
        self.assertFalse(settings.voice_enabled())  # nothing set: the router does not even start

    def test_off_executes_nothing_even_when_a_center_sends_calls(self):
        entities = self.router.brain.entities(request(), self.router.brain._states())
        os.environ['IQ_VOICE_BRAIN'] = 'off'
        answer = calls(act('light.turn_on', 'light.sala'), act('cover.open_cover', 'cover.cortina'), {'tool': 'get_state', 'entity_ids': ['sensor.temperatura']})[1]
        results = self.router.brain.run_calls(answer, entities, None, CONV)
        self.assertEqual(results, [{'id': f'c{n}', 'ok': False, 'error': 'refused'} for n in (1, 2, 3)])
        self.assertEqual((self.services(), self.router.brain.stats()['refusals']), ([], {'off': 3}))

    def test_the_options_and_the_door(self):
        for variable in settings.VOICE_OPTIONS.values():
            os.environ.pop(variable, None)
        path = settings.data_dir() / 'options.json'
        settings.write_json(path, {'voice_brain': ' On ', 'voice_city': '  Cidade   Teste  '}, private=False)
        self.assertEqual(settings.apply_voice_options(), ['voice_brain', 'voice_city'])
        self.assertEqual((settings.voice_brain_on(), settings.voice_city(), settings.voice_agent_kind()), (True, 'Cidade Teste', ''))
        self.assertTrue(settings.voice_enabled())  # the brain alone opens the router's door (no main agent needed)
        for variable in settings.VOICE_OPTIONS.values():
            os.environ.pop(variable, None)
        for value in ('sometimes', 'true', 5, True, None, ['on'], ''):
            settings.write_json(path, {'voice_brain': value, 'voice_city': value if isinstance(value, str) else None}, private=False)
            applied = settings.apply_voice_options()
            self.assertNotIn('voice_brain', applied, value)
            self.assertFalse(settings.voice_brain_on(), value)
        settings.write_json(path, {'voice_city': 'x' * 300}, private=False)
        settings.apply_voice_options()
        self.assertEqual(len(settings.voice_city()), 80)


class LocalFirstTests(BrainCase):
    """Step a: Home Assistant's own assistant first; the rule of "it understood"."""

    def test_the_local_assistant_answers_and_the_center_is_not_asked(self):
        for kind in ('action_done', 'query_answer'):
            self.local('Luz acesa.', kind)
            self.assertEqual(self.say('acende a luz da sala'), 'Luz acesa.')
        self.local('', 'action_done')
        self.assertEqual(self.say('acende a luz da sala'), 'Pronto.')  # it acted without a sentence: never asked twice
        self.assertEqual((self.center.turned, self.center.routed, self.center.chatted), ([], [], []))
        self.assertEqual(self.router.brain.stats()['local'], 3)

    def test_not_understood_or_no_such_device_goes_to_the_center(self):
        for code in ('no_intent_match', 'no_valid_targets'):
            self.local('Desculpe, não entendi.', 'error', code)
            self.center.turn_answers.append(done('Resposta do centro.'))
            self.assertEqual(self.say(), 'Resposta do centro.')
        self.ha.conversation_answers['conversation.home_assistant'] = (500, {'message': 'Error'})  # no answer at all
        self.center.turn_answers.append(done('Resposta do centro.'))
        self.assertEqual(self.say(), 'Resposta do centro.')
        self.assertEqual(len(self.starts()), 3)
        self.assertEqual((self.center.routed, self.center.chatted), ([], []))  # never the classifier nor the general chat

    def test_understood_but_failed_speaks_home_assistants_sentence(self):
        self.local('Não consegui ligar a cafeteira.', 'error', 'failed_to_handle')
        self.assertEqual(self.say('liga a cafeteira'), 'Não consegui ligar a cafeteira.')
        self.assertEqual(self.center.turned, [])

    def test_words_that_could_open_or_unlock_skip_the_local_assistant(self):
        """Home Assistant's own assistant has no confirmation: it must never get "open the gate"."""
        texts = ('abre o portão', 'Abra a garagem por favor', 'open the front door', 'destranca a porta', 'sobe a persiana',
                 'liga a entrada', 'fecha o motor', 'desliga o alarme', 'unlock it')
        for text in texts:
            self.center.turn_answers.append(done('ok'))
            self.say(text, exposed=exposed_entities(aliases={'cover.entrada': ['Motor']}))
        self.assertEqual(self.ha.conversations, [])  # the local assistant got none of them
        self.assertEqual(len(self.starts()), len(texts))
        self.local('Luz acesa.')
        self.assertEqual(self.say('acende a luz da sala'), 'Luz acesa.')  # an ordinary request still goes local first

    def test_raise_and_all_words_go_to_the_center_in_a_home_with_a_garage_door(self):
        """Leader's review: opening a cover without the word "open" (sobe, levanta, alza, lift, up...) and "all" with a cover verb."""
        texts = ('sobe tudo', 'levanta a porta da garagem', 'ergue a cortina', 'alza la persiana', 'lift the shade', 'blinds up',
                 'fecha tudo', 'liga todas', 'close everything', 'desce todas as cortinas')
        for text in texts:
            self.center.turn_answers.append(done('ok'))
            self.say(text)
        self.assertEqual((self.ha.conversations, len(self.starts())), ([], len(texts)))
        self.local('Luz apagada.')
        self.assertEqual(self.say('apaga a luz da sala'), 'Luz apagada.')  # no verb that opens: still local first

    def test_a_home_with_only_shades_lets_the_local_assistant_raise_them(self):
        only = ['cover.cortina', 'light.sala']
        self.local('Feito.')
        for text in ('sobe a persiana', 'abre a cortina', 'fecha tudo', 'levanta tudo'):
            self.assertEqual(self.say(text, exposed=exposed_entities(only)), 'Feito.', text)
        self.assertEqual((len(self.ha.conversations), self.center.turned), (4, []))

    def test_an_exposure_that_cannot_be_read_counts_as_a_home_at_risk(self):
        self.ha.states = []  # /api/states answers nothing usable: no device classes to look at
        self.local('Feito.')
        self.center.turn_answers.append(done('ok'))
        self.assertEqual(self.say('sobe a persiana', exposed=exposed_entities(['cover.cortina'])), 'ok')
        self.assertEqual(self.say('acende a luz'), 'Feito.')  # nothing that could open: local
        self.assertEqual(len(self.ha.conversations), 1)

    def test_a_long_text_after_the_local_assistant_is_a_sentence(self):
        self.assertEqual(self.say('a' * 501), 'Desculpe, o pedido ficou longo demais. Pode dizer de forma mais curta?')
        self.assertEqual(self.center.turned, [])
        self.assertEqual(len(self.ha.conversations), 1)


class StartTests(BrainCase):
    """Step b: what the center gets when a turn starts."""

    def test_the_start_body(self):
        self.center.turn_answers.append(done('Feito.'))
        self.assertEqual(self.say(), 'Feito.')
        sent = self.center.turned[0]
        self.assertEqual(sent['headers']['X-IQ-Edge-Contract'], '3')
        body = sent['body']
        self.assertEqual({k: body[k] for k in body if k != 'entities'},
                         {'text': TEXT, 'language': 'pt-BR', 'conversation_id': CONV, 'room': 'Sala', 'speaker': 'Pessoa Teste',
                          'time_zone': 'America/New_York', 'city': 'Cidade Teste'})
        rows = {row['id']: row for row in body['entities']}
        self.assertEqual(set(rows), set(EXPOSED))  # light.escondida exists but is not exposed: never sent
        self.assertEqual(rows['light.sala'], {'id': 'light.sala', 'name': 'Luz da Sala', 'area': 'Sala', 'state': 'off', 'attrs': {'brightness': None}})
        self.assertEqual(rows['sensor.temperatura']['attrs'], {'unit_of_measurement': '°C', 'device_class': 'temperature'})  # no token
        self.assertEqual(rows['media_player.sala']['attrs'], {'volume_level': 0.3})  # a list with a nested value is left out whole
        self.assertNotIn('tok-secreto', sent['raw'].decode('utf-8'))
        self.assertEqual({i: rows[i]['attrs']['device_class'] for i in ('cover.cortina', 'cover.garagem', 'cover.janela', 'cover.entrada')},
                         {'cover.cortina': 'shade', 'cover.garagem': 'garage', 'cover.janela': None, 'cover.entrada': 'gate'})
        self.assertNotIn('area', rows['lock.social'])
        self.assertIn('"Cidade Teste"', sent['raw'].decode('utf-8'))  # UTF-8, not escaped
        self.assertEqual((self.center.routed, self.center.chatted), ([], []))

    def test_the_room_from_the_area_registry_the_id_and_the_fallbacks(self):
        self.center.turn_answers += [done('a'), done('b'), done('c')]
        self.say(area='cozinha', user=None)  # no exposed entity in the kitchen: the area registry (websocket) names it
        self.say(conversation='conversa com espaços / outra forma', area=None, exposed='não é uma lista')
        self.say(conversation='')
        first, second, third = self.starts()
        self.assertEqual((first['room'], 'speaker' in first), ('Cozinha', False))
        self.assertNotIn('room', second)
        self.assertRegex(second['conversation_id'], r'^ha-[0-9a-f]{40}$')  # another shape: a fixed digest (a follow-up still matches)
        self.assertRegex(third['conversation_id'], r'^[0-9a-f]{32}$')
        self.assertEqual({row['id'] for row in second['entities']}, set(EXPOSED))  # no list in the request: Home Assistant's expose list

    def test_at_most_400_entities_devices_first(self):
        many = [{'entity_id': f'sensor.s{n:03d}', 'state': '1', 'attributes': {'friendly_name': f'S{n}'}} for n in range(450)]
        self.ha.states += many
        listed = [{'entity_id': row['entity_id'], 'name': 'x'} for row in many] + exposed_entities()
        self.center.turn_answers.append(done('ok'))
        self.say(exposed=listed)
        rows = self.starts()[0]['entities']
        self.assertEqual(len(rows), 400)
        self.assertTrue({'light.sala', 'cover.garagem', 'lock.social', 'scene.noite'} <= {row['id'] for row in rows})


class CallTests(BrainCase):
    """Step c: the calls run, their results go back, the final speech is spoken."""

    def test_calls_are_executed_and_the_results_returned(self):
        self.ha.service_answers['/api/services/light/turn_on'] = (200, [{'entity_id': 'light.sala', 'state': 'on', 'attributes': {'x': 1}},
                                                                        {'entity_id': 'light.outra', 'state': 'on'}])
        self.center.turn_answers += [calls(act('light.turn_on', 'light.sala', brightness_pct=50.0),
                                           {'tool': 'get_state', 'entity_ids': ['sensor.temperatura']},
                                           {'tool': 'run_scene', 'entity_id': 'scene.noite'}),
                                     done('A luz está acesa e faz 23 graus.')]
        self.assertEqual(self.say(), 'A luz está acesa e faz 23 graus.')
        self.assertEqual(self.services(), [('/api/services/light/turn_on', {'brightness_pct': 50, 'entity_id': ['light.sala']}),
                                           ('/api/services/scene/turn_on', {'entity_id': ['scene.noite']})])
        self.assertEqual(self.continues(), [{'turn_id': TURN, 'results': [
            {'id': 'c1', 'ok': True, 'states': [{'entity_id': 'light.sala', 'state': 'on'}]},
            {'id': 'c2', 'ok': True, 'entities': [{'entity_id': 'sensor.temperatura', 'state': '23.5',
                                                    'attributes': {'unit_of_measurement': '°C', 'device_class': 'temperature'}}]},
            {'id': 'c3', 'ok': True}]}])
        self.assertEqual(self.center.turned[1]['headers']['X-IQ-Edge-Contract'], '3')
        self.assertEqual(self.router.brain.stats()['executed'], 2)

    def test_home_assistant_errors_become_the_contracts_codes(self):
        self.ha.service_answers['/api/services/switch/turn_on'] = (500, {'message': 'Error'})
        self.ha.service_answers['/api/services/switch/turn_off'] = (404, {'message': 'Service not found'})
        self.center.turn_answers += [calls(act('switch.turn_on', 'switch.cafeteira'), act('switch.turn_off', 'switch.cafeteira')), done('x')]
        self.say()
        self.assertEqual([r['error'] for r in self.continues()[0]['results']], ['failed', 'not_found'])

    def test_refused_calls_never_reach_home_assistant(self):
        self.center.turn_answers += [calls(
            act('cover.toggle', 'cover.cortina'),                               # not in the closed list
            act('light.turn_on', 'light.escondida'),                            # an entity this turn did not send
            act('homeassistant.turn_on', 'light.sala'),                         # not the entity's domain
            act('light.turn_on', 'light.sala', flash='long'),                   # a field the service does not take
            act('light.turn_on', 'light.sala', brightness_pct=150),             # out of its limits
            {'tool': 'call_service', 'service': 'light.turn_on', 'entity_ids': ['light.sala']},  # not a tool of the contract
            dict(act('light.turn_on', 'light.sala'), path='/api/events/x'),     # a key the contract does not have
            {'tool': 'run_scene', 'entity_id': 'light.sala'},                   # run_scene only runs scenes and scripts
            act('media_player.volume_set', 'media_player.sala'),                # a field the service needs is missing
            act('light.turn_on', 'light.sala', 'switch.cafeteira')),            # two domains in one call
            done('Não consegui.')]
        self.assertEqual(self.say(), 'Não consegui.')
        self.assertEqual(self.services(), [])
        self.assertEqual(self.continues()[0]['results'], [{'id': f'c{n}', 'ok': False, 'error': 'refused'} for n in range(1, 11)])
        self.assertEqual(self.router.brain.stats()['refusals'], {'not_allowed': 4, 'not_sent': 1, 'bad_data': 3, 'bad_call': 2})

    def test_an_entity_no_longer_exposed_or_an_expose_list_that_cannot_be_read(self):
        self.center.turn_answers += [calls(act('light.turn_on', 'light.sala'), {'tool': 'get_state', 'entity_ids': ['sensor.temperatura']}), done('x')]
        self.expose([i for i in EXPOSED if i != 'light.sala'])  # the request still lists it; Home Assistant's expose list no longer does
        self.say()
        self.assertEqual([r.get('error') for r in self.continues()[0]['results']], ['refused', None])  # exposure read again before running
        self.assertEqual(self.services(), [])
        del self.ws.results['homeassistant/expose_entity/list']  # Home Assistant refuses the read: nothing can be verified, nothing runs
        self.center.turn_answers += [calls(act('switch.turn_on', 'switch.cafeteira')), done('x')]
        self.say()
        self.assertEqual(self.continues()[1]['results'], [{'id': 'c1', 'ok': False, 'error': 'refused'}])
        self.assertEqual(self.services(), [])
        self.assertEqual(self.router.brain.stats()['refusals'], {'not_exposed': 1, 'unverified': 1})

    def test_a_malformed_calls_answer_runs_nothing(self):
        for answer in ({'status': 'calls', 'turn_id': 'curto', 'calls': [act('light.turn_on', 'light.sala') | {'id': 'c1'}]},
                       {'status': 'calls', 'turn_id': TURN, 'calls': [act('light.turn_on', 'light.sala')]},  # no id
                       {'status': 'calls', 'turn_id': TURN, 'calls': [dict(act('light.turn_on', 'light.sala'), id='c1')] * 2},
                       {'status': 'calls', 'turn_id': TURN, 'calls': [dict(act('light.turn_on', 'light.sala'), id=f'c{n}') for n in range(11)]},
                       {'status': 'calls', 'turn_id': TURN, 'calls': []}):
            self.center.turn_answers.append((200, answer, {}))
            self.assertEqual(self.say(), 'Desculpe, o assistente não está disponível agora.')
        self.assertEqual((self.services(), self.continues()), ([], []))


class SensitiveTests(BrainCase):
    """Guard 3 on the add-on's side, with the device_class this add-on sent."""

    def run_one(self, call, conversation=CONV, text=TEXT):
        self.center.turn_answers += [calls(call), done('x')]
        before = len(self.services())
        self.say(text, conversation)
        return self.continues()[-1]['results'][0], self.services()[before:]

    def test_held_without_a_confirmation(self):
        for call in (act('cover.open_cover', 'cover.garagem'), act('cover.open_cover', 'cover.janela'),  # garage, and no class at all
                     act('cover.set_cover_position', 'cover.entrada', position=30), act('lock.unlock', 'lock.social'),
                     act('switch.turn_on', 'switch.portao_social'),  # a relay whose id speaks of a gate
                     dict(act('cover.open_cover', 'cover.garagem'), confirmed=True),  # marked, but nothing was asked here
                     dict(act('cover.open_cover', 'cover.garagem'), confirmed=1)):  # only the JSON true counts
            result, ran = self.run_one(call)
            self.assertEqual((result, ran), ({'id': 'c1', 'ok': False, 'error': 'refused'}, []), call)
        self.assertEqual(self.router.brain.stats()['refusals'], {'not_confirmed': 6, 'bad_call': 1})

    def test_allowed_without_a_confirmation(self):
        for call, path in ((act('cover.open_cover', 'cover.cortina'), 'cover/open_cover'),  # a shade opens without a question
                           (act('cover.stop_cover', 'cover.garagem'), 'cover/stop_cover'),  # stop: always allowed
                           (act('cover.close_cover', 'cover.garagem'), 'cover/close_cover'),
                           (act('cover.set_cover_position', 'cover.garagem', position=0), 'cover/set_cover_position'),  # closing
                           (act('lock.lock', 'lock.social'), 'lock/lock'), (act('switch.turn_on', 'switch.cafeteira'), 'switch/turn_on')):
            result, ran = self.run_one(call)
            self.assertEqual((result['ok'], [p for p, _ in ran]), (True, ['/api/services/' + path]), call)

    def test_the_confirmation_releases_exactly_the_held_call_once(self):
        held = act('cover.open_cover', 'cover.garagem')
        self.center.turn_answers.append(done('Confirma abrir Porta da Garagem? Diga sim ou não.', 'confirm', True, pending=[held]))
        self.assertEqual(self.say('abre a garagem'), 'Confirma abrir Porta da Garagem? Diga sim ou não?')  # Home Assistant listens again
        asked = len(self.ha.conversations)
        released = dict(held, confirmed=True)
        self.center.turn_answers += [calls(released, dict(released, id='c2')), done('Pronto.', 'confirmed')]
        self.assertEqual(self.say('sim'), 'Pronto.')
        self.assertEqual(len(self.ha.conversations), asked)  # a pending confirmation: the "sim" went straight to the center
        self.assertEqual(self.services(), [('/api/services/cover/open_cover', {'entity_id': ['cover.garagem']})])  # once
        self.assertEqual([r['ok'] for r in self.continues()[0]['results']], [True, False])
        result, ran = self.run_one(released)  # the next turn: nothing held any more
        self.assertEqual((result['ok'], ran), (False, []))

    def test_a_confirmation_that_expired_another_conversation_or_another_call(self):
        held = act('cover.open_cover', 'cover.garagem')
        released = dict(held, confirmed=True)
        cases = (
            (lambda: setattr(self.clock, 'now', self.clock.now + 31), released, CONV),   # 30 s at most
            (lambda: None, released, 'OUTRA-CONVERSA'),                                   # another conversation
            (lambda: None, dict(act('cover.open_cover', 'cover.janela'), confirmed=True), CONV),  # not what was held
            (lambda: None, dict(act('cover.set_cover_position', 'cover.garagem', position=50), confirmed=True), CONV),  # another call
        )
        for before, call, conversation in cases:
            self.center.turn_answers.append(done('Confirma?', 'confirm', True, pending=[held]))
            self.say('abre a garagem')
            before()
            result, ran = self.run_one(call, conversation, 'sim')
            self.assertEqual((result['ok'], ran), (False, []), call)

    def test_any_new_turn_consumes_the_confirmation_and_the_device_must_still_be_sent(self):
        held = act('cover.open_cover', 'cover.garagem')
        self.center.turn_answers.append(done('Confirma?', 'confirm', True, pending=[held]))
        self.say('abre a garagem')
        self.center.turn_answers.append(done('Oi.'))
        self.say('abre a cortina', 'OUTRA-CONVERSA')  # a turn of the home: the held call is gone (the center does the same)
        result, ran = self.run_one(dict(held, confirmed=True), CONV, 'sim')
        self.assertEqual((result['ok'], ran), (False, []))
        self.center.turn_answers.append(done('Confirma?', 'confirm', True, pending=[held]))
        self.say('abre a garagem')
        self.center.turn_answers += [calls(dict(held, confirmed=True)), done('x')]
        self.say('sim', exposed=exposed_entities([i for i in EXPOSED if i != 'cover.garagem']))  # no longer exposed in the yes turn
        self.assertEqual((self.continues()[-1]['results'][0]['ok'], self.services()), (False, []))


class ErrorTests(BrainCase):
    """Every error of the contract is a short spoken sentence, at once, and no other agent is asked."""

    def test_each_contract_error_is_spoken(self):
        unavailable, late = 'Desculpe, o assistente não está disponível agora.', 'Desculpe, demorei demais. Pode repetir?'
        for status, error, expected in ((400, 'contract', unavailable), (401, 'unauthorized', unavailable), (404, 'turn', late),
                                        (409, 'busy', unavailable), (410, 'home_deleted', unavailable), (413, None, unavailable),
                                        (422, 'invalid', unavailable), (429, 'rate', 'Muitos pedidos seguidos. Espere um pouco.'),
                                        (500, 'server', unavailable), (200, b'not json', unavailable), (200, {'status': 'x'}, unavailable)):
            body = error if isinstance(error, (bytes, dict)) else {'error': error, 'message': 'x'}
            self.center.turn_answers.append((status, body, {}))
            self.assertEqual(self.say(), expected, status)
        self.center.turn_answers += [calls(act('switch.turn_on', 'switch.cafeteira')), (404, {'error': 'turn'}, {})]  # while continuing
        self.assertEqual(self.say(), late)
        self.center.turn_answers.append((429, {'error': 'rate'}, {'Retry-After': '30'}))
        self.assertEqual(self.say(language='en'), 'Too many requests in a row. Please wait a moment.')
        self.assertEqual((self.center.routed, self.center.chatted), ([], []))

    def test_offline_slow_or_not_paired(self):
        with mock.patch.object(brain, 'TURN_SECONDS', 1.5):
            self.center.turn_delay = 2.5
            self.assertEqual(self.say(language='es'), 'Perdón, tardé demasiado. ¿Puedes repetirlo?')
            self.center.turn_delay = 0
        self.center.stop()
        self.assertEqual(self.say(), 'Desculpe, o assistente não está disponível agora.')
        self.edge.forget()
        self.assertEqual(self.say(language='en'), 'Sorry, the assistant is not available right now.')
        stats = self.router.brain.stats()
        self.assertEqual((stats['failed'], stats['last']), (3, 'error:unpaired'))

    def test_the_centers_own_outcomes_are_spoken_as_they_come(self):
        for outcome, speech in (('off', 'O controle por voz ainda não está ligado nesta casa.'), ('failed', 'Desculpe, o assistente não está disponível agora.'),
                                ('timeout', 'Desculpe, demorei demais. Pode repetir?'), ('ok', 'Qual cômodo?')):
            self.center.turn_answers.append(done(speech, outcome, speech.endswith('?')))
            self.assertEqual(self.say(), speech)
        self.center.turn_answers.append(done('', 'ok'))
        self.assertEqual(self.say(), 'Desculpe, o assistente não está disponível agora.')
        self.center.turn_answers.append(done('Em qual cômodo', 'ok', True))  # the center asks to keep listening: it must end in "?"
        self.assertEqual(self.say(), 'Em qual cômodo?')


class RecordsTests(BrainCase):
    def test_numbers_only_in_the_log(self):
        word = 'palavra-secreta-qwerty'
        self.local('Luz acesa agora.')
        self.say(f'acende {word}')
        self.ha.conversation_answers.clear()
        self.ha.service_answers['/api/services/light/turn_on'] = (200, [{'entity_id': 'light.sala', 'state': 'on'}])
        self.center.turn_answers += [calls(act('light.turn_on', 'light.sala'), act('cover.open_cover', 'cover.garagem')), done(f'Fala {word}.')]
        self.say(f'{word} {TEXT}')
        self.center.turn_answers.append((500, {'error': 'server'}, {}))
        self.say(f'{word} de novo')
        logged = '\n'.join(self.records.lines)
        for secret in (word, TEXT, 'Luz da Sala', 'Porta da Garagem', 'Pessoa Teste', 'Cidade Teste', 'Luz acesa agora', 'light.sala',
                       'cover.garagem', '23.5'):
            self.assertNotIn(secret, logged)
        self.assertIn('Voz (voice_brain): local em', logged)
        self.assertIn('Voz (voice_brain): ok em', logged)
        self.assertIn('1 chamada(s) feita(s), 1 recusada(s)', logged)
        self.assertIn('Voz (voice_brain): error:http_500 em', logged)
        kept = repr(self.router.brain.stats()) + repr(self.router.brain.pending) + repr(self.router.memory.items)
        self.assertNotIn(word, kept)


class PromiseTests(unittest.TestCase):
    """The closed list is pinned (a change is a change of the owner's promise) and the jobs channel still cannot act."""

    def test_the_closed_list_and_the_confirmation_rule_are_pinned(self):
        on_off = {'turn_on': (), 'turn_off': (), 'toggle': ()}
        self.assertEqual(brain.ALLOWED, {
            'light': {'turn_on': ('brightness_pct', 'color_temp_kelvin', 'rgb_color'), 'turn_off': (), 'toggle': ()},
            'switch': on_off, 'input_boolean': on_off, 'humidifier': on_off,
            'fan': {'turn_on': ('percentage',), 'turn_off': (), 'toggle': (), 'set_percentage': ('percentage',)},
            'climate': {'turn_on': (), 'turn_off': (), 'set_temperature': ('temperature', 'hvac_mode'), 'set_hvac_mode': ('hvac_mode',)},
            'media_player': {'turn_on': (), 'turn_off': (), 'toggle': (), 'volume_up': (), 'volume_down': (), 'volume_set': ('volume_level',),
                             'volume_mute': ('is_volume_muted',), 'media_play': (), 'media_pause': (), 'media_play_pause': (), 'media_stop': (),
                             'media_next_track': (), 'media_previous_track': (), 'select_source': ('source',)},
            'remote': {'turn_on': ('activity',), 'turn_off': (), 'toggle': ()},
            'cover': {'open_cover': (), 'close_cover': (), 'stop_cover': (), 'set_cover_position': ('position',)},
            'lock': {'lock': (), 'unlock': ()},
            'scene': {'turn_on': ()}, 'script': {'turn_on': ()}})
        for absent in ('alarm_control_panel', 'button', 'select', 'vacuum', 'valve', 'water_heater', 'homeassistant', 'automation'):
            self.assertNotIn(absent, brain.ALLOWED)
        self.assertNotIn('toggle', brain.ALLOWED['cover'])
        self.assertNotIn('open', brain.ALLOWED['lock'])
        self.assertEqual(brain.SAFE_COVER_CLASSES, ('shade', 'curtain', 'blind', 'awning', 'shutter'))
        self.assertEqual(brain.SENSITIVE, {'cover': ('open_cover', 'set_cover_position'), 'lock': ('unlock',), 'alarm_control_panel': ('alarm_disarm',)})
        cover = lambda device_class: {'id': 'cover.x', 'name': 'X', 'attrs': {'device_class': device_class}}  # noqa: E731
        for device_class, held in (('shade', False), ('curtain', False), ('blind', False), ('awning', False), ('shutter', False),
                                   ('garage', True), ('gate', True), ('door', True), ('window', True), ('damper', True), (None, True)):
            self.assertEqual(brain.is_sensitive('cover', 'open_cover', cover(device_class), {}), held, device_class)
        self.assertFalse(brain.is_sensitive('cover', 'stop_cover', cover(None), {}))
        self.assertFalse(brain.is_sensitive('cover', 'set_cover_position', cover('garage'), {'position': 0}))
        for name in ('Portão Social', 'Garage door', 'Fechadura', 'Interfone', 'Abrir a porta', 'Open the front door', 'Alarme'):
            self.assertTrue(brain.is_sensitive('switch', 'turn_on', {'id': 'switch.rele_1', 'name': name}, {}), name)
        self.assertFalse(brain.is_sensitive('switch', 'turn_on', {'id': 'switch.cafeteira', 'name': 'Cafeteira'}, {}))

    def test_the_words_that_keep_a_request_from_the_local_assistant_are_pinned(self):
        self.assertEqual(brain.OPEN_VERBS, (r'abr\w*', r'open\w*'))
        self.assertEqual(brain.RAISE_VERBS, (r'sobe', r'sobem', r'subir', r'suba', r'subam', r'sube', r'suben', r'levant\w*', r'ergu\w*',
                                             r'alz\w*', r'raise\w*', r'lift\w*', r'up'))
        self.assertEqual(brain.UNLOCK_VERBS, (r'destranc\w*', r'destrav\w*', r'desbloq\w*', r'unlock\w*'))
        self.assertEqual(brain.DISARM_VERBS, (r'desarm\w*', r'disarm\w*'))
        self.assertEqual(brain.OTHER_COVER_VERBS, (r'fech\w*', r'close\w*', r'shut\w*', r'desc[eia]\w*', r'baix\w*', r'abaix\w*', r'lower\w*',
                                                   r'down', r'cierr\w*', r'baj\w*', r'lig\w*', r'enciend\w*', r'turn\s+on', r'par[ae]\w*',
                                                   r'stop\w*'))
        self.assertEqual(brain.ALL_WORDS, (r'tud[oa]', r'tod[oa]s?', r'all', r'everything', r'every'))
        self.assertEqual(brain.AT_RISK_NOUNS, (r'portao', r'portoes', r'porton\w*', r'gates?', r'garag\w*', r'cochera\w*', r'portas?',
                                               r'puertas?', r'doors?', r'janelas?', r'ventanas?', r'windows?', r'fechadura\w*', r'cerradura\w*',
                                               r'locks?', r'deadbolt\w*', r'tranc\w*', r'trinco\w*', r'alarm\w*', r'interfone\w*',
                                               r'intercom\w*', r'buzzer\w*'))
        garage = {'cover.garagem': {'id': 'cover.garagem', 'name': 'Porta da Garagem', 'attrs': {'device_class': 'garage'}}}
        shade = {'cover.cortina': {'id': 'cover.cortina', 'name': 'Cortina', 'attrs': {'device_class': 'shade'}}}
        for text in ('Sobe tudo', 'levanta a porta da garagem', 'Ábrela', 'sube la persiana', 'raise it', 'destrava', 'disarm', 'fecha tudo'):
            self.assertTrue(brain.needs_center(text, garage), text)
            self.assertFalse(brain.needs_center(text, shade), text)  # a home with nothing that needs a yes: the local assistant may
            self.assertTrue(brain.needs_center(text, shade, known=False), text)  # exposure unknown: as if there were
        for text in ('apaga a luz', 'sobre o que falamos', 'subwoofer mais alto', 'qual a temperatura'):
            self.assertFalse(brain.needs_center(text, garage), text)

    def test_the_jobs_channel_still_cannot_act(self):
        for path in ('/api/services/light/turn_on', '/api/services/cover/open_cover', '/api/services/lock/unlock'):
            self.assertFalse(relay.allowed('POST', path), path)
            self.assertEqual(relay.execute({'method': 'POST', 'path': path, 'body': {'entity_id': 'light.sala'}})['error'], 'forbidden')
        self.assertEqual([methods for methods, _ in relay.ALLOWED], [('GET',), ('GET',), ('GET',), ('GET',), ('GET', 'POST', 'DELETE'), ('POST',)])


class DoorTests(BrainCase):
    """From the integration's request to its answer, through the router's door."""

    def setUp(self):
        super().setUp()
        self.server = voice_http.start(self.router, host='127.0.0.1', port=0)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def post(self, body):
        import base64
        connection = HTTPConnection('127.0.0.1', self.server.server_port, timeout=60)
        auth = 'Basic ' + base64.b64encode(f'{voice_http.USER}:{voice_http.password()}'.encode()).decode()
        connection.request('POST', voice_http.PATH, json.dumps(body).encode(), {'Content-Type': 'application/json', 'Authorization': auth})
        answer = connection.getresponse()
        content = answer.read()
        connection.close()
        return answer.status, content

    def test_a_turn_and_a_confirmation_through_the_door(self):
        self.center.turn_answers += [calls(act('switch.turn_on', 'switch.cafeteira')), done('Cafeteira ligada.')]
        self.assertEqual(self.post(request('liga a cafeteira')), (200, json.dumps({'output': 'Cafeteira ligada.'}, ensure_ascii=False).encode()))
        self.center.turn_answers.append(done('Confirma abrir Porta da Garagem? Diga sim ou não.', 'confirm', True,
                                             pending=[act('cover.open_cover', 'cover.garagem')]))
        status, content = self.post(request('abre a garagem', stream=True))
        lines = [json.loads(line) for line in content.decode('utf-8').splitlines()]
        self.assertEqual(lines[1], {'type': 'item', 'content': 'Confirma abrir Porta da Garagem? Diga sim ou não?'})
        self.assertEqual(self.services(), [('/api/services/switch/turn_on', {'entity_id': ['switch.cafeteira']})])
        self.assertEqual(self.starts()[0]['speaker'], 'Pessoa Teste')


class TextTurnTests(BrainCase):
    """0.4.0 (lote WC1b): a text turn (the family's WhatsApp, a `text_turn` job). Off or empty = refused and nothing runs; on = a voice-turn
    opened with the origin only (no words, no room, no speaker, no local assistant), calls checked as in voice; a sensitive call only marked
    `direct` with the option `direct`, never by a confirmation; the job's answer is the outcome only."""

    ORIGIN = 'a' * 32

    def setUp(self):
        super().setUp()
        os.environ.pop('IQ_WHATSAPP_BRAIN', None)
        self.addCleanup(os.environ.pop, 'IQ_WHATSAPP_BRAIN', None)
        self.brain = self.router.brain

    def turn(self, *answers, mode='on'):
        if mode is None:
            os.environ.pop('IQ_WHATSAPP_BRAIN', None)
        else:
            os.environ['IQ_WHATSAPP_BRAIN'] = mode
        self.center.turn_answers += list(answers)
        return self.brain.text_turn({'origin': self.ORIGIN})

    def test_off_or_empty_refuses_and_nothing_runs(self):
        for mode in (None, '', 'off', 'yes'):
            self.assertEqual(self.turn(mode=mode), {'ok': False, 'error': 'refused', 'detail': 'whatsapp_brain off'}, mode)
        self.assertEqual((self.center.turned, self.services(), self.ha.requests_to('/core/api/conversation')), ([], [], []))
        os.environ['IQ_WHATSAPP_BRAIN'] = 'on'
        for request in ({}, {'origin': 'xyz'}, {'origin': 'A' * 32}, None):
            self.assertEqual(self.brain.text_turn(request), {'ok': False, 'error': 'invalid', 'detail': 'origin'})
        self.assertEqual(self.center.turned, [])

    def test_the_turn_opens_with_the_origin_only_and_runs_the_calls(self):
        answer = self.turn(calls(act('light.turn_on', 'light.sala'), {'tool': 'run_scene', 'entity_id': 'scene.noite'}), done('Pronto.'))
        self.assertEqual(answer, {'ok': True, 'status': 200, 'data': {'outcome': 'ok'}})  # never the reply
        sent = self.center.turned[0]
        self.assertEqual(sent['headers']['X-IQ-Edge-Contract'], '3')
        self.assertEqual({k: v for k, v in sent['body'].items() if k != 'entities'},
                         {'origin': self.ORIGIN, 'direct': False, 'time_zone': 'America/New_York', 'city': 'Cidade Teste'})
        self.assertEqual({row['id'] for row in sent['body']['entities']}, set(EXPOSED))  # Home Assistant's expose list
        self.assertEqual(self.services(), [('/api/services/light/turn_on', {'entity_id': ['light.sala']}),
                                           ('/api/services/scene/turn_on', {'entity_id': ['scene.noite']})])
        self.assertEqual(self.ha.requests_to('/core/api/conversation'), [])  # no local assistant
        stats = self.brain.stats()
        self.assertEqual((stats['text'], stats['text_last'], stats['turns'], stats['executed']), (1, 'ok', 0, 2))
        logged = '\n'.join(self.records.lines)
        self.assertIn('WhatsApp (whatsapp_brain): ok em', logged)
        for secret in ('Luz da Sala', 'light.sala', 'Pronto.', self.ORIGIN):
            self.assertNotIn(secret, logged)

    def test_a_sensitive_call_only_direct_and_with_the_option_direct(self):
        garage = act('cover.open_cover', 'cover.garagem')
        self.turn(calls(dict(garage, direct=True), act('light.turn_on', 'light.sala')), done('x'), mode='on')  # `on`: never, even marked
        self.assertEqual(self.continues()[-1]['results'][0], {'id': 'c1', 'ok': False, 'error': 'refused'})
        self.assertEqual(self.services(), [('/api/services/light/turn_on', {'entity_id': ['light.sala']})])
        for call in (garage, dict(garage, confirmed=True), dict(garage, direct=1), dict(act('lock.unlock', 'lock.social'), direct=False)):
            self.turn(calls(call), done('x'), mode='direct')  # `direct`, but not marked direct (a confirmation is no way in)
            self.assertEqual(self.continues()[-1]['results'][0], {'id': 'c1', 'ok': False, 'error': 'refused'}, call)
        self.assertEqual(len(self.services()), 1)
        self.turn(calls(dict(garage, direct=True), dict(act('lock.unlock', 'lock.social'), direct=True)), done('Abri.'), mode='direct')
        self.assertEqual(self.starts_text()[-1]['direct'], True)
        self.assertEqual(self.services()[1:], [('/api/services/cover/open_cover', {'entity_id': ['cover.garagem']}),
                                               ('/api/services/lock/unlock', {'entity_id': ['lock.social']})])
        self.assertEqual(self.brain.stats()['refusals'], {'not_direct': 4, 'bad_call': 1})
        # A voice turn never takes `direct`: a key the voice contract does not have.
        os.environ['IQ_VOICE_BRAIN'] = 'on'
        self.center.turn_answers += [calls(dict(garage, direct=True)), done('x')]
        self.say()
        self.assertEqual(self.continues()[-1]['results'][0], {'id': 'c1', 'ok': False, 'error': 'refused'})
        self.assertEqual(self.brain.stats()['refusals']['bad_call'], 2)

    def test_errors_are_codes_and_the_option_off_mid_turn_runs_nothing(self):
        answer = self.turn((500, {'error': 'server'}, {}))
        self.assertEqual(answer, {'ok': False, 'error': 'error', 'detail': 'http_500'})
        self.assertEqual((self.brain.stats()['text_failed'], self.brain.stats()['text_last']), (1, 'error:http_500'))

        def off_then_calls(body):  # the option is switched off while the turn runs (a restart would also stop it)
            os.environ['IQ_WHATSAPP_BRAIN'] = 'off'
            return calls(act('light.turn_on', 'light.sala'))
        self.turn(off_then_calls, done('x'))
        self.assertEqual((self.services(), self.continues()[-1]['results'][0]['error']), ([], 'refused'))

    def starts_text(self):
        return [t['body'] for t in self.center.turned if 'origin' in t['body']]


class CenterTurnTests(BrainCase):
    def test_contract_3_only_on_voice_turn_and_the_body_limit(self):
        self.edge.heartbeat()  # the other routes keep contract 2 (the fake refuses anything else)
        self.assertEqual(len(self.center.heartbeats), 1)
        self.assertEqual(self.center.log[-1][:2], ('POST', 'heartbeat'))
        self.center.turn_answers.append(done('x'))
        self.edge.voice_turn({'text': 'oi', 'conversation_id': CONV, 'entities': []})
        self.assertEqual(self.center.turned[-1]['headers']['X-IQ-Edge-Contract'], '3')
        with self.assertRaises(NoTurn) as caught:
            self.edge.voice_turn({'text': 'x' * (center_module.MAX_TURN_BODY + 1)})
        self.assertEqual((caught.exception.reason, len(self.center.turned)), ('too_big', 1))  # never sent

    def test_ws_reads_only(self):
        self.assertEqual(brain.ws_command({'type': 'config/area_registry/list'})[0]['name'], 'Sala')
        with self.assertRaises(ValueError):
            brain.ws_command({'type': 'call_service', 'domain': 'light', 'service': 'turn_on'})
        del self.ws.results['homeassistant/expose_entity/list']  # Home Assistant answers success: false
        with self.assertRaises(Exception):
            brain.ws_command({'type': 'homeassistant/expose_entity/list'})
        self.assertIsNone(self.router.brain.exposed_now())  # = "could not verify": nothing runs


if __name__ == '__main__':
    unittest.main()
