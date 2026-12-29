#include <arpa/inet.h>
#include <openssl/err.h>
#include <openssl/provider.h>
#include <openssl/ssl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#define CHECK(expr) do { if (!(expr)) { \
    fprintf(stderr, "Failed at line %d: %s\n", __LINE__, #expr); \
    ERR_print_errors_fp(stderr); exit(1); \
} } while (0)

static struct sockaddr_in endpoint;
static const char *expected_leaf;

static SSL_CTX *client(OSSL_LIB_CTX *lib, int private_ca) {
    SSL_CTX *ctx = SSL_CTX_new_ex(lib, NULL, TLS_client_method());
    CHECK(ctx);
    SSL_CTX_set_verify(ctx, SSL_VERIFY_PEER, NULL);
    if (private_ca)
        CHECK(SSL_CTX_load_verify_file(ctx, "ca.pem"));
    else
        CHECK(SSL_CTX_set_default_verify_paths(ctx));
    return ctx;
}

static void handshake(SSL_CTX *ctx, const char *label, const char *host,
                      long expected, int version, const char *cipher) {
    ERR_clear_error();
    int fd = socket(AF_INET, SOCK_STREAM, 0);
    CHECK(fd >= 0);
    CHECK(connect(fd, (struct sockaddr *)&endpoint, sizeof(endpoint)) == 0);
    SSL *ssl = SSL_new(ctx);
    CHECK(ssl && SSL_set_fd(ssl, fd));
    CHECK(SSL_set_tlsext_host_name(ssl, host));
    CHECK(SSL_set1_host(ssl, host));
    int rc = SSL_connect(ssl);
    long verify = SSL_get_verify_result(ssl);
    CHECK(verify == expected);
    if (expected != X509_V_OK) {
        CHECK(rc <= 0);
        printf("PASS %s: %s\n", label, X509_verify_cert_error_string(verify));
        ERR_clear_error();
    } else {
        if (rc != 1 || SSL_version(ssl) != version)
            fprintf(stderr, "%s: SSL_connect=%d, protocol=%s\n", label, rc, SSL_get_version(ssl));
        CHECK(rc == 1 && SSL_version(ssl) == version);
        CHECK(!cipher || strcmp(SSL_get_cipher_name(ssl), cipher) == 0);
        unsigned char digest[EVP_MAX_MD_SIZE];
        unsigned int n;
        char hex[65];
        X509 *leaf = SSL_get0_peer_certificate(ssl);
        CHECK(leaf && X509_digest(leaf, EVP_sha256(), digest, &n) && n == 32);
        for (unsigned i = 0; i < n; i++)
            snprintf(hex + 2*i, 3, "%02x", digest[i]);
        CHECK(strcmp(hex, expected_leaf) == 0);
        printf("PASS %s: %s %s\n", label, SSL_get_version(ssl), SSL_get_cipher_name(ssl));
        SSL_shutdown(ssl);
    }
    SSL_free(ssl);
    close(fd);
}

static void providers(OSSL_LIB_CTX *lib) {
    // Explicitly activating the null provider prevents automatic default loading here.
    OSSL_PROVIDER *none = OSSL_PROVIDER_load(lib, "null");
    CHECK(none);
    ERR_clear_error();
    CHECK(EVP_MD_fetch(lib, "SHA256", NULL) == NULL);
    CHECK(ERR_GET_REASON(ERR_peek_last_error()) == ERR_R_UNSUPPORTED);
    ERR_clear_error();
    EVP_MD *global = EVP_MD_fetch(NULL, "SHA256", NULL);
    CHECK(global);
    printf("PASS null-only context lacks SHA256, global provider=%s\n",
           OSSL_PROVIDER_get0_name(EVP_MD_get0_provider(global)));
    EVP_MD_free(global);
    OSSL_PROVIDER *def = OSSL_PROVIDER_load(lib, "default");
    CHECK(def);
    EVP_MD *local = EVP_MD_fetch(lib, "SHA256", "provider=default");
    CHECK(local && EVP_MD_get0_provider(local) == def);
    EVP_MD_free(local);
    SSL_CTX *ctx = client(lib, 1);
    handshake(ctx, "explicit default provider", "zoo.test", X509_V_OK, TLS1_3_VERSION, NULL);
    SSL_CTX_free(ctx);
    OSSL_PROVIDER_unload(def);
    OSSL_PROVIDER_unload(none);
}

int main(int argc, char **argv) {
    CHECK(argc == 4);
    setbuf(stdout, NULL);
    printf("PID %ld, %s\n", (long)getpid(), OpenSSL_version(OPENSSL_VERSION));
    endpoint.sin_family = AF_INET;
    endpoint.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    endpoint.sin_port = htons(atoi(argv[1]));
    expected_leaf = argv[2];

    SSL_CTX *system = client(NULL, 0);
    SSL_CTX *trusted = client(NULL, 1);
    handshake(system, "system roots", "zoo.test", X509_V_ERR_UNABLE_TO_GET_ISSUER_CERT_LOCALLY, 0, NULL);
    handshake(trusted, "private CA", "zoo.test", X509_V_OK, TLS1_3_VERSION, NULL);
    handshake(trusted, "identity control", "other.test", X509_V_ERR_HOSTNAME_MISMATCH, 0, NULL);

    OSSL_LIB_CTX *configured = OSSL_LIB_CTX_new();
    CHECK(configured && OSSL_LIB_CTX_load_config(configured, argv[3]));
    SSL_CTX *limited = client(configured, 1);
    CHECK(SSL_CTX_config(limited, "zoo_tls12"));
    CHECK(SSL_CTX_get_max_proto_version(limited) == TLS1_2_VERSION);
    handshake(limited, "private config", "zoo.test", X509_V_OK, TLS1_2_VERSION, NULL);

    OSSL_LIB_CTX *isolated = OSSL_LIB_CTX_new();
    CHECK(isolated);
    providers(isolated);

    SSL_CTX *selected = client(NULL, 1);
    handshake(selected, "fresh global defaults", "zoo.test", X509_V_OK, TLS1_3_VERSION, NULL);
    const char *suite = "TLS_AES_128_GCM_SHA256";
    CHECK(SSL_CTX_set_min_proto_version(selected, TLS1_3_VERSION));
    CHECK(SSL_CTX_set_ciphersuites(selected, suite));
    handshake(selected, "explicit suite", "zoo.test", X509_V_OK, TLS1_3_VERSION, suite);
    handshake(trusted, "original context", "zoo.test", X509_V_OK, TLS1_3_VERSION, NULL);
    handshake(system, "system roots unchanged", "zoo.test", X509_V_ERR_UNABLE_TO_GET_ISSUER_CERT_LOCALLY, 0, NULL);

    SSL_CTX_free(selected);
    SSL_CTX_free(limited);
    SSL_CTX_free(trusted);
    SSL_CTX_free(system);
    OSSL_LIB_CTX_free(isolated);
    OSSL_LIB_CTX_free(configured);
    return 0;
}
