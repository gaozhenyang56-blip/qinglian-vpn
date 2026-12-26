package controller

import (
	"bytes"
	"crypto/tls"
	"encoding/json"
	"html/template"
	"net/http"
	"net/http/httptest"
	"net/url"
	"os"
	"strings"
	"testing"
	"time"

	"github.com/gin-contrib/sessions"
	"github.com/gin-contrib/sessions/cookie"
	"github.com/gin-gonic/gin"
	"x-ui/database/model"
	"x-ui/web/session"
)

func TestQForwardProfilesRequireAuthenticationAndNoCertificateBypass(t *testing.T) {
	a := &QinglianController{cfg: qConfig{ServerAddress: "2001:db8::1"}}
	for _, p := range []string{"socks5", "http"} {
		profile, err := a.exportProfile(p, 22542, strings.Repeat("a", 32), "test / 备注")
		if err != nil {
			t.Fatal(err)
		}
		node := profile["node"].(map[string]interface{})
		in := profile["inbound"].(map[string]interface{})
		settings := in["settings"].(map[string]interface{})
		accounts := settings["accounts"].([]interface{})
		account := accounts[0].(map[string]interface{})
		if len(accounts) != 1 || len(account["pass"].(string)) < 32 || account["user"] != node["username"] || account["pass"] != node["password"] {
			t.Fatal("missing mandatory independent credentials")
		}
		if p == "socks5" && (in["protocol"] != "socks" || settings["auth"] != "password" || settings["udp"] != false) {
			t.Fatal("SOCKS authentication/UDP policy")
		}
		if p == "http" && settings["allowTransparent"] != false {
			t.Fatal("HTTP transparent proxy enabled")
		}
		link, err := url.Parse(profile["uri"].(string))
		if err != nil || link.Scheme != p || link.Host != "[2001:db8::1]:22542" || link.Fragment != "test / 备注" || link.User.Username() != account["user"] {
			t.Fatal("incomplete standard proxy URI")
		}
		pass, has := link.User.Password()
		if !has || pass != account["pass"] {
			t.Fatal("URI credentials mismatch")
		}
		out := profile["clientConfig"].(map[string]interface{})["outbounds"].([]interface{})[0].(map[string]interface{})
		server := out["settings"].(map[string]interface{})["servers"].([]interface{})[0].(map[string]interface{})
		if server["users"] == nil || out["streamSettings"].(map[string]interface{})["security"] != "none" {
			t.Fatal("proxy client configuration incomplete")
		}
		if _, ok := out["streamSettings"].(map[string]interface{})["tlsSettings"]; ok {
			t.Fatal("plaintext proxy disguised as TLS")
		}
		if profile["proxy"].(map[string]interface{})["tls"] != false || !strings.Contains(profile["tlsNotice"].(string), "do not encrypt") {
			t.Fatal("missing transport notice")
		}
	}
	if _, err := a.exportProfile("socks4", 22542, strings.Repeat("a", 32)); err == nil {
		t.Fatal("unsupported protocol silently accepted")
	}
}

