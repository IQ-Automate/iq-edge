"""The add-on's tab (web.py) with the FAKE center and HA: only the Supervisor's address gets in, links under X-Ingress-Path, every form
needs the user's anti-CSRF token, pairing and unpairing from the tab, and the Bom dia form (speakers from the home, schedule) that
tests, saves here and sends to the center."""
import os
import re
import time
import unittest
from datetime import datetime, timedelta, timezone
from http.client import HTTPConnection
from pathlib import Path
from unittest import mock
from urllib.parse import urlencode

from iq_edge import briefing, center, prefs, ready, settings, voice, voice_http, web
from iq_edge.center import Center
from tests.fakes import EdgeCase

INGRESS = '/api/hassio_ingress/AbCdEf123_-'
USER = {'X-Remote-User-Id': 'u-123', 'X-Remote-User-Name': 'franco', 'X-Remote-User-Display-Name': 'Franco <C>'}


class WebCase(EdgeCase):
    peers = '127.0.0.1'

    def setUp(self):
        super().setUp()
        env = mock.patch.dict(os.environ, {'IQ_INGRESS_PEERS': self.peers})
        env.start()
        self.addCleanup(env.stop)
        self.edge = Center()
        self.app = web.App(self.edge)
        self.server = web.start(self.app, host='127.0.0.1', port=0)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def call(self, method, path, form=None, headers=None):
        connection = HTTPConnection('127.0.0.1', self.server.server_port, timeout=60)
        sent = {'X-Ingress-Path': INGRESS, **USER, **(headers or {})}
        body = None
        if form is not None:
            body = urlencode(form, doseq=True)
            sent['Content-Type'] = 'application/x-www-form-urlencoded'
        connection.request(method, path, body, sent)
        answer = connection.getresponse()
        text = answer.read().decode('utf-8')
        connection.close()
        return answer.status, text, answer

    def token(self, html):
        return re.search(r'name="csrf" value="([0-9a-f]{40})"', html).group(1)


class OnlyTheSupervisorTests(WebCase):
    peers = '172.30.32.2'

    def test_any_other_address_is_refused(self):
        for method, path in (('GET', '/'), ('GET', '/bom-dia'), ('GET', '/style.css'), ('POST', '/parear'),
                             ('GET', '/painel/v1/state'), ('GET', '/painel/v1/list'), ('POST', '/painel/v1/draft'), ('POST', '/painel/v1/act')):
            with mock.patch.dict(os.environ, {'IQ_AUTOMATIONS_PANEL': 'on'}):  # 0.5.0: the card's calls too, even with the option on
                self.assertEqual(self.call(method, path, {} if method == 'POST' else None)[0], 403, path)


