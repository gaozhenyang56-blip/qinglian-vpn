import copy,datetime,hashlib,importlib.util,plistlib,unittest
from unittest.mock import patch
from pathlib import Path
spec=importlib.util.spec_from_file_location('resign',Path(__file__).resolve().parents[1]/'Scripts/resign.py');sign=importlib.util.module_from_spec(spec);spec.loader.exec_module(sign)
class SigningTests(unittest.TestCase):
 def setUp(self):
  cert=b'controlled-fixture-only';self.identity=hashlib.sha1(cert).hexdigest();self.value={'ExpirationDate':datetime.datetime.utcnow()+datetime.timedelta(days=1),'ProvisionedDevices':['fixture-device'],'DeveloperCertificates':[cert],'TeamIdentifier':['FIXTURE001'],'Entitlements':{'application-identifier':'FIXTURE001.com.example.qinglian','com.apple.developer.networking.networkextension':['packet-tunnel-provider'],'keychain-access-groups':['FIXTURE001.*']}}
 def decode(self,v):
  with patch.object(sign,'run',return_value=plistlib.dumps(v)):return sign.profile(Path('fixture.mobileprovision'),self.identity)
 def test_explicit_matching_certificate_and_vpn_capability(self):
  bundle,team,ent=self.decode(self.value);self.assertEqual(bundle,'com.example.qinglian');self.assertEqual(ent['keychain-access-groups'],['FIXTURE001.com.example.qinglian'])
 def test_rejects_missing_capability_wildcard_expired_or_store_only(self):
  for change in ['capability','wildcard','expired','store']:
   v=copy.deepcopy(self.value)
   if change=='capability':v['Entitlements'].pop('com.apple.developer.networking.networkextension')
   if change=='wildcard':v['Entitlements']['application-identifier']='FIXTURE001.*'
   if change=='expired':v['ExpirationDate']=datetime.datetime.utcnow()-datetime.timedelta(days=1)
   if change=='store':v.pop('ProvisionedDevices')
   with self.assertRaises(ValueError):self.decode(v)
 def test_certificate_must_match_both_profiles(self):
  v=copy.deepcopy(self.value);v['DeveloperCertificates']=[b'another-fixture']
  with self.assertRaises(ValueError):self.decode(v)
if __name__=='__main__':unittest.main()
