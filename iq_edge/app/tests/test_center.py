"""The add-on against a FAKE center and a FAKE Home Assistant (tests/fakes.py): pairing with the options' code (and the code leaves the
options), a refused code is never sent again by itself, poll → run → result, a forbidden path is refused here, the heartbeat, prefs
and preview jobs, the client's Bom dia sent (and re-sent after a failure), rotation, revocation, back-off and an expired job never runs."""
import json
import os
import stat
import threading
import time
import unittest
from unittest import mock

from iq_edge import center as center_module, prefs, settings
from iq_edge.center import Center
from tests.fakes import EdgeCase


class PairingTests(EdgeCase):
    def test_pairs_with_the_options_code_and_clears_it(self):
        from iq_edge import settings
        settings.write_json(settings.data_dir() / 'options.json', {'center_url': 'https://business.iqautom8.com', 'pairing_code': '123456'},
                            private=False)
        with mock.patch.dict(os.environ, {'IQ_PAIRING_CODE': '123 456'}):
            edge = Center()
            self.assertEqual(edge.step(), 0)
        self.assertTrue(edge.paired())
        saved = json.loads(edge.path().read_text(encoding='utf-8'))
        self.assertEqual((saved['home_id'], saved['home_name'], saved['credential']), ('home-1', 'Casa <Teste>', 'C' * 43))
        if os.name == 'posix':
            self.assertEqual(stat.S_IMODE(os.stat(edge.path()).st_mode), 0o600)
        self.assertEqual(self.center.pair_info['code'], '123456')
        self.assertEqual((self.center.pair_info['addon_version'], self.center.pair_info['arch'], self.center.pair_info['ha_version']),
                         (settings.VERSION, 'amd64', '2026.10.4'))
        self.assertEqual(self.ha.options_posts, [{'options': {'center_url': self.center.url, 'pairing_code': ''}}])
        public = edge.public()
        self.assertEqual((public['state'], public['paired'], public['home_name']), ('paired', True, 'Casa <Teste>'))
        self.assertNotIn('C' * 43, json.dumps(public))

    def test_unreadable_options_are_never_written_back(self):
        from iq_edge import settings
        with mock.patch.dict(os.environ, {'IQ_PAIRING_CODE': '123456'}), self.assertLogs('iq_edge.center', level='WARNING') as logs:
            self.assertEqual(Center().step(), 0)  # no options.json: paired, but the Supervisor is never asked to replace the options
        self.assertEqual(self.ha.options_posts, [])
        self.assertIn('Não consegui ler as opções', logs.output[0])
        (settings.data_dir() / 'options.json').write_text('{not json', encoding='utf-8')
        Center().clear_option_code()
        self.assertEqual(self.ha.options_posts, [])

    def test_a_refused_code_is_not_sent_again_by_itself(self):
        with mock.patch.dict(os.environ, {'IQ_PAIRING_CODE': '999999'}):
            edge = Center()
            self.assertEqual(edge.step(), 5)
            self.assertEqual(edge.step(), 5)
        self.assertEqual(len([e for e in self.center.log if e[1] == 'pair']), 1)
        self.assertEqual(edge.public()['state'], 'code_refused')
        self.assertEqual(edge.pair('12-34-5'), (False, 'format'))
        self.assertEqual(edge.pair('123456'), (True, ''))  # a new code (typed in the tab) works

    def test_no_code_no_call(self):
        edge = Center()
        self.assertEqual(edge.step(), 5)
        self.assertEqual(self.center.log, [])


class PairedCase(EdgeCase):
    def setUp(self):
        super().setUp()
        self.edge = Center()
        self.assertEqual(self.edge.pair('123456'), (True, ''))
        self.center.log.clear()


