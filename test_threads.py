"""Offline coverage for Feishu threads flattened into an existing group chat."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import bot
from test_bridge import event
import transport as fs
from workbench import Desk


def row(i, **extra):
    base = dict(chat_id='oc_a', message_id=f'om_{i}', thread_id='omt_a',
                thread_message_position=i-1, msg_type='text', create_time=str(100+i),
                sender=dict(id='ou_owner', name='Alex', sender_type='user'),
                body=dict(content=json.dumps(dict(text=f'line {i}'))))
    if i:
        base.update(root_id='om_0', parent_id='om_0')
    return dict(base, **extra)


def incoming(i, **extra):
    return event(**dict(dict(chat_type='group',message_id=f'om_{i}',thread_id='omt_a',
                             create_time=str(100+i),root_id='om_0',reply_to='om_previous'),**extra))


class Threads(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.cfg = dict(app='cli_demo',bot='ou_bot',owner='ou_owner',name='Desk',
                        history=True,everyone=True)
        self.desk = Desk(self.cfg,Path(temp.name)/'test.sqlite')
        self.desk.receive(event(chat_type='group',message_id='om_earlier',create_time='50'))
        for name in ['verify','get','invoke','recalled','reply']:
            p = patch.object(fs,name)
            setattr(self,name,p.start())
            self.addCleanup(p.stop)
        self.recalled.return_value = set()
        self.root = row(0,parent_id='om_earlier',root_id='om_earlier')

    def items(self):
        return {r['mid']:r for r in self.desk.snapshot('oc_a',500)['messages']}

    def test_history_paginates_in_chat_without_promoting_old_mentions(self):
        page = dict(items=[self.root],has_more=True,page_token='chat')
        self.get.side_effect = [page,dict(items=[self.root,row(1)],has_more=True,page_token='thread'),
                                dict(items=[row(1),row(2,mentions=[dict(id='ou_bot')])]),
                                dict(items=[])]
        self.desk.history('oc_a')
        messages = self.items()
        self.assertEqual(list(messages),['om_earlier','om_0','om_1','om_2'])
        self.assertEqual(messages['om_0']['parent'],'om_earlier')
        for mid in ['om_1','om_2']:
            self.assertEqual(messages[mid]['parent'],'om_0')
            self.assertEqual(messages[mid]['quoted'],'line 0')
            self.assertFalse(messages[mid]['canreply'])
        self.assertFalse(self.desk.wake.is_set())
        self.assertEqual(self.desk.history('oc_a','om_0'),3)
        self.desk.history('oc_a')
        self.assertEqual([c.kwargs['container_id_type'] for c in self.get.call_args_list],
                         ['chat','thread','thread','chat'])
        self.assertEqual(self.get.call_args_list[2].kwargs['page_token'],'thread')
        self.assertEqual(self.get.call_args_list[3].kwargs['page_token'],'chat')

    def test_live_request_has_context_before_wake_and_replies_to_original_id(self):
        job = incoming(2,mentions=[dict(id='ou_bot')])
        self.desk.receive(job)
        self.assertEqual(self.items()['om_2']['parent'],'om_0')
        self.get.return_value = dict(items=[self.root,row(1),row(2)])
        with patch('sky.synced',return_value=True), patch('sky.prepare'), \
                patch('sky.notify',side_effect=lambda:self.assertIn('om_1',self.items())) as notify:
            self.assertTrue(bot.remind(self.desk,Mock()))
            self.assertFalse(bot.remind(self.desk,Mock()))
            notify.assert_called_once_with()
        self.assertFalse(self.desk.receive(job))
        self.reply.return_value='om_out'
        self.desk.action(dict(op='send',mid='om_2',chat='oc_a',text='Done',kind='text',key='a'*32))
        self.reply.assert_called_once_with('om_2','a'*32,text='Done')
        self.desk.sync_thread('oc_a','omt_a',live=True)
        messages=self.items()
        self.assertEqual(messages['om_out']['parent'],'om_0')
        self.assertTrue(messages['om_2']['handled'])
        self.assertEqual(messages['om_2']['notice'],'sent')

    def test_poll_recovers_only_fresh_user_at_once(self):
        self.desk.started_ms = 101
        at = dict(mentions=[dict(id='cli_demo',id_type='app_id')])
        other = dict(id='cli_other',sender_type='app',name='Other bot')
        rows = [self.root,row(1,**at),row(2,**at),row(3,sender=other,**at),
                row(4,updated=True,**at),row(5),row(6,deleted=True,**at)]
        def fetch(path,**params):
            if path.endswith('/mget'):
                return dict(items=[])
            return dict(items=rows if params['container_id_type']=='thread' else [self.root])
        self.get.side_effect = fetch
        self.desk.poll_threads('oc_a')
        self.assertTrue(self.desk.wake.is_set())
        self.desk.wake.clear()
        self.desk.poll_threads('oc_a')
        self.assertFalse(self.desk.wake.is_set())
        self.assertFalse(self.desk.receive(incoming(2,mentions=[dict(id='ou_bot')])))
        messages=self.items()
        self.assertEqual([m for m in messages if messages[m]['canreply']],['om_2'])
        self.assertEqual(messages['om_6']['kind'],'recalled')
        self.assertEqual(messages['om_3']['author'],'Other bot')
        self.assertEqual(len(messages),8)

    def test_old_message_becomes_thread_without_push(self):
        self.get.side_effect=[dict(items=[]),dict(items=[row(0,message_id='om_earlier')]),
                              dict(items=[row(0,message_id='om_earlier'),row(1)])]
        self.desk.poll_threads('oc_a')
        self.assertEqual(self.items()['om_1']['parent'],'om_earlier')
        self.assertFalse(self.desk.wake.is_set())

    def test_clear_during_fetch_or_before_new_reply_never_revives_context(self):
        def delayed(*args,**kwargs):
            with patch('workbench.time.time',return_value=.102):
                self.desk.clear_history(self.desk.preview_clear()['token'])
            return dict(items=[self.root,row(1),row(2),row(3)])
        self.get.side_effect=delayed
        self.desk.sync_thread('oc_a','omt_a')
        self.assertFalse(self.items())
        self.get.side_effect=None
        self.get.return_value=dict(items=[self.root,row(1),row(2),row(3)])
        self.desk.sync_thread('oc_a','omt_a')
        self.assertEqual(list(self.items()),['om_3'])
        self.assertFalse(self.items()['om_3']['quoted'])
        self.assertFalse(self.items()['om_3']['parent'])

    def test_recall_cannot_be_reopened(self):
        self.desk.receive(incoming(2,mentions=[dict(id='ou_bot')]))
        for deleted in [True,False]:
            self.get.return_value=dict(items=[self.root,row(2,deleted=deleted)])
            self.desk.sync_thread('oc_a','omt_a')
        m=self.items()['om_2']
        self.assertEqual(m['kind'],'recalled')
        self.assertFalse(m['notice'] or m['canreply'])

    def test_incomplete_cross_chat_or_wrong_thread_does_not_merge(self):
        for bad in [dict(chat_id='oc_b'),dict(thread_id='omt_foreign')]:
            self.get.return_value=dict(items=[self.root,row(1,**bad)])
            with self.assertRaises(ValueError):
                self.desk.sync_thread('oc_a','omt_a')
        self.get.return_value=dict(items=[self.root],has_more=True,page_token='same')
        with self.assertRaises(ValueError):
            self.desk.sync_thread('oc_a','omt_a')
        self.assertEqual(list(self.items()),['om_earlier'])

    def test_history_first_live_second_attachments_and_identity(self):
        self.get.return_value=dict(items=[self.root,row(1,msg_type='file',
            body=dict(content='{"file_key":"file_demo","file_name":"brief.pdf"}'),
            sender=dict(id='ou_maya',sender_type='user'))])
        self.invoke.return_value=dict(data=dict(chat_id='oc_a',users=[dict(name='Maya',member_id='ou_maya')]))
        self.desk.sync_thread('oc_a','omt_a')
        self.assertTrue(self.desk.receive(incoming(1,mentions=[dict(id='ou_bot')])))
        m=self.items()['om_1']
        self.assertTrue(m['media'] and m['canreply'])
        self.assertEqual((m['text'],m['quoted'],m['author']),('brief.pdf','line 0','Maya'))

    def test_no_background_history_without_scope_or_group(self):
        self.cfg['history']=False
        self.desk.sync_thread('oc_a','omt_a')
        self.desk.poll_threads('oc_a')
        self.cfg.update(history=True,everyone=False)
        self.desk.poll_threads('oc_a')
        self.desk.sync_thread('oc_unknown','omt_a')
        self.get.assert_not_called()
