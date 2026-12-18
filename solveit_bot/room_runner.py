"""Serialize room turns with existing BotHub work. The browser never owns an LLM request."""
import asyncio, logging
from .rooms import Rooms

log = logging.getLogger(__name__)
CHAT_TOOLS = ' '.join('&`'+t+'`' for t in ('chat_list','chat_read','chat_message','chat_search','chat_zoom'))

class Runner:
    def __init__(self,hub,clean):
        self.hub,self.clean=hub,clean
        self.rooms=Rooms(hub.db_path.with_suffix('.rooms.sqlite'))
        self.active={}

    def sync(self):
        for b in self.hub.bots(): self.rooms.register('bot:'+b['path'],b['name'],b['path'])

    def dispatch(self):
        for job in self.rooms.pending():
            path=job['path']
            if path in self.hub.tasks or path in self.hub._active_calls: continue
            if self.rooms.claim(job):
                task=asyncio.create_task(self.deliver(job))
                self.active[path]=self.hub.tasks[path]=task

    async def run(self):
        self.rooms.recover()
        while True:
            self.dispatch()
            await asyncio.sleep(0.6)

    async def stop(self):
        tasks=list(self.active.values())
        for task in tasks: task.cancel()
        await asyncio.gather(*tasks,return_exceptions=True)
        self.rooms.db.close()

    async def deliver(self,job):
        path=job['path']
        hub=self.hub
        try:
            bot=hub.get_bot(path)
            if not bot: raise ValueError('Mochi no longer exists')
            hub._upd(path,status='working',msg_id='')
            kernel=await hub._bootstrap(path)
            msgs=await hub.rusty.messages(path)
            # Stop before any legacy chat history. Tools and memory are pinned setup notes.
            prefix=[]
            for m in msgs:
                if m['msg_type']=='prompt': break
                if not m.get('skipped'): prefix.append(m)
            if not prefix: raise ValueError('No setup anchor in bot notebook')
            prompt=CHAT_TOOLS+'\n'+self.rooms.context(job)
            reply=''
            async for event in hub.rusty.stream_prompt(kernel['id'],prefix[-1]['id'],use_thinking=bool(bot['thinking']),text=prompt):
                if 'error' in event: raise RuntimeError(str(event['error']))
                if 'reply' in event: reply=self.clean(event['reply']).strip()
            if not reply: raise RuntimeError('No final reply. Check the kernel and tool setup.')
            self.rooms.post(job['chat'],job['actor'],reply,job['post'],job['root'])
        except asyncio.CancelledError:
            self.rooms.failed(job,'Stopped. Check effects before sending again.')
            raise
        except Exception as exc:
            self.rooms.failed(job,str(exc) or type(exc).__name__)
            log.exception('Room turn failed for %s',path)
        finally:
            self.active.pop(path,None)
            hub.tasks.pop(path,None)
            if hub.get_bot(path): hub._upd(path,status='idle')
            hub.emit('refresh',bot=path)
