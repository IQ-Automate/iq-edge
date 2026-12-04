"""python -m iq_edge (0.2.5): the voice router's door starts with the add-on only when an agent is set (voice_agent or voice_agent_url),
with its own password and port; with every voice option empty (or only voice_route) there is no door and no /data/voice.json, as in 0.2.4;
a port that is taken never stops the rest of the add-on. The signals and the Home Assistant event listener are replaced; the servers
are real."""
import base64
import json
import logging
import os
import socket
import threading
import time
import unittest
from http.client import HTTPConnection
from unittest import mock

from iq_edge import __main__ as main_module
from iq_edge import briefing, settings, voice_http
from tests.fakes import EdgeCase, FakeAgent


def free_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


class Records(logging.Handler):
    def __init__(self):
        super().__init__(logging.DEBUG)
        self.lines = []

    def emit(self, record):
        self.lines.append(record.getMessage())


class MainTests(EdgeCase):
    def start(self, voice_port):
        self.web_port = free_port()
        env = mock.patch.dict(os.environ, {'IQ_INGRESS_PORT': str(self.web_port), 'IQ_VOICE_PORT': str(voice_port), 'IQ_INGRESS_PEERS': '127.0.0.1'})
        env.start()
        self.addCleanup(env.stop)
        self.addCleanup(briefing.usar_centro, None)  # main() hands the center to the Bom dia
        self.handlers = {}
        fake_signal = mock.Mock(SIGTERM=15, SIGINT=2)
        fake_signal.signal = lambda number, handler: self.handlers.__setitem__(number, handler)
        for target in (mock.patch.object(main_module, 'signal', fake_signal), mock.patch.object(main_module, 'Listener')):
            target.start()
            self.addCleanup(target.stop)
        self.records = Records()
        root = logging.getLogger()
        self.addCleanup(root.setLevel, root.level)
        root.setLevel(logging.INFO)  # (main()'s basicConfig does nothing once the root logger has a handler)
        root.addHandler(self.records)
        self.addCleanup(logging.getLogger().removeHandler, self.records)
        self.thread = threading.Thread(target=main_module.main, daemon=True)
        self.thread.start()
        self.addCleanup(self.stop)

    def stop(self):
        if self.handlers.get(15) and self.thread.is_alive():
            self.handlers[15]()
            self.thread.join(10)

    def wait_for(self, port):
        for _ in range(100):
            try:
                socket.create_connection(('127.0.0.1', port), timeout=1).close()
                return True
            except OSError:
                time.sleep(0.1)
        return False

    def post(self, port, password, user='iq'):
        connection = HTTPConnection('127.0.0.1', port, timeout=30)
        auth = 'Basic ' + base64.b64encode(f'{user}:{password}'.encode()).decode()
        connection.request('POST', '/v1/conversation', json.dumps({'query': 'oi', 'language': 'pt'}), {'Authorization': auth})
        answer = connection.getresponse()
        data = answer.read()
        connection.close()
        return answer.status, json.loads(data)

    def test_the_door_starts_with_the_add_on_and_stops_with_it(self):
        settings.write_json(settings.data_dir() / 'options.json', {'center_url': self.center.url, 'voice_agent': 'conversation.iq_assistant',
                                                                 'voice_route': 'observe'}, private=False)
        port = free_port()
        self.start(port)
        self.assertTrue(self.wait_for(port))
        self.assertEqual((os.environ['IQ_VOICE_AGENT'], os.environ['IQ_VOICE_ROUTE']), ('conversation.iq_assistant', 'observe'))
        password = voice_http.password()
        self.assertGreaterEqual(len(password), 32)
        self.assertEqual(self.post(port, 'wrong')[0], 401)
        status, answer = self.post(port, password)  # not paired: the center is not asked, the agent (the fake HA) answers
        self.assertEqual((status, answer), (200, {'output': 'Resposta do assistente.'}))
        self.assertEqual([body['agent_id'] for body in self.ha.conversations], ['conversation.iq_assistant'])
        self.assertTrue((settings.data_dir() / 'voice.json').exists())
        page = self.page('/assistente')[1]  # the tab is still there, with the router's page
        self.assertIn('/v1/conversation', page)
        self.assertIn('conversation.iq_assistant', page)
        self.assertNotIn(password, page)
        logged = '\n'.join(self.records.lines)
        self.assertIn('Roteador de voz na porta', logged)
        self.assertIn('assistente escolhido', logged)
        self.assertNotIn(password, logged)
        self.assertNotIn('conversation.iq_assistant', logged)
        self.assertIn('conversa geral pelo centro', logged)  # 0.2.7: no chat agent set: the center's Claude answers the conversation
        self.assertIn('<dt>Conversa geral</dt><dd>pelo centro</dd>', page)
        self.stop()
        self.assertFalse(self.thread.is_alive())

    def test_the_log_names_the_chat_agent_when_there_is_one_and_never_a_secret(self):
        """0.2.7: the start lines cite voice_chat_agent (the option name, then the entity id: no secret) and the tab shows it."""
        settings.write_json(settings.data_dir() / 'options.json', {
            'center_url': self.center.url, 'voice_agent_url': 'http://agente-secreto.local:5000/caminho-secreto', 'voice_agent_user': 'usuario-secreto',
            'voice_agent_password': 'senha-secreta', 'voice_chat_agent': 'conversation.iq_conversa'}, private=False)
        port = free_port()
        self.start(port)
        self.assertTrue(self.wait_for(port))
        logged = '\n'.join(self.records.lines)
        self.assertIn('Opções do roteador de voz: voice_chat_agent, voice_agent_url, voice_agent_user, voice_agent_password.', logged)
        self.assertIn('conversa geral pelo agente de conversa conversation.iq_conversa.', logged)
        for secret in ('agente-secreto', 'caminho-secreto', 'usuario-secreto', 'senha-secreta', voice_http.password()):
            self.assertNotIn(secret, logged)
        self.assertIn('<dt>Conversa geral</dt><dd>conversation.iq_conversa</dd>', self.page('/assistente')[1])

    def test_a_chat_agent_alone_does_not_turn_the_router_on(self):
        self.options(voice_chat_agent='conversation.iq_conversa')
        port = free_port()
        self.start(port)
        self.assertNoDoor(port)

    def options(self, **values):
        settings.write_json(settings.data_dir() / 'options.json', dict({'center_url': self.center.url}, **values), private=False)
        for name in settings.VOICE_OPTIONS.values():
            os.environ.pop(name, None)

    def page(self, path):
        connection = HTTPConnection('127.0.0.1', self.web_port, timeout=30)  # the tab, as the Supervisor's ingress proxy opens it
        connection.request('GET', path, headers={'X-Ingress-Path': '/api/hassio_ingress/abc'})
        answer = connection.getresponse()
        text = answer.read().decode('utf-8')
        connection.close()
        return answer.status, text

    def assertNoDoor(self, port):
        self.assertTrue(self.wait_for(self.web_port))  # (the tab starts after the door would have)
        with self.assertRaises(OSError):
            socket.create_connection(('127.0.0.1', port), timeout=2).close()
        self.assertFalse((settings.data_dir() / 'voice.json').exists())  # no new file
        self.assertNotIn('Roteador de voz na porta', '\n'.join(self.records.lines))
        status, page = self.page('/assistente')  # the tab says the router is off and what turns it on
        self.assertEqual(status, 200)
        self.assertIn('O roteador de voz está desligado', page)
        self.assertIn('voice_agent', page)
        self.assertIn('voice_agent_url', page)
        for hidden in ('/v1/conversation', 'Mostrar a senha', 'Foram ao assistente'):
            self.assertNotIn(hidden, page)

    def test_with_every_voice_option_empty_there_is_no_door_and_no_file(self):
        self.options(voice_agent='', voice_route='', voice_agent_url='', voice_agent_user='', voice_agent_password='')
        port = free_port()
        self.start(port)
        self.assertNoDoor(port)
        self.assertEqual(self.page('/')[0], 200)  # the rest of the add-on is what it was

    def test_a_mode_or_a_user_alone_does_not_start_the_door(self):
        self.options(voice_route='observe', voice_agent_user='franco', voice_agent_password='senha')
        port = free_port()
        self.start(port)
        self.assertNoDoor(port)

    def test_the_door_starts_with_only_an_address_and_hands_the_request_over(self):
        agent = FakeAgent()
        self.addCleanup(agent.stop)
        self.options(voice_agent_url=agent.address + '?token=chave-secreta', voice_agent_user='usuario-secreto',
                     voice_agent_password='senha-secreta')
        port = free_port()
        self.start(port)
        self.assertTrue(self.wait_for(port))
        self.assertTrue((settings.data_dir() / 'voice.json').exists())
        status, answer = self.post(port, voice_http.password())  # not paired: the center is not asked, the address answers
        self.assertEqual((status, answer), (200, {'output': 'Resposta do agente antigo.'}))
        self.assertEqual(agent.requests[0]['path'], '/hook?token=chave-secreta')
        self.assertEqual(json.loads(agent.requests[0]['body']), {'query': 'oi', 'language': 'pt'})
        self.assertEqual(self.ha.conversations, [])
        status, page = self.page('/assistente')
        self.assertIn('/v1/conversation', page)
        self.assertIn('agente por endereço', page)
        logged = '\n'.join(self.records.lines + [page])
        self.assertIn('assistente por endereço', logged)
        for secret in (agent.url[len('http://'):], 'chave-secreta', 'usuario-secreto', 'senha-secreta', voice_http.password()):
            self.assertNotIn(secret, logged)

    def test_a_refused_address_still_starts_the_door_and_says_so(self):
        self.options(voice_agent_url='ftp://usuario-secreto:senha-secreta@agent.local/hook')
        port = free_port()
        self.start(port)
        self.assertTrue(self.wait_for(port))
        status, answer = self.post(port, voice_http.password())
        self.assertEqual(status, 200)
        self.assertIn('sem assistente configurado', answer['output'])
        page = self.page('/assistente')[1]
        self.assertIn('endereço recusado', page)
        logged = '\n'.join(self.records.lines + [page])
        self.assertIn('foi recusado', logged)
        for secret in ('usuario-secreto', 'senha-secreta', 'agent.local'):
            self.assertNotIn(secret, logged)

    def test_voice_brain_alone_starts_the_door_and_says_so(self):
        """0.3.0 (lote V1b): voice_brain `on` opens the door with no main agent; the start log says the home can act by voice; the tab
        shows the brain's numbers; a request of a home that is not paired is a short sentence (no other agent: there is none)."""
        os.environ['IQ_HA_WS_URL'] = 'ws://127.0.0.1:9/core/websocket'  # (no websocket here: the expose list cannot be read)
        self.options(voice_brain='on', voice_city='Cidade Teste')
        port = free_port()
        self.start(port)
        self.assertTrue(self.wait_for(port))
        status, answer = self.post(port, voice_http.password())
        self.assertEqual((status, answer), (200, {'output': 'Desculpe, o assistente não está disponível agora.'}))
        self.assertEqual([body['agent_id'] for body in self.ha.conversations], ['conversation.home_assistant'])  # the local one first
        self.assertEqual(self.center.routed + self.center.chatted + self.center.turned, [])  # not paired: nothing went to the center
        logged = '\n'.join(self.records.lines)
        self.assertIn('Opções do roteador de voz: voice_brain, voice_city.', logged)
        self.assertIn('Voz pelo centro (voice_brain) ligada', logged)
        self.assertIn('sem assistente principal', logged)
        self.assertIn('Voz (voice_brain): error:unpaired em', logged)
        self.assertNotIn('Cidade Teste', logged)
        page = self.page('/assistente')[1]
        self.assertIn('Voz pelo centro (voice_brain ligada)', page)
        self.assertIn('<dt>Sem resposta do centro</dt><dd>1</dd>', page)

    def test_whatsapp_brain_alone_never_opens_the_door_and_says_so(self):
        """0.4.0 (lote WC1b): whatsapp_brain `on` gives the platform loop a brain for the text turns but never opens the voice door; the
        start log and the tab say it."""
        self.options(whatsapp_brain='on')
        port = free_port()
        self.start(port)
        self.assertNoDoor(port)
        logged = '\n'.join(self.records.lines)
        self.assertIn('Opções do roteador de voz: whatsapp_brain.', logged)
        self.assertIn('WhatsApp da família (whatsapp_brain) ligado', logged)
        self.assertIn('nunca abre portão, garagem nem fechadura', logged)

    def test_a_port_that_is_taken_does_not_stop_the_add_on(self):
        self.options(voice_agent='conversation.iq_assistant')
        with mock.patch.object(main_module.voice_http, 'start', side_effect=OSError('address in use')):  # (Windows lets a port be shared)
            self.start(8098)
            self.assertTrue(self.wait_for(self.web_port))  # the tab works as before
            status, page = self.page('/')
            self.assertEqual(status, 200)
            self.assertIn('/assistente', page)  # the Assistente page is always there...
            status, page = self.page('/assistente')
            self.assertIn('não abriu a porta', page)  # ...and says the router did not open (the options are filled in)
            self.assertNotIn('/v1/conversation', page)
            self.assertIn('Não consegui abrir o roteador de voz', '\n'.join(self.records.lines))
            self.stop()


if __name__ == '__main__':
    unittest.main()
