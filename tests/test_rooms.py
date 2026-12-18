import asyncio, tempfile, unittest
from pathlib import Path
from solveit_bot.rooms import Rooms
from solveit_bot.room_runner import Runner

class History(unittest.TestCase):
    def setUp(self):
        self.log=r=Rooms(':memory:')
        self.addCleanup(r.db.close)
        self.a=r.register('a','Rens')
        self.b=r.register('b','Jeremy')
        self.g=r.register('g','Green Tea','green.ipynb')
        self.y=r.register('y','Yuzu','yuzu.ipynb')
        self.group=r.create(self.a,[self.b,self.g,self.y],'Research')
        self.dm=r.create(self.a,[self.g])

    def test_delivery(self):
        r=self.log
        self.assertEqual(self.dm,r.create(self.g,[self.a]))
        p=r.post(self.group,self.a,'quiet @unknown a@yuzu.dev @green')
        r.post(self.group,self.b,'quote only',p)
        self.assertFalse(r.pending())
        r.post(self.group,self.b,'@Green-tea @green-tea @yuzu!',p)
        self.assertEqual({j['actor'] for j in r.pending()},{self.g,self.y})
        self.assertEqual(len(r.pending()),2)
        with self.assertRaises(ValueError): r.post(self.dm,self.b,'not a member')
        with self.assertRaises(ValueError): r.post(self.dm,self.a,'wrong chat',p)
        self.assertEqual(r.register('a','Renamed'),self.a)

    def test_context(self):
        r=self.log
        first=r.post(self.dm,self.a,'a unique detail')
        for n in range(63):
            r.post(self.group,self.b,str(n))
            r.post(r.create(self.b,[self.a]),self.a,'unrelated')
        r.post(self.group,self.a,'@green-tea check')
        self.assertEqual([x['size'] for x in r.timeline(self.g)],[64,1])
        self.assertEqual([n['size'] for n in r.zoom(self.g,first,64)],[32,32])
        self.assertEqual(r.zoom(self.g,first,1)[0]['body'],'a unique detail')
        self.assertEqual(r.read(self.g,query='unique')[0]['id'],first)
        self.assertFalse(r.read(self.y,query='unique'))
        self.assertNotIn('unrelated',r.context(r.pending()[-1]))
        self.assertEqual(len(r.read(self.g,self.group,before=20)),9)

    def test_recovery(self):
        r=self.log
        r.post(self.dm,self.a,'first'); r.post(self.dm,self.a,'second')
        first,second=r.pending()
        self.assertTrue(r.claim(first))
        self.assertFalse(r.claim(first))
        r.recover()
        self.assertEqual(r.pending(),[second])
        self.assertEqual(r.one('select state from inbox where post=?',first['post'])['state'],'interrupted')

class Hub:
    def __init__(self,folder):
        self.db_path=Path(folder)/'bot.db'
        self.tasks,self._active_calls={},set()
        self.rusty=self
        self.prompts=[]
    def bots(self): return [dict(path='a.ipynb',name='Ricy'),dict(path='b.ipynb',name='Green Tea')]
    def get_bot(self,path): return {'thinking':False}
    def _upd(self,*args,**kw): pass
    def emit(self,*args,**kw): pass
    def pending_approvals(self,path): return []
    async def _bootstrap(self,path): return {'id':path}
    async def messages(self,path): return [dict(id='setup',msg_type='note'),dict(id='legacy',msg_type='prompt')]
    async def stream_prompt(self,kid,anchor,use_thinking,text):
        self.prompts.append((kid,anchor,text))
        yield {'text':'transient'}
        yield {'reply':'@green-tea check this' if kid=='a.ipynb' else '@ricy done'}

class Delivery(unittest.IsolatedAsyncioTestCase):
    async def test_runner(self):
        with tempfile.TemporaryDirectory() as tmp:
            hub=Hub(tmp)
            q=Runner(hub,str.strip)
            q.sync()
            r=q.rooms
            me=r.register('me','Me')
            group=r.create(me,[1,2],'Research')
            dm=r.create(me,[1])
            r.post(group,me,'@ricy hello')
            r.post(dm,me,'DM while busy')
            q.dispatch(); q.dispatch()
            self.assertEqual(len(hub.tasks),1)
            await asyncio.gather(*hub.tasks.values())
            q.dispatch()
            self.assertEqual(len(hub.tasks),2)
            await asyncio.gather(*hub.tasks.values())
            self.assertFalse(r.pending())
            self.assertEqual([x['author'] for x in r.read(me,group)],[me,1,2])
            self.assertEqual([x['author'] for x in r.read(me,dm)],[me,1])
            self.assertEqual([p[1] for p in hub.prompts],['setup']*3)
            self.assertIn('check this',hub.prompts[1][2])
            self.assertFalse(hub.tasks)
            await q.stop()
            again=Rooms(hub.db_path.with_suffix('.rooms.sqlite'))
            self.assertEqual(len(again.read(me,group)),3)
            again.db.close()
