"""0.5.0 (lote AU3): the dashboard card's /painel/v1 calls (panel.py) through the tab's real server, with the FAKE center (its panel
routes), the FAKE Home Assistant (states) and the FAKE websocket (config/auth/list, validate_config). Only the option on and an ADMIN of
Home Assistant get through (a check that cannot be made refuses); every POST needs the user's X-IQ-Csrf; each call is one edge route with
`user`; the center's answers and refusals keep their code and sentence; `checking` is validated here and never reaches the card;
automation.entity_id is filled from the home's states; an approve that waits on a job of the poll loop never stops the loop nor the tab; an
older center (404) is `center`; the words of a request never reach the log."""
import json
import logging
import os
import threading
import time
import unittest
from http.client import HTTPConnection
from unittest import mock

from iq_edge import panel, relay, web
from iq_edge.center import Center
from tests.fake_ws import FakeWebSocketHA
from tests.fakes import EdgeCase

INGRESS = '/api/hassio_ingress/AbCdEf123_-'
DRAFT = '1b2c3d4e-0000-4000-8000-000000000001'
PID = '5a6b7c8d-0000-4000-8000-000000000002'
WORDS = 'Quando a porta da frente abrir depois das dez da noite, acende a luz do teto da sala.'
CAN = {'approve': True, 'include': True, 'rename': True, 'undo': False, 'delete': False, 'edit': False}
P_DRAFT = {'id': PID, 'state': 'draft', 'name': 'Luz da sala à noite', 'when': ['A porta da frente abrir'], 'if': ['For entre 22h e 6h'],
           'then': ['Acende a luz do teto da sala'], 'sensitive': False, 'suggestion': {'text': 'Apagar sozinha depois de 5 minutos.'},
           'request': WORDS, 'automation': None, 'created_at': '2026-12-04T22:10:00+00:00', 'can': CAN}
P_ON = dict(P_DRAFT, state='on', suggestion=None, automation={'id': 'iqp_abc123', 'entity_id': ''},
            can={'approve': False, 'include': False, 'rename': True, 'undo': True, 'delete': True, 'edit': True})
STATE_ON = {'ok': True, 'on': True, 'why': '', 'cap_usd': '1.00', 'spent_today_usd': '0.32', 'busy': False}
CONFIG = {'alias': 'Luz da sala à noite', 'description': '', 'mode': 'single',
          'triggers': [{'trigger': 'state', 'entity_id': 'binary_sensor.porta_frente', 'to': 'on'}],
          'conditions': [{'condition': 'time', 'after': '22:00:00', 'before': '06:00:00'}],
          'actions': [{'action': 'light.turn_on', 'target': {'entity_id': 'light.teto_sala'}}]}
BAD = dict(CONFIG, actions=[{'action': 'light.nao_existe', 'target': {'entity_id': 'light.teto_sala'}}])
HA_ERROR = 'Serviço light.nao_existe não encontrado'
USERS = [
    {'id': 'u-admin', 'name': 'Pessoa Admin', 'is_owner': False, 'is_active': True, 'system_generated': False, 'group_ids': ['system-admin']},
    {'id': 'u-owner', 'name': 'Pessoa Dona', 'is_owner': True, 'is_active': True, 'system_generated': False, 'group_ids': ['system-users']},
    {'id': 'u-user', 'name': 'Pessoa Comum', 'is_owner': False, 'is_active': True, 'system_generated': False, 'group_ids': ['system-users']},
    {'id': 'u-inactive', 'name': 'Pessoa Inativa', 'is_owner': False, 'is_active': False, 'system_generated': False, 'group_ids': ['system-admin']},
    {'id': 'u-system', 'name': 'Supervisor', 'is_owner': False, 'is_active': True, 'system_generated': True, 'group_ids': ['system-admin']},
]


def validate(message):
    """The fake Home Assistant's validate_config: a section that names light.nao_existe is invalid."""
    out = {}
    for key in ('triggers', 'conditions', 'actions'):
        if key in message:
            bad = 'nao_existe' in json.dumps(message[key])
            out[key] = {'valid': not bad, 'error': HA_ERROR if bad else None}
    return out


class Records(logging.Handler):
    def __init__(self):
        super().__init__(logging.DEBUG)
        self.lines = []

    def emit(self, record):
        self.lines.append(record.getMessage())