class StatusTests(WebCase):
    def test_unpaired_page_pairs_with_the_typed_code(self):
        status, html, answer = self.call('GET', '/')
        self.assertEqual(status, 200)
        self.assertIn("default-src 'none'", answer.getheader('Content-Security-Policy'))
        self.assertNotIn('<script', html)
        self.assertIn(f'href="{INGRESS}/style.css"', html)
        self.assertIn(f'action="{INGRESS}/parear"', html)
        self.assertIn('Código de pareamento', html)
        token = self.token(html)
        self.assertEqual(self.call('POST', '/parear', {'code': '123456'})[0], 403)  # no token
        self.assertEqual(self.call('POST', '/parear', {'code': '123456', 'csrf': token}, {'X-Remote-User-Id': 'someone-else'})[0], 403)
        status, html, _ = self.call('POST', '/parear', {'code': '12 34 56', 'csrf': token})
        self.assertEqual(status, 200)
        self.assertIn('Casa pareada com a plataforma IQ.', html)
        self.assertIn('Casa: Casa &lt;Teste&gt;', html)
        self.assertNotIn('C' * 43, html)
        status, html, _ = self.call('GET', '/', headers={'Accept-Language': 'en-US,en'})
        self.assertIn('Home: Casa &lt;Teste&gt;', html)
        self.assertIn('>Unpair</a>', html)

    def test_refused_code_and_unpair_with_confirmation(self):
        html = self.call('GET', '/')[1]
        html = self.call('POST', '/parear', {'code': '000000', 'csrf': self.token(html)})[1]
        self.assertIn('A plataforma recusou o código', html)
        html = self.call('POST', '/parear', {'code': '123456', 'csrf': self.token(html)})[1]
        self.assertTrue(self.edge.paired())
        status, html, _ = self.call('GET', '/desparear')
        self.assertIn('Desparear esta casa?', html)
        self.assertIn(f'href="{INGRESS}/">Cancelar</a>', html)
        status, html, _ = self.call('POST', '/desparear', {'csrf': self.token(html)})
        self.assertIn('Despareado. Para desfazer', html)
        self.assertFalse(self.edge.paired())
        self.assertEqual(self.center.log[-1][2], {'user': {'name': 'Franco <C>'}})

    def test_the_bom_dia_lines_ai_by_the_center_prepared_and_the_event(self):
        self.edge.pair('123456')
        html = self.call('GET', '/')[1]
        self.assertIn('<dt>IA pelo centro</dt><dd>ainda não usada</dd>', html)
        self.assertIn('<dt>Bom dia</dt><dd>ainda não preparado</dd>', html)
        self.assertNotIn('Evento iq_bom_dia', html)  # outside Home Assistant there is no listener
        from iq_edge import briefing
        briefing.usar_centro(self.edge)
        self.addCleanup(briefing.usar_centro, None)
        prefs.save_local(self.prefs())
        ready.prepare('pt')  # the fake center answers 503 (no key): the rule text, and "no answer" on the tab
        self.app.listener = mock.Mock(public=lambda: {'state': 'listening'})
        html = self.call('GET', '/')[1]
        self.assertRegex(html, r'<dt>IA pelo centro</dt><dd>sem resposta \(última vez \d\d:\d\d\)</dd>')
        self.assertRegex(html, r'<dt>Bom dia</dt><dd>preparado às \d\d:\d\d</dd>')
        self.assertIn('<dt>Evento iq_bom_dia</dt><dd>ouvindo</dd>', html)
        self.center.compose_answer = (200, {'text': 'Bom dia!', 'picks': []}, {})
        prefs.preview(self.prefs())
        self.app.listener = mock.Mock(public=lambda: {'state': 'auth_failed'})
        html = self.call('GET', '/', headers={'Accept-Language': 'en'})[1]
        self.assertRegex(html, r'<dt>AI by the platform</dt><dd>ok \(last time \d\d:\d\d\)</dd>')
        self.assertIn('<dd>Home Assistant refused the access</dd>', html)

    def test_the_family_whatsapp_line(self):
        """0.4.0 (lote WC1b): the option whatsapp_brain and, when on, the text turns since the start (codes and numbers only)."""
        self.edge.pair('123456')
        env = mock.patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop('IQ_WHATSAPP_BRAIN', None)
        self.assertIn('<dt>WhatsApp da família</dt><dd>desligado (opção whatsapp_brain)</dd>', self.call('GET', '/')[1])
        os.environ['IQ_WHATSAPP_BRAIN'] = 'on'
        self.edge.text_brain = mock.Mock(stats=lambda: {'text': 3, 'text_last': 'ok'})
        self.assertIn('<dd>ligado: a casa age por mensagem, sem abrir portão, garagem nem fechadura · 3 pedido(s) desde o início · último: ok</dd>',
                      self.call('GET', '/')[1])
        os.environ['IQ_WHATSAPP_BRAIN'] = 'direct'
        html = self.call('GET', '/', headers={'Accept-Language': 'en'})[1]
        self.assertIn('<dt>Family WhatsApp</dt><dd>direct: gate, garage and lock too, only for members IQ allowed · 3 request(s) since the start', html)


    def test_the_automations_panel_line(self):
        """0.5.0 (lote AU3): the option automations_panel in one line of the Estado page; the panel's own calls answer JSON."""
        self.edge.pair('123456')
        env = mock.patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop('IQ_AUTOMATIONS_PANEL', None)
        self.assertIn('<dt>Automações pelo painel</dt><dd>desligado (opção automations_panel)</dd>', self.call('GET', '/')[1])
        status, text, answer = self.call('GET', '/painel/v1/state')
        self.assertEqual((status, answer.getheader('Content-Type')), (200, 'application/json; charset=utf-8'))
        self.assertIn('"why": "off"', text)
        os.environ['IQ_AUTOMATIONS_PANEL'] = 'on'
        self.assertIn('<dd>ligado: administradores do Home Assistant criam automações pelo painel da casa (a chave da casa no centro também '
                      'precisa estar ligada)</dd>', self.call('GET', '/')[1])
        self.assertIn('<dt>Automations from the dashboard</dt><dd>on: Home Assistant administrators', self.call('GET', '/', headers={'Accept-Language': 'en'})[1])
        self.assertEqual(self.call('POST', '/painel/v1/draft', {'text': 'x'})[0], 401)  # a form body is no panel call: no X-IQ-Csrf
        self.assertEqual(self.call('GET', '/painel/v1/nada')[0], 404)


