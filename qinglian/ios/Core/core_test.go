package qcore

import (
	"encoding/pem"
	"io"
	"net"
	"net/http"
	"net/http/httptest"
	"sync/atomic"
	"testing"
	"time"
)

func TestVerifyRejectsNonHTTPS(t *testing.T) {
	for _, s := range []string{"http://example.com", "https://user:secret@example.com", "bad"} {
		if Verify(s, "", "", "") == nil {
			t.Fatal("unsafe endpoint")
		}
	}
}

func TestVerifyUsesCONNECTAndStrictTLS(t *testing.T) {
	var hits atomic.Int32
	origin := httptest.NewTLSServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Header.Get("Authorization") != "Bearer fixture-token" || r.Header.Get("X-Qinglian-Device") != "fixture-device" {
			t.Error("request credentials not forwarded to target")
		}
		w.Header().Set("X-Qinglian-Speed", "server-v1")
		w.Header().Set("Content-Length", "1")
		w.Write([]byte{0})
	}))
	defer origin.Close()
	listener, err := net.Listen("tcp", "127.0.0.1:10809")
	if err != nil {
		t.Fatal("fixture proxy port unavailable")
	}
	proxy := &http.Server{Handler: http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Method != "CONNECT" || r.Host != origin.Listener.Addr().String() {
			http.Error(w, "fixture only", 403)
			return
		}
		hits.Add(1)
		remote, err := net.DialTimeout("tcp", origin.Listener.Addr().String(), time.Second)
		if err != nil {
			t.Error(err)
			return
		}
		defer remote.Close()
		client, _, err := w.(http.Hijacker).Hijack()
		if err != nil {
			t.Error(err)
			return
		}
		defer client.Close()
		io.WriteString(client, "HTTP/1.1 200 Connection Established\r\n\r\n")
		go func() { io.Copy(remote, client); remote.Close() }()
		io.Copy(client, remote)
	})}
	go proxy.Serve(listener)
	defer proxy.Close()
	ca := pem.EncodeToMemory(&pem.Block{Type: "CERTIFICATE", Bytes: origin.Certificate().Raw})
	if err := Verify(origin.URL+"/speed?bytes=1", "fixture-token", "fixture-device", string(ca)); err != nil {
		t.Fatal(err)
	}
	if hits.Load() != 1 {
		t.Fatal("verification did not traverse the explicit proxy")
	}
	if Verify(origin.URL+"/speed?bytes=1", "fixture-token", "fixture-device", "") == nil {
		t.Fatal("untrusted TLS certificate accepted")
	}
}
