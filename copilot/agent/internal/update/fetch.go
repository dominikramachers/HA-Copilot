package update

// Ohne “update_key“ lädt der Root-Helfer die neue Fassung selbst vom Hub. Die Datei, die der Agent abgelegt hat, nimmt er dann
// nicht: Sonst könnte ein gekaperter Agent (ein Prozess ohne Rechte) dem Helfer ein beliebiges Programm unterschieben, das als root
// läuft. Woran der Hub zu erkennen ist, hält der Helfer in einer Datei fest, die nur root beschreibt; die Adresse und das
// Zertifikat zur Anmeldung kommen aus dem Zustand des Agenten (beides reicht ohne den Schlüssel der Hub-CA zu nichts).

import (
	"context"
	"crypto/tls"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"strings"
	"syscall"
	"time"

	"github.com/dominikramachers/ha-copilot/agent/internal/tlsutil"
)

// PinName ist die Datei im Richtlinienverzeichnis mit dem Fingerabdruck der Hub-CA.
const PinName = "hub-ca"

const maxAgentFile = 64 * 1024

// readAgentFile liest eine Datei aus dem Verzeichnis des Agenten als root: nur gewöhnliche Dateien, keine Links, begrenzte Größe
// (O_NONBLOCK, damit eine untergeschobene Pipe den Helfer nicht aufhält).
func readAgentFile(path string) ([]byte, error) {
	f, err := os.OpenFile(path, os.O_RDONLY|syscall.O_NOFOLLOW|syscall.O_NONBLOCK, 0)
	if err != nil {
		return nil, err
	}
	defer f.Close()
	info, err := f.Stat()
	if err != nil {
		return nil, err
	}
	if !info.Mode().IsRegular() {
		return nil, fmt.Errorf("%s is not a regular file", path)
	}
	return io.ReadAll(io.LimitReader(f, maxAgentFile))
}

type agentState struct {
	Hub           string `json:"hub"`
	CAFingerprint string `json:"ca_fingerprint"`
}

func readState(stateDir string) (agentState, error) {
	var s agentState
	data, err := readAgentFile(filepath.Join(stateDir, "agent.json"))
	if err != nil {
		return s, err
	}
	if err := json.Unmarshal(data, &s); err != nil {
		return s, err
	}
	if s.Hub == "" {
		return s, errors.New("agent.json names no hub")
	}
	return s, nil
}

// PinHub hält den Fingerabdruck der Hub-CA fest, falls noch keiner festgehalten ist (beim Start des Helfers). Ein vorhandener Wert
// wird nie überschrieben.
func PinHub(policyDir, stateDir string) error {
	path := filepath.Join(policyDir, PinName)
	if _, err := os.Lstat(path); !errors.Is(err, os.ErrNotExist) {
		return err // vorhanden (nil) oder nicht prüfbar
	}
	state, err := readState(stateDir)
	if err != nil {
		return err
	}
	fingerprint, err := tlsutil.NormalizeFingerprint(state.CAFingerprint)
	if err != nil {
		return err
	}
	f, err := os.OpenFile(path, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0o644)
	if err != nil {
		return err
	}
	_, err = f.WriteString(fingerprint + "\n")
	if cerr := f.Close(); err == nil {
		err = cerr
	}
	return err
}

// clientCert lädt Zertifikat und Schlüssel des Agenten (auch nach einer unterbrochenen Erneuerung), ohne etwas umzubenennen.
func clientCert(stateDir string) (*tls.Certificate, error) {
	var first error
	for _, pair := range [][2]string{{"agent.crt", "agent.key"}, {"agent.crt.new", "agent.key.new"}, {"agent.crt.new", "agent.key"}, {"agent.crt", "agent.key.new"}} {
		certPEM, err := readAgentFile(filepath.Join(stateDir, pair[0]))
		if err == nil {
			var keyPEM []byte
			if keyPEM, err = readAgentFile(filepath.Join(stateDir, pair[1])); err == nil {
				var cert tls.Certificate
				if cert, err = tls.X509KeyPair(certPEM, keyPEM); err == nil {
					return &cert, nil
				}
			}
		}
		if first == nil {
			first = err
		}
	}
	return nil, first
}

// Fetcher lädt eine angebotene Fassung für eine Architektur nach dst.
type Fetcher func(ctx context.Context, arch, dst string, offer Offer) error

// HubFetcher lädt vom Hub, den der festgehaltene Fingerabdruck ausweist.
func HubFetcher(policyDir, stateDir string) Fetcher {
	return func(ctx context.Context, arch, dst string, offer Offer) error {
		pin, err := os.ReadFile(filepath.Join(policyDir, PinName))
		if err != nil {
			return fmt.Errorf("the helper does not know which hub to trust (%w); restart copilot-helper.service or set update_key", err)
		}
		fingerprint, err := tlsutil.NormalizeFingerprint(strings.TrimSpace(string(pin)))
		if err != nil {
			return err
		}
		state, err := readState(stateDir)
		if err != nil {
			return err
		}
		cert, err := clientCert(stateDir)
		if err != nil {
			return err
		}
		client := &http.Client{Transport: &http.Transport{TLSClientConfig: tlsutil.Config(fingerprint, cert), TLSHandshakeTimeout: 15 * time.Second}}
		defer client.CloseIdleConnections()
		return Download(ctx, client, "https://"+state.Hub+"/agent-update/"+arch, dst, offer)
	}
}
