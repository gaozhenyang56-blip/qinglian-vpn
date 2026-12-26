"""Pinned upstream binaries for loopback-only integration tests; no server upgrade."""
import concurrent.futures,hashlib,io,os,sys,urllib.request,zipfile
from pathlib import Path
SPECS={
 'xray':('https://github.com/XTLS/Xray-core/releases/download/v1.8.24/Xray-linux-64.zip','47a860787e823474a358d6bca536547df6dd08b69c6de482ea92a9e7e8f8969c','xray'),
 'v2ray':('https://github.com/v2fly/v2ray-core/releases/download/v5.54.2/v2ray-linux-64.zip','595f22e9f56936c8f4c471b3e81a9fe35d356dae9342fd71d1caf8dc99ac8378','v2ray'),
 'hysteria':('https://github.com/apernet/hysteria/releases/download/app%2Fv2.13.0/hysteria-linux-amd64','907ba8c9693edb104b20582681fb7dc15639d5b64a9cbb616a7b539190a86691',None)
}
def fetch(name,root):
 url,sha,member=SPECS[name];dest=root/name
 cache=root/(name+'.download')
 if cache.is_file():data=cache.read_bytes()
 else:
  with urllib.request.urlopen(url,timeout=90) as response:data=response.read(128*1024*1024)
 assert hashlib.sha256(data).hexdigest()==sha,'Native dependency checksum mismatch'
 if not cache.exists():cache.write_bytes(data)
 if member:
  with zipfile.ZipFile(io.BytesIO(data)) as archive:data=archive.read(member)
 dest.write_bytes(data);dest.chmod(0o700);return name
if __name__=='__main__':
 root=Path(sys.argv[1]).resolve();root.mkdir(parents=True,exist_ok=True)
 with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
  for name in pool.map(lambda name:fetch(name,root),SPECS):print('Verified pinned integration binary:',name)
