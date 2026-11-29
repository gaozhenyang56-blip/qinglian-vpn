"""Launch registered OpenAI MSIX apps through Windows activation, never runas.
No WindowsApps ACL changes, shell command interpolation or registry mutation.
"""
import ctypes
from ctypes import wintypes
import json,os,re,subprocess,sys,threading,uuid
from pathlib import Path,PureWindowsPath

class LaunchError(RuntimeError):
    def __init__(self,code,number=None):
        messages={
         'B-PATH':'应用路径不可用，请重新选择 Codex/ChatGPT 程序',
         'B-PACKAGE':'无法识别当前 Windows 用户安装的 Codex/ChatGPT，请确认应用已安装',
         'B-ACCESS':'Windows 拒绝直接运行该应用，请选择当前安装版本或使用商店版启动',
         'B-ELEVATION':'该程序要求额外管理员权限，请选择正常安装的 Codex/ChatGPT',
         'B-START':'Windows 未能启动应用',
         'B-ACTIVATE':'Windows 注册应用启动失败',
         'B-METADATA':'无法读取商店应用信息，请确认应用安装完整',
        }
        if code not in messages:code='B-START'
        self.code=code;self.number=number
        detail=(' / 0x%08X'%(number&0xffffffff)) if number is not None else ''
        super().__init__(messages[code]+' ['+code+detail+']')

_NAMES=('OpenAI.Codex','OpenAI.ChatGPT-Desktop','OpenAI.ChatGPT')
def package_hint(path):
    parts=PureWindowsPath(str(path)).parts
    for i,p in enumerate(parts):
        if p.lower()=='windowsapps' and i+1<len(parts):
            folder=parts[i+1].lower()
            return next((n for n in _NAMES if folder.startswith(n.lower()+'_')),None)
    return None

_SCRIPT=r'''
$env:PSModulePath=Join-Path $PSHOME Modules
$ErrorActionPreference='Stop';[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false)
$name=$env:QINGLIAN_APP_PACKAGE
if($name -notin @('OpenAI.Codex','OpenAI.ChatGPT-Desktop','OpenAI.ChatGPT')){throw 'Package rejected'}
$items=@(Get-AppxPackage -Name $name|Sort-Object Version -Descending|ForEach-Object {
 $p=$_;$m=Get-AppxPackageManifest -Package $p.PackageFullName
 foreach($a in @($m.Package.Applications.Application)) {
  if($a.Executable -and ([IO.Path]::GetFileName([string]$a.Executable) -ieq 'ChatGPT.exe')) {
   @{name=$p.Name;family=$p.PackageFamilyName;location=$p.InstallLocation;id=[string]$a.Id;executable=[string]$a.Executable}
  }
 }
})
ConvertTo-Json -InputObject $items -Compress
'''
def powershell_path():
    if os.name!='nt':raise LaunchError('B-METADATA')
    api=ctypes.WinDLL('kernel32',use_last_error=True);api.GetSystemDirectoryW.argtypes=[wintypes.LPWSTR,wintypes.UINT];api.GetSystemDirectoryW.restype=wintypes.UINT
    buf=ctypes.create_unicode_buffer(32768)
    if not api.GetSystemDirectoryW(buf,len(buf)):raise LaunchError('B-METADATA')
    return str(Path(buf.value)/'WindowsPowerShell/v1.0/powershell.exe')

def validate_package(items,name):
    if not isinstance(items,list) or len(items)>64:raise LaunchError('B-METADATA')
    for item in items:
        if not isinstance(item,dict) or item.get('name')!=name:continue
        family=item.get('family','');entry=item.get('id','');location=item.get('location','');exe=item.get('executable','')
        if not all(isinstance(v,str) for v in (family,entry,location,exe)):continue
        if not family.lower().startswith(name.lower()+'_') or not re.fullmatch(r'[A-Za-z0-9._-]{1,240}',family) or not re.fullmatch(r'[A-Za-z0-9._-]{1,128}',entry):continue
        base=PureWindowsPath(location);relative=PureWindowsPath(exe)
        if not base.is_absolute() or not relative.parts or relative.is_absolute() or relative.drive or '..' in relative.parts or relative.name.lower()!='chatgpt.exe':continue
        if not any(p.lower()=='windowsapps' for p in base.parts) or not base.name.lower().startswith(name.lower()+'_'):continue
        return {'aumid':family+'!'+entry,'executable':str(base/relative)}
    raise LaunchError('B-PACKAGE')

