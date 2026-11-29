#!/usr/bin/env python3
"""Download fixed public build inputs; no remote scripts or signing material."""
import hashlib,urllib.request,zipfile,os
from pathlib import Path
root=Path(__file__).resolve().parents[1]
items=[('geoip-cn.srs','https://raw.githubusercontent.com/SagerNet/sing-geoip/66c864fcfe1535549e0658569cb514dbd35756ba/geoip-cn.srs','29ed29ad2fee7a60dc1a94d73d6812a277e02aff46822689c8368be9caf45ed8'),('geosite-cn.srs','https://raw.githubusercontent.com/SagerNet/sing-geosite/6befceb67b19adb8bb27812072a6d6f26ca1e2a3/geosite-cn.srs','e0bdff40b78c030f51992234936fbe56608a5cc3e90d0b02275df0557d9e6580'),('xcodegen.zip','https://github.com/yonaskolb/XcodeGen/releases/download/2.44.1/xcodegen.zip','a2e905fb68446e9bb4008cdfe2e13e3f176d0cbcca828b71770f8e53fca91b73')]
for name,url,sha in items:
 target=root/('build/'+name if name.endswith('.zip') else 'Resources/'+name);target.parent.mkdir(parents=True,exist_ok=True)
 if not target.exists() or hashlib.sha256(target.read_bytes()).hexdigest()!=sha:
  with urllib.request.urlopen(url,timeout=90) as r:data=r.read(40*1024*1024)
  if hashlib.sha256(data).hexdigest()!=sha:raise RuntimeError('Dependency hash mismatch')
  target.write_bytes(data)
 if name.endswith('.zip'):
  with zipfile.ZipFile(target) as z:
   matches=[n for n in z.namelist() if n.endswith('/bin/xcodegen')];assert len(matches)==1
   destination=root/'build/tooling';z.extractall(destination)
   output=destination/matches[0];output.chmod(0o755)
   assert (destination/'xcodegen/share/xcodegen/SettingPresets/base.yml').is_file()
print('Fixed XcodeGen and China rule sets verified')