class PanelCase(EdgeCase):
    def setUp(self):
        super().setUp()
        self.ws = FakeWebSocketHA()
        self.addCleanup(self.ws.stop)
        self.ws.results = {'config/auth/list': [dict(u) for u in USERS], 'validate_config': validate}
        env = mock.patch.dict(os.environ, {'IQ_INGRESS_PEERS': '127.0.0.1', 'IQ_AUTOMATIONS_PANEL': 'on', 'IQ_HA_WS_URL': self.ws.url})
        env.start()
        self.addCleanup(env.stop)
        self.edge = Center()
        self.assertEqual(self.edge.pair('123456'), (True, ''))
        self.center.log.clear()
        self.ha.log.clear()  # (pairing read the home's version and states)
        self.app = web.App(self.edge)
        self.server = web.start(self.app, host='127.0.0.1', port=0)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.center.panel_answers['automation-state'] = (200, dict(STATE_ON))
        self.records = Records()
        logger = logging.getLogger('iq_edge')
        self.addCleanup(logger.setLevel, logger.level)
        logger.setLevel(logging.INFO)
        logger.addHandler(self.records)
        self.addCleanup(logger.removeHandler, self.records)

    def call(self, method, name, body=None, user='u-admin', csrf=None, raw=None, display='Pessoa Admin', full=False):
        connection = HTTPConnection('127.0.0.1', self.server.server_port, timeout=60)
        headers = {'X-Ingress-Path': INGRESS, 'Accept': 'application/json'}
        if user is not None:
            headers.update({'X-Remote-User-Id': user, 'X-Remote-User-Name': 'login', 'X-Remote-User-Display-Name': display})
        data = raw if raw is not None else None if body is None else json.dumps(body).encode()
        if data is not None:
            headers['Content-Type'] = 'application/json'
        if csrf:
            headers['X-IQ-Csrf'] = csrf
        connection.request(method, panel.PREFIX + name, data, headers)
        answer = connection.getresponse()
        text = answer.read().decode('utf-8')
        connection.close()
        result = (answer.status, json.loads(text) if text else None)
        return result + (answer,) if full else result

    def token(self, user='u-admin'):
        return self.call('GET', 'state', user=user)[1]['csrf']

    def calls(self, route=None):
        return [(r, body) for r, body in self.center.panel_calls if route is None or r == route]


class GateTests(PanelCase):
    def test_state_on_with_the_users_csrf_and_the_centers_numbers(self):
        status, data, answer = self.call('GET', 'state', full=True)
        self.assertEqual(status, 200)
        self.assertTrue(answer.getheader('Content-Type').startswith('application/json'))
        self.assertEqual(answer.getheader('Cache-Control'), 'no-store')
        self.assertRegex(data.pop('csrf'), r'^[0-9a-f]{40}$')
        self.assertEqual(data, {'ok': True, 'on': True, 'why': '', 'cap_usd': '1.00', 'spent_today_usd': '0.32', 'busy': False})
        self.assertEqual(self.calls(), [('automation-state', {})])
        self.assertNotEqual(self.token('u-admin'), self.token('u-owner'))  # tied to the user
        self.assertNotEqual(self.token('u-admin'), self.app.csrf('u-admin'))  # never the forms' token
        self.center.panel_answers['automation-state'] = (200, {'ok': True, 'on': False, 'why': 'off', 'reason': 'option_off'})
        data = self.call('GET', 'state')[1]
        self.assertEqual((data['on'], data['why'], sorted(data)), (False, 'off', ['csrf', 'ok', 'on', 'why']))  # `reason` only to the log
        self.assertIn('Automações pelo painel: a central diz que estão desligadas nesta casa (option_off).', self.records.lines)

    def test_with_the_option_off_nothing_is_asked_of_anyone(self):
        for value in (None, '', 'off', 'sim'):
            if value is None:
                os.environ.pop('IQ_AUTOMATIONS_PANEL', None)
            else:
                os.environ['IQ_AUTOMATIONS_PANEL'] = value
            status, data = self.call('GET', 'state')
            self.assertEqual(status, 200)
            self.assertEqual((data['ok'], data['on'], data['why']), (True, False, 'off'), value)
            self.assertRegex(data['csrf'], r'^[0-9a-f]{40}$')
            for method, name, body in (('POST', 'draft', {'text': WORDS}), ('GET', 'draft?id=' + DRAFT, None), ('POST', 'act', {'id': PID, 'action': 'approve'}),
                                       ('GET', 'list', None)):
                status, data = self.call(method, name, body)  # no csrf either: "off" first
                self.assertEqual((status, data['ok'], data['error']), (200, False, 'off'), (value, name))
                self.assertEqual(data['message'], 'A opção automations_panel do add-on IQ está desligada.')
        self.assertEqual(self.center.panel_calls, [])
        self.assertEqual(self.ws.connections, 0)  # not even the admin check
        self.assertEqual(self.ha.requests_to('/core/api/states'), [])

    def test_a_non_admin_or_an_unknown_user_is_refused(self):
        for user in ('u-user', 'u-inactive', 'u-system', 'u-nobody', None, ''):
            data = self.call('GET', 'state', user=user)[1]
            self.assertEqual((data['on'], data['why']), (False, 'not_admin'), user)
            token = data['csrf']
            for method, name, body in (('POST', 'draft', {'text': WORDS}), ('GET', 'draft?id=' + DRAFT, None), ('POST', 'act', {'id': PID, 'action': 'approve'}),
                                       ('GET', 'list', None)):
                status, data = self.call(method, name, body, user=user, csrf=token)
                self.assertEqual((status, data['error']), (200, 'not_admin'), (user, name))
        self.assertEqual(data['message'], 'Não consegui confirmar no Home Assistant que você é administrador. Tente de novo em instantes.')  # no id
        self.assertEqual(self.call('GET', 'list', user='u-user')[1]['message'], 'Só um administrador do Home Assistant pode criar automações por aqui.')
        self.assertEqual(self.calls(), [])  # the center never heard of them
        self.assertTrue(self.call('GET', 'state', user='u-owner')[1]['on'])  # the owner is an admin

    def test_when_the_check_cannot_be_made_it_refuses(self):
        self.ws.results.pop('config/auth/list')  # Home Assistant refuses the command
        data = self.call('GET', 'state')[1]
        self.assertEqual((data['on'], data['why']), (False, 'not_admin'))
        status, data = self.call('GET', 'list')
        self.assertEqual((status, data['error']), (200, 'not_admin'))
        self.assertIn('Não consegui confirmar', data['message'])
        self.ws.results['config/auth/list'] = {'users': 'not a list'}  # a malformed answer
        self.assertEqual(self.call('GET', 'state')[1]['why'], 'not_admin')
        self.ws.stop()  # no websocket at all
        self.assertEqual(self.call('GET', 'state')[1]['why'], 'not_admin')
        self.assertEqual(self.calls(), [])
        self.assertEqual(sum('não consegui conferir no Home Assistant se o usuário é administrador' in line for line in self.records.lines), 1)

    def test_every_post_needs_the_users_own_token(self):
        self.center.panel_answers['automation-draft'] = (200, {'ok': True, 'draft': DRAFT})
        for csrf in (None, 'x' * 40, self.token('u-owner'), self.app.csrf('u-admin')):
            status, data = self.call('POST', 'draft', {'text': WORDS}, csrf=csrf)
            self.assertEqual((status, data['ok'], data['error']), (401, False, 'csrf'), csrf)  # 401: the card opens a session and asks again
        self.assertEqual(self.calls('automation-draft'), [])
        self.assertEqual(self.call('POST', 'draft', {'text': WORDS}, csrf=self.token())[1], {'ok': True, 'draft': DRAFT})

    def test_names_methods_and_bodies(self):
        token = self.token()
        self.assertEqual(self.call('GET', 'nada')[0], 404)
        self.assertEqual(self.call('POST', 'state', {}, csrf=token)[0], 405)
        self.assertEqual(self.call('GET', 'act')[0], 405)
        self.assertEqual(self.call('POST', 'list', {}, csrf=token)[0], 405)
        for raw in (b'not json', b'[1, 2]', '{"text": "\xff"}'.encode('latin-1'), b'{"text": "' + b'a' * (panel.MAX_BODY + 10) + b'"}'):
            status, data = self.call('POST', 'draft', raw=raw, csrf=token)
            self.assertEqual((status, data['error'], data['message']), (200, 'invalid', 'Pedido inválido.'))
        self.assertEqual(self.calls('automation-draft'), [])


