"""Archive, local review, and explicit task-origin checks without network access."""
from datetime import datetime
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import Mock, patch

import bot
import schedules
from test_bridge import event
from workbench import Desk, Feedback


class JournalTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.path = Path(root.name)/'test.sqlite'
        self.cfg = dict(name='Demo',owner='ou_owner',bot='ou_bot',history=True)
        clock = patch('schedules.local_minute',return_value=datetime(2026,12,17,14,0))
        self.now = clock.start()
        self.addCleanup(clock.stop)
        self.desk = Desk(self.cfg,self.path)

    def save(self, key, version, done, stamp, **kw):
        ns=int(datetime.fromisoformat(stamp).timestamp())*10**9
        with patch('workbench.time.time_ns',return_value=ns):
            result=self.desk.action(dict(op='journal_save',task=key*32,version=version,
                                         body=key+' task',done=done,**kw))
        self.assertEqual(result,dict(updated=ns//10**6,version=version+1))
        return result['updated']

    def versions(self):
        return {r['id']:r['version'] for r in self.desk.journal_list(True)}

    def archive(self, versions, summary='Summary'):
        return self.desk.action(dict(op='journal_archive',summary=summary,versions=versions))

    def test_edit_check_and_reopen_each_have_fresh_time(self):
        for version,done in enumerate((False,False,True,False)):
            stamp = self.save('a',version,done,'2026-12-17T10:0'+str(version))
            self.assertEqual(self.desk.journal_list(done)[0]['updated'],stamp)
            self.assertFalse(self.desk.journal_list(not done))

    def test_batch_is_immutable_and_grouped_by_completion_not_archive_time(self):
        self.save('a',0,True,'2026-12-31T23:55')
        self.save('b',0,False,'2027-01-01T08:00')
        self.save('c',0,True,'2027-01-02T18:00')
        self.save('d',0,True,'2027-01-02T09:05')
        key=self.archive(self.versions(),'Two days\nSummary')
        self.desk=Desk(self.cfg,self.path)
        self.assertEqual(self.desk.archives(),[dict(id=key,first='2026-12-31',last='2027-01-02')])
        self.assertFalse(self.desk.journal_list(True))
        self.assertEqual(len(self.desk.journal_list(False)),1)
        detail=self.desk.action(dict(op='archive_detail',archive=key))
        self.assertEqual(detail['summary'],'Two days\nSummary')
        self.assertEqual([r['body'] for r in detail['items']],['a task','d task','c task'])
        self.assertEqual(detail['items'][0]['stamp'],'2026-12-31 23:55:00')
        with self.assertRaises(Feedback):
            self.save('a',1,False,'2027-02-12T06:30')
        self.save('b',1,True,'2027-02-12T06:30')
        key2=self.archive(self.versions())
        self.assertEqual([r['id'] for r in self.desk.archives()],[key2,key])
        self.assertEqual(self.desk.archives(key),detail)

    def test_stale_summary_cannot_move_unreviewed_tasks(self):
        self.save('a',0,True,'2026-12-17T10:00')
        before=self.versions()
        self.save('b',0,True,'2026-12-17T10:01')
        with self.assertRaises(Feedback):
            self.archive(before)
        with self.assertRaises(Feedback):
            self.archive(self.versions(),'  ')
        self.assertFalse(self.desk.archives())
        batch=self.versions()
        self.assertEqual(len(batch),2)
        self.archive(batch)
        with self.assertRaises(Feedback):
            self.archive(batch)

    def test_prior_database_upgrade(self):
        path=self.path.with_name('legacy.sqlite')
        db=sqlite3.connect(path)
        with db:
            db.executescript("""CREATE TABLE journal_tasks(id TEXT PRIMARY KEY,body TEXT,version INTEGER,finished INTEGER);
                INSERT INTO journal_tasks VALUES('a','old',1,0),('b','done',3,1780000000000000000);
                CREATE TABLE rooms(chat TEXT PRIMARY KEY,title TEXT,kind TEXT,cursor TEXT);
                INSERT INTO rooms VALUES('oc_a','Demo','p2p','');""")
            db.execute(schedules.SCHEMA.replace('chat TEXT REFERENCES','chat TEXT NOT NULL REFERENCES'))
            db.execute('CREATE INDEX schedule_due ON schedules(next_at)')
            db.execute("""INSERT INTO schedules VALUES('test',2,'test','prompt','oc_a','once',NULL,
                          '2027-01-17T10:00',NULL,'2027-01-17T10:00',NULL)""")
        db.close()
        desk=Desk(self.cfg,path)
        self.assertIsNone(desk.journal_list(False)[0]['updated'])
        observed=desk.journal_list(False)[0]['observed']
        self.assertIsInstance(observed,int)
        desk=Desk(self.cfg,path)
        self.assertEqual(desk.journal_list(False)[0]['observed'],observed)
        self.assertEqual(desk.journal_list(True)[0]['updated'],1780000000000)
        self.assertEqual([r['sid'] for r in desk.action(dict(op='schedule_list'))],[schedules.REVIEW_ID,'test'])

    @patch('transport.invoke',side_effect=AssertionError('no Feishu calls'))
    @patch('sky.prepare')
    @patch('sky.synced',return_value=True)
    @patch('sky.notify')
    def test_monday_review_without_a_chat_or_completed_tasks(self,notify,*mocks):
        review,=self.desk.action(dict(op='schedule_list'))
        self.assertEqual(review['title'],'工作复盘和自进化')
        self.assertTrue(review['prompt'].startswith('请你总结并归档过去一周的已完成工作'))
        self.assertIn('超过 3 天',review['prompt'])
        self.assertIsNone(review['chat'])
        self.assertEqual(review['next_at'],'2026-12-21T04:00')
        for minute in (datetime(2026,12,21,3,59),datetime(2026,12,21,4)):
            self.now.return_value=minute
            with self.desk.db() as db:
                schedules.enqueue(db)
            if minute.hour==3:
                self.assertFalse(bot.remind(self.desk,Mock()))
        self.assertFalse(self.desk.preview_clear()['count'])
        self.assertFalse(self.desk.snapshot('',50)['rooms'])
        self.assertTrue(bot.remind(self.desk,Mock()))
        self.assertFalse(bot.remind(self.desk,Mock()))
        notify.assert_called_once()
        self.assertIn('禁止外发总结',notify.call_args.args[0])
        self.assertEqual(self.desk.action(dict(op='schedule_list'))[0]['next_at'],'2026-12-28T04:00')

    def test_local_review_cannot_be_redirected_and_stays_deleted(self):
        item,=self.desk.action(dict(op='schedule_list'))
        self.desk.action(dict(item,op='schedule_save',title='Edited',chat='oc_other'))
        reopened=Desk(self.cfg,self.path)
        new,=reopened.action(dict(op='schedule_list'))
        self.assertEqual(new['title'],'Edited')
        self.assertIsNone(new['chat'])
        reopened.action(dict(new,op='schedule_delete'))
        self.assertFalse(Desk(self.cfg,self.path).action(dict(op='schedule_list')))

    def test_origin_requires_exact_replyable_message_and_disappears_on_clear(self):
        self.desk.receive(event())
        self.desk.receive(event(chat_type='group',chat_id='oc_b',message_id='om_2'))
        for key,mid,room in [('a','om_1','oc_a'),('b','om_1','oc_b'),('c','om_2','oc_b')]:
            self.save(key,0,False,'2026-12-17T10:00',source=mid,originChat=room)
        self.assertEqual(self.desk.task_origin('a'*32),dict(chat='oc_a',mid='om_1',count=1))
        for key in 'bc':
            with self.assertRaises(Feedback):
                self.desk.task_origin(key*32)
        self.desk.clear_history(self.desk.preview_clear()['token'])
        with self.assertRaises(Feedback):
            self.desk.task_origin('a'*32)