class FamilyPlaceTests(WebCase):
    """0.4.1 (lote WC2): the block "WhatsApp age em" of the Estado page. Only the member whose name is the signed-in user's, only with
    whatsapp_brain on or direct, read from the center every time, saved with the anti-CSRF token and checked again against the center's
    answer; every other case is one plain line and no form; a failure never counts as saved; another member is never listed."""
    ANA = {'id': 'm-ana', 'name': 'Ana Teste', 'current': 'h-1', 'places': [{'id': 'h-1', 'name': 'Casa <Azul>'}, {'id': 'h-2', 'name': 'Casa da Praia'}]}
    BRUNO = {'id': 'm-bruno', 'name': 'Bruno Exemplo', 'current': 'h-2', 'places': [{'id': 'h-2', 'name': 'Casa da Praia'}, {'id': 'h-3', 'name': 'Sítio'}]}

    def setUp(self):
        super().setUp()
        env = mock.patch.dict(os.environ, {'IQ_WHATSAPP_BRAIN': 'on'})
        env.start()
        self.addCleanup(env.stop)
        self.edge.pair('123456')
        self.center.family = [dict(self.ANA), dict(self.BRUNO)]
        self.me = self.as_user('Ana Teste', 'u-ana')

    @staticmethod
    def as_user(name, identifier):
        """The headers Home Assistant's ingress sends (UTF-8 bytes read as latin-1, as http.server hands them over)."""
        return {'X-Remote-User-Id': identifier, 'X-Remote-User-Name': 'login', 'X-Remote-User-Display-Name': name.encode('utf-8').decode('latin-1')}

    def page(self, headers=None, language=None):
        sent = dict(headers or self.me, **({'Accept-Language': language} if language else {}))
        return self.call('GET', '/', headers=sent)[1]

    def reads(self):
        return [m for m, p, _ in self.center.log if p == 'family-places']

    def post(self, form, headers=None):
        headers = headers or self.me
        token = self.token(self.call('GET', '/desparear', headers=headers)[1])  # the token is the user's own; a page of theirs always has it
        return self.call('POST', '/whatsapp-lugar', dict(form, csrf=token), headers)[1]

    def test_the_member_of_this_name_picks_the_place_and_nobody_else_is_listed(self):
        html = self.page()
        self.assertIn('<h2>WhatsApp age em</h2>', html)
        self.assertIn(f'<form method="post" action="{INGRESS}/whatsapp-lugar">', html)
        self.assertRegex(html, r'name="csrf" value="[0-9a-f]{40}"')
        self.assertIn('<input type="hidden" name="member" value="m-ana">', html)
        self.assertIn('<input type="radio" name="place" value="h-1" checked> Casa &lt;Azul&gt;</label>', html)
        self.assertIn('<input type="radio" name="place" value="h-2"> Casa da Praia</label>', html)
        self.assertIn('Agora: Casa &lt;Azul&gt;.', html)
        self.assertIn('>Salvar</button>', html)
        for other in ('Bruno', 'm-bruno', 'Sítio', 'h-3'):
            self.assertNotIn(other, html)  # never another member
        english = self.page(language='en')
        self.assertIn('<h2>WhatsApp acts in</h2>', english)
        self.assertIn('Now: Casa &lt;Azul&gt;.', english)
        self.assertIn('>Save</button>', english)
        os.environ['IQ_WHATSAPP_BRAIN'] = 'direct'
        self.assertIn('name="place" value="h-2"', self.page())

    def test_the_names_match_without_case_or_accents_by_first_word_and_never_by_guess(self):
        plain = lambda who: self.page(self.as_user(who, 'u-1'))  # noqa: E731
        for who in ('ANA TESTE', 'ána têste', 'Ana', ' ana   teste '):
            self.assertIn('name="place" value="h-2"', plain(who), who)  # equal, or the same first word
        for who in ('Anabela', 'Bia', 'Teste', ''):
            html = plain(who)
            self.assertIn('Sem escolha para você', html, who)
            self.assertNotIn('<form method="post" action="' + INGRESS + '/whatsapp-lugar', html, who)
            self.assertNotIn('Bruno', html)
        members = [{'name': 'Ana Silva'}, {'name': 'Ana Costa'}, {'name': 'Bruno'}, {'name': 'Bruno Exemplo'}]
        self.assertIsNone(web.match_member(members, 'Ana'))  # two Anas fit the same way: none, never a guess
        self.assertEqual(web.match_member(members, 'Ana Costa'), members[1])  # the whole name beats the first word
        self.assertEqual(web.match_member(members, 'bruno')['name'], 'Bruno')  # an equal name beats a shared first word
        self.assertIsNone(web.match_member(members, 'Bruno Outro'))  # the same first word as two members: none
        self.assertEqual(web.match_member(members[:3], 'Bruno Outro')['name'], 'Bruno')  # as one member only: that one
        self.assertIsNone(web.match_member(members, 'Carla'))
        self.assertIsNone(web.match_member([], 'Ana'))
        self.assertIsNone(web.match_member([{'name': ''}], ''))
        self.assertIsNone(web.match_member([{'name': 'Ana'}, {'name': 'ana'}], 'Ana'))  # two equal names

    def test_a_single_place_the_option_off_or_no_name_is_one_plain_line_and_no_form(self):
        form = f'action="{INGRESS}/whatsapp-lugar"'
        self.center.family = [dict(self.ANA, places=[self.ANA['places'][0]], current='h-1')]  # a member with one place is never offered a choice
        html = self.page()
        self.assertIn('Sem escolha para você', html)
        self.assertNotIn(form, html)
        self.center.family = [dict(self.ANA)]
        os.environ.pop('IQ_WHATSAPP_BRAIN')
        before = len(self.reads())
        html = self.page()
        self.assertIn('Desligado: a opção whatsapp_brain deste add-on está desligada.', html)
        self.assertNotIn(form, html)
        self.assertEqual(len(self.reads()), before)  # off: the center is not even asked
        os.environ['IQ_WHATSAPP_BRAIN'] = 'on'
        self.assertIn('Sem escolha para você', self.page({'X-Remote-User-Id': '', 'X-Remote-User-Name': '', 'X-Remote-User-Display-Name': ''}))
        self.assertEqual(len(self.reads()), before)  # no name: not asked either
        self.assertIn('Off: the option whatsapp_brain of this add-on is off.', (os.environ.pop('IQ_WHATSAPP_BRAIN'), self.page(language='en'))[1])
        self.edge.forget('unpaired')
        self.assertNotIn('WhatsApp age em', self.page())  # not paired: no block at all

    def test_the_page_reads_the_center_each_time_so_a_change_by_message_shows(self):
        self.assertIn('value="h-1" checked', self.page())
        self.center.family[0]['current'] = 'h-2'  # changed by a WhatsApp message, in the center
        html = self.page()
        self.assertIn('value="h-2" checked', html)
        self.assertNotIn('value="h-1" checked', html)
        self.assertIn('Agora: Casa da Praia.', html)
        self.assertEqual(len(self.reads()), 2)  # one read for each time the page opened

    def test_saving_sets_the_place_in_the_center_and_shows_the_place_in_force(self):
        html = self.post({'member': 'm-ana', 'place': 'h-2'})
        self.assertEqual(self.center.family_sets, [{'member_id': 'm-ana', 'place': 'h-2'}])
        self.assertIn('Pronto: o WhatsApp agora age em Casa da Praia.', html)
        self.assertIn('value="h-2" checked', html)  # read again from the center
        self.assertIn('Agora: Casa da Praia.', html)
        self.assertEqual(self.center.log[-1][1], 'family-places')  # the last thing the page did was to read the center
        self.assertEqual(self.center.family[1]['current'], 'h-2')  # Bruno's place did not move
        html = self.post({'member': 'm-ana', 'place': 'h-1'})
        self.assertIn('Pronto: o WhatsApp agora age em Casa &lt;Azul&gt;.', html)  # escaped
        self.assertEqual([s['place'] for s in self.center.family_sets], ['h-2', 'h-1'])

    def test_a_form_that_is_not_the_signed_in_users_is_refused_before_the_center_is_asked_to_change_anything(self):
        refused = 'Não foi possível trocar'
        for form in ({'member': 'm-bruno', 'place': 'h-2'},  # another member's id
                     {'member': 'm-ana', 'place': 'h-3'},  # a place that is not on his list (it is Bruno's)
                     {'member': 'm-ana', 'place': 'nowhere'}, {'member': 'm-ana'}, {'place': 'h-2'}, {}):
            self.assertIn(refused, self.post(form), form)
        self.assertEqual(self.center.family_sets, [])
        stranger = self.as_user('Carla Outra', 'u-carla')  # does not match any member: even Ana's real ids do nothing
        self.assertIn(refused, self.post({'member': 'm-ana', 'place': 'h-2'}, stranger))
        os.environ['IQ_WHATSAPP_BRAIN'] = 'off'
        self.assertIn(refused, self.post({'member': 'm-ana', 'place': 'h-2'}, dict(self.me)))
        self.assertEqual(self.center.family_sets, [])
        os.environ['IQ_WHATSAPP_BRAIN'] = 'on'
        token = self.token(self.page())
        self.assertEqual(self.call('POST', '/whatsapp-lugar', {'member': 'm-ana', 'place': 'h-2'}, self.me)[0], 403)  # no token
        self.assertEqual(self.call('POST', '/whatsapp-lugar', {'member': 'm-ana', 'place': 'h-2', 'csrf': token}, stranger)[0], 403)  # another user's token
        self.assertEqual(self.center.family_sets, [])
        self.assertEqual(self.center.family[0]['current'], 'h-1')

    def test_a_failure_is_one_plain_line_and_nothing_is_assumed_saved(self):
        self.center.family_set_fail = (422, {'error': 'place', 'message': 'x'})
        html = self.post({'member': 'm-ana', 'place': 'h-2'})
        self.assertIn('Esse lugar não está mais na sua lista. Confira abaixo o lugar atual.', html)
        self.assertNotIn('Pronto:', html)
        self.assertIn('value="h-1" checked', html)  # what the center has
        for failure in ((500, {'error': 'server'}), (404, {'error': 'route'}), (200, {'ok': False})):
            self.center.family_set_fail = failure
            html = self.post({'member': 'm-ana', 'place': 'h-2'})
            self.assertIn('Não consegui trocar agora. Confira abaixo o lugar atual.', html, failure)
            self.assertNotIn('Pronto:', html)
        self.assertEqual(self.center.family[0]['current'], 'h-1')
        # The center cannot be read (or is older and has no such route): one line, no form, no other member.
        read_error = 'Não consegui ler os lugares agora. Tente de novo mais tarde.'
        for failure in ((500, {'error': 'server'}), (401, {'error': 'unauthorized'}), (200, {'members': 'x'}), (200, {})):
            self.center.family_read_fail = failure
            html = self.page()
            self.assertIn(read_error, html, failure)
            self.assertNotIn('/whatsapp-lugar"', html)
            self.assertNotIn('Bruno', html)
        self.assertTrue(self.edge.paired())  # a 401 here does not make the add-on forget its credential: the loop decides that
        self.center.family_read_fail = None
        self.center.family = None  # an older center answers 404 `route`
        self.assertIn(read_error, self.page())
        self.assertIn('Casa: Casa &lt;Teste&gt;', self.page())  # and the rest of the page is as it was
        self.center.family = [dict(self.ANA)]
        with mock.patch.dict(os.environ, {'IQ_CENTER_URL': 'http://127.0.0.1:9'}):  # no center at all
            self.assertIn(read_error, self.page())
            self.assertIn('Não foi possível trocar', self.post({'member': 'm-ana', 'place': 'h-2'}))  # it cannot even read the list: nothing is sent
        self.center.family = [dict(self.ANA, current='nowhere')]  # an answer that makes no sense is not used
        self.assertIn(read_error, self.page())

    def test_a_slow_center_does_not_hold_the_page_for_long(self):
        self.center.family_delay = 1.5
        with mock.patch.object(center, 'FAMILY_TIMEOUT', (0.5, 0.4)):
            started = time.monotonic()
            html = self.page()
        self.assertLess(time.monotonic() - started, 1.4)
        self.assertIn('Não consegui ler os lugares agora.', html)
        self.assertNotIn('/whatsapp-lugar"', html)