def registered_package(path):
    name=package_hint(path)
    if not name:return None
    env={**os.environ,'QINGLIAN_APP_PACKAGE':name}
    try:
        result=subprocess.run([powershell_path(),'-NoProfile','-NonInteractive','-Command',_SCRIPT],env=env,capture_output=True,text=True,encoding='utf-8-sig',errors='strict',creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),timeout=15)
        if result.returncode or len(result.stdout)>65536:raise LaunchError('B-METADATA')
        return validate_package(json.loads(result.stdout),name)
    except LaunchError:raise
    except Exception:raise LaunchError('B-METADATA') from None

class GUID(ctypes.Structure):
    _fields_=[('Data1',ctypes.c_uint32),('Data2',ctypes.c_uint16),('Data3',ctypes.c_uint16),('Data4',ctypes.c_ubyte*8)]
    @classmethod
    def parse(cls,value):return cls.from_buffer_copy(uuid.UUID(value).bytes_le)

def activate(aumid,arguments):
    if os.name!='nt':raise LaunchError('B-ACTIVATE')
    if not isinstance(aumid,str) or not re.fullmatch(r'[A-Za-z0-9._-]{1,240}![A-Za-z0-9._-]{1,128}',aumid):raise LaunchError('B-ACTIVATE')
    ole=ctypes.WinDLL('ole32');hr_type=ctypes.c_int32
    ole.CoInitializeEx.argtypes=[ctypes.c_void_p,wintypes.DWORD];ole.CoInitializeEx.restype=hr_type
    ole.CoCreateInstance.argtypes=[ctypes.POINTER(GUID),ctypes.c_void_p,wintypes.DWORD,ctypes.POINTER(GUID),ctypes.POINTER(ctypes.c_void_p)];ole.CoCreateInstance.restype=hr_type
    ole.CoUninitialize.argtypes=[]
    initialized=ole.CoInitializeEx(None,2);interface=ctypes.c_void_p();release=None
    if initialized<0 and (initialized&0xffffffff)!=0x80010106:raise LaunchError('B-ACTIVATE',initialized)
    try:
        cls=GUID.parse('45ba127d-10a8-46ea-8ab7-56ea9078943c');iid=GUID.parse('2e941141-7f97-4756-ba1d-9decde894a3d')
        hr=ole.CoCreateInstance(ctypes.byref(cls),None,4,ctypes.byref(iid),ctypes.byref(interface))
        if hr<0:raise LaunchError('B-ACTIVATE',hr)
        table=ctypes.cast(interface,ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        release=ctypes.WINFUNCTYPE(wintypes.ULONG,ctypes.c_void_p)(table[2])
        call=ctypes.WINFUNCTYPE(hr_type,ctypes.c_void_p,wintypes.LPCWSTR,wintypes.LPCWSTR,wintypes.DWORD,ctypes.POINTER(wintypes.DWORD))(table[3])
        pid=wintypes.DWORD();hr=call(interface,aumid,subprocess.list2cmdline(arguments),2,ctypes.byref(pid))
        if hr<0 or not pid.value:raise LaunchError('B-ACTIVATE',hr)
        return int(pid.value)
    finally:
        if release:release(interface)
        if initialized>=0:ole.CoUninitialize()

_dll_lock=threading.Lock()
def start(path,arguments,env):
    # Resolve registered package first, including when a saved version directory
    # was removed by an automatic Store update. Do not elevate or change ACLs.
    info=registered_package(path)
    if info:
        return {'method':'registered','pid':activate(info['aumid'],arguments)}
    try:
        if not Path(path).is_file() or Path(path).suffix.lower()!='.exe':raise LaunchError('B-PATH')
        with _dll_lock:
            frozen=bool(os.name=='nt' and getattr(sys,'frozen',False));api=None
            if frozen:
                api=ctypes.WinDLL('kernel32',use_last_error=True);api.SetDllDirectoryW.argtypes=[wintypes.LPCWSTR];api.SetDllDirectoryW.restype=wintypes.BOOL
                if not api.SetDllDirectoryW(None):raise LaunchError('B-START',ctypes.get_last_error())
            try:p=subprocess.Popen([str(path),*arguments],env=env,cwd=str(Path(path).parent),creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            finally:
                if api:api.SetDllDirectoryW(str(sys._MEIPASS))
        return {'method':'executable','pid':p.pid}
    except LaunchError:raise
    except OSError as error:
        code=getattr(error,'winerror',None) or getattr(error,'errno',None)
        label='B-ACCESS' if code in (5,13,1920) else 'B-ELEVATION' if code==740 else 'B-PATH' if code in (2,3) else 'B-START'
        raise LaunchError(label,code) from None
