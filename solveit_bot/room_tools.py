"""History lookups run inside the bot kernel, bound to its identity, not the latest chat."""
import os
from .rooms import Rooms
from .vault import db_path

def _lookup(method,*args):
    log=Rooms(db_path().with_suffix('.rooms.sqlite'))
    try:
        actor=log.one('select id from actors where path=?',os.environ['SOLVEIT_BOT_PATH'])['id']
        return getattr(log,method)(actor,*args)
    finally: log.db.close()

def chat_list():
    "List chats I participate in. An empty title means a direct chat."
    return _lookup('chats')

def chat_read(chat:int, before:int=0, limit:int=20):
    "Read the latest messages in chat, optionally before a message ID."
    return _lookup('read',chat,before,min(limit,30))

def chat_message(message:int):
    "Read one complete message by ID."
    return _lookup('read',0,0,1,'',message)

def chat_search(query:str, chat:int=0, limit:int=10):
    "Find text across my conversations or in one chat."
    return _lookup('read',chat,0,min(limit,30),query)

def chat_zoom(first:int, size:int):
    "Expand a timeline entry into its two children or the original message for size 1."
    return _lookup('zoom',first,size)
