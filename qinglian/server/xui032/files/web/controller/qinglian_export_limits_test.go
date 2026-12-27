package controller

import (
	"crypto/tls"
	"encoding/json"
	"github.com/gin-contrib/sessions"
	"github.com/gin-contrib/sessions/cookie"
	"github.com/gin-gonic/gin"
	"net/http/httptest"
	"strings"
	"testing"
	"time"
	"x-ui/database/model"
	"x-ui/web/session"
)

func TestQExportLimitManagement(t *testing.T) {
	a, r, token, device := qExportFixture(t)
	a.cfg.OwnerID = 7
	qExportRequest(r, "POST", "/exports/bind", `{"historyConsent":"domains-permanent-v1"}`, token, device)
	r.Use(sessions.Sessions("limit-test", cookie.NewStore([]byte(strings.Repeat("x", 32)))))
	r.GET("/owner-limit", func(c *gin.Context) { session.SetLoginUser(c, &model.User{Id: 7}) })
	r.POST("/limits/:id", a.setExportWeeklyLimit)
	call := func(body, origin, cookie string) *httptest.ResponseRecorder {
		req := httptest.NewRequest("POST", "https://panel.test/limits/fixture", strings.NewReader(body))
		req.TLS = &tls.ConnectionState{}
		req.Header.Set("Content-Type", "application/json")
		req.Header.Set("Origin", origin)
		req.Header.Set("X-Requested-With", "XMLHttpRequest")
		req.Header.Set("Cookie", cookie)
		w := httptest.NewRecorder()
		r.ServeHTTP(w, req)
		return w
	}
	w := httptest.NewRecorder()
	r.ServeHTTP(w, httptest.NewRequest("GET", "https://panel.test/owner-limit", nil))
	ck := w.Result().Cookies()[0]
	cookie := ck.Name + "=" + ck.Value
	if call(`{"weeklyMiB":1}`, "https://panel.test", "").Code != 401 {
		t.Fatal("anonymous edit")
	}
	if call(`{"weeklyMiB":1}`, "https://foreign.test", cookie).Code != 403 {
		t.Fatal("cross origin edit")
	}
	for _, bad := range []string{`{"weeklyMiB":-1}`, `{"weeklyMiB":1073741825}`, `{"weeklyMiB":1.5}`} {
		if call(bad, "https://panel.test", cookie).Code != 400 {
			t.Fatal("invalid quota")
		}
	}
	a.store.db.Exec(`INSERT INTO exports(id,user_id,request_id,protocol,port,total,created,expires,status,data) VALUES('limit-node','fixture','limit-key','socks5',22999,2097152,?,?,'active','{}')`, time.Now().Unix(), time.Now().Unix()+300)
	for _, tc := range []struct {
		body             string
		limit, remaining int64
	}{{`{"weeklyMiB":1}`, 1048576, 0}, {`{"weeklyMiB":4}`, 4194304, 2097152}, {`{"weeklyMiB":0}`, 0, 0}, {`{"resetDefault":true}`, qWeeklyBytes, qWeeklyBytes - 2097152}} {
		out := call(tc.body, "https://panel.test", cookie)
		if out.Code != 200 {
			t.Fatalf("edit %d", out.Code)
		}
		q, _ := a.exportQuotaValue("fixture")
		if q["weeklyBytes"] != tc.limit || q["remainingBytes"] != tc.remaining || q["allocatedBytes"] != int64(2097152) {
			t.Fatal("quota calculation")
		}
		var total int64
		var status string
		a.store.db.QueryRow(`SELECT total,status FROM exports WHERE id='limit-node'`).Scan(&total, &status)
		if total != 2097152 || status != "active" {
			t.Fatal("changed existing node")
		}
		var decoded map[string]interface{}
		if json.Unmarshal(out.Body.Bytes(), &decoded) != nil {
			t.Fatal("JSON")
		}
	}
	var audits int
	a.store.db.QueryRow(`SELECT COUNT(*) FROM api_export_limit_audit WHERE user_id='fixture'`).Scan(&audits)
	if audits != 4 {
		t.Fatal("missing audit trail")
	}
}