class CallTests(PanelCase):
    def test_draft_passes_the_words_and_the_user_once(self):
        self.center.panel_answers['automation-draft'] = (200, {'ok': True, 'draft': DRAFT})
        token = self.token()
        status, data = self.call('POST', 'draft', {'text': '  ' + WORDS.replace(' ', '   ') + '\n', 'base': PID}, csrf=token)
        self.assertEqual((status, data), (200, {'ok': True, 'draft': DRAFT}))
        self.assertEqual(self.calls('automation-draft'), [('automation-draft', {'text': WORDS, 'base': PID, 'user': {'id': 'u-admin', 'name': 'Pessoa Admin'}})])
        for body in ({'text': 'oi'}, {'text': 'a' * 601}, {'text': 5}, {}, {'text': WORDS, 'base': 'não é id'}, {'text': WORDS, 'base': 7}):
            status, data = self.call('POST', 'draft', body, csrf=token)
            self.assertEqual((data['ok'], data['error']), (False, 'invalid'), body)
        self.assertEqual(self.call('POST', 'draft', {'text': 'oi'}, csrf=token)[1]['message'], 'Escreva o pedido com 3 a 600 caracteres.')
        self.assertEqual(len(self.calls('automation-draft')), 1)  # refused here: never sent
        self.assertEqual(self.call('POST', 'draft', {'text': WORDS, 'base': ''}, csrf=token)[1]['ok'], True)
        self.assertNotIn('base', self.calls('automation-draft')[-1][1])

    def test_the_centers_refusals_keep_their_code_and_sentence(self):
        token = self.token()
        for code in ('cap', 'busy', 'off', 'gone', 'invalid'):
            self.center.panel_answers['automation-draft'] = (200, {'ok': False, 'error': code, 'message': f'Frase do centro ({code}).'})
            self.assertEqual(self.call('POST', 'draft', {'text': WORDS}, csrf=token)[1], {'ok': False, 'error': code, 'message': f'Frase do centro ({code}).'})
        self.center.panel_answers['automation-draft'] = (200, {'ok': False, 'error': 'cap'})
        self.assertEqual(self.call('POST', 'draft', {'text': WORDS}, csrf=token)[1]['message'], 'O limite de uso de hoje acabou. Tente de novo amanhã.')
        self.center.panel_answers['automation-draft'] = (200, {'ok': False, 'error': 'outra_coisa', 'message': 'Algo.'})
        self.assertEqual(self.call('POST', 'draft', {'text': WORDS}, csrf=token)[1]['error'], 'center')
        self.center.panel_answers['automation-draft'] = (200, {'ok': True, 'draft': 'não é um id'})
        self.assertEqual(self.call('POST', 'draft', {'text': WORDS}, csrf=token)[1]['error'], 'center')

    def test_draft_get_working_ready_and_failed(self):
        answers = iter([(200, {'ok': True, 'status': 'working'}), (200, {'ok': True, 'status': 'ready', 'proposal': dict(P_DRAFT, extra='x')}),
                        (200, {'ok': True, 'status': 'failed', 'error': 'failed', 'message': 'Não entendi o pedido.'}),
                        (200, {'ok': True, 'status': 'failed', 'error': 'center', 'message': ''}),
                        (200, {'ok': False, 'error': 'gone', 'message': 'Essa automação não existe mais ou já terminou.'})])
        self.center.panel_answers['automation-draft-get'] = lambda body: next(answers)
        self.assertEqual(self.call('GET', 'draft?id=' + DRAFT)[1], {'ok': True, 'status': 'working'})
        self.assertEqual(self.call('GET', 'draft?id=' + DRAFT)[1], {'ok': True, 'status': 'ready', 'proposal': P_DRAFT})  # only the contract's keys
        self.assertEqual(self.call('GET', 'draft?id=' + DRAFT)[1], {'ok': True, 'status': 'failed', 'error': 'failed', 'message': 'Não entendi o pedido.'})
        self.assertEqual(self.call('GET', 'draft?id=' + DRAFT)[1]['message'], 'A central da IQ não respondeu. Nada mudou na casa.')
        self.assertEqual(self.call('GET', 'draft?id=' + DRAFT)[1]['error'], 'gone')
        self.assertEqual(self.calls('automation-draft-get'), [('automation-draft-get', {'id': DRAFT})] * 5)
        for wrong in ('draft', 'draft?id=', 'draft?id=a%20b', 'draft?id=' + 'a' * 101, 'draft?' + '&'.join(f'x{n}=1' for n in range(9))):
            self.assertEqual(self.call('GET', wrong)[1]['error'], 'gone', wrong)
        self.assertEqual(len(self.calls('automation-draft-get')), 5)

    def test_act_each_action(self):
        token = self.token()
        self.ha.states.append({'entity_id': 'automation.luz_da_sala_a_noite', 'state': 'on', 'attributes': {'id': 'iqp_abc123', 'friendly_name': 'Luz'}})
        given = {'approve': (200, {'ok': True, 'proposal': dict(P_ON)}), 'include': (200, {'ok': True, 'proposal': dict(P_DRAFT, suggestion=None)}),
                 'rename': (200, {'ok': True, 'proposal': dict(P_ON, name='Novo nome')}), 'undo': (200, {'ok': True, 'proposal': dict(P_ON, state='undone', automation=None)}),
                 'delete': (200, {'ok': True}), 'discard': (200, {'ok': True})}
        self.center.panel_answers['automation-act'] = lambda body: given[body['action']]
        status, data = self.call('POST', 'act', {'id': PID, 'action': 'approve'}, csrf=token)
        self.assertEqual(data['proposal']['automation'], {'id': 'iqp_abc123', 'entity_id': 'automation.luz_da_sala_a_noite'})
        self.assertEqual(self.call('POST', 'act', {'id': PID, 'action': 'include'}, csrf=token)[1]['proposal']['suggestion'], None)
        self.assertEqual(self.call('POST', 'act', {'id': PID, 'action': 'rename', 'name': '  Novo   nome '}, csrf=token)[1]['proposal']['name'], 'Novo nome')
        self.assertEqual(self.call('POST', 'act', {'id': PID, 'action': 'undo'}, csrf=token)[1]['proposal']['automation'], None)
        self.assertEqual(self.call('POST', 'act', {'id': PID, 'action': 'delete'}, csrf=token)[1], {'ok': True})
        self.assertEqual(self.call('POST', 'act', {'id': PID, 'action': 'discard'}, csrf=token)[1], {'ok': True})
        user = {'id': 'u-admin', 'name': 'Pessoa Admin'}
        self.assertEqual([body for _, body in self.calls('automation-act')],
                         [{'id': PID, 'action': 'approve', 'user': user}, {'id': PID, 'action': 'include', 'user': user},
                          {'id': PID, 'action': 'rename', 'name': 'Novo nome', 'user': user}, {'id': PID, 'action': 'undo', 'user': user},
                          {'id': PID, 'action': 'delete', 'user': user}, {'id': PID, 'action': 'discard', 'user': user}])
        for body, code in (({'id': PID, 'action': 'run'}, 'invalid'), ({'id': PID}, 'invalid'), ({'id': PID, 'action': 'rename', 'name': ' '}, 'invalid'),
                           ({'id': PID, 'action': 'rename', 'name': 'a' * 61}, 'invalid'), ({'id': 'x y', 'action': 'approve'}, 'gone'),
                           ({'action': 'approve'}, 'gone')):
            self.assertEqual(self.call('POST', 'act', body, csrf=token)[1]['error'], code, body)
        self.assertEqual(len(self.calls('automation-act')), 6)  # refused here: never sent
        for code in ('changed', 'failed', 'busy', 'gone', 'invalid'):
            self.center.panel_answers['automation-act'] = (200, {'ok': False, 'error': code, 'message': f'Frase ({code}).'})
            self.assertEqual(self.call('POST', 'act', {'id': PID, 'action': 'approve'}, csrf=token)[1], {'ok': False, 'error': code, 'message': f'Frase ({code}).'})

    def test_discard_of_a_running_draft_goes_as_it_is(self):
        """The amendment of 04/12 ("Desistir"): the card sends the DRAFT's id; it goes to the center unchanged; a `gone` comes back as it is."""
        token = self.token()
        self.center.panel_answers['automation-act'] = (200, {'ok': True})
        self.assertEqual(self.call('POST', 'act', {'id': DRAFT, 'action': 'discard'}, csrf=token)[1], {'ok': True})
        self.assertEqual(self.calls('automation-act'), [('automation-act', {'id': DRAFT, 'action': 'discard', 'user': {'id': 'u-admin', 'name': 'Pessoa Admin'}})])
        self.center.panel_answers['automation-act'] = (200, {'ok': False, 'error': 'gone', 'message': 'Essa automação não existe mais ou já terminou.'})
        self.assertEqual(self.call('POST', 'act', {'id': DRAFT, 'action': 'discard'}, csrf=token)[1]['error'], 'gone')

    def test_list_fills_the_entity_id_from_the_home(self):
        self.ha.states += [{'entity_id': 'automation.luz_da_sala_a_noite', 'state': 'on', 'attributes': {'id': 'iqp_abc123'}},
                           {'entity_id': 'automation.outra', 'state': 'on', 'attributes': {'id': 'iqp_outra'}},
                           {'entity_id': 'light.engano', 'state': 'on', 'attributes': {'id': 'iqp_zzz'}}]
        items = [dict(P_ON), dict(P_ON, id=DRAFT, automation={'id': 'iqp_zzz', 'entity_id': ''}), dict(P_DRAFT), {'no': 'id'}]
        self.center.panel_answers['automation-list'] = (200, {'ok': True, 'items': items})
        status, data = self.call('GET', 'list')
        self.assertEqual((status, data['ok'], len(data['items'])), (200, True, 3))  # an item without an id is left out
        self.assertEqual([p['automation'] for p in data['items']],
                         [{'id': 'iqp_abc123', 'entity_id': 'automation.luz_da_sala_a_noite'}, {'id': 'iqp_zzz', 'entity_id': ''}, None])
        self.assertEqual(self.calls(), [('automation-list', {})])
        self.center.panel_answers['automation-list'] = (200, {'ok': True, 'items': [dict(P_DRAFT)] * 60})
        self.assertEqual(len(self.call('GET', 'list')[1]['items']), 50)

    def test_an_older_center_offline_or_unpaired(self):
        token = self.token()
        self.center.panel_answers.clear()  # an older center: 404 `route` for every route
        data = self.call('GET', 'state')[1]
        self.assertEqual((data['ok'], data['on'], data['why']), (True, False, 'center'))
        for method, name, body in (('POST', 'draft', {'text': WORDS}), ('GET', 'draft?id=' + DRAFT, None), ('POST', 'act', {'id': PID, 'action': 'approve'}),
                                   ('GET', 'list', None)):
            status, data = self.call(method, name, body, csrf=token)
            self.assertEqual((status, data), (200, {'ok': False, 'error': 'center',
                                                    'message': 'A central da IQ ainda não tem as automações pelo painel. Nada mudou na casa.'}), name)
        self.center.panel_answers['automation-list'] = (500, {'error': 'server'})
        self.assertEqual(self.call('GET', 'list')[1]['message'], 'A central da IQ não respondeu. Nada mudou na casa.')
        self.center.panel_answers['automation-list'] = (429, {'error': 'rate'})
        self.assertEqual(self.call('GET', 'list')[1]['message'], 'A central da IQ pediu uma pausa. Tente de novo em instantes.')
        self.assertIn('Automações pelo painel: a central não respondeu bem a automation-list (http_404).', self.records.lines)
        self.center.stop()  # no center at all: an action may still have happened there, so the sentence says to check the list
        self.assertEqual(self.call('POST', 'act', {'id': PID, 'action': 'approve'}, csrf=token)[1],
                         {'ok': False, 'error': 'center', 'message': 'A central da IQ não respondeu a tempo. Confira a lista antes de tentar de novo.'})
        self.assertEqual(self.call('GET', 'list')[1]['message'], 'A central da IQ não respondeu. Nada mudou na casa.')
        self.assertEqual(self.call('GET', 'state')[1]['why'], 'center')
        self.edge.forget()  # not paired: the feature is off
        self.assertEqual(self.call('GET', 'state')[1]['why'], 'off')
        self.assertEqual(self.call('GET', 'list')[1], {'ok': False, 'error': 'off', 'message': 'O add-on IQ desta casa não está pareado com a central.'})

    def test_the_words_never_reach_the_log(self):
        token = self.token()
        self.center.panel_answers['automation-draft'] = (200, {'ok': True, 'draft': DRAFT})
        self.center.panel_answers['automation-draft-get'] = lambda body: (200, {'ok': True, 'status': 'ready', 'proposal': P_DRAFT}) if 'results' in body else \
            (200, {'ok': True, 'status': 'checking', 'check': [{'key': 'main', 'config': BAD}]})
        self.call('POST', 'draft', {'text': WORDS}, csrf=token)
        self.call('GET', 'draft?id=' + DRAFT)
        self.center.panel_answers.pop('automation-draft-get')
        self.call('GET', 'draft?id=' + DRAFT)
        logged = '\n'.join(self.records.lines)
        for secret in (WORDS, 'porta da frente', HA_ERROR, 'light.teto_sala', 'Pessoa Admin', 'u-admin', 'C' * 43):
            self.assertNotIn(secret, logged)


