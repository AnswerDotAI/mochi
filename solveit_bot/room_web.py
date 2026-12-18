"""Rooms routes share Mochi's authentication and workspace."""
import re
from pathlib import Path
from starlette.responses import HTMLResponse, JSONResponse
from .room_runner import Runner

def install_rooms(app,hub,clean):
    runner=Runner(hub,clean)
    rooms=runner.rooms

    def identity(req,sess):
        if sess.get('auth'): return 'user:'+str(sess['auth'])
        # The private Solveit proxy authenticates users but does not forward cookies.
        token=req.headers.get('x-mochi-profile','')
        if not re.fullmatch('[a-f0-9]{32}',token): raise ValueError('Missing browser profile')
        return 'guest:'+token

    def snapshot(req,sess,chat=0,before=0):
        runner.sync()
        ids=rooms.rows('select id from actors where ident=?',identity(req,sess))
        if not ids: return {'me':None}
        me=ids[0]['id']
        actors=rooms.rows('select id,name,handle,path from actors order by name')
        chats=rooms.chats(me)
        for c in chats: c['people']=[p['id'] for p in rooms.members(c['id'])]
        data=dict(me=me,actors=actors,chats=chats)
        if not chat: return data
        current=next((c for c in chats if c['id']==chat),None)
        if not current: raise ValueError('Not a member')
        messages=rooms.read(me,chat,before,60)
        jobs=rooms.rows("""select i.actor,i.post,i.state,i.error from inbox i join posts p on p.id=i.post
            where p.chat=? and i.state!='done' order by i.post desc limit 30""",chat)
        for actor in actors:
            if actor['path']: actor['approval']=bool(hub.pending_approvals(actor['path']))
        return dict(data,messages=messages,jobs=jobs)

    @app.get('/rooms')
    async def room_home(sess):
        return HTMLResponse(Path(__file__).with_name('rooms.html').read_text(),headers={'Cache-Control':'no-store'})

    @app.get('/rooms/data')
    async def room_data(req,sess, chat:int=0, before:int=0):
        try: return JSONResponse(snapshot(req,sess,chat,before),headers={'Cache-Control':'no-store'})
        except ValueError as e: return JSONResponse({'error':str(e)},400)

    @app.post('/rooms/do')
    async def room_action(req,sess):
        try:
            obj=await req.json()
            op=obj['op']
            key=identity(req,sess)
            if op=='name': return JSONResponse({'me':rooms.register(key,obj['name'])})
            me=rooms.one('select id from actors where ident=?',key)['id']
            if op=='create': return JSONResponse({'chat':rooms.create(me,obj['people'],obj['title'])})
            if op=='send':
                msg=rooms.post(int(obj['chat']),me,obj['body'],obj.get('parent'))
                runner.dispatch()
                return JSONResponse({'id':msg})
            if op=='memory':
                actor=int(obj['actor'])
                rooms.one('select id from actors where id=? and path is not null',actor)
                result=rooms.zoom(actor,int(obj['first']),int(obj['size'])) if 'first' in obj else rooms.timeline(actor)
                return JSONResponse({'items':result})
            raise ValueError('Unknown action')
        except (TypeError,KeyError,ValueError) as e: return JSONResponse({'error':str(e)},400)
    return runner
