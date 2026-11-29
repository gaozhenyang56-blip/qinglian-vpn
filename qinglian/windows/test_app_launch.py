import json,os,subprocess
from pathlib import Path
import sys,tempfile,unittest
from unittest.mock import MagicMock,patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
import app_launch

class LaunchTests(unittest.TestCase):
 def test_saved_old_store_path_uses_current_registered_package_and_arguments(self):
  old=r'C:\Program Files\WindowsApps\OpenAI.Codex_1.0_x64__test\app\ChatGPT.exe'
  record={'name':'OpenAI.Codex','family':'OpenAI.Codex_test','location':r'C:\Program Files\WindowsApps\OpenAI.Codex_2.0_x64__test','id':'App','executable':r'app\ChatGPT.exe'}
  result=MagicMock(returncode=0,stdout=json.dumps([record]))
  with patch.object(app_launch,'powershell_path',return_value='powershell-fixture'),patch.object(app_launch.subprocess,'run',return_value=result) as query,patch.object(app_launch,'activate',return_value=123) as activate,patch.object(app_launch.subprocess,'Popen') as direct:
   value=app_launch.start(old,['--proxy-pac-url=http://127.0.0.1:32100/fixture/browser.pac','--disable-quic'],{})
  self.assertEqual(value,{'method':'registered','pid':123});direct.assert_not_called()
  self.assertEqual(activate.call_args.args[0],'OpenAI.Codex_test!App');self.assertEqual(activate.call_args.args[1][0],'--proxy-pac-url=http://127.0.0.1:32100/fixture/browser.pac')
  args=query.call_args.args[0];self.assertNotIn(old,args[-1]);self.assertEqual(query.call_args.kwargs['env']['QINGLIAN_APP_PACKAGE'],'OpenAI.Codex')
 def test_invalid_or_missing_package_metadata_never_falls_back_to_unsafe_exe(self):
  for executable in (r'..\ChatGPT.exe',r'C:\elsewhere\ChatGPT.exe',r'\\remote\ChatGPT.exe'):
   with self.assertRaises(app_launch.LaunchError):app_launch.validate_package([{'name':'OpenAI.Codex','family':'OpenAI.Codex_test','location':r'C:\Program Files\WindowsApps\OpenAI.Codex_1_x64','id':'App','executable':executable}],'OpenAI.Codex')
  with self.assertRaises(app_launch.LaunchError):app_launch.validate_package([],'OpenAI.Codex')
 def test_regular_exe_os_errors_are_local_and_redacted(self):
  with tempfile.TemporaryDirectory() as d:
   path=Path(d)/'ChatGPT.exe';path.write_bytes(b'fixture');error=PermissionError(13,'private-path-and-message')
   with patch.object(app_launch,'registered_package',return_value=None),patch.object(app_launch.subprocess,'Popen',side_effect=error):
    with self.assertRaises(app_launch.LaunchError) as caught:app_launch.start(path,[],{})
   self.assertIn('B-ACCESS',str(caught.exception));self.assertNotIn('private',str(caught.exception))
 def test_hresults_do_not_expose_windows_exception_details(self):
  self.assertIn('0x80070005',str(app_launch.LaunchError('B-ACTIVATE',-2147024891)))
  self.assertNotIn('runas',app_launch._SCRIPT)

if __name__=='__main__':unittest.main()

# A disposable MSIX desktop fixture proves Windows activation delivers argv.
# This never runs in normal application startup or on a user machine.
def activation_fixture():
 if os.name!='nt' or os.environ.get('GITHUB_ACTIONS')!='true' or os.environ.get('QINGLIAN_CI_WINDOWS')!='1':raise RuntimeError('Disposable GitHub Windows runner only')
 import time,uuid
 root=Path(tempfile.mkdtemp(prefix='qinglian-msix-'));tag=uuid.uuid4().hex[:12];name='Qinglian.LaunchFixture'+tag
 try:
  env={**os.environ,'QINGLIAN_FIXTURE_ROOT':str(root),'QINGLIAN_FIXTURE_NAME':name}
  ps=(Path(sys._MEIPASS)/'resources/source/launch_fixture.ps1') if getattr(sys,'frozen',False) else Path(__file__).with_name('launch_fixture.ps1')
  result=subprocess.run([app_launch.powershell_path(),'-NoProfile','-NonInteractive','-File',str(ps),'-Mode','install'],env=env,capture_output=True,text=True,timeout=90,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
  if result.returncode:raise RuntimeError('CI fixture package setup failed: '+result.stdout[-6000:]+result.stderr[-6000:])
  data=json.loads((root/'package.json').read_text(encoding='utf-8-sig'));output=root/'record with spaces.json'
  url='http://127.0.0.1:32100/11111111111111111111111111111111/browser.pac';args=['--proxy-pac-url='+url,'--disable-quic','--output='+str(output)]
  pid=app_launch.activate(data['aumid'],args);assert pid>0
  deadline=time.monotonic()+15
  while not output.exists() and time.monotonic()<deadline:time.sleep(.1)
  record=json.loads(output.read_text(encoding='utf-8-sig'));assert record['pid']==pid and record['arguments']==args
  print(json.dumps({'registeredDesktopMSIXActivation':True,'pacArgumentsDelivered':True,'outputPathWithSpacesPreserved':True,'processIdVerified':True}))
 finally:
  try:
   subprocess.run([app_launch.powershell_path(),'-NoProfile','-NonInteractive','-File',str(ps),'-Mode','remove'],env={**os.environ,'QINGLIAN_FIXTURE_ROOT':str(root),'QINGLIAN_FIXTURE_NAME':name},capture_output=True,timeout=40,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),check=True)
  finally:
   import shutil;shutil.rmtree(root,ignore_errors=True)
