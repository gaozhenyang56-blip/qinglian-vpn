package controller

import (
	"database/sql"
	"encoding/json"
	"github.com/gin-gonic/gin"
	"strings"
	"time"
)

// Credentials are served only to the panel owner over HTTPS and same-origin
// XMLHttpRequest. They never appear in the ordinary node listing or URLs.
func (a *QinglianController) panelProxyAuth(c *gin.Context, write bool) bool {
	if !a.panelAuth(c) {
		return false
	}
	origin := c.GetHeader("Origin")
	if c.Request.TLS == nil || c.GetHeader("X-Requested-With") != "XMLHttpRequest" ||
		(write && origin == "") || (origin != "" && origin != "https://"+c.Request.Host) || c.GetHeader("Sec-Fetch-Site") == "cross-site" {
		c.JSON(403, gin.H{"error": "HTTPS same-origin panel request required"})
		return false
	}
	return true
}

func (a *QinglianController) panelExportProfile(c *gin.Context) {
	if !a.panelProxyAuth(c, false) {
		return
	}
	id := c.Param("id")
	if len(id) != 32 || strings.Trim(id, "0123456789abcdef") != "" {
		c.Status(404)
		return
	}
	var data []byte
	var status string
	var expires, total, up, down int64
	var enabled, consent bool
	err := a.store.db.QueryRow(`SELECT e.data,e.status,e.expires,e.total,e.up,e.down,u.enabled,u.history_consent FROM exports e JOIN api_users u ON u.id=e.user_id WHERE e.id=? AND e.kind='export'`, id).Scan(&data, &status, &expires, &total, &up, &down, &enabled, &consent)
	if err != nil {
		if err == sql.ErrNoRows {
			c.Status(404)
		} else {
			c.Status(503)
		}
		return
	}
	if !enabled || !consent {
		c.Status(403)
		return
	}
	if expires <= time.Now().Unix() || up+down >= total || status == "revoked" || status == "expired" || status == "exhausted" {
		c.Status(410)
		return
	}
	if status != "active" {
		c.JSON(202, gin.H{"id": id, "status": status, "expiresAt": expires})
		return
	}
	var profile map[string]interface{}
	if json.Unmarshal(data, &profile) != nil {
		c.Status(503)
		return
	}
	delete(profile, "inbound")
	c.JSON(200, gin.H{"id": id, "status": status, "expiresAt": expires, "profile": profile})
}
