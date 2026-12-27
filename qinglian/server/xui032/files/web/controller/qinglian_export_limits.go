package controller

import (
	"database/sql"
	"github.com/gin-gonic/gin"
	"net/http"
	"time"
)

func (a *QinglianController) exportWeeklyLimit(user string) (int64, error) {
	var limit int64
	err := a.store.db.QueryRow(`SELECT weekly_bytes FROM api_export_limits WHERE user_id=?`, user).Scan(&limit)
	if err == sql.ErrNoRows {
		return qWeeklyBytes, nil
	}
	return limit, err
}
func (a *QinglianController) setExportWeeklyLimit(c *gin.Context) {
	if !a.panelProxyAuth(c, true) {
		return
	}
	var in struct {
		WeeklyMiB    *int64 `json:"weeklyMiB"`
		ResetDefault bool   `json:"resetDefault"`
	}
	c.Request.Body = http.MaxBytesReader(c.Writer, c.Request.Body, 1024)
	if c.ShouldBindJSON(&in) != nil || (!in.ResetDefault && in.WeeklyMiB == nil) || (in.WeeklyMiB != nil && (*in.WeeklyMiB < 0 || *in.WeeklyMiB > 1073741824)) {
		c.Status(400)
		return
	}
	user := c.Param("id")
	a.store.mu.Lock()
	defer a.store.mu.Unlock()
	var count int
	if err := a.store.db.QueryRow(`SELECT COUNT(*) FROM api_users WHERE id=? AND id NOT IN (SELECT user_id FROM guest_sessions)`, user).Scan(&count); err != nil {
		c.Status(503)
		return
	}
	if count != 1 {
		c.Status(404)
		return
	}
	old, err := a.exportWeeklyLimit(user)
	if err != nil {
		c.Status(503)
		return
	}
	limit := qWeeklyBytes
	if !in.ResetDefault {
		limit = *in.WeeklyMiB * 1048576
	}
	tx, err := a.store.db.Begin()
	if err != nil {
		c.Status(503)
		return
	}
	defer tx.Rollback()
	if in.ResetDefault {
		_, err = tx.Exec(`DELETE FROM api_export_limits WHERE user_id=?`, user)
	} else {
		_, err = tx.Exec(`INSERT INTO api_export_limits(user_id,weekly_bytes) VALUES(?,?) ON CONFLICT(user_id) DO UPDATE SET weekly_bytes=excluded.weekly_bytes`, user, limit)
	}
	if err != nil {
		c.Status(503)
		return
	}
	if _, err = tx.Exec(`INSERT INTO api_export_limit_audit(user_id,old_bytes,new_bytes,owner_id,changed) VALUES(?,?,?,?,?)`, user, old, limit, a.cfg.OwnerID, time.Now().Unix()); err != nil {
		c.Status(503)
		return
	}
	if tx.Commit() != nil {
		c.Status(503)
		return
	}
	quota, err := a.exportQuotaValue(user)
	if err != nil {
		c.Status(503)
		return
	}
	c.JSON(200, gin.H{"quota": quota, "existingNodesUnchanged": true})
}
