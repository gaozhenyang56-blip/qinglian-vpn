"""Small authenticated-proxy probe used only by integration/deployment checks."""
import base64,http.client,ipaddress,socket,ssl,struct
class ProxyFailure(RuntimeError):pass
def receive(sock,n):
 data=b''
 while len(data)<n:
  block=sock.recv(n-len(data))
  if not block:raise ProxyFailure('PROXY_CLOSED')
  data+=block
 return data
def connect_proxy(proxy,host,port,auth=True,wrong=False):
 sock=socket.create_connection((proxy['host'],int(proxy['port'])),timeout=8)
 try:
  username=proxy['username'];password='wrong-fixture-password' if wrong else proxy['password']
  if proxy['type']=='socks5':
   sock.sendall(bytes((5,1,2 if auth else 0)))
   if receive(sock,2)!=bytes((5,2)):raise ProxyFailure('AUTH_REJECTED')
   user=username.encode();secret=password.encode();sock.sendall(bytes((1,len(user)))+user+bytes((len(secret),))+secret)
   if receive(sock,2)!=bytes((1,0)):raise ProxyFailure('AUTH_REJECTED')
   try:
    addr=ipaddress.ip_address(host);target=bytes((1 if addr.version==4 else 4,))+addr.packed
   except ValueError:
    name=host.encode('idna');target=bytes((3,len(name)))+name
   sock.sendall(bytes((5,1,0))+target+struct.pack('!H',port));reply=receive(sock,4)
   if reply[1]!=0:raise ProxyFailure('CONNECT_REJECTED')
   size=4 if reply[3]==1 else 16 if reply[3]==4 else receive(sock,1)[0] if reply[3]==3 else 0
   if not size:raise ProxyFailure('INVALID_PROXY_REPLY')
   receive(sock,size+2)
  elif proxy['type']=='http':
   authority=('['+host+']') if ':' in host else host;authority+=':'+str(port)
   headers=f'CONNECT {authority} HTTP/1.1\r\nHost: {authority}\r\n'
   if auth:headers+='Proxy-Authorization: Basic '+base64.b64encode((username+':'+password).encode()).decode()+'\r\n'
   sock.sendall((headers+'\r\n').encode('ascii'));response=b''
   while b'\r\n\r\n' not in response:
    response+=receive(sock,1)
    if len(response)>16384:raise ProxyFailure('INVALID_PROXY_REPLY')
   status=response.split(b'\r\n',1)[0].split()
   if len(status)<2 or status[1]!=b'200':raise ProxyFailure('AUTH_REJECTED' if len(status)>1 and status[1]==b'407' else 'CONNECT_REJECTED')
  else:raise ProxyFailure('UNSUPPORTED_PROXY')
  return sock
 except BaseException:sock.close();raise
def get_https(proxy,host,path,port=443,context=None):
 raw=connect_proxy(proxy,host,port)
 try:
  with (context or ssl.create_default_context()).wrap_socket(raw,server_hostname=host) as sock:
   authority=host if port==443 else host+':'+str(port)
   sock.sendall(f'GET {path} HTTP/1.1\r\nHost: {authority}\r\nConnection: close\r\n\r\n'.encode('ascii'))
   response=http.client.HTTPResponse(sock);response.begin();body=response.read(65536)
   return response.status,body
 finally:raw.close()
