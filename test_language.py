"""Check language defaults, UI labels and instruction budgets offline."""
import html
import json
import os
from pathlib import Path
import re
import unittest
from unittest.mock import patch

import sky
from scripts import language


ROOT = Path(__file__).resolve().parent


class TestLanguage(unittest.TestCase):
    @patch.dict(os.environ, {'SKYDIVE_WORKER_LANG': ''})
    @patch('scripts.language.subprocess.run')
    def test_first_install_and_upgrades(self, run):
        self.assertEqual(language.desk_language('zh'), 'zh')
        self.assertEqual(language.desk_language('en'), 'en')
        run.assert_not_called()
        for first, expected in [('zh-Hans', 'zh'), ('en-US', 'en'), ('fr', 'en')]:
            run.return_value.stdout = f'(\n "{first}", "zh-Hant"\n)'
            self.assertEqual(language.desk_language(None), expected)
        run.side_effect = OSError()
        self.assertEqual(language.desk_language(None), 'zh')

    @patch.dict(os.environ, {'SKYDIVE_WORKER_LANG': 'zh'})
    def test_explicit_language(self):
        self.assertEqual(language.desk_language('en'), 'zh')
        os.environ['SKYDIVE_WORKER_LANG'] = 'other'
        with self.assertRaises(ValueError):
            language.desk_language(None)

    def test_translation_coverage(self):
        catalog = json.loads((ROOT / 'desk.en.json').read_text())
        template, script = (ROOT / 'desk.html').read_text().split('<script>')
        labels = re.findall(r"uiText\('([^']+)'\)", script)
        labels += re.findall(r'>([^<>\n]+)<', template.split('</style>')[1])
        labels += re.findall(r'(?:aria-label|placeholder)="([^"]+)"', template)
        labels += re.findall(r'localized\("([^"]+)"\)', (ROOT / 'Desk.swift').read_text())
        labels += re.findall(r"raise Feedback\('([^']+)'", (ROOT / 'workbench.py').read_text())
        labels += re.findall(r"raise Invalid\('([^']+)'", (ROOT / 'schedules.py').read_text())
        for value in labels:
            if re.search('[一-龥]', value):
                self.assertTrue(catalog.get(html.unescape(value)), value)

    def test_memory_tab_matches_english_instructions(self):
        catalog = json.loads((ROOT / 'desk.en.json').read_text())
        label = catalog['自进化记忆']
        self.assertEqual(label, 'Self-Evolving Memory')
        self.assertIn(label, (ROOT / 'WORK_RULES.en.md').read_text())

    def test_both_rule_templates_fit(self):
        for name in ('WORK_RULES.md', 'WORK_RULES.en.md'):
            rules = (ROOT / name).read_text().strip()
            self.assertIn(sky.NOTICE, rules)
            self.assertLessEqual(len(rules), 4000)
            sky.combine(rules, '', '')
