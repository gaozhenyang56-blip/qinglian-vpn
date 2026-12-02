"""Windows desktop client; shares strict control API/probe/routing with Ubuntu."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
import urllib.parse
import uuid
import zipfile
import win_platform as platform
import probe

try: import server_config
except ModuleNotFoundError:
    _spec=importlib.util.spec_from_file_location('server_config',Path(__file__).resolve().parents[1]/'ubuntu/server_config.py')
    server_config=importlib.util.module_from_spec(_spec);sys.modules['server_config']=server_config;_spec.loader.exec_module(server_config)

try: import shared_runtime as common
except ModuleNotFoundError:
    spec=importlib.util.spec_from_file_location('shared_runtime',Path(__file__).resolve().parents[1]/'ubuntu/runtime.py')
    common=importlib.util.module_from_spec(spec); sys.modules['shared_runtime']=common; spec.loader.exec_module(common)

ROOT=Path(getattr(sys,'_MEIPASS',Path(__file__).resolve().parent))/'resources'
common.ROOT=ROOT; common.STATE=platform.STATE
common.save=platform.save; common.read=platform.read; common.device_identity=platform.identity
common.ProxySettings=platform.ProxySettings; common.spawn=platform.spawn; common.stop_process=platform.stop_process
save=platform.save; read=platform.read; STATE=platform.STATE; CONSENT=common.CONSENT

def v2_config(node,rule):
    args=[str(ROOT/'jre/bin/java.exe'),'-Dfile.encoding=UTF-8','-cp',os.pathsep.join([str(ROOT/'node-config.jar'),str(ROOT/'json.jar')]),'NodeConfigCli']
    if rule: args.append('bypass-cn')
    result=subprocess.run(args,input=json.dumps(node),encoding='utf-8',capture_output=True,timeout=15,creationflags=platform.NO_WINDOW)
    if result.returncode: raise RuntimeError('面板节点配置不受支持或证书不安全')
    config=json.loads(result.stdout)
    # V2Fly's Windows getCertPool ignores embedded verify CAs unless this is
    # explicit. Restrict private-CA channels to their supplied CA, keeping
    # allowInsecure=false and certificate hostname validation intact.
    for outbound in config['outbounds']:
        tls=outbound.get('streamSettings',{}).get('tlsSettings',{})
        if tls.get('certificates'): tls['disableSystemRoot']=True
    for inbound in config['inbounds']: inbound['sniffing']={'enabled':True,'destOverride':['http','tls']}
    config['log']={'loglevel':'none'}
    return config
common.v2_config=v2_config

def spawn(args,**kwargs):
    # Shared runtime names are platform neutral; Windows binaries have .exe.
    args=list(args)
    if Path(args[0]).name in ('v2ray','hysteria'): args[0]+='.exe'
    return platform.spawn(args,**kwargs)
common.spawn=spawn

_port_free=common.port_free
def port_free(port):
    # Winsock SO_REUSEADDR can bind over an existing listener. Check it first;
    # never mistake another proxy's listening port for our newly started core.
    try:
        with common.socket.create_connection(('127.0.0.1',port),.2):
            raise RuntimeError('本地代理端口已被占用，请先关闭其他代理')
    except OSError: _port_free(port)
common.port_free=port_free

class Api(common.Api):
    hold_session=False
    user_agent='Qinglian/Windows-preview1'
    def begin(self):
        # An automatic transport fallback must not mint a fresh 64 GiB guest.
        if not self.account and self.guest is None: super().begin()
    def end(self):
        if not self.hold_session: super().end()
    def verify_proxy(self,cancel=None,cold_hy2=False):
        try: probe.verify(self,cancel,cold_hy2)
        except probe.Cancelled: raise common.ProbeCancelled('已取消连接') from None
    def current(self,path,body=None):
        value=super().current(path,body)
        if path=='profile' and getattr(self,'tun_required',False) and value.get('ready'):
            host=urllib.parse.urlsplit(self.config['url']).hostname
            nodes=[value.get('node',{}),(value.get('acceleration') or {}).get('node',{})]
            if any(node and node.get('add')!=host for node in nodes): raise RuntimeError('TUN 仅支持面板同服务器节点，请使用系统代理模式')
        return value

def may_fallback(error):
    # Permission/quota/auth/TLS errors are never treated as a blocked UDP route.
    return any('['+code+']' in error for code in ('H-TIMEOUT','H-VERIFY','H-CORE','H502','H503','H504'))

# Preserve only fixed local startup categories, never arbitrary OS/URL text.
class PostTunProbe(RuntimeError):
    def __init__(self,cause):self.cause=cause;super().__init__('post-TUN verification failed')

class StartupError(RuntimeError):
    def __init__(self,code):self.code=code;super().__init__(code)
_STARTUP_MESSAGES={
 'S-TUN-AUTH':'管理员授权被取消或未完成',
 'S-TUN-CONFLICT':'已有轻连适配器或其他 VPN 正在使用路由',
 'S-TUN-UPSTREAM':'找不到可用的物理网络或服务器直达路由',
 'S-TUN-INTEGRITY':'TUN 资源校验失败，请重新更新程序',
 'S-TUN-DRIVER':'TUN 引擎或驱动未能启动',
 'S-TUN-ADDRESS':'TUN 地址尚未就绪或 IPv6 配置不可用',
 'S-TUN-ROUTES':'无法建立本应用的临时路由',
 'S-TUN-DNS':'无法配置本应用适配器的 DNS',
 'S-TUN':'TUN 启动超时或本地通信失败',
 'S-PROXY-STATE':'系统代理恢复记录不可用，请退出轻连后重新打开',
 'S-PROXY-CHANGED':'其他程序改变了代理地址、PAC 或绕行配置，请关闭该代理后重连',
 'S-PROXY-WRITE':'无法切换本用户的系统代理设置',
}
_original_failure=common.connection_failure
def windows_failure(error,phase,accelerated):
    if isinstance(error,PostTunProbe):return _original_failure(error.cause,'verify',accelerated)
    if isinstance(error,StartupError) and error.code in _STARTUP_MESSAGES:return '连接失败 ['+error.code+']，'+_STARTUP_MESSAGES[error.code]
    return _original_failure(error,phase,accelerated)
common.connection_failure=windows_failure

def startup_tun(session,cancel):
    try:return session.start(cancel)
    except Exception as error:
        import re
        match=re.search(r'\[(S-TUN(?:-[A-Z]+)?)\]',str(error))
        code=match.group(1) if match and match.group(1) in _STARTUP_MESSAGES else 'S-TUN'
        raise StartupError(code) from None

def switch_browser_proxy(proxy):
    try:proxy.enable_tun_only()
    except platform.ProxyTransitionError as error:raise StartupError(error.code) from None
    except Exception:raise StartupError('S-PROXY-WRITE') from None

class Connection(common.Connection):
    def start(self,mode='compat',performance=True,rule=True,tun=False,browser_direct=False,skip_connection_check=False):
        if mode not in ('compat','hy2','auto'): raise ValueError('不支持的连接模式')
        if self.thread and self.thread.is_alive(): raise RuntimeError('请等待当前连接操作完成')
        self.skip_connection_check=skip_connection_check is True
        self.mode=mode; self.tun_requested=tun; self.api.tun_required=tun
        self.browser_direct=bool(tun and browser_direct);self.browser_session=None
        if self.browser_direct and not getattr(self,'browser_pac',None):
            from browser_pac import BrowserPAC
            self.browser_pac=BrowserPAC()
        self.proxy=platform.ProxySettings()
        super().start(mode!='compat',performance,False if tun else rule,False)
    def verify_connection(self,accelerated):
        if self.cancel.is_set(): raise common.ProbeCancelled('已取消连接')
        if getattr(self,'skip_connection_check',False):
            self.notify('state','已跳过连通性检测，正在完成本地连接…')
            return
        super().verify_connection(accelerated)
    def run(self,accelerated,performance,rule,tun):
        notify=self.notify; self.api.hold_session=True
        try:
            choices=[accelerated]+([False] if getattr(self,'mode','compat')=='auto' else [])
            for index,choice in enumerate(choices):
                errors=[]; reached=[False]
                def capture(event,value):
                    if event=='error': errors.append(value)
                    elif event!='stopped':
                        if event=='connected':
                            if getattr(self,'tun_requested',False):
                                from tun_ipc import TunSession
                                self.connected=False; notify('state','正在请求管理员授权并建立 TUN…')
                                helper=startup_tun(TunSession(server=urllib.parse.urlsplit(self.api.config['url']).hostname,browser_direct=getattr(self,'browser_direct',False),browser_pac=getattr(self,'browser_pac',None),on_status=lambda v:notify('browser',v)),self.cancel); self.browser_session=helper; self.procs.append(helper)
                                if getattr(self,'browser_direct',False):switch_browser_proxy(self.proxy)
                                elif getattr(helper,'browser_direct',False):helper.disable_browser()
                                try:self.verify_connection(choice)
                                except Exception as error:
                                    raise PostTunProbe(error) from None
                                if self.cancel.is_set(): raise common.ProbeCancelled('已取消连接')
                                self.connected=True; value=value.split(' · ')[0]+' · TUN 全局'
                            if getattr(self,'skip_connection_check',False): value+=' · 未验证链路'
                            reached[0]=True
                        notify(event,value)
                self.notify=capture
                super().run(choice,performance,rule,False)
                if self.cancel.is_set() or reached[0]:
                    if errors and not self.cancel.is_set(): notify('error',errors[-1])
                    break
                if index+1<len(choices) and errors and may_fallback(errors[-1]):
                    notify('warning','HY2 验证未通过，正在用同一会话尝试兼容通道…')
                    continue
                if errors: notify('error',errors[-1])
                break
        except Exception:
            if not self.cancel.is_set(): notify('error','连接已停止 [S-CLEANUP]，请检查 Windows 代理设置')
        finally:
            self.notify=notify; self.api.hold_session=False
            # Registry recovery must not prevent native cleanup if it fails.
            failed=False
            for process in reversed(self.procs):
                try: platform.stop_process(process)
                except Exception: failed=True
            self.procs.clear()
            try: self.proxy.close()
            except Exception: failed=True
            try: self.api.end()
            except Exception: failed=True
            self.connected=False
            if failed: notify('error','连接已停止，但清理未全部确认 [S-CLEANUP]，请检查 Windows 代理设置')
            notify('stopped','已断开')
    def restore_browser_proxy(self):
        helper=getattr(self,'browser_session',None)
        if helper:helper.disable_browser()
        self.browser_direct=False
    def launch_browser_direct(self,path):
        if not self.connected or not getattr(self,'tun_requested',False) or not getattr(self,'browser_direct',False):raise RuntimeError('请先开启浏览器直连并连接 TUN')
        from app_launch import start,LaunchError
        if not str(path).strip():raise LaunchError('B-PATH')
        path=Path(path)
        env={k:v for k,v in os.environ.items() if k.lower() not in ('http_proxy','https_proxy','all_proxy','no_proxy','webview2_additional_browser_arguments')}
        # PAC separates browser URL policy before TLS/ECH; TUN identifies only
        # network services launched with this exact per-GUI loopback PAC.
        return start(path,['--proxy-pac-url='+self.browser_pac.url,'--disable-quic'],env)
    def launch_chatgpt(self,path):
        if not self.connected: raise RuntimeError('请先连接轻连')
        path=Path(path)
        if not path.is_file() or path.suffix.lower()!='.exe': raise RuntimeError('请选择 ChatGPT 的可执行文件')
        if getattr(self,'browser_direct',False):
            raise RuntimeError('浏览器直连时请完全退出 Codex/ChatGPT，再使用“为 TUN 浏览器直连启动”')
        env=os.environ.copy()
        for key in ('http_proxy','https_proxy','HTTP_PROXY','HTTPS_PROXY'): env[key]='http://127.0.0.1:10809'
        env['ALL_PROXY']=env['all_proxy']='socks5h://127.0.0.1:10808'
        env['NO_PROXY']=env['no_proxy']='localhost,127.0.0.1,::1'
        env['WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS']='--proxy-server=http://127.0.0.1:10809 --proxy-bypass-list=localhost;127.0.0.1;[::1] --disable-quic'
        subprocess.Popen([str(path),'--proxy-server=http://127.0.0.1:10809','--proxy-bypass-list=localhost;127.0.0.1;[::1]','--disable-quic'],env=env,creationflags=platform.NO_WINDOW,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)

def export_node(api,details,path):
    pending=read(api.pending_path,{})
    if any(pending.get(k)!=v for k,v in details.items()):
        pending=dict(details,requestId=str(uuid.uuid4())); save(api.pending_path,pending)
    result=api.request('exports/nodes',pending)
    for _ in range(20):
        match=next((n for n in api.request('exports/nodes').get('nodes',[]) if n.get('id')==result['id']),{})
        if match.get('status')=='error': raise RuntimeError('节点启动失败，申请已保留，请勿重复创建')
        profile=match.get('profile',{})
        if all(k in profile for k in ('node','uri','caPem','clientConfig')): break
        time.sleep(.5)
    else: raise RuntimeError('配置尚未就绪，请稍后用相同参数重试，不会重复扣额')
    with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED) as output:
        for name,value in [('node.json',profile['node']),('share-uri.txt',profile['uri']),('qinglian-ca.pem',profile['caPem']),('client-config.json',profile['clientConfig'])]:
            output.writestr(name,json.dumps(value,ensure_ascii=False,indent=2) if isinstance(value,dict) else value)
    (api.pending_path).unlink(missing_ok=True)
    return '节点已保存；导出文件含节点凭据，请妥善保存。'
