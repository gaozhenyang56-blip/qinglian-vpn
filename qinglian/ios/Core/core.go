// Package qcore is the narrow Go/Swift bridge. No shell or arbitrary config API.
package qcore

import (
	"crypto/tls"
	"crypto/x509"
	"encoding/json"
	"errors"
	"github.com/sagernet/sing-box/experimental/libbox"
	"io"
	"net/http"
	"net/url"
	"os"
	"path/filepath"
	"sync"
	"time"
)

type Host interface {
	ConfigureTunnel() error
	InterfaceName() string
	InterfaceIndex() int32
	InterfaceExpensive() bool
	InterfaceConstrained() bool
	InterfacesJSON() string
}
type Engine struct {
	mu     sync.Mutex
	server *libbox.CommandServer
	path   string
}

func NewEngine(host Host, path string) (*Engine, error) {
	if host == nil || !filepath.IsAbs(path) {
		return nil, errors.New("I-SETUP")
	}
	for _, p := range []string{path, filepath.Join(path, "tmp")} {
		if err := os.MkdirAll(p, 0700); err != nil {
			return nil, errors.New("I-STORAGE")
		}
	}
	err := libbox.Setup(&libbox.SetupOptions{BasePath: path, WorkingPath: path, TempPath: filepath.Join(path, "tmp"), LogMaxLines: 0, OomKillerEnabled: true, CrashReportSource: "qinglian"})
	if err != nil {
		return nil, errors.New("I-SETUP")
	}
	p := &platform{host: host}
	s, err := libbox.NewCommandServer(p, p)
	if err != nil {
		return nil, errors.New("I-CORE")
	}
	return &Engine{server: s, path: path}, nil
}
func (e *Engine) Start(config string) error {
	e.mu.Lock()
	defer e.mu.Unlock()
	if e.server == nil {
		return errors.New("I-CLOSED")
	}
	if libbox.CheckConfig(config) != nil {
		return errors.New("I-CONFIG")
	}
	// No gRPC listener: only the in-process service is started.
	if e.server.StartOrReloadService(config, &libbox.OverrideOptions{}) != nil {
		return errors.New("I-CORE")
	}
	return nil
}
func (e *Engine) Close() {
	e.mu.Lock()
	defer e.mu.Unlock()
	if e.server != nil {
		e.server.Close()
		e.server = nil
	}
	os.RemoveAll(e.path)
}
func CheckConfig(config string) error {
	if libbox.CheckConfig(config) != nil {
		return errors.New("I-CONFIG")
	}
	return nil
}

// Verify always uses the probe inbound, whose first rule forces proxy.
func Verify(endpoint, token, device, ca string) error {
	u, err := url.Parse(endpoint)
	if err != nil || u.Scheme != "https" || u.Host == "" || u.User != nil {
		return errors.New("I-VERIFY")
	}
	roots, err := x509.SystemCertPool()
	if err != nil {
		roots = x509.NewCertPool()
	}
	if ca != "" {
		roots = x509.NewCertPool()
		if !roots.AppendCertsFromPEM([]byte(ca)) {
			return errors.New("I-TLS")
		}
	}
	proxy, _ := url.Parse("http://127.0.0.1:10809")
	t := &http.Transport{Proxy: http.ProxyURL(proxy), TLSClientConfig: &tls.Config{RootCAs: roots, MinVersion: tls.VersionTLS12}, DisableKeepAlives: true}
	defer t.CloseIdleConnections()
	c := &http.Client{Timeout: 15 * time.Second, Transport: t, CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}
	r, _ := http.NewRequest("GET", endpoint, nil)
	r.Header.Set("Authorization", "Bearer "+token)
	r.Header.Set("X-Qinglian-Device", device)
	r.Header.Set("Accept-Encoding", "identity")
	v, err := c.Do(r)
	if err != nil {
		return errors.New("I-VERIFY")
	}
	defer v.Body.Close()
	b, err := io.ReadAll(io.LimitReader(v.Body, 2))
	if err != nil || v.StatusCode != 200 || len(b) != 1 || v.Header.Get("X-Qinglian-Speed") != "server-v1" || v.ContentLength != 1 {
		return errors.New("I-VERIFY")
	}
	return nil
}

type platform struct {
	host Host
	mu   sync.Mutex
	stop chan struct{}
}

var _ libbox.PlatformInterface = (*platform)(nil)
var _ libbox.CommandServerHandler = (*platform)(nil)

