"""The add-on's package as the Supervisor reads it: config.yaml (the same version as the code, ingress on 8099, Core API only, the
voice router's port 8098 not published on the host, amd64 + aarch64, the options), the Dockerfile (a fixed base image tag, no build.yaml), repository.yaml and the files a person sees. 0.2.6: the media folder is
mapped (read and write) for the audio of the last Bom dia."""
import os
import re
import unittest
from pathlib import Path
from unittest import mock

import yaml

import iq_edge
from iq_edge import settings
from tests.fakes import EdgeCase

ADDON = Path(__file__).resolve().parents[2]
REPO = ADDON.parent


class PackageTests(unittest.TestCase):
    def test_config_yaml(self):
        config = yaml.safe_load((ADDON / 'config.yaml').read_text(encoding='utf-8'))
        self.assertEqual(config['version'], iq_edge.__version__)
        self.assertEqual((config['name'], config['slug'], sorted(config['arch'])), ('IQ Edge', 'iq_edge', ['aarch64', 'amd64']))
        self.assertEqual((config['init'], config['ingress'], config['ingress_port'], config['panel_title'], config['panel_admin']),
                         (False, True, 8099, 'IQ', False))
        self.assertTrue(config['homeassistant_api'])
        for key in ('hassio_api', 'host_network', 'privileged', 'full_access', 'docker_api'):
            self.assertNotIn(key, config)  # nothing more than the Core API
        # 0.2.6: only Home Assistant's media folder is mapped (the last Bom dia's audio, in iq-edge/), read and write, nothing else
        self.assertEqual(config['map'], ['media:rw'])
        self.assertEqual(settings.media_dir().as_posix(), '/media')
        # 0.2.5: the voice router's port for Home Assistant Core, on the internal network; null = NOT published on the host by default
        self.assertEqual(config['ports'], {'8098/tcp': None})
        self.assertEqual(settings.voice_port(), 8098)
        self.assertEqual(config['options'], {'center_url': 'https://business.iqautom8.com', 'pairing_code': ''})
        # lote A5: the Bom dia's options are all optional (out of `options`, so they stay unset until someone fills them in)
        self.assertEqual(set(config['schema']), {'center_url', 'pairing_code'} | set(settings.BRIEFING_OPTIONS) | set(settings.VOICE_OPTIONS)
                         | set(settings.PANEL_OPTIONS))
        for key in settings.VOICE_OPTIONS:  # 0.2.5: optional, and out of `options`: empty = what the add-on did before
            self.assertNotIn(key, config['options'])
        self.assertEqual(config['schema']['voice_route'], 'list(' + '|'.join(settings.VOICE_MODES) + ')?')
        agent = re.fullmatch(r'match\((.*)\)\?', config['schema']['voice_agent']).group(1)
        self.assertEqual(re.compile(agent).pattern, '^conversation\\.[a-z0-9_]+$')
        self.assertTrue(re.match(agent, 'conversation.iq_assistant'))
        for wrong in ('light.sala', 'conversation.', 'conversation.A', 'conversation.a b', 'xconversation.a'):
            self.assertIsNone(re.match(agent, wrong), wrong)
            self.assertIsNone(settings.VOICE_AGENT.fullmatch(wrong), wrong)  # the code reads exactly what the schema lets in
        self.assertEqual(config['schema']['greet_names'], 'bool?')  # 0.2.2: a switch; 0.2.3: unset = off (no names)
        for key in settings.DAY_OPTIONS:  # 0.2.4: an optional list of weekday names (a one-element YAML list is the Supervisor's list form)
            self.assertEqual(config['schema'][key], ['list(' + '|'.join(settings.WEEKDAYS) + ')?'], key)
            self.assertNotIn(key, config['options'])
        for key, kind in config['schema'].items():
            if key in settings.DAY_OPTIONS:
                continue
            if key != 'center_url':
                self.assertTrue(kind.endswith('?'), key)
            match = re.fullmatch(r'match\((.*)\)\??', kind)
            if match:
                re.compile(match.group(1))
        self.assertTrue(re.fullmatch(config['schema']['prepare_at'][6:-2], '06:00'))
        self.assertIsNone(re.fullmatch(config['schema']['prepare_at'][6:-2], '24:00'))
        self.assertTrue(re.match(config['schema']['satellite'][6:-2], 'assist_satellite.cozinha'))
        for name in ('en', 'pt-BR'):
            translations = yaml.safe_load((ADDON / 'translations' / f'{name}.yaml').read_text(encoding='utf-8'))['configuration']
            self.assertEqual(set(translations), set(config['schema']), name)
            self.assertTrue(all(item.get('name') and item.get('description') for item in translations.values()), name)
            network = yaml.safe_load((ADDON / 'translations' / f'{name}.yaml').read_text(encoding='utf-8'))['network']
            self.assertEqual(set(network), set(config['ports']), name)  # the port's description, in both languages
            self.assertTrue(all(isinstance(text, str) and text for text in network.values()), name)

    def test_the_agent_by_address_options(self):
        """0.2.5 (lote J1b): voice_agent_url, voice_agent_user and voice_agent_password are optional (out of `options`), have the schema types
        the Supervisor reads, sit in the options-to-environment map, in both translations and in the docs; no new version number."""
        config = yaml.safe_load((ADDON / 'config.yaml').read_text(encoding='utf-8'))
        self.assertEqual(config['version'], iq_edge.__version__)
        self.assertEqual(config['schema']['voice_agent_url'], 'url?')
        self.assertEqual(config['schema']['voice_agent_user'], 'str(0,200)?')
        self.assertEqual(config['schema']['voice_agent_password'], 'password?')  # the Supervisor hides it in the options form
        env = {'voice_agent_url': 'IQ_VOICE_AGENT_URL', 'voice_agent_user': 'IQ_VOICE_AGENT_USER', 'voice_agent_password': 'IQ_VOICE_AGENT_PASSWORD'}
        for option, variable in env.items():
            self.assertEqual(settings.VOICE_OPTIONS[option], variable)
            self.assertNotIn(option, config['options'])
        self.assertEqual(config['ports'], {'8098/tcp': None})  # still not published on the host
        for name, speaking in (('en', 'who is speaking'), ('pt-BR', 'quem está falando')):
            translations = yaml.safe_load((ADDON / 'translations' / f'{name}.yaml').read_text(encoding='utf-8'))['configuration']
            for option in ('voice_agent', 'voice_agent_url', 'voice_agent_user', 'voice_agent_password'):
                self.assertTrue(translations[option]['name'] and translations[option]['description'], (name, option))
            # the address keeps who is speaking and the device; the entity does not: both descriptions say it
            self.assertIn(speaking, translations['voice_agent_url']['description'], name)
            self.assertIn(speaking, translations['voice_agent']['description'], name)
            self.assertIn('voice_agent', translations['voice_route']['description'], name)  # the mode works only with an agent set
        docs = (ADDON / 'DOCS.md').read_text(encoding='utf-8')
        changelog = (ADDON / 'CHANGELOG.md').read_text(encoding='utf-8')
        entry = changelog[changelog.index('## 0.2.5'):changelog.index('## 0.2.4')]
        self.assertEqual(changelog.count('## 0.2.5'), 1)
        self.assertEqual(re.findall(r'^## (\d+\.\d+\.\d+)$', changelog, re.M)[:5], ['0.5.1', '0.5.0', '0.4.1', '0.4.0', '0.3.0'])  # 0.3.0 (the brain), 0.4.0 (the family's WhatsApp), 0.4.1 (its place), 0.5.0 (the dashboard's automations) and 0.5.1 (it changes an existing automation) on top
        for option in ('voice_agent', 'voice_route', *env):
            self.assertIn(f'`{option}`', docs, option)
            self.assertIn(f'`{option}`', entry, option)
        steps = ' '.join(docs[docs.index('### Casa que já usa a integração'):docs.index('### Casa cujo assistente é uma entidade')].split())
        for text in ('Mantenha a entrada antiga', '`voice_agent_url`, `voice_agent_user` e `voice_agent_password`', 'Reinicie o add-on',
                     'Mostrar a senha', 'entrada **nova**', 'Assistentes de voz', 'escolha de novo o agente antigo', 'depende de "este cômodo"'):
            self.assertIn(text, steps, text)  # the owner's steps, and the known limit of the local path
        self.assertIn('o roteador está desligado', ' '.join(docs.split()))

    def test_the_chat_agent_option(self):
        """0.2.7: voice_chat_agent is optional (out of `options`), takes exactly what voice_agent takes, is read from IQ_VOICE_CHAT_AGENT,
        has a name and a description in both languages that say it must not control the house, and is in the docs and the changelog."""
        config = yaml.safe_load((ADDON / 'config.yaml').read_text(encoding='utf-8'))
        self.assertEqual(config['version'], '0.5.1')  # (0.2.7 when this option came; 0.3.0 since the brain, lote V1b; 0.4.0 since WC1b; 0.4.1 since WC2; 0.5.0 since AU3; 0.5.1 since AU6)
        self.assertEqual(iq_edge.__version__, '0.5.1')
        self.assertEqual(config['schema']['voice_chat_agent'], config['schema']['voice_agent'])  # the same shape: conversation.<name>?
        self.assertNotIn('voice_chat_agent', config['options'])
        self.assertEqual(settings.VOICE_OPTIONS['voice_chat_agent'], 'IQ_VOICE_CHAT_AGENT')
        chat = re.fullmatch(r'match\((.*)\)\?', config['schema']['voice_chat_agent']).group(1)
        self.assertTrue(re.match(chat, 'conversation.iq_conversa'))
        for wrong in ('light.sala', 'conversation.', 'conversation.A', 'conversation.a b', 'xconversation.a', 'Conversation.a'):
            self.assertIsNone(re.match(chat, wrong), wrong)  # an invalid value is refused by the schema
        for name, control in (('en', 'control the house'), ('pt-BR', 'controlar a casa')):
            translations = yaml.safe_load((ADDON / 'translations' / f'{name}.yaml').read_text(encoding='utf-8'))['configuration']
            self.assertTrue(translations['voice_chat_agent']['name'], name)
            self.assertIn(control, translations['voice_chat_agent']['description'], name)
        docs = (ADDON / 'DOCS.md').read_text(encoding='utf-8')
        changelog = (ADDON / 'CHANGELOG.md').read_text(encoding='utf-8')
        self.assertIn('`voice_chat_agent`', docs)
        self.assertIn('não deve ter controle da casa', docs)
        self.assertIn('Conversa e perguntas gerais', docs)
        self.assertIn('`voice_chat_agent`', changelog[changelog.index('## 0.2.7'):changelog.index('## 0.2.6')])

    def test_the_brain_options(self):
        """0.3.0 (lote V1b): voice_brain (off|on, optional: empty = off) and voice_city are out of `options`, read from IQ_VOICE_BRAIN and
        IQ_VOICE_CITY, have both translations (the brain's says plainly that it can act in the home and needs the center's switch), and
        the docs, the changelog and the README say the promise changed only with the option on."""
        config = yaml.safe_load((ADDON / 'config.yaml').read_text(encoding='utf-8'))
        self.assertEqual((config['version'], iq_edge.__version__), ('0.5.1', '0.5.1'))
        self.assertEqual(config['schema']['voice_brain'], 'list(' + '|'.join(settings.BRAIN_MODES) + ')?')
        self.assertEqual(settings.BRAIN_MODES, ('off', 'on'))
        self.assertEqual(config['schema']['voice_city'], 'str(0,80)?')
        for option, variable in (('voice_brain', 'IQ_VOICE_BRAIN'), ('voice_city', 'IQ_VOICE_CITY')):
            self.assertEqual(settings.VOICE_OPTIONS[option], variable)
            self.assertNotIn(option, config['options'])
        self.assertEqual(config['ports'], {'8098/tcp': None})  # still not published on the host
        for name, acts, switch in (('en', 'CAN ACT IN THE HOME', 'switch'), ('pt-BR', 'PODE AGIR NA CASA', 'chave')):
            translations = yaml.safe_load((ADDON / 'translations' / f'{name}.yaml').read_text(encoding='utf-8'))['configuration']
            self.assertIn(acts, translations['voice_brain']['description'], name)
            self.assertIn(switch, translations['voice_brain']['description'], name)
            self.assertTrue(translations['voice_city']['name'] and translations['voice_city']['description'], name)
        docs = ' '.join((ADDON / 'DOCS.md').read_text(encoding='utf-8').split())
        changelog = (ADDON / 'CHANGELOG.md').read_text(encoding='utf-8')
        entry = ' '.join(changelog[changelog.index('## 0.3.0'):changelog.index('## 0.2.7')].split())
        for text in (docs, entry):
            for option in ('`voice_brain`', '`voice_city`'):
                self.assertIn(option, text)
            self.assertIn('lista fechada', text)
            self.assertIn('Com a opção desligada, nada mudou', text)
            self.assertIn('ainda não pode agir', text)  # the jobs channel
        self.assertIn('pode agir na casa', ' '.join((REPO / 'README.md').read_text(encoding='utf-8').split()))

    def test_the_whatsapp_option(self):
        """0.4.0 (lote WC1b): whatsapp_brain (off|on|direct, optional: empty = off) is out of `options`, read from IQ_WHATSAPP_BRAIN, has both
        translations (they say plainly the home can act and that gate and lock need direct), and the docs, the changelog and the README
        say the text never comes to the home and that with the option off nothing changed."""
        config = yaml.safe_load((ADDON / 'config.yaml').read_text(encoding='utf-8'))
        self.assertEqual(config['schema']['whatsapp_brain'], 'list(' + '|'.join(settings.WHATSAPP_MODES) + ')?')
        self.assertEqual(settings.WHATSAPP_MODES, ('off', 'on', 'direct'))
        self.assertEqual(settings.VOICE_OPTIONS['whatsapp_brain'], 'IQ_WHATSAPP_BRAIN')
        self.assertNotIn('whatsapp_brain', config['options'])
        for name, acts, direct in (('en', 'CAN MAKE THE HOME ACT', 'With direct'), ('pt-BR', 'PODE FAZER A CASA AGIR', 'Com direct')):
            translations = yaml.safe_load((ADDON / 'translations' / f'{name}.yaml').read_text(encoding='utf-8'))['configuration']
            self.assertIn(acts, translations['whatsapp_brain']['description'], name)
            self.assertIn(direct, translations['whatsapp_brain']['description'], name)
        docs = ' '.join((ADDON / 'DOCS.md').read_text(encoding='utf-8').split())
        changelog = (ADDON / 'CHANGELOG.md').read_text(encoding='utf-8')
        entry = ' '.join(changelog[changelog.index('## 0.4.0'):changelog.index('## 0.3.0')].split())
        for text in (docs, entry):
            self.assertIn('`whatsapp_brain`', text)
            self.assertIn('`text_turn`', text)
            self.assertIn('nunca o texto', text)
            self.assertIn('ainda não pode agir', text)
        self.assertIn('Com a opção vazia ou `off`, nada mudou', docs)
        self.assertIn('## WhatsApp da família (`whatsapp_brain`, 0.4.0)', (ADDON / 'DOCS.md').read_text(encoding='utf-8'))
        self.assertIn('`whatsapp_brain`', (REPO / 'README.md').read_text(encoding='utf-8'))
        with mock.patch.dict(os.environ):
            for value, mode in ((None, 'off'), ('', 'off'), ('off', 'off'), ('ON', 'on'), (' direct ', 'direct'), ('sim', 'off')):
                if value is None:
                    os.environ.pop('IQ_WHATSAPP_BRAIN', None)
                else:
                    os.environ['IQ_WHATSAPP_BRAIN'] = value
                self.assertEqual(settings.whatsapp_brain(), mode, value)

    def test_the_whatsapp_place_block_is_documented(self):
        """0.4.1 (lote WC2): no new option; the changelog, the docs and the README say the Estado page picks where the messages act, only for
        the member whose name is the signed-in user's, never another member, and that the center's answer for a failed save is a plain line."""
        config = yaml.safe_load((ADDON / 'config.yaml').read_text(encoding='utf-8'))
        self.assertNotIn('family', ' '.join(config['schema']))  # the block has no option of its own: whatsapp_brain decides
        docs = ' '.join((ADDON / 'DOCS.md').read_text(encoding='utf-8').split())
        changelog = (ADDON / 'CHANGELOG.md').read_text(encoding='utf-8')
        entry = ' '.join(changelog[changelog.index('## 0.4.1'):changelog.index('## 0.4.0')].split())
        for text in (docs, entry):
            self.assertIn('WhatsApp age em', text)
            self.assertIn('family-places', text)
            self.assertIn('Nunca lista outros membros', text)
        self.assertIn('nada é dado como salvo', entry)
        self.assertIn('**Sem opção nova**', entry)
        self.assertIn('### Em que casa a mensagem age (**WhatsApp age em**, 0.4.1)', (ADDON / 'DOCS.md').read_text(encoding='utf-8'))
        self.assertIn('WhatsApp age em', (REPO / 'README.md').read_text(encoding='utf-8'))

    def test_the_automations_panel_option(self):
        """0.5.0 (lote AU3): automations_panel (off|on, optional: empty = off) is out of `options`, read from IQ_AUTOMATIONS_PANEL, has both
        translations (only administrators; nothing changes in the home before approval; the center's switch too), and the docs, the
        changelog and the README say the bridge, the admin check, the calls and that with the option off nothing changed."""
        config = yaml.safe_load((ADDON / 'config.yaml').read_text(encoding='utf-8'))
        self.assertEqual((config['version'], iq_edge.__version__), ('0.5.1', '0.5.1'))
        self.assertEqual(config['schema']['automations_panel'], 'list(' + '|'.join(settings.PANEL_MODES) + ')?')
        self.assertEqual(settings.PANEL_MODES, ('off', 'on'))
        self.assertEqual(settings.PANEL_OPTIONS, {'automations_panel': 'IQ_AUTOMATIONS_PANEL'})
        self.assertNotIn('automations_panel', config['options'])
        self.assertNotIn('automations_panel', settings.VOICE_OPTIONS)  # it never turns the voice router on
        self.assertEqual(config['ports'], {'8098/tcp': None})  # no new port: the card comes through ingress
        for name, admin, nothing, switch in (('en', 'ADMINISTRATOR', 'NOTHING CHANGES IN THE HOME', 'switch'),
                                             ('pt-BR', 'ADMINISTRADOR', 'NADA MUDA NA CASA', 'chave')):
            translations = yaml.safe_load((ADDON / 'translations' / f'{name}.yaml').read_text(encoding='utf-8'))['configuration']
            for text in (admin, nothing, switch):
                self.assertIn(text, translations['automations_panel']['description'], name)
            self.assertTrue(translations['automations_panel']['name'], name)
        docs = ' '.join((ADDON / 'DOCS.md').read_text(encoding='utf-8').split())
        changelog = (ADDON / 'CHANGELOG.md').read_text(encoding='utf-8')
        entry = ' '.join(changelog[changelog.index('## 0.5.0'):changelog.index('## 0.4.1')].split())
        for text in (docs, entry):
            for needed in ('`automations_panel`', '/painel/v1', 'administrador', '`config/auth/list`', '`validate_config`', 'X-IQ-Csrf',
                           'automation-state', 'automation-draft-get', 'automation-act', 'automation-list', 'Com a opção vazia ou `off`, nada mudou'):
                self.assertIn(needed, text, needed)
        self.assertIn('## Automações pelo painel (`automations_panel`, 0.5.0)', (ADDON / 'DOCS.md').read_text(encoding='utf-8'))
        self.assertIn('`automations_panel`', (REPO / 'README.md').read_text(encoding='utf-8'))
        with mock.patch.dict(os.environ):
            for value, mode in ((None, 'off'), ('', 'off'), ('off', 'off'), ('ON', 'on'), (' on ', 'on'), ('sim', 'off'), ('direct', 'off')):
                if value is None:
                    os.environ.pop('IQ_AUTOMATIONS_PANEL', None)
                else:
                    os.environ['IQ_AUTOMATIONS_PANEL'] = value
                self.assertEqual(settings.automations_panel(), mode, value)

    def test_dockerfile_and_repository(self):
        dockerfile = (ADDON / 'Dockerfile').read_text(encoding='utf-8')
        self.assertRegex(dockerfile, r'ARG BUILD_FROM=ghcr\.io/home-assistant/base-python:\d+\.\d+-alpine\d+\.\d+\n')
        self.assertIn('FROM ${BUILD_FROM}', dockerfile)
        self.assertIn('CMD ["python3", "-m", "iq_edge"]', dockerfile)
        self.assertFalse((ADDON / 'build.yaml').exists())
        requirements = (ADDON / 'app' / 'requirements.txt').read_text(encoding='utf-8')
        self.assertEqual(sorted(re.findall(r'^([A-Za-z0-9_-]+)==', requirements, re.M)), ['PyYAML', 'requests'])
        repository = yaml.safe_load((REPO / 'repository.yaml').read_text(encoding='utf-8'))
        self.assertEqual(repository['name'], 'IQ Autom8')
        for name in ('DOCS.md', 'CHANGELOG.md', 'icon.png', 'logo.png', 'translations/en.yaml', 'translations/pt-BR.yaml'):
            self.assertTrue((ADDON / name).exists(), name)
        self.assertIn(f'## {iq_edge.__version__}', (ADDON / 'CHANGELOG.md').read_text(encoding='utf-8'))
        self.assertEqual((ADDON / 'icon.png').read_bytes()[:8], b'\x89PNG\r\n\x1a\n')



