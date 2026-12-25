package plan

import (
	"os"
	"path/filepath"
	"testing"

	"github.com/dominikramachers/ha-copilot/agent/internal/tools"
)

func TestAptNamesThatReverseTheAction(t *testing.T) {
	old := tools.PackageManager
	tools.PackageManager = func() string { return tools.PkgApt }
	defer func() { tools.PackageManager = old }()
	for action, name := range map[string]string{"install": "openssh-server-", "upgrade": "sudo:amd64-", "remove": "nano+"} {
		if _, err := Classify(ToolPackage, Args{"action": action, "packages": []any{name}}); err == nil {
			t.Errorf("%s %s must be refused", action, name)
		}
	}
	for action, name := range map[string]string{"install": "g++", "remove": "g++"} {
		if _, err := Classify(ToolPackage, Args{"action": action, "packages": []any{name}}); err != nil {
			t.Errorf("%s %s: %v", action, name, err)
		}
	}
}

func TestReviewSimulationBlocksHiddenRemovals(t *testing.T) {
	a := Action{Tool: ToolPackage, Class: 1, Argv: []string{"apt-get", "-y", "install", "--", "x"}}
	if got, _ := ReviewSimulation(a, "Remv openssh-server [1.0]\nInst x (1 stable)\n"); got.Class != 3 {
		t.Errorf("removing a protected package must be class 3, got %d", got.Class)
	}
	if got, _ := ReviewSimulation(a, "Remv nginx [1.0]\n"); got.Class != 2 {
		t.Errorf("removing something must be class 2, got %d", got.Class)
	}
	if got, _ := ReviewSimulation(a, "Inst x (1 stable)\n"); got.Class != 1 {
		t.Errorf("a plain install stays class 1, got %d", got.Class)
	}
}

func TestWrappedCommandsAndHiddenExecution(t *testing.T) {
	class := func(argv ...any) int {
		a, err := Classify(ToolRun, Args{"argv": argv})
		if err != nil {
			t.Fatal(argv, err)
		}
		return a.Class
	}
	for _, argv := range [][]any{
		{"env", "reboot"}, {"env", "A=1", "-u", "B", "reboot"}, {"nice", "-n", "5", "shutdown", "-h", "now"},
		{"timeout", "-s", "KILL", "5", "mkfs.ext4", "/dev/sda1"}, {"nohup", "setsid", "poweroff"}, {"sudo", "-u", "root", "userdel", "x"},
		{"chroot", "/mnt", "passwd"}, {"busybox", "reboot"}, {"xargs", "-n", "1", "shred"}, {"service", "ssh", "stop"},
	} {
		if got := class(argv...); got != 3 {
			t.Errorf("%v: class %d, want 3", argv, got)
		}
	}
	for _, argv := range [][]any{
		{"env"}, {"timeout", "5", "apt-get", "install", "passwd"}, {"sudo", "-u", "postgres", "psql", "-c", "select 1"},
		{"rpm", "-qa", "--pipe", "sh"}, {"rpm", "-q", "-E", "%(id)"}, {"rpm", "-q", "--define", "x y", "bash"},
		{"sort", "--compress-program=/tmp/x", "f"}, {"sort", "-ro", "/tmp/o", "f"}, {"ss", "-K", "dst", "1.2.3.4"},
		{"ip", "netns", "exec", "x", "sh"}, {"journalctl", "--cursor-file=/tmp/c"},
	} {
		if got := class(argv...); got != 2 {
			t.Errorf("%v: class %d, want 2", argv, got)
		}
	}
	for _, argv := range [][]any{{"rpm", "-qa"}, {"sort", "-rn", "/etc/hosts"}, {"ss", "-tulpn"}, {"journalctl", "-u", "nginx"}} {
		if got := class(argv...); got != 1 {
			t.Errorf("%v: class %d, want 1", argv, got)
		}
	}
	for script, want := range map[string]int{"/sbin/reboot": 3, "x=1; /usr/sbin/shutdown now": 3, "cat /etc/hosts": 2, "ls /usr/local/share": 2} {
		a, err := Classify(ToolRun, Args{"script": script})
		if err != nil || a.Class != want {
			t.Errorf("%q: class %d, want %d (%v)", script, a.Class, want, err)
		}
	}
}

func TestWritesNeverFollowASwappedDirectory(t *testing.T) {
	root := t.TempDir()
	real := filepath.Join(root, "real")
	_ = os.MkdirAll(filepath.Join(real, "sub"), 0o755)
	f, err := openDirNoLinks(filepath.Join(real, "sub"))
	if err != nil {
		t.Fatal(err)
	}
	f.Close()
	if err := os.Symlink(real, filepath.Join(root, "link")); err != nil {
		t.Fatal(err)
	}
	for _, dir := range []string{filepath.Join(root, "link"), filepath.Join(root, "link", "sub")} {
		if f, err := openDirNoLinks(dir); err == nil {
			f.Close()
			t.Errorf("%s: a link on the way must be refused", dir)
		}
	}
	for _, path := range []string{"/etc/pam.conf", "/etc/nologin", "/etc/default/grub", "/etc/grub.d/40_custom", "/etc/polkit-1/rules.d/x.rules"} {
		if !writeDenied(path) {
			t.Errorf("%s must never be written", path)
		}
	}
}

// Die KI sieht Kennwörter nur als ***: diese Platzhalter dürfen nicht an die Stelle der echten Werte geschrieben werden.
func TestHiddenSecretsAreNeverWrittenBack(t *testing.T) {
	old := "DB_HOST=db\nDB_PASSWORD=hunter2x\n"
	if !writesPlaceholders(old, "DB_HOST=db2\nDB_PASSWORD=***\n") {
		t.Error("writing *** over a secret must be refused")
	}
	for _, ok := range [][2]string{{old, "DB_HOST=db2\nDB_PASSWORD=hunter2x\n"}, {old, "DB_PASSWORD=neu12345\n"}, {"# ***\n", "# ***\n# ***\n"}} {
		if writesPlaceholders(ok[0], ok[1]) {
			t.Errorf("must be allowed: %q -> %q", ok[0], ok[1])
		}
	}
}