func TestQPanelProxyOwnerConsentCredentialsAndQuota(t *testing.T) {
	a, r, token, device := qExportFixture(t)
	a.cfg.OwnerID = 7
	r.Use(sessions.Sessions("panel-proxy-test", cookie.NewStore([]byte(strings.Repeat("s", 32)))))
	r.GET("/owner", func(c *gin.Context) { session.SetLoginUser(c, &model.User{Id: 7}) })
	r.GET("/other", func(c *gin.Context) { session.SetLoginUser(c, &model.User{Id: 8}) })
	r.POST("/panel/exports", a.createExport)
	r.GET("/panel/exports", a.exports)
	r.GET("/panel/exports/:id/profile", a.panelExportProfile)
	var cookies []*http.Cookie
	call := func(method, path, body, origin string, secure, xhr bool) *httptest.ResponseRecorder {
		req := httptest.NewRequest(method, "https://panel.test"+path, strings.NewReader(body))
		req.TLS = nil
		if secure {
			req.TLS = &tls.ConnectionState{ServerName: "panel.test"}
		}
		req.Header.Set("Content-Type", "application/json")
		req.Header.Set("Origin", origin)
		req.Header.Set("Authorization", "Bearer "+token)
		if xhr {
			req.Header.Set("X-Requested-With", "XMLHttpRequest")
		}
		for _, cookie := range cookies {
			req.AddCookie(cookie)
		}
		w := httptest.NewRecorder()
		r.ServeHTTP(w, req)
		return w
	}
	body := `{"userId":"fixture","requestId":"11111111-1111-4111-8111-111111111111","protocol":"socks5","sizeMiB":2,"remark":"Panel SOCKS"}`
	if call("POST", "/panel/exports", body, "https://panel.test", true, true).Code != 401 {
		t.Fatal("App token entered owner endpoint")
	}
	cookies = call("GET", "/other", "", "", true, true).Result().Cookies()
	if call("POST", "/panel/exports", body, "https://panel.test", true, true).Code != 403 {
		t.Fatal("nonowner allocated proxy")
	}
	cookies = call("GET", "/owner", "", "", true, true).Result().Cookies()
	for _, test := range []struct {
		origin      string
		secure, xhr bool
	}{{"", true, true}, {"https://evil.test", true, true}, {"https://panel.test", false, true}, {"https://panel.test", true, false}} {
		if call("POST", "/panel/exports", body, test.origin, test.secure, test.xhr).Code != 403 {
			t.Fatal("HTTPS/CSRF boundary")
		}
	}
	if call("POST", "/panel/exports", body, "https://panel.test", true, true).Code != 403 {
		t.Fatal("admin bypassed user disclosure consent")
	}
	if qExportRequest(r, "POST", "/exports/bind", `{"historyConsent":"domains-permanent-v1"}`, token, device).Code != 200 {
		t.Fatal("fixture consent")
	}
	w := call("POST", "/panel/exports", body, "https://panel.test", true, true)
	if w.Code != 202 {
		t.Fatalf("create status %d", w.Code)
	}
	var created struct {
		ID string `json:"id"`
	}
	json.Unmarshal(w.Body.Bytes(), &created)
	if call("POST", "/panel/exports", body, "https://panel.test", true, true).Code != 200 {
		t.Fatal("idempotent retry failed")
	}
	quota, err := a.exportQuotaValue("fixture")
	if err != nil || quota["allocatedBytes"] != int64(2*1048576) {
		t.Fatal("retry charged twice")
	}
	if call("POST", "/panel/exports", strings.Replace(body, "Panel SOCKS", "another", 1), "https://panel.test", true, true).Code != 409 {
		t.Fatal("idempotency silently changed request")
	}
	if qExportRequest(r, "POST", "/exports/nodes", strings.Replace(body, `"fixture"`, `"another-user"`, 1), token, device).Code != 403 {
		t.Fatal("App changed owning user")
	}
	path := "/panel/exports/" + created.ID + "/profile"
	w = call("GET", path, "", "", true, true)
	if w.Code != 202 || strings.Contains(w.Body.String(), "password") {
		t.Fatal("pending credentials exposed")
	}
	a.store.db.Exec(`UPDATE exports SET status='active' WHERE id=?`, created.ID)
	for _, test := range []struct {
		origin      string
		secure, xhr bool
	}{{"https://evil.test", true, true}, {"", false, true}, {"", true, false}} {
		if call("GET", path, "", test.origin, test.secure, test.xhr).Code != 403 {
			t.Fatal("profile boundary")
		}
	}
	w = call("GET", path, "", "", true, true)
	if w.Code != 200 || !strings.Contains(w.Header().Get("Cache-Control"), "no-store") {
		t.Fatal("profile authorization/cache")
	}
	var decoded struct {
		Profile map[string]interface{} `json:"profile"`
	}
	json.Unmarshal(w.Body.Bytes(), &decoded)
	if decoded.Profile["inbound"] != nil || decoded.Profile["proxy"] == nil {
		t.Fatal("server-side configuration exposed")
	}
	secret := decoded.Profile["proxy"].(map[string]interface{})["password"].(string)
	if strings.Contains(call("GET", "/panel/exports", "", "", true, true).Body.String(), secret) {
		t.Fatal("node listing exposed credentials")
	}
	for _, change := range []string{"status='revoked'", "expires=1", "up=total"} {
		a.store.db.Exec(`UPDATE exports SET status='active',expires=?,up=0 WHERE id=?`, time.Now().Unix()+300, created.ID)
		a.store.db.Exec(`UPDATE exports SET `+change+` WHERE id=?`, created.ID)
		if call("GET", path, "", "", true, true).Code != 410 {
			t.Fatal("inactive credentials disclosed")
		}
	}
	a.store.db.Exec(`UPDATE exports SET status='active',expires=?,up=0 WHERE id=?`, time.Now().Unix()+300, created.ID)
	a.store.db.Exec(`UPDATE api_users SET enabled=0 WHERE id='fixture'`)
	if call("GET", path, "", "", true, true).Code != 403 {
		t.Fatal("disabled user credentials disclosed")
	}
}

// Reuse the real existing panel template and assets in the browser test.
func TestQForwardProxyRender(t *testing.T) {
	if out := os.Getenv("QINGLIAN_FORWARD_PROXY_RENDER"); out != "" {
		// Existing diagnostics renderer covers all manage sections in the shared template.
		tpl, err := template.New("").ParseFiles("../html/common/head.html", "../html/common/js.html", "../html/xui/common_sider.html", "../html/xui/qinglian.html")
		if err != nil {
			t.Fatal(err)
		}
		var b bytes.Buffer
		if err = tpl.ExecuteTemplate(&b, "qinglian.html", map[string]interface{}{"title": "Proxy fixture", "base_path": "/", "cur_ver": "0.3.2", "request_uri": "/xui/qinglian/manage/nodes"}); err != nil {
			t.Fatal(err)
		}
		if err = os.WriteFile(out, b.Bytes(), 0600); err != nil {
			t.Fatal(err)
		}
	}
}
