#!/usr/bin/env python3
import hashlib,json,plistlib,shutil,subprocess,zipfile
from pathlib import Path
root=Path(__file__).resolve().parents[1];out=root/'build/delivery';out.mkdir(exist_ok=True)
app=root/'build/device/Build/Products/Release-iphoneos/Qinglian.app';ext=app/'PlugIns/QinglianTunnel.appex'
a=plistlib.loads((app/'Info.plist').read_bytes());e=plistlib.loads((ext/'Info.plist').read_bytes())
assert a['CFBundleIdentifier']=='com.gzy.qinglian.ios' and e['CFBundleIdentifier']==a['CFBundleIdentifier']+'.PacketTunnel'
assert e['NSExtension']['NSExtensionPointIdentifier']=='com.apple.networkextension.packet-tunnel'
for folder,info in [(app,a),(ext,e)]:
 binary=folder/info['CFBundleExecutable'];assert binary.stat().st_size>1000
 assert 'arm64' in subprocess.check_output(['xcrun','lipo','-archs',str(binary)],text=True)
 assert not (folder/'embedded.mobileprovision').exists()
package=out/'Qinglian-1.0.0-preview1-ios-arm64-unsigned-resign.ipa'
stage=root/'build/ipa-stage';shutil.rmtree(stage,ignore_errors=True);(stage/'Payload').mkdir(parents=True);shutil.copytree(app,stage/'Payload/Qinglian.app',symlinks=True)
subprocess.run(['ditto','-c','-k','--sequesterRsrc','--keepParent',str(stage/'Payload'),str(package)],check=True)
with zipfile.ZipFile(package) as z:
 assert 'Payload/Qinglian.app/PlugIns/QinglianTunnel.appex/Info.plist' in z.namelist()
 assert any(n.endswith('/geoip-cn.srs') for n in z.namelist())
 assert not any(n.endswith(('.p12','.mobileprovision')) for n in z.namelist())
(out/'SHA256SUMS.txt').write_text(hashlib.file_digest(package.open('rb'),'sha256').hexdigest()+'  '+package.name+'\n')
subprocess.run(['git','archive','--format=zip','-o',str(out/'Qinglian-iOS-preview1-source.zip'),'HEAD','qinglian/ios'],cwd=root.parents[1],check=True)
for name in ['README.md','SIGNING.md']:
 if (root/name).exists():shutil.copy2(root/name,out/name)
print(json.dumps({'unsignedResignIPA':True,'deviceArm64AndEmbeddedVPNEExtension':True,'certificateRequiredToInstall':True,'size':package.stat().st_size}))
