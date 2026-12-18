"""Only use fictional identities. Never access the real app or chat store."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import transport
from test_bridge import event
from workbench import Desk, Feedback


class TestMembers(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        cfg = dict(everyone=True, history=True, bot='ou_bot', name='Demo')
        self.desk = Desk(cfg,Path(temp.name)/'desk.sqlite')
        self.desk.receive(event(chat_type='group',sender_name='Alex'))
        self.desk.receive(event(message_id='om_2',chat_id='oc_b',sender_name='Private'))
        self.request = dict(op='members',chat='oc_a')

    @patch('transport.invoke')
    @patch('transport.verify')
    def test_group_only(self, verify, invoke):
        for room in ('oc_b','oc_unknown','../',''):
            with self.assertRaises(Feedback):
                self.desk.action(dict(self.request,chat=room))
        verify.assert_not_called()
        invoke.assert_not_called()

    @patch('transport.invoke')
    @patch('transport.verify')
    def test_roster_names_only(self, verify, invoke):
        data = dict(chat_id='oc_a',users=[dict(name='A',member_id='ou_a',tenant_key='private'),
                                         dict(name='A',member_id='ou_b')],
                    bots=[dict(name='Bot')],has_more=False,truncations=[])
        invoke.return_value = dict(data=data)
        result = self.desk.action(self.request)
        verify.assert_called_once_with(self.desk.cfg)
        self.assertEqual(result,dict(items=[dict(name='A',bot=False)]*2+[dict(name='Bot',bot=True)],
                                     local=False,partial=False))
        args = invoke.call_args.args[0]
        self.assertEqual(args[args.index('--as')+1], 'bot')
        self.assertEqual(args[args.index('--chat-id')+1], 'oc_a')
        self.assertIn('--page-all',args)
        data['truncations'] = ['users']
        self.assertTrue(self.desk.action(self.request)['partial'])
        data['chat_id'] = 'oc_b'
        self.assertTrue(self.desk.action(self.request)['local'])

    @patch('transport.verify',side_effect=RuntimeError)
    def test_local_senders_do_not_claim_membership(self, verify):
        result = self.desk.action(self.request)
        self.assertEqual(result,dict(items=[dict(name='Alex',bot=False)],local=True,partial=True))
        self.desk.clear_history(self.desk.preview_clear()['token'])
        self.assertFalse(self.desk.action(self.request)['items'])

    def test_batch_import(self):
        path = Path(__file__).with_name('feishu-scopes.json')
        template = json.loads(path.read_text())['scopes']
        self.assertEqual(template['user'],[])
        scopes = set(template['tenant'])
        self.assertEqual(len(scopes),len(template['tenant']))
        self.assertFalse(transport.missing_scopes(scopes))
        self.assertEqual(transport.missing_scopes(scopes-{'im:chat.members:read','im:message.group_msg'}),
                         ['im:chat.members:read','im:message.group_msg'])
        self.assertFalse(transport.missing_scopes(scopes-{'im:message.p2p_msg:readonly'} |
                                                  {'im:message.p2p_msg'}))


class TestMentions(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.desk = Desk(dict(everyone=True,history=True,bot='ou_bot',name='Demo'),
                         Path(temp.name)/'desk.sqlite')
        self.desk.receive(event(chat_type='group',mentions=[dict(id='ou_bot')]))
        self.req = dict(op='send',chat='oc_a',mid='om_1',key='a'*32,kind='text')
        self.data = dict(chat_id='oc_a',
                         users=[dict(name=name,member_id='ou_'+str(i)) for i,name in
                                enumerate(['张三','Alex','Alex Chen','A&B'])],
                         bots=[dict(name='Team助理-Test',member_id='ou_test'),
                               dict(name='Demo',member_id='ou_bot')])
        for name in ('invoke','verify','recalled'):
            mock = patch('transport.'+name)
            setattr(self,name,mock.start())
            self.addCleanup(mock.stop)
        self.recalled.return_value = set()
        self.calls = []

        def invoke(args, body=None, **kw):
            if args[1]=='+chat-members-list':
                self.assertEqual(args[args.index('--chat-id')+1],'oc_a')
                return dict(data=self.data)
            self.calls.append((args,json.loads(body)['text']))
            return dict(data=dict(message_id='om_reply'))
        self.invoke.side_effect = invoke

    def test_multiple_people_and_bot_plain_in_history(self):
        text='收到。 @Team助理-Test 请和 @Alex Chen、＠张三，@A&B 一起确认。'
        self.desk.action(dict(self.req,text=text))
        (args,wire),=self.calls
        self.assertEqual(args[:6],['im','+messages-reply','--as','bot','--message-id','om_1'])
        self.assertEqual(wire,'收到。 <at user_id="ou_test">Team助理-Test</at> 请和 '
                         '<at user_id="ou_2">Alex Chen</at>、<at user_id="ou_0">张三</at>，'
                         '<at user_id="ou_3">A&amp;B</at> 一起确认。')
        self.assertEqual(self.desk.target('oc_a','om_reply')['text'],text)
        self.assertEqual(self.invoke.call_count,2)

    def test_direct_send_resolves_mentions_in_the_current_group(self):
        self.desk.action(dict(self.req,mid='',pending='om_1',text='@张三 请确认'))
        (args,wire),=self.calls
        self.assertEqual(args[:6],['im','+messages-send','--as','bot','--chat-id','oc_a'])
        self.assertEqual(wire,'<at user_id="ou_0">张三</at> 请确认')
        self.assertFalse(self.desk.target('oc_a','om_reply')['parent'])
        self.assertTrue(self.desk.target('oc_a','om_1')['handled'])

    def test_no_partial_or_wrong_target(self):
        for text in ['@张三丰','@Alexandra','@Alex-Test','@Demo','@all','@张三 @未知',
                     '<at user_id="all"></at>']:
            with self.subTest(text=text),self.assertRaises(Feedback):
                self.desk.action(dict(self.req,text=text))
        self.data['bots'].append(dict(name='张三',member_id='ou_other'))
        with self.assertRaisesRegex(Feedback,'同名'):
            self.desk.action(dict(self.req,text='@张三'))
        self.assertFalse(self.calls)
        self.assertFalse(self.desk.target('oc_a','om_1')['handled'])

    def test_chinese_inline_and_end(self):
        self.desk.action(dict(self.req,text='请@张三，抄送@Alex Chen'))
        self.assertEqual(self.calls[0][1],'请<at user_id="ou_0">张三</at>，抄送<at user_id="ou_2">Alex Chen</at>')

    def test_fail_closed_on_stale_or_incomplete_roster(self):
        for changes in [dict(has_more=True),dict(truncations=['bots']),dict(chat_id='oc_other'),
                        dict(users=[dict(name='张三',member_id='all')])]:
            with patch.dict(self.data,changes),self.assertRaises(Feedback):
                self.desk.action(dict(self.req,text='@张三'))
        self.invoke.side_effect=TimeoutError()
        with self.assertRaisesRegex(Feedback,'核对群成员'):
            self.desk.action(dict(self.req,text='@张三'))
        self.assertFalse(self.calls)

    def test_private_and_plain_text_no_lookup(self):
        text='Alex@example.org，https://example.org/@Alex 和 @ 我'
        self.desk.action(dict(self.req,text=text))
        self.assertEqual(self.calls[-1][1],text)
        self.desk.receive(event(chat_id='oc_private',message_id='om_dm'))
        self.desk.action(dict(self.req,chat='oc_private',mid='om_dm',text='@Alex'))
        self.assertEqual(self.calls[-1][1],'@Alex')
        self.assertEqual(self.invoke.call_count,2)