class BriefingTests(WebCase):
    def setUp(self):
        super().setUp()
        self.edge.pair('123456')

    def form(self, html, **changes):
        values = {'csrf': self.token(html), 'house_state': 'on', 'sources': f'Cidade = {self.ha.url}/rss\nOutra | {self.ha.url}/rss?x=1',
                  'picks': 'Cidade = 2', 'total_min': '1', 'total_max': '3', 'max_words': '120', 'rules': 'Só o que importa.',
                  'speaker': 'media_player.sala', 'volume': '40', 'tts_engine': 'tts.google_pt', 'language': 'pt', 'temp_unit': 'C',
                  'time': '06:45', 'day0': 'on', 'day4': 'on', 'action': 'save'}
        values.update(changes)
        return {k: v for k, v in values.items() if v is not None}

    def test_the_form_shows_the_home_and_saves_and_sends(self):
        status, html, _ = self.call('GET', '/bom-dia')
        self.assertEqual(status, 200)
        self.assertIn('<option value="media_player.sala">Sonos &lt;Sala&gt;</option>', html)
        self.assertIn('<option value="tts.google_pt">Google PT</option>', html)
        self.assertIn('Valores iniciais: nada salvo ainda.', html)
        self.assertIn(f'action="{INGRESS}/falar"', html)
        status, html, _ = self.call('POST', '/bom-dia', self.form(html))
        self.assertIn('Salvo. A plataforma guardou a versão 8.', html)
        version, values, _ = prefs.load()
        self.assertEqual((version, values['schedule'], values['temp_unit'], values['picks']),
                         (8, {'time': '06:45', 'days': [0, 4]}, 'C', {'Cidade': 2, 'Outra': 1}))
        sent = self.center.prefs[0]
        self.assertEqual((sent['user'], sent['prefs']['schedule']['time']), ({'id': 'u-123', 'name': 'Franco <C>'}, '06:45'))
        self.assertFalse(prefs.pending())
        self.assertIn('Versão 8', self.call('GET', '/bom-dia')[1])

    def test_test_shows_the_text_and_saves_nothing(self):
        html = self.call('GET', '/bom-dia')[1]
        status, html, _ = self.call('POST', '/bom-dia', self.form(html, action='test', max_words='90'))
        self.assertEqual(status, 200)
        self.assertIn('Prefeitura anuncia obras', html)
        self.assertIn('nada foi falado nem salvo', html)
        self.assertEqual(prefs.load()[0], 0)
        self.assertEqual(self.center.prefs, [])

    def test_invalid_values_and_offline_center(self):
        html = self.call('GET', '/bom-dia')[1]
        status, html, _ = self.call('POST', '/bom-dia', self.form(html, sources='sem endereço'))
        self.assertEqual(status, 400)
        self.assertIn('Fontes: de 1 a 20 linhas', html)
        status, html, _ = self.call('POST', '/bom-dia', self.form(html, time='25:00'))
        self.assertIn('Fala automática: horário HH:MM', html)
        self.center.stop()
        status, html, _ = self.call('POST', '/bom-dia', self.form(html))
        self.assertIn('Salvo nesta casa. A plataforma recebe quando a conexão voltar.', html)
        self.assertTrue(prefs.pending())
        self.assertIn('ainda não chegaram à plataforma', self.call('GET', '/bom-dia')[1])

    def test_speak_now(self):
        html = self.call('GET', '/bom-dia')[1]
        with mock.patch.object(prefs, 'speak_now', return_value=(False, '')):
            self.assertIn('Escolha o alto-falante e o motor de voz', self.call('POST', '/falar', {'csrf': self.token(html)})[1])
        with mock.patch.object(prefs, 'speak_now', return_value=(True, 'Um instante.')):
            self.assertIn('Falando o Bom dia', self.call('POST', '/falar', {'csrf': self.token(html)})[1])


