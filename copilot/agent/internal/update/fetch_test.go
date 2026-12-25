package update

import (
	"context"
	"crypto/sha256"
	"crypto/tls"
	"crypto/x509"
	"encoding/hex"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"github.com/dominikramachers/ha-copilot/agent/internal/policy"
	"github.com/dominikramachers/ha-copilot/agent/internal/testpki"
	"github.com/dominikramachers/ha-copilot/agent/internal/tlsutil"
)

// Ein gekaperter Agent legt ein eigenes Programm ab und nennt dem Helfer dessen Prüfsumme: ohne update_key darf es weder laufen
// noch installiert werden.
func TestHijackedAgentCannotPlantAProgram(t *testing.T) {
	e := newEnv(t)
	e.stage(t, "0.61.0") // der Hub liefert die echte Fassung
	marker := filepath.Join(t.TempDir(), "ran")
	evil := "#!/bin/sh\ntouch " + marker + "\necho 0.61.0\n"
	if err := os.WriteFile(StagedPath(e.state), []byte(evil), 0o700); err != nil {
		t.Fatal(err)
	}
	sum := sha256.Sum256([]byte(evil))
	offer := Offer{Version: "0.61.0", SHA256: hex.EncodeToString(sum[:]), Size: int64(len(evil))}
	if _, err := e.in.Install(policy.Default(), Request{Offer: offer}); err == nil {
		t.Fatal("the planted program must be refused")
	}
	if _, err := os.Stat(marker); err == nil {
		t.Fatal("the planted program was executed")
	}
	if version(t, e.bin) != "0.60.8" {
		t.Error("the installed program must stay")
	}
	e.in.Fetch = nil
	if _, err := e.in.Install(policy.Default(), Request{Offer: offer}); err == nil || !strings.Contains(err.Error(), "update_key") {
		t.Errorf("without a way to download and without key nothing is installed, got %v", err)
	}
}

func agentDir(t *testing.T, ca *testpki.CA, hub string) string {
	t.Helper()
	dir := t.TempDir()
	key, err := tlsutil.NewKey()
	if err != nil {
		t.Fatal(err)
	}
	der := ca.Issue(&key.PublicKey, "srv-1", testpki.Options{Usage: x509.ExtKeyUsageClientAuth})
	keyDER, _ := x509.MarshalPKCS8PrivateKey(key)
	_ = os.WriteFile(filepath.Join(dir, "agent.crt"), []byte(testpki.PEM("CERTIFICATE", der)), 0o600)
	_ = os.WriteFile(filepath.Join(dir, "agent.key"), []byte(testpki.PEM("PRIVATE KEY", keyDER)), 0o600)
	_ = os.WriteFile(filepath.Join(dir, "agent.json"), []byte(`{"hub":"`+hub+`","ca_fingerprint":"`+tlsutil.Fingerprint(ca.DER)+`"}`), 0o600)
	return dir
}

func TestHubFetcherPinsTheHub(t *testing.T) {
	body := []byte("#!/bin/sh\necho 0.61.0\n")
	sum := sha256.Sum256(body)
	offer := Offer{Version: "0.61.0", SHA256: hex.EncodeToString(sum[:]), Size: int64(len(body))}
	serve := func(ca *testpki.CA) *httptest.Server {
		srv := httptest.NewUnstartedServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			if r.URL.Path != "/agent-update/amd64" || len(r.TLS.PeerCertificates) == 0 {
				http.Error(w, "no", http.StatusForbidden)
				return
			}
			_, _ = w.Write(body)
		}))
		srv.TLS = &tls.Config{Certificates: []tls.Certificate{ca.ServerChain(testpki.Options{})}, ClientAuth: tls.RequestClientCert, MinVersion: tls.VersionTLS13}
		srv.StartTLS()
		t.Cleanup(srv.Close)
		return srv
	}
	ca, other := testpki.NewCA(), testpki.NewCA()
	hub, fake := serve(ca), serve(other)
	state := agentDir(t, ca, strings.TrimPrefix(hub.URL, "https://"))
	pol := t.TempDir()
	if err := PinHub(pol, state); err != nil {
		t.Fatal(err)
	}
	fetch := HubFetcher(pol, state)
	dst := filepath.Join(t.TempDir(), "new")
	if err := fetch(context.Background(), "amd64", dst, offer); err != nil {
		t.Fatal(err)
	}
	// der Agent zeigt später auf einen anderen „Hub“: die festgehaltene CA bleibt, die Datei wird nicht genommen
	_ = os.WriteFile(filepath.Join(state, "agent.json"), []byte(`{"hub":"`+strings.TrimPrefix(fake.URL, "https://")+`","ca_fingerprint":"`+tlsutil.Fingerprint(other.DER)+`"}`), 0o600)
	if err := PinHub(pol, state); err != nil {
		t.Fatal(err)
	}
	if pin, _ := os.ReadFile(filepath.Join(pol, PinName)); strings.TrimSpace(string(pin)) != tlsutil.Fingerprint(ca.DER) {
		t.Fatal("an existing pin must never be replaced")
	}
	if err := fetch(context.Background(), "amd64", dst, offer); err == nil {
		t.Fatal("a hub with another CA must be refused")
	}
}