class JobTests(PairedCase):
    def test_heartbeat_then_poll_run_and_answer(self):
        job = self.center.queue('ha', {'method': 'GET', 'path': '/api/config'})
        self.assertEqual(self.edge.step(), 0)
        beat = self.center.heartbeats[0]
        self.assertEqual((beat['ha_version'], beat['health'], beat['addon_version'], beat['programs']),
                         ('2026.10.4', 'ok', settings.VERSION, {'automations': 1, 'scripts': 0, 'scenes': 0}))
        self.assertEqual(self.center.results[job], {'ok': True, 'status': 200, 'data': self.ha.config})
        self.assertEqual(self.edge.time_zone, 'America/New_York')
        self.assertEqual(self.edge.step(), 0.0)  # nothing queued: 204, poll again at once
        self.assertEqual(len(self.center.heartbeats), 1)  # the next one only in 5 minutes

    def test_writes_and_the_allow_list(self):
        self.edge.last_heartbeat = self.edge.clock()
        write = self.center.queue('ha', {'method': 'POST', 'path': '/api/config/automation/config/2', 'body': {'alias': 'Nova'}}, job_id='w')
        self.edge.step()
        self.assertEqual((self.center.results[write]['status'], self.ha.objects['automation']['2']['alias']), (200, 'Nova'))
        rejected = self.center.queue('ha', {'method': 'POST', 'path': '/api/config/automation/config/3', 'body': {'bogus': 1}}, job_id='r')
        self.edge.step()
        self.assertEqual((self.center.results[rejected]['status'], self.center.results[rejected]['data']['message'][:17]), (400, 'Message malformed'))
        for index, (method, path) in enumerate((('POST', '/api/services/light/turn_on'), ('GET', '/api/services/light/turn_on'),
                                                 ('POST', '/api/events/x'), ('GET', '/api/template'), ('DELETE', '/api/states/light.x'),
                                                 ('GET', '/api/config?x=1'), ('GET', '/api/config/automation/config/../x'))):
            job = self.center.queue('ha', {'method': method, 'path': path}, job_id=f'f{index}')
            self.edge.step()
            self.assertEqual(self.center.results[job]['error'], 'forbidden', path)
        self.assertEqual(self.ha.requests_to('/core/api/services/'), [])
        self.assertEqual(self.ha.requests_to('/core/api/events'), [])

    def test_prefs_and_preview_jobs(self):
        self.edge.last_heartbeat = self.edge.clock()
        prefs.save_local(self.prefs(schedule={'time': '06:30', 'days': [0, 2]}))
        job = self.center.queue('prefs', {'version': 4, 'prefs': self.prefs(max_words=90)}, job_id='p')
        self.edge.step()
        self.assertEqual((self.center.results[job]['ok'], self.center.results[job]['data']['version']), (True, 4))
        version, values, _ = prefs.load()
        self.assertEqual((version, values['max_words'], values['schedule']), (4, 90, {'time': '06:30', 'days': [0, 2]}))  # the home's schedule stays
        bad = self.center.queue('prefs', {'version': 5, 'prefs': {'sources': []}}, job_id='b')
        self.edge.step()
        self.assertEqual((self.center.results[bad]['ok'], self.center.results[bad]['error']), (False, 'refused'))
        preview = self.center.queue('preview', {'prefs': self.prefs(), 'language': 'pt'}, job_id='v')
        self.edge.step()
        answer = self.center.results[preview]
        self.assertTrue(answer['ok'], answer)
        self.assertIn('Franco', answer['data']['text'])
        self.assertIn('Prefeitura anuncia obras', answer['data']['text'])
        self.assertEqual(prefs.load()[0], 4)  # the test saved nothing
        self.assertEqual(self.ha.requests_to('/core/api/services/tts'), [])  # and spoke nothing
        ping = self.center.queue('ping', {}, job_id='g')
        self.edge.step()
        self.assertEqual(self.center.results[ping]['data'], {'pong': True, 'addon_version': settings.VERSION})

    def test_an_expired_job_never_runs(self):
        self.edge.last_heartbeat = self.edge.clock()
        late = self.center.queue('ha', {'method': 'POST', 'path': '/api/config/automation/config/9', 'body': {'alias': 'Tarde'}},
                                 job_id='late', deadline='2020-01-01T00:00:00+00:00')
        self.edge.step()
        self.assertNotIn(late, self.center.results)
        self.assertNotIn('9', self.ha.objects['automation'])


