import base64
import json
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import bot
import sky
import transport as fs
from workbench import Desk, Feedback, clean_name


def event(**values):
    return dict(dict(sender_id='ou_owner', sender_type='user', message_type='text',
                     chat_type='p2p', chat_id='oc_a', message_id='om_1',
                     type='im.message.receive_v1', content='测试',
                     create_time=str(int(time.time()*1000))), **values)


def tree(value='', working=False):
    rows = [dict(role='AXTextArea', i=0, AXValue=value, AXFocused=True),
            dict(role='AXButton', i=1, AXTitle='Stop task' if working else 'Stop Skydive')]
    return dict(pid=12, rows=rows)


class TestDesk(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cfg = dict(app='cli_demo', bot='ou_bot', owner='ou_owner', name='数字员工')
        self.db = Path(tmp.name)/'test.db'
        self.desk = Desk(self.cfg, self.db)
        recalls = patch.object(self.desk, 'sync_recalls',return_value=set())
        recalls.start()
        self.addCleanup(recalls.stop)
        self.window = Mock()
        self.request = dict(op='send', chat='oc_a', mid='om_1', key='c'*32, kind='text', text='测试')

    def messages(self):
        return self.desk.snapshot('oc_a',50)['messages']

    def test_permissions_and_true_mentions(self):
        foreign = event(sender_id='ou_b')
        self.assertFalse(fs.accept(foreign,self.cfg))
        self.cfg['everyone'] = True
        self.assertTrue(fs.accept(foreign,self.cfg))
        group = dict(foreign,chat_type='group',content='@数字员工',reply_to='om_1')
        self.assertFalse(fs.accept(group,self.cfg))
        self.assertFalse(fs.accept(dict(group,mentions=[dict(id='ou_else')]),self.cfg))
        group['mentions'] = [dict(id='ou_bot')]
        self.assertTrue(fs.accept(group,self.cfg))
        for change in (dict(sender_type='bot'),dict(message_id='--help'),dict(chat_id='other'),
                       dict(sender_type='app'),dict(type='fake')):
            self.assertFalse(fs.accept(dict(group,**change),self.cfg))

    @patch('sky.synced', return_value=True)
    @patch('sky.prepare')
    @patch('sky.notify')
    def test_live_group_context_is_visible_but_only_mention_notifies(self, notify, prepare, synced):
        self.cfg.update(everyone=True, history=True)
        group = event(chat_type='group', sender_id='ou_b', content='明天改为下午两点')
        self.assertTrue(self.desk.receive(group))
        self.assertFalse(self.desk.receive(group))
        self.assertTrue(self.desk.receive(dict(group,message_id='om_2',content='@数字员工',
                                               mentions=[dict(id='ou_else')])))
        self.assertFalse(self.desk.wake.is_set())
        self.assertFalse(bot.remind(self.desk,self.window))
        self.assertEqual(self.desk.preview_clear()['pending'],0)
        with self.assertRaises(Feedback):
            self.desk.action(self.request)
        job = dict(group,message_id='om_3',content='按上面改一下 @数字员工',
                   mentions=[dict(id='ou_bot')],reply_to='om_1')
        self.assertTrue(self.desk.receive(job))
        self.assertTrue(self.desk.wake.is_set())
        self.assertTrue(bot.remind(self.desk,self.window))
        self.assertFalse(bot.remind(self.desk,self.window))
        notify.assert_called_once_with()
        snapshot = self.desk.snapshot('oc_a',50)
        self.assertEqual(snapshot['rooms'][0]['unread'],1)
        self.assertEqual([m['notice'] for m in snapshot['messages']],['','','sent'])
        self.assertEqual([m['canreply'] for m in snapshot['messages']],[0,0,1])
        self.assertEqual(snapshot['messages'][-1]['quoted'],group['content'])

    def test_group_context_scope_and_clear(self):
        self.cfg.update(history=True)
        group = event(chat_type='group', sender_id='ou_b', create_time='100')
        self.assertFalse(self.desk.receive(group))
        self.cfg['groups'] = ['oc_a']
        self.assertFalse(self.desk.receive(dict(group,sender_type='app')))
        self.assertFalse(self.desk.receive(dict(group,chat_type='p2p')))
        self.assertTrue(self.desk.receive(group))
        self.assertEqual(self.desk.clear_history(self.desk.preview_clear()['token']),1)
        self.assertFalse(self.desk.receive(dict(group,message_id='om_late')))
        self.assertTrue(self.desk.receive(dict(group,message_id='om_new',message_type='file',
            content='[file: file_demo]',create_time=str(int(time.time()*1000)+1))))
        self.assertEqual(len(self.messages()),1)
        self.assertTrue(self.messages()[0]['media'])
        self.assertFalse(self.messages()[0]['canreply'])
        self.assertFalse(self.desk.wake.is_set())

    @patch('transport.verify')
    def test_live_context_reuses_author_only_in_same_chat(self, verify):
        self.cfg.update(history=True)
        group = event(chat_type='group')
        self.desk.receive(dict(group,chat_id='oc_b',message_id='om_other',sender_name='Elsewhere'))
        self.desk.receive(dict(group,sender_name='Alex'))
        with self.desk.db() as db:
            db.execute("UPDATE rooms SET title='Team' WHERE chat='oc_a'")
        self.desk.receive(dict(group,message_id='om_next'))
        self.desk.identify('om_next')
        verify.assert_not_called()
        self.assertEqual(self.messages()[-1]['author'],'Alex')

    def test_seen_and_recovery(self):
        self.assertTrue(self.desk.receive(event()))
        self.assertFalse(Desk(self.cfg,self.db).receive(event()))
        self.assertEqual(self.messages()[0]['notice'],'pending')
        with self.desk.db() as db:
            db.execute("UPDATE messages SET notice='sending'")
        Desk(self.cfg,self.db)
        self.assertEqual(self.messages()[0]['notice'],'uncertain')
        self.assertFalse(bot.remind(self.desk,self.window))

    @patch('sky.synced', return_value=True)
    @patch('sky.prepare')
    @patch('sky.notify')
    def test_independent_reminders(self, notify, prepare, synced):
        self.cfg['everyone'] = True
        for i in range(4):
            self.desk.receive(event(message_id='om_'+str(i),sender_id='ou_'+str(i)))
        for _ in range(4):
            self.assertTrue(bot.remind(self.desk,self.window))
        self.assertFalse(bot.remind(self.desk,self.window))
        self.assertEqual(notify.call_count,4)
        self.assertEqual([m['handled'] for m in self.messages()],[0]*4)

    @patch('sky.synced',return_value=True)
    @patch('sky.prepare',side_effect=sky.Blocked('draft'))
    def test_draft_pending(self, prepare, synced):
        self.desk.receive(event())
        with self.assertRaisesRegex(sky.Blocked,'draft'):
            bot.remind(self.desk,self.window)
        self.assertEqual(self.messages()[0]['notice'],'pending')

    def test_no_cross_chat_or_arbitrary_reply(self):
        self.desk.receive(event())
        for change in [dict(chat='oc_b'),dict(mid='om_other')]:
            with self.assertRaises(Feedback):
                self.desk.action(dict(self.request,**change))

    @patch('transport.verify')
    @patch('transport.invoke', return_value={'data':{'message_id':'om_plain'}})
    def test_direct_send_without_message_id(self, invoke, verify):
        self.desk.receive(event())
        self.desk.receive(event(message_id='om_2'))
        req = self.request.copy()
        del req['mid']
        self.assertEqual(self.desk.action(req), 'om_plain')
        args, body = invoke.call_args.args
        self.assertEqual(args, ['im','+messages-send','--as','bot','--chat-id','oc_a',
                                '--idempotency-key',req['key'],'--msg-type','text','--content','-'])
        self.assertEqual(json.loads(body), {'text':'测试'})
        self.assertFalse(self.desk.target('oc_a','om_plain')['parent'])
        self.assertEqual(self.desk.snapshot('oc_a',50)['rooms'][0]['unread'], 2)
        self.desk.sync_recalls.assert_not_called()

    @patch('transport.verify')
    @patch('transport.invoke', return_value={'data':{'message_id':'om_plain'}})
    def test_direct_group_send_without_eligible_quote(self, invoke, verify):
        self.cfg['history'] = True
        self.desk.receive(event(chat_type='group'))
        self.assertFalse(self.messages()[0]['canreply'])
        self.desk.action(dict(self.request, mid=''))
        self.assertEqual(invoke.call_args.args[0][:6], ['im','+messages-send','--as','bot','--chat-id','oc_a'])
        self.assertFalse(self.desk.target('oc_a','om_plain')['parent'])

    @patch('transport.verify')
    @patch('transport.invoke')
    def test_direct_send_checks_chat_and_local_request(self, invoke, verify):
        self.desk.receive(event())
        self.desk.receive(event(chat_id='oc_b',message_id='om_2'))
        for change in [dict(chat='oc_unknown'),dict(chat=''),dict(chat='--help'),
                       dict(pending='om_2'),dict(pending='om_1',mid='om_1'),dict(mid=False)]:
            with self.subTest(change=change), self.assertRaises(Feedback):
                self.desk.action(dict(dict(self.request,mid=''),**change))
        invoke.assert_not_called()
        verify.assert_not_called()

    @patch('transport.verify')
    @patch('transport.invoke')
    def test_direct_media_resolves_only_linked_request_after_last_part(self, invoke, verify):
        group = event(chat_type='group',mentions=[dict(id='ou_bot')],thread_id='omt_topic')
        self.desk.receive(group)
        req = dict(self.request,mid='',pending='om_1',data='YQ==')
        invoke.side_effect = [dict(data=dict(message_id='om_img')),TimeoutError(),
                              dict(data=dict(message_id='om_file'))]
        self.desk.action(dict(req,kind='image',filename='a.png',more=True))
        self.desk.receive(dict(group,message_id='om_2'))
        last = dict(req,kind='file',filename='a.txt',key='b'*32)
        with self.assertRaisesRegex(Feedback, '未确认发送成功'):
            self.desk.action(last)
        self.assertFalse(self.desk.target('oc_a','om_1')['handled'])
        self.desk.action(last)
        self.assertTrue(self.desk.target('oc_a','om_1')['handled'])
        self.assertFalse(self.desk.target('oc_a','om_2')['handled'])
        for call,mid,flag in zip(invoke.call_args_list, ['om_img','om_file','om_file'],
                                 ['--image','--file','--file']):
            args = call.args[0]
            self.assertEqual(args[:6], ['im','+messages-send','--as','bot','--chat-id','oc_a'])
            self.assertEqual(args[-2], flag)
            row = self.desk.target('oc_a',mid)
            self.assertFalse(row['parent'] or row['thread_id'] or row['thread_root'])
        with self.assertRaises(Feedback):
            self.desk.action(last)

    @patch('transport.verify')
    @patch('transport.reply', side_effect=TimeoutError())
    def test_unlinked_direct_failure_does_not_lookup_a_message(self, reply, verify):
        self.desk.receive(event())
        with self.assertRaisesRegex(Feedback, '未确认发送成功'):
            self.desk.action(dict(self.request,mid=''))
        self.desk.sync_recalls.assert_not_called()
        self.assertFalse(self.desk.target('oc_a','om_1')['handled'])

    @patch('transport.verify')
    @patch('transport.reply',return_value='om_sent')
    def test_reply_mapping(self, send, verify):
        self.desk.receive(event())
        self.desk.receive(event(message_id='om_2',content='另一条'))
        self.desk.action(self.request)
        send.assert_called_once_with('om_1','c'*32,text='测试')
        rows = {m['mid']:m for m in self.messages()}
        self.assertEqual(rows['om_sent']['parent'],'om_1')
        self.assertTrue(rows['om_1']['handled'])
        self.assertFalse(rows['om_2']['handled'])

    @patch('transport.verify')
    @patch('transport.reply',side_effect=TimeoutError())
    def test_failure_does_not_mark_done(self, send, verify):
        self.desk.receive(event())
        with self.assertRaises(Feedback):
            self.desk.action(self.request)
        self.assertEqual(self.messages()[0]['handled'],0)

    @patch('transport.verify')
    def test_file_and_image(self, verify):
        self.desk.receive(event())
        for kind in ['file','image']:
            def send(mid,key,filename,kind,cwd):
                self.assertEqual(mid,'om_1')
                self.assertEqual(Path(filename).name,filename)
                self.assertEqual((Path(cwd)/filename).read_bytes(),b'test')
                return 'om_'+kind
            with patch('transport.reply',side_effect=send) as sent:
                self.desk.action(dict(self.request,kind=kind,filename='../../a.png',
                                      data=base64.b64encode(b'test').decode()))
                self.assertFalse(Path(sent.call_args.kwargs['cwd']).exists())
        self.assertNotIn('/',clean_name('../../escape'))

    @patch('transport.verify')
    @patch('transport.reply', return_value='om_sent')
    def test_file_upload_boundary(self, reply, verify):
        self.desk.receive(event())
        limit = 30 * 1024 * 1024
        def check_size(mid, key, filename, kind, cwd):
            self.assertEqual((Path(cwd)/filename).stat().st_size, limit)
            return 'om_sent'
        reply.side_effect = check_size
        def upload(kind, size):
            return self.desk.action(dict(self.request, kind=kind, filename='sample.bin',
                                         data=base64.b64encode(bytes(size)).decode('ascii')))
        for kind, size in [('file', limit+1), ('image', 10*1024*1024+1)]:
            with self.assertRaisesRegex(Feedback, '图片最大 10 MB，附件最大 30 MB'):
                upload(kind, size)
        reply.assert_not_called()
        self.assertFalse(self.desk.target('oc_a', 'om_1')['handled'])
        self.assertEqual(upload('file', limit), 'om_sent')
        reply.assert_called_once()

    @patch('transport.verify')
    @patch('transport.invoke')
    def test_file_download_boundary(self, invoke, verify):
        self.desk.receive(event(message_type='file', content='[file: file_demo]'))
        def receive(args, cwd, timeout):
            with (Path(cwd)/'received.bin').open('wb') as f:
                f.truncate(size)
        invoke.side_effect = receive
        size = 30 * 1024 * 1024
        self.assertEqual(len(self.desk.download('oc_a','om_1')['data']), size//3*4)
        size += 1
        with self.assertRaisesRegex(Feedback, '30 MB'):
            self.desk.download('oc_a','om_1')

    @patch('transport.verify')
    @patch('transport.reply', side_effect=['om_pic', TimeoutError(), 'om_doc', 'om_note'])
    def test_multifile_reply_completes_only_after_last_part(self, reply, verify):
        self.assertTrue(self.desk.receive(event(chat_type='group',mentions=[dict(id='ou_bot')])))
        image = dict(self.request, kind='image', filename='shot.png', data='cGlj', more=True)
        doc = dict(image, kind='file', filename='report.pdf', key='d'*32)
        self.desk.action(image)
        with self.assertRaises(Feedback):
            self.desk.action(doc)
        self.assertEqual(self.desk.target('oc_a','om_1')['handled'], 0)
        self.desk.action(doc)
        self.assertEqual(self.desk.target('oc_a','om_1')['handled'], 0)
        self.desk.action(dict(self.request, key='e'*32, more=False))
        self.assertEqual(self.desk.target('oc_a','om_1')['handled'], 1)
        self.assertEqual([call.args[1] for call in reply.call_args_list],
                         ['c'*32, 'd'*32, 'd'*32, 'e'*32])
        rows = [m for m in self.messages() if m['own']]
        self.assertCountEqual([m['kind'] for m in rows], ['image','file','text'])
        self.assertTrue(all(m['parent']=='om_1' for m in rows))

    @patch('transport.invoke',return_value={'data':{'message_id':'om_ok'}})
    def test_literal_text(self, invoke):
        fs.reply('om_1','k'*32,text='@/private/file')
        args,body=invoke.call_args.args
        self.assertNotIn('@/private/file',args)
        self.assertEqual(json.loads(body)['text'],'@/private/file')

    def task(self, text, version=0, done=False, task='a'*32):
        return self.desk.action(dict(op='journal_save',task=task,body=text,version=version,done=done))['version']

    def test_journal_is_durable(self):
        self.assertEqual(self.task('继续原任务'), 1)
        with self.assertRaises(Feedback):
            self.task('旧数据')
        self.assertEqual(self.task('下一步', 1), 2)
        with self.assertRaises(Feedback):
            self.task('过期数据', 1, True)
        reopened = Desk(self.cfg,self.db)
        item, = reopened.action(dict(op='journal_list'))
        self.assertGreater(item.pop('updated'), 0)
        self.assertEqual(item,dict(id='a'*32,body='下一步',version=2,observed=None,source=None))
        self.assertNotIn('journal', reopened.snapshot('',50))

    def test_journal_move_restore_and_order(self):
        self.task('甲')
        self.task('乙', task='b'*32)
        self.task('甲已回复', 1, True)
        self.assertEqual([r['body'] for r in self.desk.journal_list(False)], ['乙'])
        self.task('乙已回复', 1, True, 'b'*32)
        reopened=Desk(self.cfg,self.db)
        self.assertEqual(reopened.journal_list(False), [])
        self.assertEqual([r['body'] for r in reopened.journal_list(True)], ['乙已回复','甲已回复'])
        self.task('甲继续', 2)
        self.assertEqual([r['body'] for r in reopened.journal_list(False)], ['甲继续'])
        self.assertEqual([r['body'] for r in reopened.journal_list(True)], ['乙已回复'])

    def test_migrate_journal_once(self):
        body='进行中\n\n待办\n查资料\n已完成\n已查收\n待办：等待授权\n- [x] 已回复\n- [ ] 还在做'
        with self.desk.db() as db:
            db.execute('CREATE TABLE journal(id INTEGER PRIMARY KEY,body TEXT,version INTEGER)')
            db.execute('INSERT INTO journal VALUES(1,?,5)', (body,))
        for _ in range(2):
            desk=Desk(self.cfg,self.db)
            self.assertEqual([r['body'] for r in desk.journal_list(False)], ['查资料','待办：等待授权','还在做'])
            self.assertCountEqual([r['body'] for r in desk.journal_list(True)], ['已查收','已回复'])
            with desk.db() as db:
                self.assertEqual(db.execute('SELECT body FROM journal_legacy').fetchone()[0], body)

    def test_blank_journal_task_rejected(self):
        with self.assertRaises(Feedback):
            self.task('  ')
        self.assertEqual(self.desk.journal_list(False), [])

    @patch('transport.verify')
    @patch('transport.get')
    def test_history_never_schedules(self, get, verify):
        self.desk.receive(event())
        row = dict(chat_id='oc_a',message_id='om_history',msg_type='image',
                   create_time='100',sender={'id':'ou_owner'},body={'content':'{"image_key":"img_x"}'})
        get.return_value = dict(items=[row, dict(row,chat_id='oc_foreign',message_id='om_foreign')])
        self.desk.history('oc_a')
        self.assertEqual(len(self.messages()),2)
        self.assertEqual(self.messages()[0]['notice'],'')
        self.assertTrue(self.messages()[0]['media'])

    def test_logging_or_checking_a_task_cannot_acknowledge_a_message(self):
        self.desk.receive(event())
        self.task('正在做')
        self.task('完成',1,True)
        with self.assertRaises(Feedback):
            self.desk.action(dict(op='handle',chat='oc_a',mid='om_1'))
        self.assertFalse(self.messages()[0]['handled'])
        self.assertEqual(self.desk.snapshot('oc_a',50)['rooms'][0]['unread'], 1)

    def test_clear_all_preserves_journal_rooms_and_deduplication(self):
        self.task('继续之前的工作')
        self.task('已完成',done=True,task='b'*32)
        self.desk.receive(event())
        self.desk.receive(event(message_id='om_file',chat_id='oc_b',message_type='file'))
        with self.desk.db() as db:
            db.execute("UPDATE messages SET handled=1 WHERE mid='om_1'")
            db.execute("UPDATE rooms SET cursor='end'")
        preview = self.desk.action(dict(op='preview_clear'))
        self.assertEqual((preview['count'],preview['pending']), (2,1))
        self.assertEqual(self.desk.action(dict(op='clear_history',token=preview['token'])),2)
        desk = Desk(self.cfg,self.db)
        self.assertFalse(desk.receive(event()))
        self.assertFalse(bot.remind(desk,self.window))
        for chat in ('oc_a','oc_b'):
            state = desk.snapshot(chat,50)
            self.assertEqual(state['messages'],[])
            self.assertEqual(desk.journal_list(False)[0]['body'],'继续之前的工作')
            self.assertEqual(desk.journal_list(True)[0]['body'],'已完成')
            self.assertEqual(len(state['rooms']),2)
            self.assertTrue(all(not r['more'] and not r['preview'] and not r['unread']
                                for r in state['rooms']))

    def test_clear_requires_current_one_time_confirmation(self):
        self.assertEqual(self.desk.preview_clear()['count'],0)
        self.desk.receive(event())
        old = self.desk.preview_clear()
        current = self.desk.preview_clear()
        for token in (None,old['token'],'invalid'):
            with self.assertRaises(Feedback):
                self.desk.clear_history(token)
        self.assertEqual(len(self.messages()),1)
        self.desk.clear_history(current['token'])
        self.desk.receive(event(message_id='om_new', create_time=str(int(time.time()*1000)+1)))
        with self.assertRaises(Feedback):
            self.desk.clear_history(current['token'])
        self.assertEqual(len(self.messages()),1)

    def test_clear_keeps_messages_received_during_confirmation(self):
        self.desk.receive(event())
        preview = self.desk.preview_clear()
        self.desk.receive(event(message_id='om_new', create_time='100'))
        self.assertEqual(self.desk.clear_history(preview['token']),1)
        self.assertEqual([(m['mid'],m['notice']) for m in self.messages()],[('om_new','pending')])

    @patch('transport.verify')
    @patch('transport.get')
    def test_history_in_flight_cannot_undo_clear(self, get, verify):
        self.desk.receive(event())
        row = dict(chat_id='oc_a',message_id='om_cache',msg_type='text',
                   create_time='100',sender={'id':'ou_owner'},body={'content':'{"text":"历史"}'})
        def delayed(*args, **kwargs):
            self.desk.clear_history(self.desk.preview_clear()['token'])
            return dict(items=[row])
        get.side_effect = delayed
        self.desk.history('oc_a')
        self.assertEqual(self.messages(),[])
        get.side_effect = None
        get.return_value = dict(items=[row])
        self.desk.history('oc_a')
        self.assertEqual(self.messages(),[])
        self.assertEqual(get.call_count,1)

    @patch('transport.verify')
    @patch('transport.get')
    def test_clear_survives_restart_scroll_and_reference(self, get, verify):
        self.desk.receive(event())
        with patch('workbench.time.time', return_value=1000.123):
            preview = self.desk.preview_clear()
        self.desk.clear_history(preview['token'])
        self.desk = Desk(self.cfg,self.db)
        self.assertFalse(self.desk.receive(event(message_id='om_delayed',create_time='999999')))
        self.assertTrue(self.desk.receive(event(message_id='om_new',create_time='1000125',reply_to='om_1')))
        self.assertFalse(self.messages()[0]['parent'])
        with self.assertRaises(Feedback):
            self.desk.history('oc_a','om_1')
        get.assert_not_called()
        def row(mid,stamp):
            return dict(chat_id='oc_a',message_id=mid,msg_type='text',create_time=str(stamp),
                        sender={'id':'ou_owner'},body={'content':'{"text":"历史"}'})
        get.return_value = dict(items=[row('om_1',1009900),row('om_recent',1000124),
                                      row('om_boundary',1000123),row('om_old',999999)],has_more=True)
        self.desk.history('oc_a')
        self.assertEqual(get.call_args.kwargs['start_time'],'1000')
        self.assertEqual([m['mid'] for m in self.messages()],['om_recent','om_new'])
        self.assertFalse(self.desk.snapshot('oc_a',50)['rooms'][0]['more'])
        self.desk.receive(event(message_id='om_reply',create_time='1000200',reply_to='om_old'))
        get.return_value = dict(items=[row('om_old',999999)])
        self.desk.history('oc_a','om_old')
        self.assertNotIn('om_old',[m['mid'] for m in self.messages()])

    @patch('transport.verify')
    @patch('transport.get')
    def test_deleted_attachment_cannot_return_from_cloud(self, get, verify):
        self.desk.receive(event(message_type='image',content='[Image: img_test]'))
        self.desk.clear_history(self.desk.preview_clear()['token'])
        with self.assertRaises(Feedback):
            self.desk.download('oc_a','om_1')
        get.assert_not_called()
        stamp = str(int(time.time()*1000)+1000)
        self.desk.receive(event(message_id='om_next',create_time=stamp))
        get.return_value = dict(items=[dict(chat_id='oc_a',message_id='om_1',msg_type='image',
                                create_time=stamp,sender={'id':'ou_owner'},body={'content':'{"image_key":"img_test"}'})])
        self.desk.history('oc_a')
        self.assertEqual([m['mid'] for m in self.messages()],['om_next'])


class TestSky(unittest.TestCase):
    @patch('sky.time.sleep')
    @patch('sky.focus')
    def test_interrupt_without_stop_or_history(self, focus, sleep):
        actions=[]
        def ax(op='tree',**kwargs):
            actions.append(op)
            if op=='type':
                self.assertEqual(kwargs['text'],'你有新的工作消息，请查看工作窗口。')
            return tree(sky.NOTICE if 'type' in actions and 'enter' not in actions else '',True)
        with patch('sky.ax',side_effect=ax):
            sky.notify()
        self.assertEqual(actions.count('type'),1)
        self.assertEqual(actions.count('enter'),1)
        self.assertNotIn('press',actions)

    def test_protect_user_draft_while_busy(self):
        with patch('sky.ax',return_value=tree('草稿',True)) as ax:
            with self.assertRaisesRegex(sky.Blocked,'draft'):
                sky.notify()
            ax.assert_called_once_with()

    @patch('sky.time.sleep')
    @patch('sky.subprocess.run')
    def test_hidden_composer_reopens(self, run, sleep):
        snapshots=iter([dict(pid=12,rows=[])]*10+[tree()])
        with patch('sky.ax',side_effect=lambda op='tree':next(snapshots) if op=='tree' else None):
            self.assertEqual(sky.prepare(),tree())
        self.assertEqual(run.call_args.args[0][-1],'wake')

    def test_no_credentials(self):
        for bad in ('','password: test','a'*10001,'密钥：test'):
            with self.assertRaises(sky.Blocked):
                sky.load_rules(bad)

    @patch('sky.subprocess.run',return_value=Mock(returncode=1,stderr='conflict'))
    def test_helper_rejection_keeps_local_copy(self, run):
        with tempfile.TemporaryDirectory() as tmp, patch('sky.RULES',Path(tmp)/'rules'):
            sky.RULES.write_text('保留我')
            with self.assertRaisesRegex(sky.Blocked,'conflict'):
                sky.sync('其他规则')
            self.assertEqual(sky.RULES.read_text(),'保留我')



class TestMemory(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.rules = root/'WORK_RULES.md'
        self.rules.write_text('原来的规范\n')
        (root/'rules.sha256').write_text(sky.digest('原来的规范'))
        mock = patch('sky.RULES', self.rules)
        mock.start()
        self.addCleanup(mock.stop)
        self.desk = Desk({}, root/'data.sqlite')

    def save(self, value, memory):
        prefs = self.desk.action(dict(op='rules'))
        self.desk.action(dict(op='save', value=value, memory=memory, revision=prefs['revision']))

    @patch('sky.subprocess.run',return_value=Mock(returncode=0,stdout='verified_return_pending',
                                                  stderr='still_open'))
    @patch('sky.sys.stderr')
    def test_verified_content_is_kept_when_back_to_app_fails(self, stderr, run):
        result = self.desk.action(dict(op='save',value='Updated',memory='KB',
                                      revision=sky.preferences()['revision']))
        self.assertEqual(result,dict(returnPending=True))
        self.assertEqual(sky.preferences()['value'],'Updated')
        self.assertTrue(sky.synced())
        result = self.desk.action(dict(op='save_evolution',body='Lesson',version=0))
        self.assertEqual(result,dict(returnPending=True,version=1))
        self.assertTrue(sky.synced('Lesson'))
        self.assertEqual(self.desk.action(dict(op='rules'))['evolution']['body'],'Lesson')
        self.assertEqual(run.call_count,2)

    @patch('sky.subprocess.run', return_value=Mock(returncode=0, stdout='verified'))
    def test_restore_only_matching_revision_until_verified(self, run):
        path = self.rules.with_suffix('.draft.json')
        path.write_text(json.dumps(dict(value='草稿', revision='stale')))
        self.assertNotIn('draft', self.desk.action(dict(op='rules')))
        path.write_text(json.dumps(dict(value='草稿', revision=sky.preferences()['revision'])))
        run.return_value = Mock(returncode=1,stderr='verify')
        with self.assertRaisesRegex(sky.Blocked,'verify'):
            self.save('草稿', '')
        self.assertEqual(self.desk.action(dict(op='rules'))['draft'], '草稿')
        self.assertEqual(sky.load_rules(), '原来的规范')
        run.return_value = Mock(returncode=0,stdout='verified')
        self.save('草稿', '')
        self.assertFalse(path.exists())
        self.assertEqual(sky.load_rules(), '草稿')
        self.assertTrue(sky.synced())

    @patch('sky.subprocess.run', return_value=Mock(returncode=0, stdout='verified'))
    def test_full_save_replaces_native_even_after_stamp_loss(self, run):
        self.rules.with_name('rules.sha256').unlink()
        self.save('工作台版本','资料')
        self.assertEqual(json.loads(run.call_args.kwargs['input']),
                         dict(expected='',value=sky.combine('工作台版本','资料'),mode='replace'))
        self.assertTrue(sky.synced())
        self.save('工作台版本','资料')
        repeat=json.loads(run.call_args.kwargs['input'])
        self.assertEqual(repeat['mode'],'replace')
        self.assertEqual(repeat['expected'],repeat['value'])

    @patch('sky.subprocess.run', return_value=Mock(returncode=0, stdout='verified'))
    def test_roundtrip_and_clear(self, run):
        original = self.desk.action(dict(op='rules'))
        self.assertEqual(original['memory'], '')
        self.assertTrue(sky.synced())
        self.save(original['value'], '项目 A\n账号别名是运营组')
        first = json.loads(run.call_args.kwargs['input'])
        self.assertEqual(first['expected'], original['value'])
        self.assertEqual(first['value'], sky.load_rules())
        self.assertEqual(sky.preferences()['memory'], '项目 A\n账号别名是运营组')
        self.save('新规范', '调整项目名称')
        second = json.loads(run.call_args.kwargs['input'])
        self.assertEqual(second['expected'], first['value'])
        self.assertEqual(second['value'].count(sky.MEMORY_BREAK), 1)
        self.save('新规范', '')
        self.assertEqual(sky.load_rules(), '新规范')
        self.assertTrue(sky.synced())

    @patch('sky.subprocess.run')
    def test_secrets_and_overflow_rejected_before_sync(self, run):
        for memory in ('密码：sample', 'password=sample', 'token: sample',
                       'https://name:secret@example.invalid', 'a'*4000, sky.MEMORY_BREAK):
            with self.assertRaises(sky.Blocked):
                self.save('正常规则', memory)
        run.assert_not_called()
        self.assertTrue(sky.synced())

    @patch('sky.subprocess.run',return_value=Mock(returncode=1,stderr='verify'))
    def test_failed_sync_preserves_existing_file(self, run):
        with self.assertRaisesRegex(sky.Blocked,'verify'):
            self.save('新规则','新的背景')
        self.assertEqual(sky.load_rules(), '原来的规范')
        self.assertTrue(sky.synced())

    @patch('sky.subprocess.run')
    def test_native_failures_identify_step_and_keep_saved_settings(self, run):
        for code in ('activate', 'settings_page', 'skydive_page', 'editor', 'button', 'write', 'verify'):
            with self.subTest(code=code):
                run.return_value = Mock(returncode=1, stderr=code)
                with self.assertRaisesRegex(sky.Blocked, '^'+code+'$'):
                    self.save('草稿', '')
                self.assertIn(code, bot.ERRORS)
        run.side_effect = subprocess.TimeoutExpired('SyncRules', 45)
        with self.assertRaisesRegex(sky.Blocked, 'sync_timeout'):
            self.save('草稿', '')
        self.assertEqual(sky.load_rules(), '原来的规范')
        self.assertTrue(sky.synced())

    @patch('sky.subprocess.run')
    def test_stale_settings_do_not_overwrite(self, run):
        with self.assertRaisesRegex(sky.Blocked,'stale_rules'):
            sky.sync('新规则','背景','stale')
        run.assert_not_called()

    def test_legacy_knowledge_is_preserved(self):
        original = '我的指令'+sky.LEGACY_BREAK+'项目甲\n项目乙'
        self.rules.write_text(original)
        prefs = self.desk.action(dict(op='rules'))
        self.assertEqual(prefs['value'],'我的指令')
        self.assertEqual(prefs['memory'],'项目甲\n项目乙')
        self.assertEqual(prefs['evolution'],dict(body='',version=0))
        self.assertEqual(self.rules.read_text(), original)
        combined = sky.combine(prefs['value'],prefs['memory'])
        self.assertIn('【知识库',combined)
        self.assertTrue(combined.endswith('项目甲\n项目乙'))

    def test_utf8_budget(self):
        self.assertEqual(sky.BUDGETS, dict(rules=3000, memory=2900, evolution=4000))
        self.assertEqual(sky.HEADER_RESERVE, 100)
        self.assertEqual(sky.LIMIT, 10000)
        self.assertEqual(sky.preferences()['overhead'], 100)
        fields = ['工'*1000, '知'*966+'ab', '🤖'*1000]
        full = sky.combine(*fields)
        self.assertEqual(len(full.encode()), 9900 + len((sky.MEMORY_BREAK + sky.EVOLUTION_BREAK).encode()))
        self.assertLessEqual(len(full.encode()), 10000)
        with patch.object(sky, 'EVOLUTION_BREAK', 'h'*101):
            with self.assertRaisesRegex(sky.Blocked, 'rules'):
                sky.combine(*fields)
        for i, name in enumerate(('rules','memory','evolution')):
            extra = fields.copy()
            extra[i] += 'a'
            with self.assertRaisesRegex(sky.Blocked, name+'_limit'):
                sky.combine(*extra)
        self.assertEqual(sky.combine('工作', '', '经验'), '工作'+sky.EVOLUTION_BREAK+'经验')

    @patch('sky.subprocess.run', return_value=Mock(returncode=0,stdout='verified'))
    def test_memory_sync_and_clear_history(self, run):
        text = '表格导出，核对编码和行数。'
        old = self.desk.action(dict(op='rules'))
        self.assertEqual(self.desk.action(dict(op='save_evolution',body=text,version=0)),1)
        request = json.loads(run.call_args.kwargs['input'])
        self.assertEqual(request,dict(mode='memory',expected='原来的规范',value='原来的规范'+sky.EVOLUTION_BREAK+text))
        self.desk.action(dict(op='journal_save',version=0,task='c'*32,body='待办',done=False))
        self.desk.cfg.update(owner='ou_owner')
        self.desk.receive(event())
        self.desk.clear_history(self.desk.preview_clear()['token'])
        reopened = Desk({},self.desk.path)
        self.assertEqual(reopened.action(dict(op='rules')),
                         dict(old,evolution=dict(body=text,version=1)))
        self.assertEqual(self.rules.read_text(),'原来的规范\n')
        self.assertTrue(sky.synced(text))
        self.assertFalse(sky.synced())
        self.desk.action(dict(op='save_evolution',body='',version=1))
        self.assertEqual(json.loads(run.call_args.kwargs['input']),
                         dict(mode='memory',expected=request['value'],value=request['expected']))
        self.assertTrue(sky.synced())

    @patch('sky.subprocess.run',return_value=Mock(returncode=1,stderr='conflict'))
    def test_failed_memory_sync_changes_nothing(self, run):
        old = self.desk.action(dict(op='rules'))
        with self.assertRaisesRegex(sky.Blocked,'conflict'):
            self.desk.action(dict(op='save_evolution',body='经验',version=0))
        self.assertEqual(old, self.desk.action(dict(op='rules')))
        self.assertTrue(sky.synced())

    @patch('sky.subprocess.run')
    def test_memory_limits_and_unverified_owner_data(self, run):
        for text in ['汉'*1334,sky.EVOLUTION_BREAK, sky.MEMORY_BREAK,sky.LEGACY_BREAK]:
            with self.assertRaises(sky.Blocked):
                self.desk.action(dict(op='save_evolution',body=text,version=0))
        self.rules.write_text('未经核对')
        with self.assertRaisesRegex(sky.Blocked,'owner_sync'):
            self.desk.action(dict(op='save_evolution',body='经验',version=0))
        run.assert_not_called()

    @patch('sky.subprocess.run', return_value=Mock(returncode=0,stdout='verified'))
    def test_migrate_oversized_local_only_memory(self, run):
        with self.desk.db() as db:
            db.execute("UPDATE evolution SET body=?,version=7", ('甲'*3000,))
        prefs = self.desk.action(dict(op='rules'))
        self.assertTrue(prefs['migrating'])
        request = dict(op='save',value='新指令',memory='',revision=prefs['revision'],
                       migration=dict(body='精简的经验',version=6))
        with self.assertRaises(Feedback):
            self.desk.action(request)
        run.assert_not_called()
        request['migration']['version'] = 7
        self.desk.action(request)
        new = self.desk.action(dict(op='rules'))
        self.assertFalse(new['migrating'])
        self.assertEqual(new['evolution'],dict(body='精简的经验',version=8))
        self.assertTrue(sky.synced('精简的经验'))

    @patch('sky.subprocess.run', return_value=Mock(returncode=0,stdout='verified'))
    def test_upgrade_local_only_memory(self, run):
        original = '原来的规范'+sky.PREVIOUS_BREAK+'旧知识'
        self.rules.write_text(original)
        self.rules.with_name('rules.sha256').write_text(sky.digest(original))
        with self.desk.db() as db:
            db.execute("UPDATE evolution SET body='旧经验',version=1")
        self.assertFalse(sky.synced('旧经验'))
        prefs = self.desk.action(dict(op='rules'))
        self.assertEqual(prefs['memory'], '旧知识')
        self.save('新规则', prefs['memory'])
        self.assertEqual(json.loads(run.call_args.kwargs['input']),
                         dict(mode='replace',expected=original,value=sky.combine('新规则','旧知识','旧经验')))
        self.assertTrue(sky.synced('旧经验'))

    @patch('sky.subprocess.run', return_value=Mock(returncode=0,stdout='verified'))
    def test_evolution_rejects_stale_invalid_or_protected_changes(self, run):
        self.desk.action(dict(op='save_evolution',body='已验证',version=0))
        for kwargs in [dict(version=0),dict(value='改指令'),dict(memory='修改知识库'),
                       dict(body='密码：fake'),dict(body='\x00'),dict(body=None)]:
            with self.assertRaises(Feedback):
                self.desk.action(dict(dict(op='save_evolution',version=1,body='覆盖'),**kwargs))
        self.assertEqual(self.desk.action(dict(op='rules'))['evolution'],dict(body='已验证',version=1))

    @patch('sky.subprocess.run',return_value=Mock(returncode=0,stdout='verified'))
    def test_settings_save_does_not_erase_evolution(self, run):
        self.desk.action(dict(op='save_evolution',body='经验一',version=0))
        self.save('工作指令','知识库条目')
        self.assertNotIn('经验一',sky.load_rules())
        self.assertEqual(json.loads(run.call_args.kwargs['input'])['value'],
                         sky.combine('工作指令','知识库条目','经验一'))
        self.assertEqual(self.desk.action(dict(op='rules'))['evolution']['body'],'经验一')
        self.desk.action(dict(op='save_evolution',body='经验二',version=1))
        self.assertEqual(self.desk.action(dict(op='rules'))['evolution']['body'],'经验二')
        self.assertEqual(json.loads(run.call_args.kwargs['input']),
                         dict(mode='memory',expected=sky.combine('工作指令','知识库条目','经验一'),
                              value=sky.combine('工作指令','知识库条目','经验二')))


if __name__ == '__main__':
    unittest.main()
