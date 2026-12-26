"""Real authentication, HTTP CONNECT and lifecycle tests. Public loopback fixtures only."""
import copy,http.server,json,os,socket,sqlite3,ssl,sys,tempfile,threading,time,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from export_engine import ExportEngine,native_domain_target
from test_export_engine import LocalEngine,FIX,Origin
from forward_probe import ProxyFailure,connect_proxy,get_https
class SmallOrigin(http.server.BaseHTTPRequestHandler):
 def do_GET(self):
  data=b'fixture'*1000;self.send_response(200);self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
 def log_message(self,*args):pass
class NativeLogTargets(unittest.TestCase):
 def test_http_authority_only_and_other_protocols(self):
  self.assertEqual(native_domain_target('accepted http://user:password@fixture.example:80/private?token=secret [in -> out]'),'fixture.example')
  self.assertEqual(native_domain_target('accepted //fixture.example:443 [in -> out]'),'fixture.example')
  self.assertEqual(native_domain_target('accepted tcp:fixture.example:443 [in -> out]'),'fixture.example:443')
  self.assertEqual(native_domain_target('sniffed domain: fixture.example'),'fixture.example')
  self.assertIsNone(native_domain_target('accepted http://[invalid'))
@unittest.skipUnless(os.environ.get('QINGLIAN_NATIVE_TESTS')=='1','explicit pinned native core required')
class NativeForwardProxies(unittest.TestCase):
 def test_authentication_connect_private_acl_accounting_and_revoke(self):
  with tempfile.TemporaryDirectory() as folder:
   root=Path(folder);state=root/'state.db'
   with sqlite3.connect(state) as db:db.executescript("CREATE TABLE api_users(id TEXT,enabled INT,history_consent INT);INSERT INTO api_users VALUES('fixture',1,1);CREATE TABLE exports(id TEXT PRIMARY KEY,user_id TEXT,protocol TEXT,port INT,total INT,up INT DEFAULT 0,down INT DEFAULT 0,created INT,expires INT,status TEXT,data BLOB,kind TEXT DEFAULT 'export',parent_id INT DEFAULT 0);CREATE TABLE history(id INTEGER PRIMARY KEY,user_id TEXT,node_id TEXT,domain TEXT,bucket INT,first_seen INT,last_seen INT,hits INT,UNIQUE(user_id,node_id,domain,bucket));")
   engine=LocalEngine({'statePath':str(state),'work':str(root/'work'),'xrayBinary':os.environ['QINGLIAN_XRAY']})
   origin=http.server.ThreadingHTTPServer(('127.0.0.1',0),SmallOrigin);ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);ctx.load_cert_chain(FIX/'tls-server-cert.pem',FIX/'tls-server-key.pem');origin.socket=ctx.wrap_socket(origin.socket,server_side=True);threading.Thread(target=origin.serve_forever,daemon=True).start()
   try:
    for protocol in ('socks5','http'):
     with self.subTest(protocol=protocol):
      profile=json.loads((Path(os.environ['QINGLIAN_EXPORT_PROFILES'])/(protocol+'.json')).read_text());ident=protocol+'authfixture';port=engine.free_port();profile['inbound']['port']=port;profile['inbound']['tag']='export-'+ident
      proxy=copy.deepcopy(profile['proxy']);proxy.update(host='127.0.0.1',port=port)
      with engine.db() as db:db.execute("INSERT INTO exports(id,user_id,protocol,port,total,created,expires,status,data) VALUES(?,'fixture',?,?,10000000,?,?,'pending',?)",(ident,protocol,port,int(time.time()),int(time.time())+300,json.dumps(profile)))
      engine.tick();self.assertIn(ident,engine.children)
      for auth,wrong in ((False,False),(True,True)):
       with self.assertRaises((ProxyFailure,ConnectionError)):connect_proxy(proxy,'127.0.0.1',origin.server_port,auth=auth,wrong=wrong)
      status,body=get_https(proxy,'127.0.0.1','/',origin.server_port,ssl.create_default_context(cafile=FIX/'tls-ca.pem'))
      self.assertEqual(status,200);self.assertTrue(body.startswith(b'fixture'))
      engine.tick()
      with engine.db() as db:
       used=db.execute('SELECT up,down FROM exports WHERE id=?',(ident,)).fetchone();self.assertGreater(used['up'],0);self.assertGreater(used['down'],0)
       db.execute("UPDATE exports SET status='revoked' WHERE id=?",(ident,))
      engine.tick();self.assertNotIn(ident,engine.children)
      with self.assertRaises((ProxyFailure,ConnectionError,OSError)):connect_proxy(proxy,'127.0.0.1',origin.server_port)
      # Relaunch with the real production private-network ACL, still on loopback.
      ident+='acl';profile['inbound']['tag']='export-'+ident;newport=engine.free_port();profile['inbound']['port']=newport;proxy['port']=newport
      with engine.db() as db:db.execute("INSERT INTO exports(id,user_id,protocol,port,total,created,expires,status,data) VALUES(?,'fixture',?,?,10000000,?,?,'pending',?)",(ident,protocol,newport,int(time.time()),int(time.time())+300,json.dumps(profile)))
      engine.acl=lambda:ExportEngine.acl(engine);engine.tick()
      with self.assertRaises((ProxyFailure,ConnectionError,OSError)):get_https(proxy,'127.0.0.1','/',origin.server_port,ssl.create_default_context(cafile=FIX/'tls-ca.pem'))
      with engine.db() as db:db.execute("UPDATE exports SET status='revoked' WHERE id=?",(ident,))
      engine.tick();engine.acl=lambda:['192.0.2.0/24']
   finally:engine.close();origin.shutdown();origin.server_close()
if __name__=='__main__':unittest.main()
