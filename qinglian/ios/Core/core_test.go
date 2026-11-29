package qcore

import "testing"

func TestVerifyRejectsNonHTTPS(t *testing.T) {
	for _, s := range []string{"http://example.com", "https://user:secret@example.com", "bad"} {
		if Verify(s, "", "", "") == nil {
			t.Fatal("unsafe endpoint")
		}
	}
}
