"""Test the local clock, persistent queue and reply routing with no real sends."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import bot
import schedules
import sky
from test_bridge import tree
from workbench import Desk, Feedback


class ScheduleTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cfg = dict(name='Desk',bot='ou_bot')
        self.path = Path(tmp.name)/'desk.sqlite'
        self.desk = Desk(self.cfg, self.path)
        self.desk.action(dict(op='schedule_delete',sid=schedules.REVIEW_ID,version=1))
        with self.desk.db() as db:
            db.executemany('INSERT INTO rooms(chat,title,kind) VALUES(?,?,?)',
                           [('oc_group','Same','group'),('oc_private','Same','p2p')])
        clock = patch('schedules.local_minute',return_value=schedules.parse('2026-12-17T08:30'))
        self.clock = clock.start()
        self.addCleanup(clock.stop)
        self.request = dict(op='schedule_save',chat='oc_group',title='Report',
                            prompt='Get an update.\nCheck dates.',cadence='once',
                            start='2026-12-17T09:00')

    def save(self, **kwargs):
        return self.desk.action(dict(self.request, **kwargs))

    def items(self):
        return self.desk.action(dict(op='schedule_list'))

    def tick(self, value):
        self.clock.return_value = schedules.parse(value)
        with self.desk.db() as db:
            schedules.enqueue(db)

    def messages(self, chat='oc_group'):
        return self.desk.snapshot(chat, 50)['messages']

    def test_once_survives_restart_and_does_not_repeat(self):
        self.save()
        self.tick('2026-12-17T08:59')
        self.assertFalse(self.messages())
        self.desk = Desk(self.cfg, self.path)
        self.tick('2026-12-17T09:00')
        self.desk = Desk(self.cfg, self.path)
        self.tick('2026-12-17T10:00')
        m, = self.messages()
        self.assertTrue(m['canreply'])
        self.assertFalse(m['media'])
        self.assertEqual(m['notice'],'pending')
        self.assertNotIn('Check dates',str(m))
        self.assertIsNone(self.items()[0]['next_at'])

    def test_weekly_for_six_months(self):
        self.save(cadence='weekly',weekday=0,end='2027-06-17T09:00')
        self.assertEqual(self.items()[0]['next_at'],'2026-12-21T09:00')
        self.tick('2026-12-21T09:00')
        self.assertEqual(self.items()[0]['next_at'],'2026-12-28T09:00')
        self.tick('2027-06-14T09:00')
        self.assertIsNone(self.items()[0]['next_at'])
        self.assertEqual(len(self.messages()),1)  # Previous reminder still queued.

    def test_end_inclusive(self):
        self.save(cadence='daily',end='2026-12-18T09:00')
        self.tick('2026-12-17T09:00')
        self.assertEqual(self.items()[0]['next_at'],'2026-12-18T09:00')
        with self.desk.db() as db:
            db.execute("UPDATE messages SET notice='sent'")
        self.tick('2026-12-18T09:00')
        self.tick('2026-12-19T09:00')
        self.assertEqual(len(self.messages()),2)
        self.assertIsNone(self.items()[0]['next_at'])

    def test_outage_coalesces_and_skips_expired_repeats(self):
        self.save(cadence='daily',end='2027-01-17T09:00')
        self.save(cadence='daily',end='2026-12-20T09:00')
        self.tick('2027-01-05T10:10')
        self.assertEqual(len(self.messages()),1)
        self.assertEqual(self.items()[0]['next_at'],'2027-01-06T09:00')

    def test_edit_in_firing_minute_does_not_replay(self):
        sid = self.save(cadence='daily',end='2026-12-18T09:00')
        self.tick('2026-12-17T09:00')
        with self.desk.db() as db:
            db.execute("UPDATE messages SET notice='sent'")
        self.save(sid=sid,version=1,title='Changed',cadence='daily',end='2026-12-18T09:00')
        self.tick('2026-12-17T09:00')
        self.assertEqual(len(self.messages()),1)
        self.assertEqual(self.items()[0]['next_at'],'2026-12-18T09:00')

    def test_month_end_returns_to_anchor(self):
        self.save(start='2028-01-31T08:30',cadence='monthly',end='2028-04-30T08:30')
        self.tick('2028-01-31T08:30')
        self.assertEqual(self.items()[0]['next_at'],'2028-02-29T08:30')
        self.tick('2028-02-29T08:30')
        self.assertEqual(self.items()[0]['next_at'],'2028-03-31T08:30')

    def test_invalid(self):
        for kwargs in (dict(chat='oc_missing'),dict(title=' '),dict(prompt='\x00'),
                       dict(cadence='weekly',weekday=7,end='2027-01-01T08:00'),
                       dict(cadence='weekly',weekday=0,end='2026-12-18T09:00'),
                       dict(cadence='daily'),dict(cadence='other'),dict(start='bad'),
                       dict(start='2026-12-16T09:00'),
                       dict(cadence='monthly',end='2026-12-16T09:00')):
            with self.subTest(kwargs=kwargs), self.assertRaises(Feedback):
                self.save(**kwargs)
        self.assertFalse(self.items())

    def test_edit_conflict_and_delete_queued(self):
        sid = self.save()
        self.tick('2026-12-17T09:00')
        with self.assertRaises(Feedback):
            self.save(sid=sid,version=1,title='')
        self.assertEqual(len(self.messages()),1)
        self.save(sid=sid,version=1,chat='oc_private',start='2026-12-18T08:00')
        self.assertFalse(self.messages())
        with self.assertRaises(Feedback):
            self.desk.action(dict(op='schedule_delete',sid=sid,version=1))
        self.tick('2026-12-18T08:00')
        self.assertEqual(len(self.messages('oc_private')),1)
        self.desk.action(dict(op='schedule_delete',sid=sid,version=2))
        self.assertFalse(self.messages('oc_private'))
        self.assertFalse(self.items())

    @patch('sky.time.sleep')
    @patch('sky.focus')
    @patch('sky.synced',return_value=True)
    def test_full_composer_path(self, synced, focus, sleep):
        self.save()
        self.tick('2026-12-17T09:00')
        typed = []
        def ax(op='tree',**data):
            if op=='type':
                typed.append(data['text'])
            if op=='enter':
                self.assertEqual(typed[0],data['text'])
                typed.append('')
            return tree(typed[-1] if typed else '')
        with patch('sky.ax',side_effect=ax):
            self.assertTrue(bot.remind(self.desk,Mock()))
            self.assertFalse(bot.remind(self.desk,Mock()))
        m, = self.messages()
        self.assertEqual(m['notice'],'sent')
        self.assertIn(m['text'].split()[0],typed[0])
        self.assertIn(self.request['prompt'],typed[0])
        self.assertIn('回复',typed[0])

    @patch('sky.prepare')
    @patch('sky.synced',return_value=True)
    @patch('sky.notify')
    def test_blocked_draft_and_uncertain(self, notify, synced, prepare):
        self.save()
        self.tick('2026-12-17T09:00')
        for code,status in [('draft','pending'),('uncertain','uncertain')]:
            notify.side_effect=sky.Blocked(code)
            with self.assertRaises(sky.Blocked):
                bot.remind(self.desk,Mock())
            self.assertEqual(self.messages()[0]['notice'],status)
        self.assertFalse(bot.remind(self.desk,Mock()))

    @patch('transport.verify')
    @patch('transport.invoke')
    def test_reply_is_bound_to_original_group_or_dm(self, invoke, verify):
        sid=self.save()
        self.save(chat='oc_private')
        self.tick('2026-12-17T09:00')
        with self.desk.db() as db:
            db.execute("UPDATE messages SET notice='sent'")
        self.save(sid=sid,version=1,chat='oc_private',start='2026-12-19T08:00')
        for chat,other in [('oc_group','oc_private'),('oc_private','oc_group')]:
            m, = self.messages(chat)
            req=dict(op='send',chat=chat,mid=m['mid'],kind='text',text='Result',key='a'*32)
            with self.assertRaises(Feedback):
                self.desk.action(dict(req,chat=other))
            invoke.side_effect=TimeoutError()
            with self.assertRaises(Feedback):
                self.desk.action(req)
            self.assertFalse(self.desk.target(chat,m['mid'])['handled'])
            invoke.side_effect=None
            invoke.return_value={'data':{'message_id':'om_reply_'+chat}}
            self.desk.action(req)
            args, body=invoke.call_args.args
            self.assertEqual(args[:6],['im','+messages-send','--as','bot','--chat-id',chat])
            self.assertNotIn(m['mid'],args)
            self.assertEqual(json.loads(body),{'text':'Result'})
            self.assertTrue(self.desk.target(chat,m['mid'])['handled'])

    def test_external_kind_is_not_a_schedule(self):
        self.assertFalse(schedules.is_run(dict(kind='schedule',mid='om_123')))
