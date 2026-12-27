"""Shared panel in Chromium; credentials here are synthetic loopback fixtures."""
import json,mimetypes,os,re,sys,time,urllib.parse,shutil
from pathlib import Path
from playwright.sync_api import sync_playwright
render=Path(sys.argv[1]).read_bytes();assets=Path(sys.argv[2]).resolve();user='b'*32;ident='a'*32
with sync_playwright() as p:
 options={'headless':True}
 executable=os.environ.get('QINGLIAN_CHROME') or shutil.which('chromium')
 if executable:options['executable_path']=executable
 browser=p.chromium.launch(**options)
 page=browser.new_page(viewport={'width':1280,'height':1050});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
 state={'posts':[],'allocated':0,'profile_reads':0,'protocol':'socks5','revoked':False,'failed_once':False,'weeklyMiB':262144,'quota_posts':[]}
 def node():return {'id':ident,'userId':user,'userName':'Fixture Account','remark':'代理备注','protocol':state['protocol'],'kind':'export','totalBytes':1048576,'uploadBytes':100,'downloadBytes':200,'expiresAt':int(time.time())+300,'status':'revoked' if state['revoked'] else 'active'}
 def route(r):
  url=urllib.parse.urlsplit(r.request.url);path=url.path
  if url.hostname!='panel.test':raise AssertionError('Unexpected external resource')
  if path in ('/xui/qinglian/manage/proxies','/xui/qinglian/manage/accounts'):r.fulfill(status=200,body=render,content_type='text/html; charset=utf-8');return
  if path=='/xui/qinglian/api-users':r.fulfill(status=200,json={'users':[{'id':user,'name':'Fixture Account','enabled':True,'historyConsent':True,'quota':{'cumulativeTotalBytes':0,'allocatedBytes':1048576,'weeklyBytes':state['weeklyMiB']*1048576,'remainingBytes':max(0,state['weeklyMiB']-1)*1048576}}]});return
  if path=='/xui/qinglian/api-users/'+user+'/export-quota':
   body=r.request.post_data_json;state['quota_posts'].append(body);state['weeklyMiB']=262144 if body.get('resetDefault') else body['weeklyMiB'];r.fulfill(status=200,json={'quota':{'weeklyBytes':state['weeklyMiB']*1048576}});return
  if path=='/xui/qinglian/selection':r.fulfill(status=200,json={'nodes':[],'selectedId':0});return
  if path=='/xui/qinglian/acceleration':r.fulfill(status=200,json={'installed':False,'enabled':False,'running':False});return
  if path=='/xui/qinglian/exports':
   if r.request.method=='POST':
    body=r.request.post_data_json;state['posts'].append(body);assert body['userId']==user and body['sizeMiB']==1024;assert re.fullmatch(r'[0-9a-f-]{36}',body['requestId'])
    if not state['failed_once']:state['failed_once']=True;state['allocated']+=1;r.fulfill(status=503,json={'error':'fixture response lost after allocation'});return
    if len(state['posts'])==2:assert state['posts'][0]==state['posts'][1]
    else:state['allocated']+=1
    state.update(protocol=body['protocol'],profile_reads=0,revoked=False);r.fulfill(status=200,json={'id':ident});return
   r.fulfill(status=200,json={'nodes':[node()] if state['allocated'] else []});return
  if path=='/xui/qinglian/exports/'+ident+'/profile':
   assert r.request.headers.get('x-requested-with')=='XMLHttpRequest';state['profile_reads']+=1
   if state['profile_reads']==1:r.fulfill(status=202,json={'id':ident,'status':'pending'});return
   proxy={'type':state['protocol'],'host':'192.0.2.10','port':22500,'username':'fixture-user','password':'synthetic-password','tls':False,'udp':False};uri=state['protocol']+'://fixture-user:synthetic-password@192.0.2.10:22500#test'
   r.fulfill(status=200,json={'id':ident,'status':'active','expiresAt':int(time.time())+300,'profile':{'remark':'代理备注','proxy':proxy,'uri':uri,'clientConfig':{}}});return
  if path=='/xui/qinglian/exports/'+ident+'/revoke':state['revoked']=True;r.fulfill(status=200,json={'revoked':True});return
  target=(assets/path.removeprefix('/assets/')).resolve()
  if path.startswith('/assets/') and assets in target.parents and target.is_file():r.fulfill(status=200,body=target.read_bytes(),content_type=mimetypes.guess_type(str(target))[0] or 'application/octet-stream')
  else:r.fulfill(status=404,body='fixture not found')
 page.route('**/*',route);page.goto('https://panel.test/xui/qinglian/manage/proxies')
 page.locator('#proxy-user').click();page.locator('.ant-select-dropdown').get_by_text('Fixture Account',exact=True).click()
 page.locator('#proxy-remark').fill('代理备注');page.locator('#proxy-create').click()
 page.wait_for_function('app.proxyError && !app.proxyBusy')
 page.locator('#proxy-create').click();page.wait_for_function('app.proxyResult && !app.proxyBusy')
 assert state['allocated']==1 and len(state['posts'])==2
 assert page.locator('#proxy-password').get_attribute('type')=='password'
 page.get_by_text('显示连接凭据',exact=True).click();assert page.locator('#proxy-password').input_value()=='synthetic-password'
 with page.expect_download() as download:page.get_by_role('button',name='下载配置 JSON',exact=True).click()
 payload=json.loads(Path(download.value.path()).read_text());assert payload['profile']['proxy']['type']=='socks5' and 'inbound' not in payload['profile']
 page.locator('#proxy-protocol').click();page.locator('.ant-select-dropdown').get_by_text('HTTP · 支持 HTTPS CONNECT',exact=True).click()
 page.locator('#proxy-create').click();page.wait_for_function("app.proxyResult && app.proxyResult.profile.proxy.type==='http' && !app.proxyBusy")
 assert state['allocated']==2 and state['posts'][-1]['requestId']!=state['posts'][0]['requestId']
 page.get_by_role('button',name='刷新节点',exact=True).click();page.wait_for_timeout(100)
 page.get_by_text('查看 / 导出',exact=True).click();page.wait_for_function('app.proxyResult && !app.proxyBusy')
 page.get_by_text('撤销',exact=True).click();page.locator('.ant-popover').get_by_role('button').last.click();page.wait_for_function('!app.proxyResult')
 assert state['revoked']
 page.locator('.ant-popover:visible').wait_for(state='hidden',timeout=5000)
 page.locator('.ant-select-dropdown:visible').wait_for(state='hidden',timeout=5000)
 for width in (390,768):
  page.set_viewport_size({'width':width,'height':1000});page.wait_for_timeout(100)
  assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+2')
 page.goto('https://panel.test/xui/qinglian/manage/accounts')
 page.get_by_text('修改导出额度',exact=True).click();page.locator('#account-export-limit').fill('4096')
 page.locator('.ant-modal:visible').get_by_role('button',name='保存额度').click()
 page.wait_for_function('!app.quotaUser && !app.quotaBusy');assert state['quota_posts'][-1]=={'weeklyMiB':4096,'resetDefault':False}
 page.get_by_text('修改导出额度',exact=True).click();page.get_by_role('button',name='恢复默认 256 GiB / 周').click();page.wait_for_function('!app.quotaUser && !app.quotaBusy')
 assert state['weeklyMiB']==262144 and state['quota_posts'][-1]['resetDefault']
 assert not errors,errors
 browser.close()
print('PASS: panel SOCKS5/HTTP generation, pending readiness, preserved idempotency after lost response, masked credentials, JSON download, revoke and mobile layout; synthetic fixtures only.')