class RepeatTests(WebCase):
    """0.2.6: "Repetir o último" next to "Falar agora": off, with the reason, when there is nothing to repeat; POST /repetir plays the saved
    audio (never the voice engine) and tells the person why when nothing plays."""

    def setUp(self):
        super().setUp()
        self.edge.pair('123456')
        self.media = Path(self.tmp.name) / 'media'
        self.media.mkdir()
        env = mock.patch.dict(os.environ, {'IQ_BRIEFING_SATELLITE': ''})
        env.start()
        self.addCleanup(env.stop)
        prefs.save_local(self.prefs())

    def keep(self):
        self.assertTrue(briefing.guardar_ultimo('Bom dia.', 'pt', briefing.speaker_config(), baixar_fn=lambda *a: (b'ID3' + b'\0' * 64, 'mp3')))

    def test_the_button_is_off_with_the_reason_until_there_is_something_to_repeat(self):
        html = self.call('GET', '/bom-dia')[1]
        self.assertIn(f'action="{INGRESS}/falar"', html)
        self.assertIn(f'action="{INGRESS}/repetir"', html)
        self.assertRegex(html, r'<button type="submit" disabled>Repetir o último</button>')
        self.assertIn('Ainda não há um Bom dia guardado para repetir.', html)
        english = self.call('GET', '/bom-dia', headers={'Accept-Language': 'en'})[1]
        self.assertRegex(english, r'<button type="submit" disabled>Repeat the last one</button>')
        self.assertIn('There is no good morning saved to repeat yet.', english)
        self.keep()
        html = self.call('GET', '/bom-dia')[1]
        self.assertRegex(html, r'<button type="submit">Repetir o último</button>')
        self.assertRegex(html, r'Repetir toca o áudio guardado do Bom dia das \d\d:\d\d; a voz não é gerada de novo\.')
        self.assertRegex(self.call('GET', '/bom-dia', headers={'Accept-Language': 'en'})[1], r'<button type="submit">Repeat the last one</button>')
        (self.media / 'iq-edge' / 'bom-dia.mp3').unlink()
        self.assertIn('O áudio guardado não está mais na pasta de mídia do Home Assistant.', self.call('GET', '/bom-dia')[1])

    def test_an_old_one_says_so(self):
        self.keep()
        last = settings.data_dir() / 'briefing-last.json'
        old = (datetime.now(timezone.utc) - timedelta(hours=21)).isoformat()
        settings.write_json(last, dict(settings.read_json(last), spoken_at=old))
        html = self.call('GET', '/bom-dia')[1]
        self.assertIn('O último Bom dia tem mais de 20 horas e não é mais repetido.', html)
        self.assertRegex(html, r'<button type="submit" disabled>')

    def test_post_needs_the_token_and_tells_why_nothing_played(self):
        html = self.call('GET', '/bom-dia')[1]
        self.assertEqual(self.call('POST', '/repetir', {})[0], 403)  # no token
        for answer, text in (('none', 'Ainda não há um Bom dia guardado para repetir.'),
                             ('old', 'O último Bom dia tem mais de 20 horas'), ('missing', 'O áudio guardado não está mais na pasta de mídia'),
                             ('speaker', 'Escolha o alto-falante e o motor de voz'), ('busy', 'Um Bom dia está falando agora.')):
            with mock.patch.object(prefs, 'repeat_last', return_value=answer):
                status, page, _ = self.call('POST', '/repetir', {'csrf': self.token(html)})
            self.assertEqual(status, 200)
            self.assertIn(text, page, answer)
            self.assertIn('class="note warn"', page)
        with mock.patch.object(prefs, 'repeat_last', return_value='ok'):
            page = self.call('POST', '/repetir', {'csrf': self.token(html)})[1]
            self.assertIn('Repetindo o último Bom dia no alto-falante escolhido.', page)
            self.assertIn('class="note ok"', page)
            self.assertIn('Repeating the last good morning', self.call('POST', '/repetir', {'csrf': self.token(html)},
                                                                      {'Accept-Language': 'en'})[1])

    def test_post_plays_the_saved_file_and_never_asks_for_a_voice(self):
        self.keep()
        html = self.call('GET', '/bom-dia')[1]
        before = len(self.ha.log)
        with mock.patch.object(briefing, '_estimar_duracao', return_value=0.0):
            page = self.call('POST', '/repetir', {'csrf': self.token(html)})[1]
        self.assertIn('Repetindo o último Bom dia', page)
        for _ in range(100):  # the play runs in the background
            if self.ha.service_calls:
                break
            time.sleep(0.05)
        self.assertEqual(self.ha.service_calls, [('/api/services/media_player/play_media', {
            'entity_id': 'media_player.sala', 'media_content_id': 'media-source://media_source/local/iq-edge/bom-dia.mp3',
            'media_content_type': 'music', 'announce': True})])
        paths = [path for _, path in self.ha.log[before:]]
        self.assertFalse([path for path in paths if any(part in path for part in ('/tts/speak', '/tts_get_url', '/tts_proxy/', 'assist_satellite'))])
        self.assertEqual((self.ha.tts_requests, self.ha.events), ([], []))