class TextJobTests(PairedCase):
    """0.4.0 (lote WC1b): the job `text_turn` never blocks the poll loop (a thread of its own, at most MAX_TEXT_JOBS), is refused with the
    option whatsapp_brain off or empty, and the heartbeat says the option."""

    def setUp(self):
        super().setUp()
        self.edge.last_heartbeat = self.edge.clock()
        env = mock.patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop('IQ_WHATSAPP_BRAIN', None)

    def test_refused_with_the_option_off_and_the_heartbeat_says_it(self):
        for value in (None, 'off', 'yes'):
            if value is None:
                os.environ.pop('IQ_WHATSAPP_BRAIN', None)
            else:
                os.environ['IQ_WHATSAPP_BRAIN'] = value
            self.edge.text_brain = mock.Mock()  # even with a brain, the option decides
            job = self.center.queue('text_turn', {'origin': 'a' * 32}, job_id=f'0f0f0f0f-0000-4000-8000-00000000000{len(self.center.results)}')
            self.assertEqual(self.edge.step(), 0)
            for _ in range(100):  # the job ran in its own thread: wait for its answer
                if job in self.center.results:
                    break
                time.sleep(0.02)
            self.assertEqual(self.center.results[job], {'ok': False, 'error': 'refused', 'detail': 'whatsapp_brain off'}, value)
            self.assertFalse(self.edge.text_brain.text_turn.called)
        for value, said in (('on', 'on'), ('DIRECT', 'direct'), ('', 'off')):
            os.environ['IQ_WHATSAPP_BRAIN'] = value
            self.edge.heartbeat()
            self.assertEqual(self.center.heartbeats[-1]['whatsapp_brain'], said)

    def test_a_text_turn_never_blocks_the_poll_loop(self):
        os.environ['IQ_WHATSAPP_BRAIN'] = 'on'
        gate, started = threading.Event(), []
        self.addCleanup(gate.set)

        class SlowBrain:
            def text_turn(self, request):
                started.append(request)
                gate.wait(5)
                return {'ok': True, 'status': 200, 'data': {'outcome': 'ok'}}
        self.edge.text_brain = SlowBrain()
        ids = [self.center.queue('text_turn', {'origin': c * 32}, job_id=f'0f0f0f0f-0000-4000-8000-00000000000{n}') for n, c in enumerate('abc')]
        ping = self.center.queue('ping', {}, job_id='0f0f0f0f-0000-4000-8000-000000000009')
        for _ in range(4):
            self.assertEqual(self.edge.step(), 0)  # each returns at once: the slow turns run in their own threads
        self.assertEqual(self.center.results[ping]['data']['pong'], True)  # the ping was answered while two turns wait
        self.assertEqual(self.center.results[ids[2]], {'ok': False, 'error': 'busy', 'detail': 'text turns'})  # the third: busy at once
        gate.set()
        for _ in range(200):
            if ids[0] in self.center.results and ids[1] in self.center.results:
                break
            time.sleep(0.02)
        self.assertEqual([self.center.results[i] for i in ids[:2]], [{'ok': True, 'status': 200, 'data': {'outcome': 'ok'}}] * 2)
        self.assertEqual(sorted(r['origin'] for r in started), ['a' * 32, 'b' * 32])
        for _ in range(100):
            if self.edge.text_jobs == 0:
                break
            time.sleep(0.02)
        self.assertEqual(self.edge.text_jobs, 0)


class PanelCallTests(PairedCase):
    """0.5.0 (lote AU3): Center.panel_call (the dashboard's automations): one try with a session of its own, the status and the answer as
    they came, a code when there is no answer, a 401 never forgets the credential here; the heartbeat says the option automations_panel."""

    def test_the_status_and_answer_or_a_code(self):
        self.center.panel_answers['automation-state'] = (200, {'ok': True, 'on': False, 'why': 'off', 'reason': 'off'})
        self.assertEqual(self.edge.panel_call('automation-state', {}), (200, {'ok': True, 'on': False, 'why': 'off', 'reason': 'off'}))
        self.assertEqual(self.center.panel_calls, [('automation-state', {})])
        self.assertEqual(self.edge.panel_call('automation-list', {}), (404, {'error': 'route'}))  # an older center
        with self.assertRaises(ValueError):
            self.edge.panel_call('heartbeat', {})  # only the five routes
        self.center.revoked = True
        self.assertEqual(self.edge.panel_call('automation-state', {})[0], 401)
        self.assertTrue(self.edge.paired())  # the poll loop decides, not this call
        self.center.revoked = False
        self.center.stop()
        self.assertEqual(self.edge.panel_call('automation-state', {}), ('offline', None))
        self.edge.forget()
        self.assertEqual(self.edge.panel_call('automation-state', {}), ('unpaired', None))

    def test_a_slow_center_is_a_timeout_and_the_sessions_are_its_own(self):
        gate = threading.Event()
        self.addCleanup(gate.set)
        self.center.panel_answers['automation-act'] = lambda body: (gate.wait(5), (200, {'ok': True}))[1]
        self.assertEqual(self.edge.panel_call('automation-act', {'id': 'x', 'action': 'approve'}, timeout=(1.0, 0.3)), ('timeout', None))
        gate.set()
        self.assertIsNot(self.edge.panel_session, self.edge.session)
        self.assertGreaterEqual(center_module.PANEL_ACT_TIMEOUT[1], 60)  # approve, undo and delete wait on this home's jobs (about a minute)

    def test_the_heartbeat_says_the_option(self):
        env = mock.patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        for value, said in ((None, 'off'), ('on', 'on'), ('ON', 'on'), ('', 'off'), ('off', 'off'), ('yes', 'off')):
            if value is None:
                os.environ.pop('IQ_AUTOMATIONS_PANEL', None)
            else:
                os.environ['IQ_AUTOMATIONS_PANEL'] = value
            self.edge.heartbeat()
            self.assertEqual(self.center.heartbeats[-1]['automations_panel'], said, value)