func (p *platform) LocalDNSTransport() libbox.LocalDNSTransport { return nil }
func (p *platform) UsePlatformAutoDetectInterfaceControl() bool { return false }
func (p *platform) AutoDetectInterfaceControl(int32) error      { return nil }
func (p *platform) OpenTun(libbox.TunOptions) (int32, error) {
	if p.host.ConfigureTunnel() != nil {
		return -1, errors.New("I-TUN")
	}
	fd := tunnelFD()
	if fd < 0 {
		return -1, errors.New("I-TUN-FD")
	}
	return fd, nil
}
func (p *platform) FindConnectionOwner(int32, string, int32, string, int32) (*libbox.ConnectionOwner, error) {
	return nil, errors.New("unsupported")
}
func (p *platform) StartDefaultInterfaceMonitor(l libbox.InterfaceUpdateListener) error {
	p.mu.Lock()
	defer p.mu.Unlock()
	if p.stop != nil {
		return errors.New("already monitoring")
	}
	stop := make(chan struct{})
	p.stop = stop
	update := func() {
		l.UpdateDefaultInterface(p.host.InterfaceName(), p.host.InterfaceIndex(), p.host.InterfaceExpensive(), p.host.InterfaceConstrained())
	}
	update()
	go func() {
		t := time.NewTicker(time.Second * 2)
		defer t.Stop()
		for {
			select {
			case <-stop:
				return
			case <-t.C:
				update()
			}
		}
	}()
	return nil
}
func (p *platform) CloseDefaultInterfaceMonitor(libbox.InterfaceUpdateListener) error {
	p.mu.Lock()
	defer p.mu.Unlock()
	if p.stop != nil {
		close(p.stop)
		p.stop = nil
	}
	return nil
}

type stringsIterator struct{ v []string }

func (i *stringsIterator) Len() int32    { return int32(len(i.v)) }
func (i *stringsIterator) HasNext() bool { return len(i.v) > 0 }
func (i *stringsIterator) Next() string {
	if len(i.v) == 0 {
		return ""
	}
	v := i.v[0]
	i.v = i.v[1:]
	return v
}

type interfacesIterator struct{ v []*libbox.NetworkInterface }

func (i *interfacesIterator) HasNext() bool { return len(i.v) > 0 }
func (i *interfacesIterator) Next() *libbox.NetworkInterface {
	if len(i.v) == 0 {
		return nil
	}
	v := i.v[0]
	i.v = i.v[1:]
	return v
}
func (p *platform) GetInterfaces() (libbox.NetworkInterfaceIterator, error) {
	var values []struct {
		Name      string
		Index     int32
		MTU       int32
		Flags     int32
		Addresses []string
	}
	if json.Unmarshal([]byte(p.host.InterfacesJSON()), &values) != nil {
		return nil, errors.New("I-INTERFACE")
	}
	result := &interfacesIterator{}
	for _, i := range values {
		result.v = append(result.v, &libbox.NetworkInterface{Index: i.Index, MTU: i.MTU, Name: i.Name, Flags: i.Flags, Addresses: &stringsIterator{i.Addresses}, DNSServer: &stringsIterator{}, Gateway: &stringsIterator{}, Type: libbox.InterfaceTypeOther})
	}
	return result, nil
}
func (p *platform) UnderNetworkExtension() bool                              { return true }
func (p *platform) IncludeAllNetworks() bool                                 { return false }
func (p *platform) ReadWIFIState() *libbox.WIFIState                         { return nil }
func (p *platform) ClearDNSCache()                                           {}
func (p *platform) SendNotification(*libbox.Notification) error              { return nil }
func (p *platform) CancelNotification(string, int32) error                   { return nil }
func (p *platform) StartNeighborMonitor(libbox.NeighborUpdateListener) error { return nil }
func (p *platform) CloseNeighborMonitor(libbox.NeighborUpdateListener) error { return nil }
func (p *platform) RegisterMyInterface(string)                               {}
func (p *platform) UsePlatformShell() bool                                   { return false }
func (p *platform) CheckPlatformShell() error                                { return errors.New("unsupported") }
func (p *platform) OpenShellSession(*libbox.PlatformUser, string, libbox.StringIterator, string, int32, int32) (libbox.ShellSession, error) {
	return nil, errors.New("unsupported")
}
func (p *platform) LookupUser(string) (*libbox.PlatformUser, error) {
	return nil, errors.New("unsupported")
}
func (p *platform) LookupSFTPServer() (string, error)     { return "", errors.New("unsupported") }
func (p *platform) ReadSystemSSHHostKey() (string, error) { return "", errors.New("unsupported") }
func (p *platform) TailscaleHostname() string             { return "" }
func (p *platform) UsePlatformBridge() bool               { return false }
func (p *platform) CreateBridge(*libbox.BridgeOptions) (libbox.BridgeSession, error) {
	return nil, errors.New("unsupported")
}
func (p *platform) ServiceStop() error   { return errors.New("unsupported") }
func (p *platform) ServiceReload() error { return errors.New("unsupported") }
func (p *platform) GetSystemProxyStatus() (*libbox.SystemProxyStatus, error) {
	return &libbox.SystemProxyStatus{}, nil
}
func (p *platform) SetSystemProxyEnabled(bool) error { return errors.New("unsupported") }
func (p *platform) TriggerNativeCrash() error        { return errors.New("unsupported") }
func (p *platform) WriteDebugMessage(string)         {}
func (p *platform) ConnectSSHAgent() (int32, error)  { return -1, errors.New("unsupported") }
