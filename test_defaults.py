"""First install, upgrade and viewing the two original templates, entirely offline."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import bot
import sky
import transport
from workbench import Desk, Feedback


class TestDefaults(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.state = Path(tmp.name)
        self.active = self.state/'WORK_RULES.md'
        self.pending = self.state/'.rules-pending'
        self.source = sky.RULES
        proxy = patch('sky.RULES', self.active)
        proxy.start()
        self.addCleanup(proxy.stop)

    def install(self, language='zh'):
        with patch('sky.RULES', self.source):
            sky.install_defaults(self.state, language)

    @patch('sky.subprocess.run', return_value=Mock(returncode=0, stdout='verified'))
    def test_first_install_only_once(self, run):
        self.install('en')
        original = self.source.with_name('WORK_RULES.en.md').read_text().strip()
        self.assertEqual(sky.load_rules(), original)
        self.assertTrue(self.pending.exists())
        self.assertFalse(sky.synced())
        desk = Desk({}, self.state/'messages.sqlite')
        with patch.dict(transport.status, {}):
            bot.initialize_rules(desk)
            self.assertFalse(transport.status['initializing'])
        self.assertEqual(json.loads(run.call_args.kwargs['input']),
                         dict(mode='initialize', value=original, expected=''))
        self.assertTrue(sky.synced())
        self.assertFalse(self.pending.exists())
        self.install('zh')
        sky.initialize_rules('')
        run.assert_called_once()
        self.assertEqual(sky.initial_rules()['language'], 'en')
        self.assertEqual(sky.load_rules(), original)

    @patch('sky.subprocess.run', return_value=Mock(returncode=1, stdout='', stderr='conflict'))
    @patch('transport.log')
    def test_existing_native_content_needs_manual_sync(self, log, run):
        self.install()
        desk = Desk({}, self.state/'messages.sqlite')
        with patch.dict(transport.status, {}):
            bot.initialize_rules(desk)
            self.assertEqual(transport.status['initial_notice'], 'conflict')
            self.assertFalse(sky.synced())
            sky.initialize_rules('')
            run.assert_called_once()
            run.return_value = Mock(returncode=0, stdout='verified')
            desk.action(dict(op='save', value='Custom', memory='', revision=sky.preferences()['revision']))
            self.assertNotIn('initial_notice', transport.status)
            self.assertEqual(json.loads(run.call_args.kwargs['input'])['mode'], 'replace')
            self.assertTrue(sky.synced())

    @patch('sky.subprocess.run')
    def test_no_automatic_sync_after_local_edits(self, run):
        self.install()
        self.active.write_text('My custom instructions')
        sky.initialize_rules('')
        self.assertFalse(self.pending.exists())
        self.assertEqual(sky.load_rules(), 'My custom instructions')
        run.assert_not_called()

    @patch('sky.subprocess.run')
    def test_never_inject_legacy_memory(self, run):
        self.install()
        sky.initialize_rules('Existing notes')
        run.assert_not_called()

    @patch('sky.subprocess.run', return_value=Mock(returncode=0, stdout='verified'))
    def test_preview_is_read_only_and_keeps_first_installed_templates(self, run):
        self.install()
        desk = Desk({}, self.state/'messages.sqlite')
        desk.action(dict(op='save', value='Personal', memory='Project',
                         revision=sky.preferences()['revision']))
        self.assertFalse(self.pending.exists())
        desk.action(dict(op='save_evolution', body='Lesson', version=0))
        stored = self.active.read_bytes()
        run.reset_mock()
        initial = desk.action(dict(op='initial_rules'))
        self.assertEqual(initial['language'], 'zh')
        self.assertEqual(initial['templates']['zh'], self.source.read_text().strip())
        self.assertEqual(initial['templates']['en'], self.source.with_name('WORK_RULES.en.md').read_text().strip())
        # Simulate new templates being shipped and a different UI language on upgrade.
        with tempfile.TemporaryDirectory() as tmp:
            self.source = Path(tmp)/'WORK_RULES.md'
            self.source.write_text('New edition')
            self.source.with_name('WORK_RULES.en.md').write_text('Updated English')
            self.install('en')
        self.assertEqual(initial, desk.action(dict(op='initial_rules')))
        self.assertEqual(sky.preferences()['value'], 'Personal')
        self.assertTrue(sky.synced('Lesson'))
        self.assertEqual(stored, self.active.read_bytes())
        run.assert_not_called()
        # Only explicit edits and Save can change the active text.
        for original in initial['templates'].values():
            prefs = desk.action(dict(op='rules'))
            desk.action(dict(op='save', value=original, memory=prefs['memory'], revision=prefs['revision']))
            self.assertEqual(sky.preferences()['value'], original)
            self.assertEqual(sky.preferences()['memory'], 'Project')
            self.assertEqual(desk.action(dict(op='rules'))['evolution'], dict(body='Lesson',version=1))
            self.assertEqual(json.loads(run.call_args.kwargs['input'])['value'],
                             sky.combine(original, 'Project', 'Lesson'))

    def test_legacy_install_keeps_custom_rules(self):
        self.active.write_text('Custom rules')
        self.install('en')
        self.assertFalse(self.pending.exists())
        self.assertEqual(sky.load_rules(), 'Custom rules')
        self.assertNotIn('Custom rules', sky.initial_rules()['templates'].values())
        (self.state/'defaults/en.md').unlink()
        desk = Desk({}, self.state/'messages.sqlite')
        with self.assertRaisesRegex(Feedback,'初始指令'):
            desk.action(dict(op='initial_rules'))
        self.assertEqual(desk.action(dict(op='rules'))['value'], 'Custom rules')