class FamilyPlaceTests(PairedCase):
    """0.4.1 (lote WC2): the two calls of the tab's "WhatsApp age em": one try each, any failure is None / a code, a malformed answer is never
    used, and a 401 here does not make the add-on forget its credential (the poll loop decides that)."""
    ANA = {'id': 'm-ana', 'name': 'Ana Teste', 'current': 'h-1', 'places': [{'id': 'h-1', 'name': 'Casa Azul'}, {'id': 'h-2', 'name': 'Casa da Praia'}]}

    def setUp(self):
        super().setUp()
        self.center.family = [json.loads(json.dumps(self.ANA))]

    def test_the_read_and_the_set(self):
        self.assertEqual(self.edge.family_places(), [self.ANA])
        self.assertEqual(self.center.log[-1], ('POST', 'family-places', {}))
        self.assertEqual(self.edge.family_set('m-ana', 'h-2'), ('', {'id': 'h-2', 'name': 'Casa da Praia'}))
        self.assertEqual(self.center.log[-1], ('POST', 'family-place-set', {'member_id': 'm-ana', 'place': 'h-2'}))
        self.assertEqual(self.edge.family_places()[0]['current'], 'h-2')
        self.assertEqual(self.edge.family_places(), self.edge.family_places())  # a read changes nothing
        self.assertEqual([s['place'] for s in self.center.family_sets], ['h-2'])

    def test_the_center_refusals_come_back_as_their_code(self):
        self.assertEqual(self.edge.family_set('nobody', 'h-2'), ('member', None))
        self.assertEqual(self.edge.family_set('m-ana', 'nowhere'), ('place', None))
        self.center.family_set_fail = (422, {'error': 'invalid', 'message': 'x'})
        self.assertEqual(self.edge.family_set('m-ana', 'h-2'), ('invalid', None))
        for failure in ((422, {'error': 'something else'}), (422, None), (500, {'error': 'server'}), (404, {'error': 'route'}),
                        (200, {'ok': True}), (200, {'ok': True, 'current': {'id': 5, 'name': 'x'}}), (200, {'ok': False, 'current': {'id': 'h-2', 'name': 'x'}})):
            self.center.family_set_fail = failure
            self.assertEqual(self.edge.family_set('m-ana', 'h-2'), ('unknown', None), failure)
        self.assertEqual(self.center.family[0]['current'], 'h-1')  # nothing changed in all of it

    def test_a_failure_or_a_malformed_answer_is_none_and_never_half_used(self):
        bad_places = [[{'id': 'h-1', 'name': 'A'}, {'id': 'h-2'}], [{'id': 'h-1', 'name': 'A'}, 'h-2'], [], 'x', None]
        for places in bad_places:
            self.center.family = [dict(self.ANA), dict(self.ANA, id='m-bad', places=places)]
            self.assertIsNone(self.edge.family_places(), places)  # one bad member and the whole answer is not used
        self.center.family = [dict(self.ANA, current='h-9')]
        self.assertIsNone(self.edge.family_places())  # the current place must be one of his places
        for member in (dict(self.ANA, id=''), dict(self.ANA, name=' '), dict(self.ANA, id=5), 'x', None):
            self.center.family = [member]
            self.assertIsNone(self.edge.family_places(), member)
        self.center.family = [dict(self.ANA, places=self.ANA['places'][:1], current='h-1')]
        self.assertEqual(len(self.edge.family_places()[0]['places']), 1)  # read as it is; the tab never offers a choice of one
        self.center.family = [dict(self.ANA, id=f'm-{n}') for n in range(center_module.MAX_FAMILY + 1)]
        self.assertIsNone(self.edge.family_places())
        for failure in ((500, {'error': 'server'}), (200, {'members': {}}), (200, {}), (200, None)):
            self.center.family = [dict(self.ANA)]
            self.center.family_read_fail = failure
            self.assertIsNone(self.edge.family_places(), failure)
        self.center.family_read_fail = None
        self.center.family = None  # an older center: 404 `route`
        self.assertIsNone(self.edge.family_places())
        self.assertEqual(self.edge.family_set('m-ana', 'h-2'), ('unknown', None))

    def test_no_center_not_paired_and_a_401_never_forgets_the_credential(self):
        self.center.revoked = True  # the center no longer knows the credential: 401
        self.assertIsNone(self.edge.family_places())
        self.assertEqual(self.edge.family_set('m-ana', 'h-2'), ('offline', None))
        self.assertTrue(self.edge.paired())
        self.center.revoked = False
        self.center.stop()
        self.assertIsNone(self.edge.family_places())
        self.assertEqual(self.edge.family_set('m-ana', 'h-2'), ('offline', None))
        self.edge.forget('unpaired')
        self.center.log.clear()
        self.assertIsNone(self.edge.family_places())
        self.assertEqual(self.edge.family_set('m-ana', 'h-2'), ('offline', None))
        self.assertEqual(self.center.log, [])  # not paired: nothing is sent

    def test_nothing_of_it_goes_to_the_log(self):
        with self.assertLogs('iq_edge', level='INFO') as logs:
            center_module.logger.info('marker')
            self.edge.family_places()
            self.edge.family_set('m-ana', 'h-2')
        self.assertFalse(any('Ana' in line or 'm-ana' in line or 'Praia' in line for line in logs.output))


