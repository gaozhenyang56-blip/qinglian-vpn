# Disposable CI fixture only. No TLS root certificates or production signing keys.
param([ValidateSet('install','remove')][string]$Mode)
$ErrorActionPreference='Stop'
if ($env:GITHUB_ACTIONS -ne 'true' -or $env:QINGLIAN_CI_WINDOWS -ne '1') {throw 'CI only'}
$env:PSModulePath=Join-Path $PSHOME Modules
Import-Module Microsoft.PowerShell.Security
$root=$env:QINGLIAN_FIXTURE_ROOT;$name=$env:QINGLIAN_FIXTURE_NAME
if (!$root -or $name -notmatch '^Qinglian\.LaunchFixture[0-9a-f]{12}$') {throw 'Invalid fixture scope'}
if ($Mode -eq 'remove') {
 $record=Join-Path $root 'record with spaces.json'
 if(Test-Path $record){$r=Get-Content $record -Raw|ConvertFrom-Json;$p=Get-Process -Id $r.pid -ErrorAction SilentlyContinue;if($p -and $p.ProcessName -eq 'ChatGPT'){$p|Stop-Process -Force}}
 try { Get-AppxPackage -Name $name -ErrorAction SilentlyContinue|Remove-AppxPackage -ErrorAction Stop } finally {
 $thumb=Join-Path $root 'thumb.txt'
 if(Test-Path $thumb){$id=(Get-Content $thumb -Raw).Trim();if($id -match '^[0-9A-F]{40}$'){foreach($store in @('Cert:\CurrentUser\My','Cert:\LocalMachine\TrustedPeople')){$cert=Get-Item "$store\$id" -ErrorAction SilentlyContinue;if($cert -and $cert.Subject -eq 'CN=QinglianLaunchFixture'){$cert|Remove-Item}}}}
 }
 exit 0
}
$stage=Join-Path $root 'package';New-Item -ItemType Directory -Force "$stage/app","$stage/Assets"|Out-Null
$source=@'
using System;using System.IO;using System.Linq;using System.Diagnostics;using System.Web.Script.Serialization;using System.Windows.Forms;
class Fixture {
 [STAThread] static void Main(string[] args){
  string output=args.Where(a=>a.StartsWith("--output=")).Select(a=>a.Substring(9)).FirstOrDefault();
  if(output!=null)File.WriteAllText(output,new JavaScriptSerializer().Serialize(new {pid=Process.GetCurrentProcess().Id,arguments=args}));
  using(var form=new Form()){form.Text="Qinglian disposable activation fixture";form.Width=200;form.Height=100;var timer=new Timer();timer.Interval=30000;timer.Tick+=(a,b)=>form.Close();timer.Start();Application.Run(form);}
 }
}
'@
$cs=Join-Path $root 'fixture.cs';$source|Set-Content $cs -Encoding utf8
$csc="$env:WINDIR/Microsoft.NET/Framework64/v4.0.30319/csc.exe"
& $csc /nologo /target:winexe /platform:x64 /reference:System.Web.Extensions.dll /reference:System.Windows.Forms.dll "/out:$stage/app/ChatGPT.exe" $cs
if($LASTEXITCODE -ne 0){throw 'Fixture compile failed'}
Add-Type -AssemblyName System.Drawing
foreach($entry in @(@('Store.png',50),@('Small.png',44),@('Large.png',150))){$bitmap=New-Object Drawing.Bitmap($entry[1],$entry[1]);try{$g=[Drawing.Graphics]::FromImage($bitmap);$g.Clear([Drawing.Color]::Blue);$g.Dispose();$bitmap.Save("$stage/Assets/$($entry[0])",[Drawing.Imaging.ImageFormat]::Png)}finally{$bitmap.Dispose()}}
$manifest=@"
<?xml version="1.0" encoding="utf-8"?>
<Package xmlns="http://schemas.microsoft.com/appx/manifest/foundation/windows10" xmlns:uap="http://schemas.microsoft.com/appx/manifest/uap/windows10" xmlns:rescap="http://schemas.microsoft.com/appx/manifest/foundation/windows10/restrictedcapabilities" IgnorableNamespaces="uap rescap">
<Identity Name="$name" Publisher="CN=QinglianLaunchFixture" Version="1.0.0.0" ProcessorArchitecture="x64"/>
<Properties><DisplayName>Qinglian launch test</DisplayName><PublisherDisplayName>Qinglian test</PublisherDisplayName><Logo>Assets\Store.png</Logo></Properties>
<Dependencies><TargetDeviceFamily Name="Windows.Desktop" MinVersion="10.0.17763.0" MaxVersionTested="10.0.22621.0"/></Dependencies>
<Resources><Resource Language="en-US"/></Resources>
<Applications><Application Id="App" Executable="app\ChatGPT.exe" EntryPoint="Windows.FullTrustApplication"><uap:VisualElements DisplayName="Qinglian launch test" Description="Disposable test" BackgroundColor="transparent" Square150x150Logo="Assets\Large.png" Square44x44Logo="Assets\Small.png"/></Application></Applications>
<Capabilities><rescap:Capability Name="runFullTrust"/></Capabilities></Package>
"@
$manifest|Set-Content "$stage/AppxManifest.xml" -Encoding utf8
$cert=New-SelfSignedCertificate -Type CodeSigningCert -Subject 'CN=QinglianLaunchFixture' -CertStoreLocation Cert:\CurrentUser\My -KeyExportPolicy NonExportable
$cert.Thumbprint|Set-Content "$root/thumb.txt"
Export-Certificate -Cert $cert -FilePath "$root/fixture.cer"|Out-Null
Import-Certificate -FilePath "$root/fixture.cer" -CertStoreLocation Cert:\LocalMachine\TrustedPeople|Out-Null
$kit=(Get-ChildItem "${env:ProgramFiles(x86)}/Windows Kits/10/bin/*/x64/makeappx.exe"|Sort-Object FullName -Descending|Select-Object -First 1).DirectoryName
if(!$kit){throw 'Windows SDK unavailable'}
& "$kit/makeappx.exe" pack /d $stage /p "$root/fixture.msix" /o
if($LASTEXITCODE -ne 0){throw 'Fixture package failed'}
& "$kit/signtool.exe" sign /fd SHA256 /sha1 $cert.Thumbprint "$root/fixture.msix"
if($LASTEXITCODE -ne 0){throw 'Fixture sign failed'}
Add-AppxPackage -Path "$root/fixture.msix"
$p=Get-AppxPackage -Name $name
@{aumid="$($p.PackageFamilyName)!App"}|ConvertTo-Json -Compress|Set-Content "$root/package.json" -Encoding utf8
