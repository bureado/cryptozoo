// One fresh Linux process per trial, so the system pool is never reused across mounts.
package main

import (
	"context"
	"crypto/sha256"
	"crypto/tls"
	"crypto/x509"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"log"
	"net"
	"net/http"
	"os"
	"runtime"
	"time"
)

func check(err error) {
	if err != nil {
		log.Fatal(err)
	}
}

func main() {
	if len(os.Args) != 4 {
		log.Fatal("usage: probe PORT NAME system|explicit|empty|append")
	}
	port, host, mode := os.Args[1], os.Args[2], os.Args[3]
	exe, err := os.ReadFile("/proc/self/exe")
	check(err)
	pool := x509.NewCertPool()
	switch mode {
	case "system", "append":
		pool, err = x509.SystemCertPool()
		check(err)
	case "explicit", "empty":
	default:
		log.Fatal("unknown pool mode")
	}
	if mode == "explicit" || mode == "append" {
		pem, err := io.ReadAll(os.Stdin)
		check(err)
		if !pool.AppendCertsFromPEM(pem) {
			log.Fatal("missing CA certificate")
		}
	}
	result := map[string]any{"go": runtime.Version(), "binary": fmt.Sprintf("%x", sha256.Sum256(exe)),
		"subjects": len(pool.Subjects()), "mode": mode}
	client := http.Client{Timeout: 5 * time.Second, Transport: &http.Transport{
		TLSClientConfig: &tls.Config{RootCAs: pool},
		DialContext: func(ctx context.Context, _, _ string) (net.Conn, error) {
			return (&net.Dialer{}).DialContext(ctx, "tcp4", "127.0.0.1:"+port)
		},
	}}
	response, err := client.Get("https://" + host + ":" + port + "/")
	if err != nil {
		var issuer x509.UnknownAuthorityError
		var hostname x509.HostnameError
		switch {
		case errors.As(err, &issuer):
			result["outcome"] = "unknown-issuer"
		case errors.As(err, &hostname):
			result["outcome"] = "wrong-name"
		default:
			log.Fatal(err)
		}
	} else {
		defer response.Body.Close()
		body, err := io.ReadAll(response.Body)
		check(err)
		if response.StatusCode != 200 || string(body) != "cryptozoo\n" {
			log.Fatal("unexpected response")
		}
		result["outcome"] = "verified"
		result["peer"] = fmt.Sprintf("%x", sha256.Sum256(response.TLS.PeerCertificates[0].Raw))
		result["tls"] = tls.VersionName(response.TLS.Version)
	}
	check(json.NewEncoder(os.Stdout).Encode(result))
}