class LifeTests(PairedCase):
    def test_the_clients_bom_dia_goes_to_the_center_now_or_later(self):
        prefs.save_local(self.prefs(), {'id': 'u1', 'name': 'Franco'})
        self.assertEqual(self.edge.send_prefs(self.prefs(), {'id': 'u1', 'name': 'Franco'}), 8)
        self.assertEqual(self.center.prefs[0]['user'], {'id': 'u1', 'name': 'Franco'})
        self.center.stop()  # no center: kept here, sent by the loop when it is back
        self.assertIsNone(self.edge.send_prefs(self.prefs(), {}))
        self.assertTrue(prefs.pending())

    def test_rotation_every_30_days(self):
        self.assertFalse(self.edge.rotate_if_due())
        data = self.edge.credential()
        from iq_edge import settings
        settings.write_json(self.edge.path(), dict(data, rotated_at='2020-01-01T00:00:00+00:00'))
        self.assertTrue(self.edge.rotate_if_due())
        self.assertEqual(self.edge.credential()['credential'], 'R' * 43)
        self.edge.last_heartbeat = self.edge.clock()
        self.assertEqual(self.edge.step(), 0.0)  # the new credential works

    def test_revoked_forgets_the_credential(self):
        self.center.revoked = True
        self.edge.last_heartbeat = self.edge.clock()
        self.assertEqual(self.edge.step(), 5)
        self.assertFalse(self.edge.paired())
        self.assertEqual(self.edge.public()['problem'], 'revoked')

    def test_unpair_from_the_tab(self):
        self.assertTrue(self.edge.unpair({'name': 'Franco'}))
        self.assertEqual(self.center.log[-1], ('POST', 'unpair', {'user': {'name': 'Franco'}}))
        self.assertFalse(self.edge.paired())

    def test_backoff_without_the_center(self):
        self.center.stop()
        self.edge.last_heartbeat = self.edge.clock()
        self.assertEqual([self.edge.step() for _ in range(8)], [1, 2, 4, 8, 15, 30, 60, 60])
        self.assertTrue(self.edge.paired())  # no contact is not a revocation
        self.assertEqual(self.edge.public()['problem'], 'offline')

    def test_nothing_secret_in_the_log(self):
        with self.assertLogs('iq_edge', level='INFO') as logs:
            center_module.logger.info('marker')
            self.edge.unpair({})
            self.edge.pair('000000')
        self.assertFalse(any('C' * 43 in line or '000000' in line or '123456' in line for line in logs.output))


if __name__ == '__main__':
    unittest.main()