class ValidationTests(PanelCase):
    """`checking`: Home Assistant's validate_config on each configuration the center sent, the results sent back at once, the card gets the
    answer to that (ready or failed) and never `checking`; Home Assistant out of reach = `working` and nothing sent."""

    def answer_with(self, check, then):
        def answer(body):
            if 'results' not in body:
                return 200, {'ok': True, 'status': 'checking', 'check': check}
            return then(body['results'])
        self.center.panel_answers['automation-draft-get'] = answer

    def test_a_valid_main_and_an_invalid_suggestion(self):
        legacy = {'alias': 'x', 'trigger': CONFIG['triggers'], 'action': CONFIG['actions']}  # the singular keys are sent as plural ones
        self.answer_with([{'key': 'main', 'config': CONFIG}, {'key': 'suggestion', 'config': BAD}],
                         lambda results: (200, {'ok': True, 'status': 'ready', 'proposal': dict(P_DRAFT, suggestion=None)}))
        status, data = self.call('GET', 'draft?id=' + DRAFT)
        self.assertEqual((status, data['status'], data['proposal']['suggestion']), (200, 'ready', None))
        sent = self.calls('automation-draft-get')
        self.assertEqual(sent, [('automation-draft-get', {'id': DRAFT}),
                                ('automation-draft-get', {'id': DRAFT, 'results': {'main': {'valid': True}, 'suggestion': {'valid': False, 'error': HA_ERROR}}})])
        asked = [m for m in self.ws.received if m.get('type') == 'validate_config']
        self.assertEqual([sorted(m) for m in asked], [['actions', 'conditions', 'id', 'triggers', 'type']] * 2)
        self.assertEqual(asked[0]['actions'], CONFIG['actions'])
        self.answer_with([{'key': 'main', 'config': legacy}], lambda results: (200, {'ok': True, 'status': 'ready', 'proposal': P_DRAFT}))
        self.assertEqual(self.call('GET', 'draft?id=' + DRAFT)[1]['status'], 'ready')
        last = [m for m in self.ws.received if m.get('type') == 'validate_config'][-1]
        self.assertEqual((last['triggers'], last['actions'], 'conditions' in last), (CONFIG['triggers'], CONFIG['actions'], False))

    def test_an_invalid_main_is_the_centers_failed(self):
        def then(results):
            self.assertEqual(results, {'main': {'valid': False, 'error': HA_ERROR}})
            return 200, {'ok': True, 'status': 'failed', 'error': 'failed', 'message': 'O Home Assistant recusou essa automação. Tente pedir de outro jeito.'}
        self.answer_with([{'key': 'main', 'config': BAD}], then)
        self.assertEqual(self.call('GET', 'draft?id=' + DRAFT)[1], {'ok': True, 'status': 'failed', 'error': 'failed',
                                                                    'message': 'O Home Assistant recusou essa automação. Tente pedir de outro jeito.'})
        self.answer_with([{'key': 'main', 'config': {'alias': 'sem gatilho', 'actions': []}}],
                         lambda results: (200, {'ok': True, 'status': 'failed', 'error': 'failed', 'message': 'Recusada.'}))
        self.call('GET', 'draft?id=' + DRAFT)
        self.assertEqual(self.calls('automation-draft-get')[-1][1]['results'], {'main': {'valid': False, 'error': 'A automação precisa de um gatilho e de uma ação.'}})

    def test_home_assistant_out_of_reach_is_working_and_nothing_is_sent(self):
        self.answer_with([{'key': 'main', 'config': CONFIG}], lambda results: self.fail('nothing may be sent'))
        self.ws.results.pop('validate_config')  # Home Assistant refuses the command
        self.assertEqual(self.call('GET', 'draft?id=' + DRAFT)[1], {'ok': True, 'status': 'working'})
        self.ws.results['validate_config'] = lambda message: {'triggers': {'valid': True}}  # a malformed answer (no actions)
        self.assertEqual(self.call('GET', 'draft?id=' + DRAFT)[1], {'ok': True, 'status': 'working'})
        self.assertEqual([body for _, body in self.calls('automation-draft-get')], [{'id': DRAFT}] * 2)
        self.answer_with([{'key': 'main', 'config': CONFIG}], lambda results: (200, {'ok': True, 'status': 'checking', 'check': []}))
        self.ws.results['validate_config'] = validate
        self.assertEqual(self.call('GET', 'draft?id=' + DRAFT)[1], {'ok': True, 'status': 'working'})  # never `checking` to the card

    def test_a_check_out_of_shape_fails_and_frees_the_home(self):
        self.center.panel_answers['automation-act'] = (200, {'ok': True})
        for check in (None, [], [{'key': 'suggestion', 'config': CONFIG}], [{'key': 'main', 'config': 'x'}],
                      [{'key': 'main', 'config': CONFIG}, {'key': 'main', 'config': CONFIG}]):
            self.answer_with(check, lambda results: self.fail('nothing may be sent'))
            self.assertEqual(self.call('GET', 'draft?id=' + DRAFT)[1], {'ok': True, 'status': 'failed', 'error': 'center',
                                                                        'message': 'Não deu para conferir a automação no Home Assistant. Nada mudou na casa.'})
        self.assertEqual({body['action'] for _, body in self.calls('automation-act')}, {'discard'})

    def test_one_validation_per_draft_at_a_time(self):
        gate = threading.Event()
        self.addCleanup(gate.set)
        slow = lambda message: gate.wait(5) and validate(message)  # noqa: E731
        self.ws.results['validate_config'] = slow
        self.answer_with([{'key': 'main', 'config': CONFIG}], lambda results: (200, {'ok': True, 'status': 'ready', 'proposal': P_DRAFT}))
        first = {}
        worker = threading.Thread(target=lambda: first.update(answer=self.call('GET', 'draft?id=' + DRAFT)))
        worker.start()
        self.assertTrue(self.ws.wait(lambda ws: any(m.get('type') == 'validate_config' for m in ws.received)))
        self.assertEqual(self.call('GET', 'draft?id=' + DRAFT)[1], {'ok': True, 'status': 'working'})  # the second question does not validate again
        gate.set()
        worker.join(10)
        self.assertEqual(first['answer'][1]['status'], 'ready')
        self.assertEqual(len([m for m in self.ws.received if m.get('type') == 'validate_config']), 1)


