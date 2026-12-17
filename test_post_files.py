"""Rich posts from Feishu, with fictional resources only."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import bot
from test_bridge import event
from workbench import Desk, Feedback


def post():
    image = dict(tag='img', image_key='img_test')
    body = dict(content=[[image], [dict(tag='text', text='Review the documents')]],
                content_v2=[[image]],
                files=[dict(file_key=f'file_test_{i}', file_name=f'item {i}.pdf')
                       for i in range(30)])
    return dict(chat_id='oc_a', message_id='om_1', msg_type='post', create_time='100',
                sender=dict(id='ou_owner'), body=dict(content=json.dumps(body)))


@patch('transport.verify', return_value=None)
@patch('transport.get')
class TestPostFiles(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        cfg = dict(app='cli_demo', bot='ou_bot', owner='ou_owner', name='Test bot')
        self.desk = Desk(cfg, Path(tmp.name)/'messages.sqlite')
        self.desk.receive(event(message_type='post', content='[媒体]'))

    def messages(self):
        return self.desk.snapshot('oc_a', 50)['messages']

    def test_manifest_before_notification(self, get, verify):
        get.return_value = dict(items=[post()])
        observed = []
        with patch('transport.recalled',return_value=set()), patch('sky.synced', return_value=True), patch('sky.prepare'), \
             patch('sky.notify', side_effect=lambda: observed.extend(self.messages())):
            self.assertTrue(bot.remind(self.desk, Mock()))
        self.assertEqual(observed[0]['text'], 'Review the documents')
        files = observed[0]['attachments']
        self.assertEqual(len(files), 31)
        self.assertEqual([f['kind'] for f in files], ['image'] + ['file']*30)
        self.assertNotIn('file_test_', json.dumps(observed))
        self.assertEqual(self.messages()[0]['notice'], 'sent')

    def test_history_and_exact_download(self, get, verify):
        get.return_value = dict(items=[post()])
        self.desk.history('oc_a')
        item = self.messages()[0]
        self.assertEqual(item['notice'], 'pending')
        def download(args, cwd, timeout):
            self.assertEqual(args[args.index('--file-key')+1], 'file_test_29')
            self.assertEqual(args[args.index('--type')+1], 'file')
            (Path(cwd)/'received.bin').write_bytes(b'pdf')
        with patch('transport.invoke', side_effect=download) as invoke:
            ref = item['attachments'][-1]['ref']
            result = self.desk.action(dict(op='download', chat='oc_a', mid='om_1', ref=ref))
            self.assertEqual(result, dict(filename='item 29.pdf', data='cGRm'))
            for bad in (None, -1, 'file_test_0', 'missing'):
                with self.assertRaises(Feedback):
                    self.desk.download('oc_a', 'om_1', bad)
            with self.assertRaises(Feedback):
                self.desk.download('oc_b', 'om_1', ref)
            self.assertEqual(invoke.call_count, 1)

    def test_retry_for_legacy_post_and_wrong_chat(self, get, verify):
        get.return_value = dict(items=[dict(post(), chat_id='oc_foreign')])
        with self.assertRaises(Feedback):
            self.desk.load_post('oc_a', 'om_1')
        self.assertTrue(self.messages()[0]['needsPost'])
        get.return_value = dict(items=[post()])
        self.desk.action(dict(op='load_post', chat='oc_a', mid='om_1'))
        self.assertEqual(len(self.messages()[0]['attachments']), 31)
        self.assertFalse(self.messages()[0]['needsPost'])

    def test_cleared_post_cannot_resurface(self, get, verify):
        def clear(*args, **kwargs):
            self.desk.clear_history(self.desk.preview_clear()['token'])
            return dict(items=[post()])
        get.side_effect = clear
        self.desk.load_post('oc_a', 'om_1')
        self.assertEqual(self.messages(), [])
        with self.assertRaises(Feedback):
            self.desk.load_post('oc_a', 'om_1')
        get.assert_called_once()

    def test_plain_post_has_no_broken_placeholder(self, get, verify):
        raw = post()
        raw['body']['content'] = json.dumps(dict(content=[[dict(tag='text',text='Hello')]]))
        get.return_value = dict(items=[raw])
        self.desk.load_post('oc_a', 'om_1')
        item = self.messages()[0]
        self.assertEqual(item['text'], 'Hello')
        self.assertEqual(item['attachments'], [])
        self.assertFalse(item['needsPost'] or item['media'])
