import os, uvicorn
from fastcore.script import call_parse

@call_parse
def main(
    host:str='0.0.0.0', # Bind host
    port:int=None, # Listen port (defaults to $PORT or 8000)
    seed:bool=False, # Seed starter bots (Ricy, Green Tea, Taro, Yuzu) when workspace is empty
):
    "Start the Mochi web workspace."
    p = int(os.environ.get('PORT', 8000)) if port is None else port
    os.environ['PORT'] = str(p)
    if seed: os.environ['SOLVEIT_SEED_BOTS'] = '1'
    uvicorn.run('solveit_bot.app:app', host=host, port=p, timeout_graceful_shutdown=2)

if __name__ == '__main__': main()