class ConcurrencyTests(PanelCase):
    def test_an_approve_waits_on_a_job_the_loop_runs_while_the_tab_keeps_answering(self):
        """The center holds the approve until this home's `ha` job ran: the add-on's own loop (Center.run, its thread) fetches and runs it
        while the approve waits in a tab thread, and the tab answers another call meanwhile."""
        self.assertTrue(issubclass(web.Server, web.ThreadingHTTPServer) and web.Server.daemon_threads)  # a thread per request
        self.assertIsNot(self.edge.panel_session, self.edge.session)  # never the loop's session
        self.center.poll_hold = 1  # a real long-poll, so the loop does not spin
        self.ha.states.append({'entity_id': 'automation.luz_da_sala_a_noite', 'state': 'on', 'attributes': {'id': 'iqp_abc123'}})
        job = '0f0f0f0f-0000-4000-8000-0000000000aa'
        in_flight, gate = threading.Event(), threading.Event()
        self.addCleanup(gate.set)

        def approve(body):
            self.center.queue('ha', {'method': 'GET', 'path': '/api/config/automation/config/1'}, job_id=job)
            for _ in range(500):  # like the center: wait for the home's answer to the job
                if job in self.center.results:
                    break
                time.sleep(0.02)
            in_flight.set()
            gate.wait(10)
            if job not in self.center.results:
                return 200, {'ok': False, 'error': 'failed', 'message': 'A casa não guardou a mudança. Nada mudou.'}
            return 200, {'ok': True, 'proposal': dict(P_ON)}
        self.center.panel_answers['automation-act'] = approve
        token = self.token()
        loop = threading.Thread(target=self.edge.run, name='test-loop', daemon=True)
        loop.start()
        self.addCleanup(loop.join, 10)
        self.addCleanup(self.edge.stop.set)
        answer = {}
        worker = threading.Thread(target=lambda: answer.update(result=self.call('POST', 'act', {'id': PID, 'action': 'approve'}, csrf=token)))
        worker.start()
        self.assertTrue(in_flight.wait(15))
        self.assertEqual(self.center.results[job], {'ok': True, 'status': 200, 'data': {'id': '1', 'alias': 'Porta'}})  # run by the loop
        started = time.monotonic()
        status, state = self.call('GET', 'state')  # the tab answers while the approve still waits
        self.assertEqual((status, state['on']), (200, True))
        self.assertLess(time.monotonic() - started, 5)
        self.assertTrue(worker.is_alive())
        gate.set()
        worker.join(15)
        status, data = answer['result']
        self.assertEqual((status, data['ok']), (200, True))
        self.assertEqual(data['proposal']['automation'], {'id': 'iqp_abc123', 'entity_id': 'automation.luz_da_sala_a_noite'})
        self.assertEqual(self.center.heartbeats[-1]['automations_panel'], 'on')


