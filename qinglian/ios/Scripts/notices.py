#!/usr/bin/env python3
"""Keep third-party license notices with the distributed app."""
import json,re,subprocess,shutil
from pathlib import Path
root=Path(__file__).resolve().parents[1];target=root/'Resources/ThirdPartyNotices';target.mkdir(exist_ok=True)
raw=subprocess.check_output(['go','list','-m','-json','all'],cwd=root/'Core',text=True)
decoder=json.JSONDecoder();modules=[]
while raw.strip():
 value,index=decoder.raw_decode(raw.lstrip());modules.append(value);raw=raw.lstrip()[index:]
index=[]
for item in modules:
 path=item.get('Dir');name=item['Path'];version=item.get('Version','workspace')
 if not path or item.get('Main'):continue
 files=[p for p in Path(path).iterdir() if p.is_file() and re.match(r'^(licen[cs]e|copying|copyright|notice)([._-]|$)',p.name,re.I) and p.stat().st_size<262144]
 if not files:continue
 dest=target/re.sub(r'[^a-zA-Z0-9._-]','_',name+'@'+version);dest.mkdir(exist_ok=True)
 for p in files:shutil.copy2(p,dest/p.name)
 index.append(name+' '+version+' https://'+name)
gopath=Path(subprocess.check_output(['go','env','GOROOT'],text=True).strip());shutil.copy2(gopath/'LICENSE',target/'Go-LICENSE.txt')
(target/'INDEX.txt').write_text('\n'.join(sorted(index))+'\nCore corresponding source and pinned module metadata: https://github.com/gaozhenyang56-blip/qinglian-vpn/tree/main/qinglian/ios/Core\n')
print('Third-party license notices prepared')
