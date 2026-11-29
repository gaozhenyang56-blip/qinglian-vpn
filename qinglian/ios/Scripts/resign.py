#!/usr/bin/env python3
"""Local macOS certificate signing; no uploads, passwords or private-key export."""
import argparse,datetime,fnmatch,hashlib,os,plistlib,re,shutil,subprocess,tempfile,zipfile
from pathlib import Path

def run(args):return subprocess.run(args,check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE).stdout

def profile(path,identity):
 value=plistlib.loads(run(['security','cms','-D','-i',str(path)]))
 if value['ExpirationDate']<=datetime.datetime.utcnow():raise ValueError('描述文件已过期')
 if not value.get('ProvisionedDevices') and not value.get('ProvisionsAllDevices'):raise ValueError('需要可侧载的开发/Ad Hoc/相应分发描述文件，不能使用仅App Store描述文件')
 if identity.lower() not in {hashlib.sha1(c).hexdigest() for c in value['DeveloperCertificates']}:raise ValueError('证书与描述文件不匹配')
 ent=value['Entitlements'];identifier=ent['application-identifier'];prefix,bundle=identifier.split('.',1)
 if '*' in bundle or 'packet-tunnel-provider' not in ent.get('com.apple.developer.networking.networkextension',[]):raise ValueError('需明确Bundle ID并包含packet-tunnel-provider，普通通配符描述文件不可用')
 team=value['TeamIdentifier'][0];group=prefix+'.'+bundle
 if not any(fnmatch.fnmatchcase(group,p) for p in ent.get('keychain-access-groups',[])):raise ValueError('缺少本应用默认Keychain访问组')
 allowed={'application-identifier':identifier,'com.apple.developer.team-identifier':team,'com.apple.developer.networking.networkextension':['packet-tunnel-provider'],'keychain-access-groups':[group],'get-task-allow':bool(ent.get('get-task-allow',False))}
 return bundle,team,allowed

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('ipa',type=Path);p.add_argument('--identity',required=True,help='Keychain signing identity SHA1, not a password');p.add_argument('--app-profile',type=Path,required=True);p.add_argument('--tunnel-profile',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
 if not re.fullmatch('[0-9A-Fa-f]{40}',a.identity):raise ValueError('请提供Keychain签名证书的40位SHA1')
 if a.output.exists():raise ValueError('输出文件已存在，请换一个新文件名')
 bundle,team,appent=profile(a.app_profile,a.identity);extension,extteam,extent=profile(a.tunnel_profile,a.identity)
 if extteam!=team or extension!=bundle+'.PacketTunnel':raise ValueError('两份描述文件须属于同一团队，扩展Bundle ID须为主应用ID+.PacketTunnel')
 with tempfile.TemporaryDirectory(prefix='qinglian-sign-') as d:
  root=Path(d)
  with zipfile.ZipFile(a.ipa) as z:
   if sum(i.file_size for i in z.infolist())>1024**3:raise ValueError('IPA过大')
   for i in z.infolist():
    path=Path(i.filename)
    if path.is_absolute() or '..' in path.parts or (i.external_attr>>16)&0o170000==0o120000:raise ValueError('不支持包含越界路径或符号链接的IPA')
   z.extractall(root)
   # zipfile does not restore executable modes; iOS bundle binaries need them.
   for info in z.infolist():
    mode=(info.external_attr >> 16) & 0o777
    if mode:os.chmod(root/info.filename,mode)
  app=root/'Payload/Qinglian.app';ext=app/'PlugIns/QinglianTunnel.appex'
  for folder,identifier,prov,ent in [(app,bundle,a.app_profile,appent),(ext,extension,a.tunnel_profile,extent)]:
   info=folder/'Info.plist';value=plistlib.loads(info.read_bytes());value['CFBundleIdentifier']=identifier;info.write_bytes(plistlib.dumps(value))
   shutil.copy2(prov,folder/'embedded.mobileprovision')
   shutil.rmtree(folder/'_CodeSignature',ignore_errors=True)
  # Sign nested code explicitly, deepest first; never codesign --deep.
  for f in sorted(app.rglob('*'),key=lambda x:len(x.parts),reverse=True):
   if f.suffix in ('.framework','.dylib'):
    run(['codesign','--force','--sign',a.identity,'--generate-entitlement-der',str(f)])
  for folder,ent in [(ext,extent),(app,appent)]:
   ep=root/(folder.name+'.entitlements.plist');ep.write_bytes(plistlib.dumps(ent))
   run(['codesign','--force','--sign',a.identity,'--entitlements',str(ep),'--generate-entitlement-der',str(folder)])
   actual=plistlib.loads(run(['codesign','-d','--entitlements',':-',str(folder)]))
   if actual.get('com.apple.developer.networking.networkextension')!=['packet-tunnel-provider']:raise ValueError('签名后VPN权限缺失')
  run(['codesign','--verify','--deep','--strict',str(app)])
  a.output.parent.mkdir(parents=True,exist_ok=True)
  run(['ditto','-c','-k','--sequesterRsrc','--keepParent',str(root/'Payload'),str(a.output.resolve())])
 print('已生成证书签名IPA；请确认描述文件包含本机UDID（如适用），再由签名服务/Apple Configurator/Xcode安装。未在你的iPhone上验收。')
if __name__=='__main__':
 try:main()
 except Exception as e:
  if isinstance(e,(ValueError,KeyError)):print('签名未完成：'+str(e))
  else:print('签名未完成，请检查macOS Keychain中的证书、私钥、有效期和系统签名工具。')
  raise SystemExit(1)