class UnitTests(unittest.TestCase):
    """The Panel alone, with fakes: the admin answer is kept ADMIN_TTL seconds; after approve the entity is looked for again."""

    def test_the_admin_answer_is_kept_briefly_and_a_failure_is_not(self):
        now, asked = [100.0], []
        users = [dict(USERS[0])]

        def ws(message):
            asked.append(message['type'])
            if users is None:
                raise OSError('down')
            return users
        p = panel.Panel(mock.Mock(), ws=ws, clock=lambda: now[0])
        self.assertTrue(p.is_admin('u-admin'))
        users[0]['group_ids'] = ['system-users']
        now[0] += panel.ADMIN_TTL - 1
        self.assertTrue(p.is_admin('u-admin'))  # still kept
        now[0] += 2
        self.assertFalse(p.is_admin('u-admin'))  # asked again: no longer admin
        self.assertEqual(len(asked), 2)
        users = None
        now[0] += panel.ADMIN_TTL + 1
        self.assertIsNone(p.is_admin('u-admin'))  # cannot tell: never allowed
        self.assertIsNone(p.is_admin('u-admin'))  # and a failure is not kept: asked again
        self.assertEqual(len(asked), 4)
        self.assertIsNone(p.is_admin(''))
        self.assertEqual(len(asked), 4)

    def test_after_approve_the_entity_is_looked_for_again(self):
        rows, pauses = [[], [{'entity_id': 'automation.nova', 'attributes': {'id': 'iqp_abc123'}}]], []

        def call_ha(method, path):
            return 200, rows.pop(0) if len(rows) > 1 else rows[0]
        p = panel.Panel(mock.Mock(), ws=lambda message: [], call_ha=call_ha, sleep=pauses.append)
        found = p._proposals([dict(P_ON)], wait=True)
        self.assertEqual((found[0]['automation']['entity_id'], pauses), ('automation.nova', [0.5]))
        found = p._proposals([dict(P_ON, automation={'id': 'iqp_nada', 'entity_id': ''})], wait=True)
        self.assertEqual((found[0]['automation']['entity_id'], pauses), ('', [0.5, 0.5, 0.5]))  # at most ENTITY_WAITS, then ''
        found = p._proposals([dict(P_ON, automation={'id': 'iqp_nada', 'entity_id': ''})])
        self.assertEqual(len(pauses), 3)  # a list never waits

        def down(method, path):
            raise relay.RelayError('offline')
        p = panel.Panel(mock.Mock(), ws=lambda message: [], call_ha=down, sleep=pauses.append)
        self.assertEqual(p._proposals([dict(P_ON)])[0]['automation'], {'id': 'iqp_abc123', 'entity_id': ''})

    def test_change_passes_through_only_when_it_fits(self):
        """0.5.1 (lote AU6): P.change is absent when the center did not send it (an older center), None stays None, {name, text} inside
        the limits keeps only those two keys, and anything else becomes None."""
        self.assertNotIn('change', panel.clean(dict(P_DRAFT)))
        self.assertIsNone(panel.clean(dict(P_DRAFT, change=None))['change'])
        fits = {'name': 'Luz da cozinha', 'text': 'Passa a esperar 5 minutos antes de apagar.'}
        self.assertEqual(panel.clean(dict(P_DRAFT, change=dict(fits, extra='x')))['change'], fits)  # only name and text
        edge = {'name': 'n' * panel.MAX_CHANGE_NAME, 'text': ''}
        self.assertEqual(panel.clean(dict(P_DRAFT, change=edge))['change'], edge)  # the limits themselves fit
        edge = {'name': 'n', 'text': 't' * panel.MAX_CHANGE_TEXT}
        self.assertEqual(panel.clean(dict(P_DRAFT, change=edge))['change'], edge)
        for wrong in ({'name': 'n' * (panel.MAX_CHANGE_NAME + 1), 'text': 'ok'}, {'name': '', 'text': 'ok'}, {'name': 7, 'text': 'ok'},
                      {'name': 'Luz', 'text': 5}, {'name': 'Luz', 'text': None}, {'name': 'Luz'}, {'text': 'ok'},
                      {'name': 'Luz', 'text': 't' * (panel.MAX_CHANGE_TEXT + 1)}, {}, 'Luz', ['Luz', 'ok'], 0, True):
            self.assertIsNone(panel.clean(dict(P_DRAFT, change=wrong))['change'], wrong)
        self.assertEqual(panel.clean(dict(P_ON, change=fits))['automation'], {'id': 'iqp_abc123', 'entity_id': ''})  # the rest is as before


if __name__ == '__main__':
    unittest.main()
