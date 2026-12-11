import json,glob,urllib.request,urllib.parse,os,re
import sys
if len(sys.argv) < 2:
    sys.exit("usage: add_years.py <album inventory dir>")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
import paths
from fileutil import write_if_changed, dump_page
AID=os.path.basename(os.path.dirname(os.path.abspath(sys.argv[1])))
cache={}
def get(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'x'}),timeout=20) as r: return json.load(r)
    except Exception: return None
def setdate(lang,sid):
    k=(lang,sid)
    if k not in cache:
        d=get(f'https://api.tcgdex.net/v2/{lang}/sets/{urllib.parse.quote(sid)}')
        cache[k]=(d or {}).get('releaseDate')
    return cache[k]
miss=0
for f in paths.page_files(paths.ROOT, AID):
    p=json.load(open(f)); ch=False
    for s in paths.all_slots(p):
        if s.get('slot_type')!='card' or s.get('release_year'): continue
        t=s.get('tcgdex_id')
        if not t: continue
        import re
        t=re.sub(r'\s*\(.*$','',t.strip())
        m=re.match(r'^(en|ja|ko|zh-tw|zh-cn)[:/](.+)$',t)
        lang='en' if (s.get('language') or '').startswith('English') else 'ja'
        if m: lang=m.group(1) if m.group(1) in('en','ja') else 'ja'; t=m.group(2)
        sid=t.rsplit('-',1)[0]
        d=setdate(lang,sid) or setdate('en' if lang=='ja' else 'ja',sid)
        if d:
            s['release_date']=d; s['release_year']=int(d[:4]); s['release_source']='TCGdex set releaseDate'+(' (Japanese set; Korean print may differ)' if s.get('language')=='Korean' else ''); ch=True
        else: miss+=1; print('miss',p['page'],s['slot'],t)
    if ch: write_if_changed(f, dump_page(p))
print('missing',miss)
