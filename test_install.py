"""Offline checks for first-run setup and matching the owner's private reply."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import transport
from scripts import verify
from workbench import Desk


class TestInstall(unittest.TestCase):
    @patch('transport.invoke')
    def test_event_check_never_consumes(self, invoke):
        ready = dict(status='ready', event_key='im.message.receive_v1', identity='bot')
        invoke.return_value = dict(dry_run=True, data=dict(decision=ready))
        transport.check_events({'callback_info': {'callback_type': 'websocket'}})
        invoke.assert_called_once_with(['event', 'consume', 'im.message.receive_v1',
                                       '--as', 'bot', '--dry-run'])
        for result in (dict(dry_run=False, data=dict(decision=ready)), {},
                       dict(dry_run=True, data=dict(decision=dict(ready, status='blocked'))),
                       dict(dry_run=True, data=dict(decision=dict(ready, identity='user')))):
            invoke.return_value = result
            with self.assertRaisesRegex(RuntimeError, '收件预检'):
                transport.check_events({})

    @patch('transport.invoke')
    def test_wrong_subscription_type(self, invoke):
        with self.assertRaisesRegex(RuntimeError, '长连接'):
            transport.check_events({'callback_info': {'callback_type': 'http'}})
        invoke.assert_not_called()

    def test_readiness(self):
        ok = dict(updated=100, feishu='listening', window=True, rules=True, skydive='ready')
        self.assertEqual(verify.issues(ok, 101), [])
        for change in (dict(updated=30), dict(window=False), dict(feishu='offline'),
                       dict(rules=False), dict(initializing=True), dict(rules_draft=True), dict(skydive='draft'), dict(skydive='accessibility'),
                       dict(skydive='rules'), dict(uncertain=1), dict(pending=2)):
            with self.subTest(change=change):
                self.assertTrue(verify.issues(dict(ok, **change), 101))

    def test_only_fresh_owner_private_reply_passes(self):
        with tempfile.TemporaryDirectory() as directory:
            desk = Desk({}, Path(directory)/'test.sqlite')
            with desk.db() as db:
                db.execute("INSERT INTO rooms(chat,kind) VALUES('room','group')")
                db.execute("""INSERT INTO messages(mid,chat,sender,own,text,notice,stamp)
                              VALUES('question','room','owner',0,'验收-1234','pending',1)""")
                db.execute("""INSERT INTO messages(mid,chat,own,text,kind,parent)
                              VALUES('answer','room',1,'42','text','question')""")
                check = lambda: verify.check_reply(db, 'owner', '验收-1234')
                self.assertIn('没收到', check())
                db.execute("UPDATE rooms SET kind='p2p'")
                self.assertIn('未确认', check())
                db.execute("UPDATE messages SET notice='sent' WHERE mid='question'")
                self.assertIn('没收到', verify.check_reply(db, 'other', '验收-1234'))
                self.assertIn('没收到', verify.check_reply(db, 'owner', '验收-4321'))
                for field, value in [('parent', 'old'), ('chat', 'elsewhere'),
                                     ('text', '142'), ('kind', 'image'), ('own', 0)]:
                    db.execute('SAVEPOINT change')
                    db.execute(f"UPDATE messages SET {field}=? WHERE mid='answer'", (value,))
                    self.assertTrue(check())
                    db.execute('ROLLBACK TO change')
                    db.execute('RELEASE change')
                self.assertEqual(check(), '')
