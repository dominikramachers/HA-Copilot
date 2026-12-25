package tools

import (
	"strings"
	"testing"
)

func TestRedactNamedSecrets(t *testing.T) {
	for _, in := range []string{
		"DB_PASSWORD=hunter2x", "MYSQL_ROOT_PASSWORD: hunter2x", `SECRET_KEY = "hunter2x"`, "define('DB_PASSWORD', 'hunter2x');",
		`"client_secret": "hunter2x"`, "PrivateKey = hunter2x", "PresharedKey=hunter2x", "AWS_SECRET_ACCESS_KEY=hunter2x",
	} {
		if out := Redact(in); strings.Contains(out, "hunter2x") {
			t.Errorf("not redacted: %q -> %q", in, out)
		}
	}
	for _, in := range []string{"PWD=/root ; USER=root", "PasswordAuthentication no", "PubkeyAuthentication yes"} {
		if out := Redact(in); out != in {
			t.Errorf("must stay: %q -> %q", in, out)
		}
	}
}

func TestMoreSensitivePaths(t *testing.T) {
	for _, p := range []string{"/home/a/.aws/config", "/home/a/.kube/config", "/home/a/.bash_history", "/home/a/.my.cnf", "/etc/wireguard/wg0.conf", "/etc/NetworkManager/system-connections/x.nmconnection"} {
		if !SensitivePath(p) {
			t.Errorf("%s must count as confidential", p)
		}
	}
	for _, p := range []string{"/etc/nginx/nginx.conf", "/var/log/syslog", "/etc/hosts"} {
		if SensitivePath(p) {
			t.Errorf("%s must stay readable", p)
		}
	}
}
