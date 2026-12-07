/* aes_key_scan.c —— 在客户端二进制里暴力找 AES-256 key
 *
 * 原理:CBC 与 GCM 下第二块都满足  P2 = D(C2) XOR C1 (与 IV 无关),
 *       于是用文件里每个 32 字节窗口当 key 解 C2、异或 C1、判是否可打印。
 *
 * build:  gcc -O3 -o aes_key_scan aes_key_scan.c -lcrypto
 * usage:  ./aes_key_scan <binary> <C1_hex32chars> <C2_hex32chars>
 *
 * 取 C1/C2: 把一段真实响应密文 base64 解出来,前 16 字节 = C1,次 16 字节 = C2。
 * 密文长度 % 16 != 0 时本方法不适用(流密码/GCM 整体)。
 */
#include <openssl/evp.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int hex2bin(const char *h, unsigned char *o, int n) {
    for (int i = 0; i < n; i++) {
        unsigned v;
        if (sscanf(h + 2 * i, "%2x", &v) != 1) return -1;
        o[i] = (unsigned char)v;
    }
    return 0;
}

static int printable(const unsigned char *p, int n) {
    for (int i = 0; i < n; i++)
        if (!((p[i] >= 32 && p[i] < 127) || p[i] == '\n' || p[i] == '\r' || p[i] == '\t'))
            return 0;
    return 1;
}

int main(int argc, char **argv) {
    if (argc < 4) {
        fprintf(stderr, "usage: %s <binary> <C1_hex> <C2_hex>\n", argv[0]);
        return 2;
    }
    unsigned char c1[16], c2[16];
    if (hex2bin(argv[2], c1, 16) || hex2bin(argv[3], c2, 16)) {
        fprintf(stderr, "bad hex\n");
        return 2;
    }

    FILE *f = fopen(argv[1], "rb");
    if (!f) { perror("open"); return 1; }
    fseek(f, 0, SEEK_END);
    long n = ftell(f);
    fseek(f, 0, SEEK_SET);
    unsigned char *buf = malloc((size_t)n);
    if (!buf || fread(buf, 1, (size_t)n, f) != (size_t)n) { fprintf(stderr, "read failed\n"); return 1; }
    fclose(f);

    EVP_CIPHER_CTX *ctx = EVP_CIPHER_CTX_new();
    unsigned char pt[16];
    long hits = 0;
    for (long off = 0; off + 32 <= n; off++) {
        if (EVP_DecryptInit_ex(ctx, EVP_aes_256_ecb(), NULL, buf + off, NULL) != 1) continue;
        EVP_CIPHER_CTX_set_padding(ctx, 0);
        int outl = 0;
        if (EVP_DecryptUpdate(ctx, pt, &outl, c2, 16) != 1) continue;
        for (int i = 0; i < 16; i++) pt[i] ^= c1[i];
        if (printable(pt, 16)) {
            printf("HIT off=0x%lx key=", off);
            for (int i = 0; i < 32; i++) printf("%02x", buf[off + i]);
            printf(" pt=");
            for (int i = 0; i < 16; i++) putchar(pt[i]);
            putchar('\n');
            if (++hits >= 50) break;   /* 噪声上限,人工看哪个像 JSON */
        }
    }
    EVP_CIPHER_CTX_free(ctx);
    free(buf);
    fprintf(stderr, "scanned %ld bytes, hits=%ld\n", n, hits);
    return 0;
}
