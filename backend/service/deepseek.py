"""Only the fixed DeepSeek endpoint receives the stored credential."""
import json,os,re
from pathlib import Path
PROFILE=Path(__file__).resolve().parents[2]/'settings/deepseek.win'
URL='https://api.deepseek.com/chat/completions'

def load():
    if os.getenv('OP21_TEST_DB') or not PROFILE.is_file():return None
    import win32crypt
    data=win32crypt.CryptUnprotectData(PROFILE.read_bytes(),None,None,None,0)[1]
    return json.loads(data)

def save(key,model):
    import win32crypt
    PROFILE.parent.mkdir(exist_ok=True)
    buf=win32crypt.CryptProtectData(json.dumps([key,model]).encode(),'OfficePilot DeepSeek',None,None,None,1)
    tmp=PROFILE.with_suffix('.new')
    tmp.write_bytes(buf)
    tmp.replace(PROFILE)

def credentials():
    try:
        pair=load()
        if pair:return pair
    except Exception:return None
    if os.getenv('MODEL_URL')==URL and os.getenv('MODEL_KEY') and os.getenv('MODEL_NAME','').startswith('deepseek-'):
        return os.environ['MODEL_KEY'],os.environ['MODEL_NAME']

def ready():
    return bool(credentials())