class BriefingOptionsTests(EdgeCase):
    """Lote A5: the Bom dia's options (config.yaml) become, at start, the IQ_BRIEFING_* variables that briefing.py reads."""

    def test_options_become_the_briefing_variables(self):
        env = mock.patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        for variable in settings.BRIEFING_OPTIONS.values():
            os.environ.pop(variable, None)
        settings.write_json(settings.data_dir() / 'options.json', {
            'center_url': 'https://business.iqautom8.com', 'pairing_code': '', 'weather_entity': 'weather.casa',
            'temp_sensor': 'sensor.fora', 'satellite': 'assist_satellite.cozinha', 'tts_voice': 'voz-pt', 'tts_voice_en': '',
            'speaker_delay': 3.5, 'speaker_wait': 12, 'speaker_busy': 'interrupt', 'card_seconds': 60, 'prepare_minutes': 45,
            'prepare_at': '05:45', 'greet_names': False, 'trash_organic_days': ['thursday', 'monday'],
            'trash_recycling_days': ['saturday']}, private=False)
        applied = settings.apply_briefing_options()
        self.assertEqual(set(applied), set(settings.BRIEFING_OPTIONS) - {'tts_voice_en'})  # an empty option sets nothing
        self.assertEqual((os.environ['IQ_BRIEFING_WEATHER_ENTITY'], os.environ['IQ_BRIEFING_TEMP_SENSOR'], os.environ['IQ_BRIEFING_CARD_SECONDS'],
                          os.environ['IQ_BRIEFING_PREPARE_MINUTES'], os.environ['IQ_BRIEFING_PREPARE_AT']),
                         ('weather.casa', 'sensor.fora', '60', '45', '05:45'))
        self.assertNotIn('IQ_BRIEFING_TTS_VOICE_EN', os.environ)
        self.assertEqual((os.environ['IQ_BRIEFING_TRASH_ORGANIC_DAYS'], os.environ['IQ_BRIEFING_TRASH_RECYCLING_DAYS']),
                         ('monday,thursday', 'saturday'))  # the Supervisor's list becomes the valid names, in week order
        self.assertEqual(os.environ['IQ_BRIEFING_GREET_NAMES'], 'False')  # the Supervisor's JSON false, as text
        from iq_edge import briefing, prefs, schedule
        self.assertFalse(briefing._nomes_ligados())
        prefs.save_local(self.prefs())
        cfg = briefing.speaker_config()
        self.assertEqual((cfg['atraso'], cfg['espera'], cfg['ocupado'], cfg['voz_pt'], cfg['voz_en'], cfg['satellite']),
                         (3.5, 12.0, 'interromper', 'voz-pt', 'voz-pt', 'assist_satellite.cozinha'))
        self.assertEqual((briefing.satellite(), schedule.prepare_minutes()), ('assist_satellite.cozinha', 45))

    def test_the_panel_option_becomes_its_variable(self):
        """0.5.0 (lote AU3): automations_panel `on` or `off` (any case, spaces ignored) becomes IQ_AUTOMATIONS_PANEL at start; empty, another
        value or no options file sets nothing (= off). Only the option's name is returned (for the log)."""
        env = mock.patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        for value, variable, mode in (('on', 'on', 'on'), (' ON ', 'on', 'on'), ('off', 'off', 'off'), ('', None, 'off'), ('sim', None, 'off'),
                                      (True, None, 'off'), (['on'], None, 'off'), (None, None, 'off')):
            os.environ.pop('IQ_AUTOMATIONS_PANEL', None)
            settings.write_json(settings.data_dir() / 'options.json', {'center_url': 'https://business.iqautom8.com', 'automations_panel': value},
                                private=False)
            applied = settings.apply_panel_options()
            self.assertEqual((os.environ.get('IQ_AUTOMATIONS_PANEL'), applied, settings.automations_panel()),
                             (variable, ['automations_panel'] if variable else [], mode), value)
            self.assertNotIn('IQ_AUTOMATIONS_PANEL', [settings.VOICE_OPTIONS.get(name) for name in settings.apply_voice_options()])
        os.environ.pop('IQ_AUTOMATIONS_PANEL', None)
        (settings.data_dir() / 'options.json').unlink()
        self.assertEqual((settings.apply_panel_options(), settings.automations_panel()), ([], 'off'))

    def test_greet_names_true_false_or_unset(self):
        """0.2.2: `greet_names` is a boolean: the Supervisor writes JSON true/false. 0.2.3: unset (or no options file) means off: no
        names (the company's default); `true` brings the names back."""
        env = mock.patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        from iq_edge import briefing
        for options, variable, on in (({'greet_names': False}, 'False', False), ({'greet_names': True}, 'True', True), ({}, None, False)):
            os.environ.pop('IQ_BRIEFING_GREET_NAMES', None)
            settings.write_json(settings.data_dir() / 'options.json', dict(options, center_url='https://business.iqautom8.com'), private=False)
            applied = settings.apply_briefing_options()
            self.assertEqual(os.environ.get('IQ_BRIEFING_GREET_NAMES'), variable, options)
            self.assertEqual('greet_names' in applied, variable is not None, options)
            self.assertEqual(briefing._nomes_ligados(), on, options)
        os.environ.pop('IQ_BRIEFING_GREET_NAMES', None)
        (settings.data_dir() / 'options.json').unlink()  # no options file at all
        self.assertEqual(settings.apply_briefing_options(), [])
        self.assertFalse(briefing._nomes_ligados())

    def test_weekday_options_list_string_or_invalid(self):
        """0.2.4: `trash_organic_days` and `trash_recycling_days` come from the Supervisor as a list; the variable is the valid names
        separated by commas (lower case, no repeats, week order). A plain string works too; other options still skip a list."""
        env = mock.patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        variable = 'IQ_BRIEFING_TRASH_ORGANIC_DAYS'
        cases = (
            (['tuesday', 'friday'], 'tuesday,friday'),
            (['Friday', ' TUESDAY ', 'friday', 'tuesday'], 'tuesday,friday'),  # case, spaces and repeats
            (['sunday', 'funday', 7, None, {'a': 1}], 'sunday'),  # only the seven names count
            ('tuesday, thursday', 'tuesday,thursday'),  # a plain string
            ('Thursday;monday saturday', 'monday,thursday,saturday'),
            ([], None), ('', None), (None, None), (['someday'], None), ('someday', None), (5, None), (True, None), ({'monday': 1}, None),
        )
        for value, expected in cases:
            os.environ.pop(variable, None)
            settings.write_json(settings.data_dir() / 'options.json', {'center_url': 'https://business.iqautom8.com',
                                'trash_organic_days': value}, private=False)
            applied = settings.apply_briefing_options()
            self.assertEqual(os.environ.get(variable), expected, value)  # nothing valid: nothing set
            self.assertEqual('trash_organic_days' in applied, expected is not None, value)
        self.assertNotIn('IQ_BRIEFING_TRASH_RECYCLING_DAYS', os.environ)
        settings.write_json(settings.data_dir() / 'options.json', {'center_url': 'https://business.iqautom8.com',
                            'weather_entity': ['weather.casa'], 'greet_names': ['true']}, private=False)
        os.environ.pop('IQ_BRIEFING_WEATHER_ENTITY', None)
        os.environ.pop('IQ_BRIEFING_GREET_NAMES', None)
        self.assertEqual(settings.apply_briefing_options(), [])  # a list in another option is still skipped
        self.assertEqual(settings.day_names('Monday, someday'), ('monday',))


if __name__ == '__main__':
    unittest.main()