class AssistantTests(WebCase):
    """0.2.5: the Assistente page (the voice router): with the router off it says so and which options turn it on; with it running, what
    to type in the integration, the password only after the button, the mode, the kind of agent (never its address) and the counters;
    never a word of a request."""

    def setUp(self):
        super().setUp()
        env = mock.patch.dict(os.environ, {'IQ_VOICE_HOSTNAME': 'abc123-iq-edge', 'IQ_VOICE_PORT': '8098', 'IQ_VOICE_AGENT': 'conversation.iq_assistant'})
        env.start()
        self.addCleanup(env.stop)
        self.edge.pair('123456')
        self.router = voice.Router(self.edge)
        self.app.voice = self.router
        self.password = voice_http.password()

    def test_with_the_router_off_the_page_says_so_and_shows_nothing_of_it(self):
        self.app.voice = None
        os.environ.pop('IQ_VOICE_AGENT')  # no voice option at all
        link = f'<a href="{INGRESS}/assistente">Assistente</a>'
        self.assertIn(link, self.call('GET', '/')[1])  # the section is always there
        self.assertIn('>Assistant</a>', self.call('GET', '/', headers={'Accept-Language': 'en'})[1])
        status, html, _ = self.call('GET', '/assistente')
        self.assertEqual(status, 200)
        self.assertIn('O roteador de voz está desligado', html)
        for option in ('voice_agent', 'voice_agent_url', 'voice_agent_user', 'voice_agent_password', 'Só voice_route não liga o roteador'):
            self.assertIn(option, html)
        for hidden in ('/v1/conversation', 'abc123-iq-edge', 'Mostrar a senha', 'Usuário', 'Foram ao assistente', 'Tempo médio', self.password):
            self.assertNotIn(hidden, html)
        english = self.call('GET', '/assistente', headers={'Accept-Language': 'en'})[1]
        self.assertIn('The voice router is off.', english)
        self.assertIn('voice_agent_url', english)
        self.assertIn('voice_route alone does not turn the router on', english)
        self.assertEqual(self.call('GET', '/assistente.js')[0], 404)
        self.assertEqual(self.call('POST', '/assistente/senha', {'csrf': self.app.csrf('u-123')})[0], 404)  # there is no password to show
        os.environ['IQ_VOICE_AGENT_URL'] = 'http://agent.local:5000/hook-secreto'  # options filled in, but the port did not open
        html = self.call('GET', '/assistente')[1]
        self.assertIn('não abriu a porta 8098', html)
        self.assertNotIn('desligado', html)
        self.assertIn('did not open port 8098', self.call('GET', '/assistente', headers={'Accept-Language': 'en'})[1])
        for secret in ('agent.local', 'hook-secreto'):
            self.assertNotIn(secret, html)

    def test_the_page_shows_the_address_user_mode_and_agent_but_not_the_password(self):
        status, html, answer = self.call('GET', '/assistente')
        self.assertEqual(status, 200)
        self.assertIn('<dd class="text">http://abc123-iq-edge:8098/v1/conversation</dd>', html)
        self.assertIn('<dt>Usuário</dt><dd>iq</dd>', html)
        self.assertIn('Ligado: o centro decide', html)
        self.assertIn('<dt>Assistente escolhido</dt><dd>conversation.iq_assistant</dd>', html)
        self.assertIn(f'action="{INGRESS}/assistente/senha"', html)
        self.assertIn('Mostrar a senha', html)
        self.assertNotIn(self.password, html)  # not until the button
        self.assertNotIn('<script', html)
        self.assertIn("script-src 'self'", answer.getheader('Content-Security-Policy'))
        self.assertIn("default-src 'none'", answer.getheader('Content-Security-Policy'))

    def test_the_button_reveals_the_password_with_a_copy_button(self):
        html = self.call('GET', '/assistente')[1]
        token = self.token(html)
        self.assertEqual(self.call('POST', '/assistente/senha', {})[0], 403)  # no token
        self.assertEqual(self.call('POST', '/assistente/senha', {'csrf': token}, {'X-Remote-User-Id': 'someone-else'})[0], 403)
        status, html, answer = self.call('POST', '/assistente/senha', {'csrf': token})
        self.assertEqual(status, 200)
        self.assertIn(f'<input id="voice-password" value="{self.password}" readonly', html)
        self.assertIn('data-copy="voice-password" data-done="Copiado">Copiar</button>', html)
        self.assertIn(f'<script src="{INGRESS}/assistente.js"></script>', html)
        self.assertEqual(answer.getheader('Cache-Control'), 'no-store')
        self.assertNotIn(self.password, self.call('GET', '/assistente')[1])  # the next visit hides it again
        status, script, answer = self.call('GET', '/assistente.js')
        self.assertEqual((status, answer.getheader('Content-Type')), (200, 'text/javascript; charset=utf-8'))
        self.assertIn('data-copy', script)
        self.assertIn('navigator.clipboard', script)
        self.assertIn('execCommand', script)  # the fallback when the page is not a secure context
        self.assertNotIn(self.password, script)
        english = self.call('POST', '/assistente/senha', {'csrf': token}, {'Accept-Language': 'en'})[1]
        self.assertIn('data-done="Copied">Copy</button>', english)

    def test_the_counters_and_the_modes(self):
        self.ha.conversation_answers['conversation.iq_assistant'] = (200, {'response': {'response_type': 'query_answer',
                                                                                         'speech': {'plain': {'speech': 'Oi.'}}}, 'conversation_id': 'c1'})
        self.center.route_answer = (200, {'route': 'agent', 'category': 'chat', 'sensitive': False, 'engine': 'jev'}, {})
        word = 'confidencial-xpto-123'
        self.router.handle(f'{word} ligar', 'pt')
        self.center.route_answer = (500, {}, {})
        self.router.handle(f'{word} desligar', 'pt')
        html = self.call('GET', '/assistente')[1]
        self.assertIn('<dt>Foram ao assistente local</dt><dd>0</dd>', html)
        self.assertIn('<dt>Foram ao assistente</dt><dd>1</dd>', html)
        self.assertIn('<dt>Plano B (centro ou assistente local sem resposta)</dt><dd>1</dd>', html)
        self.assertIn('<dt>Sem resposta de ninguém</dt><dd>0</dd>', html)
        self.assertRegex(html, r'<dt>Tempo médio da consulta ao centro</dt><dd>\d+ ms</dd>')
        self.assertIn('<dt>Último problema</dt><dd>center:http_500</dd>', html)
        self.assertNotIn(word, html)  # never a word of a request
        os.environ['IQ_VOICE_ROUTE'] = 'observe'
        html = self.call('GET', '/assistente')[1]
        self.assertIn('Observando: tudo vai ao assistente', html)
        self.assertIn('Decisões do centro (só observadas)', html)
        os.environ['IQ_VOICE_ROUTE'] = 'off'
        html = self.call('GET', '/assistente', headers={'Accept-Language': 'en'})[1]
        self.assertIn('Off: everything goes to the assistant', html)
        self.assertIn('<dt>Went to the local assistant</dt><dd>0</dd>', html)
        self.assertNotIn('Center decisions', html)

    def test_the_conversation_lines_in_both_languages(self):
        """0.2.7: who answers the general conversation (the center, or the home's chat agent) and how many conversations each answered
        or left to the main agent, with the last reason as a code; in observe, how many would go; never a word of a request."""
        word = 'confidencial-xpto-123'
        self.center.route_answer = (200, {'route': 'agent', 'category': 'chat', 'sensitive': False, 'engine': 'jev'}, {})
        self.router.handle(f'{word} oi', 'pt', 'in-1')  # the center's default for voice-chat: none / off
        html = self.call('GET', '/assistente')[1]
        for line in ('<dt>Conversa geral</dt><dd>pelo centro</dd>', '<dt>Conversa pelo centro</dt><dd>0</dd>',
                     '<dt>Conversa pelo agente da casa</dt><dd>0</dd>', '<dt>Conversa sem resposta (foi ao agente principal)</dt><dd>1</dd>',
                     '<dt>Último motivo da conversa sem resposta</dt><dd>center:off</dd>', '<dt>Foram ao assistente</dt><dd>1</dd>'):
            self.assertIn(line, html)
        self.center.chat_answer = (200, {'answer': 'ok', 'speech': f'{word} resposta', 'engine': 'claude', 'ms': 4}, {})
        self.router.handle(f'{word} oi', 'pt', 'in-1')
        html = self.call('GET', '/assistente', headers={'Accept-Language': 'en'})[1]
        for line in ('<dt>General conversation</dt><dd>by the center</dd>', '<dt>Conversation answered by the center</dt><dd>1</dd>',
                     "<dt>Conversation answered by the home's chat agent</dt><dd>0</dd>",
                     '<dt>Conversation not answered (went to the main agent)</dt><dd>1</dd>',
                     '<dt>Last reason a conversation was not answered</dt><dd>center:off</dd>'):
            self.assertIn(line, html)
        os.environ['IQ_VOICE_CHAT_AGENT'] = 'conversation.iq_conversa'  # the home's chat agent answers instead of the center
        self.router.handle(f'{word} oi', 'pt', 'in-1')
        html = self.call('GET', '/assistente')[1]
        self.assertIn('<dt>Conversa geral</dt><dd>conversation.iq_conversa</dd>', html)
        self.assertIn('<dt>Conversa pelo agente da casa</dt><dd>1</dd>', html)
        self.assertIn('<dt>General conversation</dt><dd>conversation.iq_conversa</dd>', self.call('GET', '/assistente', headers={'Accept-Language': 'en'})[1])
        os.environ['IQ_VOICE_ROUTE'] = 'observe'
        self.router.handle(f'{word} oi', 'pt', 'in-1')
        self.assertIn('local 0 · assistente 0 · conversa 1', self.call('GET', '/assistente')[1])
        self.assertIn('local 0 · assistant 0 · conversation 1', self.call('GET', '/assistente', headers={'Accept-Language': 'en'})[1])
        for page in (self.call('GET', '/assistente')[1], self.call('GET', '/assistente', headers={'Accept-Language': 'en'})[1]):
            self.assertNotIn(word, page)  # the words are only in the history, in memory

    def test_the_conversation_lines_without_a_reason_yet(self):
        html = self.call('GET', '/assistente')[1]
        self.assertIn('<dt>Conversa pelo centro</dt><dd>0</dd>', html)
        self.assertNotIn('Último motivo da conversa', html)

    def test_an_agent_by_address_is_named_by_its_kind_never_by_its_address(self):
        os.environ.update({'IQ_VOICE_AGENT_URL': 'http://agente-secreto.local:5000/caminho-secreto?token=chave-secreta',
                           'IQ_VOICE_AGENT_USER': 'usuario-secreto', 'IQ_VOICE_AGENT_PASSWORD': 'senha-secreta'})
        token = self.token(self.call('GET', '/assistente')[1])
        pages = [self.call('GET', '/assistente')[1], self.call('POST', '/assistente/senha', {'csrf': token})[1],
                 self.call('GET', '/assistente', headers={'Accept-Language': 'en'})[1]]
        self.assertIn('<dt>Assistente escolhido</dt><dd>agente por endereço</dd>', pages[0])
        self.assertIn('<dt>Chosen assistant</dt><dd>agent by address</dd>', pages[2])
        for html in pages:
            self.assertNotIn('conversation.iq_assistant', html)  # the address wins over the entity
            for secret in ('agente-secreto', 'caminho-secreto', 'chave-secreta', 'usuario-secreto', 'senha-secreta', ':5000'):
                self.assertNotIn(secret, html)
        self.assertIn(self.password, pages[1])  # (the router's own password, after the button, is what the page is for)
        os.environ['IQ_VOICE_AGENT_URL'] = 'ftp://usuario-secreto:senha-secreta@agente-secreto.local/x'  # refused, and still not shown
        html = self.call('GET', '/assistente')[1]
        self.assertIn('<dt>Assistente escolhido</dt><dd>agente por endereço (endereço recusado)</dd>', html)
        self.assertIn('agent by address (address refused)', self.call('GET', '/assistente', headers={'Accept-Language': 'en'})[1])
        for secret in ('agente-secreto', 'usuario-secreto', 'senha-secreta'):
            self.assertNotIn(secret, html)

    def test_no_agent_and_no_calls_yet(self):
        os.environ.pop('IQ_VOICE_AGENT')
        html = self.call('GET', '/assistente')[1]
        self.assertIn('nenhum (opções voice_agent ou voice_agent_url)', html)
        self.assertIn('<dt>Tempo médio da consulta ao centro</dt><dd>—</dd>', html)
        self.assertNotIn('Último problema', html)

    def test_the_other_pages_do_not_depend_on_the_router(self):
        """The Estado and Bom dia pages are the same with the router on or off, and both carry the Assistente link."""
        self.app.voice = None
        before = [self.call('GET', path)[1] for path in ('/', '/bom-dia')]
        self.app.voice = self.router
        after = [self.call('GET', path)[1] for path in ('/', '/bom-dia')]
        self.assertEqual(before, after)
        for html in after:
            self.assertIn(f'<a href="{INGRESS}/assistente">Assistente</a>', html)


if __name__ == '__main__':
    unittest.main()
