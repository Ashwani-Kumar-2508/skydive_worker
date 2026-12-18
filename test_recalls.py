"""Recalled Feishu messages never turn into new requests or reply targets."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import bot
import transport as fs
from test_bridge import event
from workbench import Desk, Feedback


class RecallTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/'db.sqlite'
        self.cfg = dict(app='cli_test',name='Desk',owner='ou_owner',bot='ou_bot',history=True)
        self.desk = Desk(self.cfg,self.path)
        self.request = dict(op='send',chat='oc_a',mid='om_1',key='c'*32,kind='text',text='Reply')
        self.gone = dict(message_id='om_1',chat_id='oc_a',deleted=True)
        for name in ('verify','invoke','reply'):
            mock = patch('transport.'+name)
            setattr(self,name,mock.start())
            self.addCleanup(mock.stop)
        self.invoke.return_value = dict(data=dict(items=[self.gone]))

    def assert_closed(self):
        s = self.desk.snapshot('oc_a',50)
        self.assertFalse(next(r for r in s['rooms'] if r['chat']=='oc_a')['unread'])
        row, = s['messages']
        self.assertEqual(row['kind'],'recalled')
        self.assertEqual(row['text'],'消息已撤回')
        for key in ('canreply','notice','media','parent'):
            self.assertFalse(row[key])
        self.assertTrue(row['handled'])

    def test_group_and_dm_after_restart(self):
        self.desk.receive(event(chat_type='group',mentions=[dict(id='ou_bot')]))
        self.desk.receive(event(chat_id='oc_b',message_id='om_2'))
        with self.desk.db() as db:
            db.execute("UPDATE messages SET notice='sent'")
        self.desk=Desk(self.cfg,self.path)
        self.assertEqual(self.desk.sync_recalls(),{('oc_a','om_1')})
        self.assert_closed()
        self.assertEqual(self.desk.target('oc_b','om_2')['handled'],0)
        self.assertFalse(self.desk.sync_recalls())

    def test_withdrawn_before_notify_or_reply(self):
        self.desk.receive(event(message_type='image',content='[image: img_1]'))
        with patch('sky.notify') as notify,patch('sky.prepare') as prepare:
            bot.remind(self.desk,Mock())
            notify.assert_not_called()
            prepare.assert_not_called()
        self.assert_closed()
        with self.assertRaisesRegex(Feedback,'已撤回'):
            self.desk.action(self.request)
        self.reply.assert_not_called()

    def test_preflight_send_refreshes_status(self):
        self.desk.receive(event())
        with self.assertRaisesRegex(Feedback,'无需回复'):
            self.desk.action(self.request)
        self.reply.assert_not_called()
        self.assert_closed()

    def test_recalled_direct_request_never_falls_back_to_unlinked_send(self):
        self.desk.receive(event())
        with self.assertRaisesRegex(Feedback,'无需回复'):
            self.desk.action(dict(self.request,mid='',pending='om_1'))
        self.reply.assert_not_called()
        self.assert_closed()

    def test_withdrawal_during_send(self):
        self.desk.receive(event())
        self.invoke.side_effect=[dict(data=dict(items=[])),self.invoke.return_value]
        self.reply.side_effect=RuntimeError('rejected')
        with self.assertRaisesRegex(Feedback,'无需回复'):
            self.desk.action(self.request)
        self.reply.assert_called_once()
        self.assert_closed()

    def test_withdrawal_during_reminder(self):
        self.desk.receive(event())
        self.invoke.side_effect=[dict(data=dict(items=[])),self.invoke.return_value]
        with patch('sky.notify',side_effect=self.desk.sync_recalls),patch('sky.prepare'),patch('sky.synced',return_value=True):
            bot.remind(self.desk,Mock())
        self.assert_closed()

    def test_history_cannot_restore_recalls(self):
        row=dict(self.gone,msg_type='post',sender=dict(id='ou_owner'),create_time='100')
        self.desk.receive(event())
        with patch('transport.get',return_value=dict(items=[row])):
            self.desk.history('oc_a')
        self.assert_closed()
        row.update(deleted=False,body=dict(content='{}'))
        with self.desk.db() as db:
            db.execute("UPDATE rooms SET cursor=''")
            db.execute('DELETE FROM seen')
        with patch('transport.get',return_value=dict(items=[row])):
            self.desk.history('oc_a')
        self.desk.receive(event())
        self.assert_closed()

    def test_mismatch_missing_and_errors_are_not_recalls(self):
        self.desk.receive(event())
        self.invoke.return_value=dict(data=dict(items=[dict(self.gone,chat_id='oc_b'),
                                  dict(self.gone,deleted='false'),dict(self.gone,message_id='om_2')]))
        self.assertFalse(self.desk.sync_recalls())
        self.invoke.side_effect=TimeoutError()
        with patch('transport.log'):
            self.assertFalse(self.desk.sync_recalls())
        self.assertEqual(self.desk.target('oc_a','om_1')['notice'],'pending')
        self.assertFalse(self.desk.target('oc_a','om_1')['handled'])
