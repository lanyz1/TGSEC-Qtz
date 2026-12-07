# 源站直连：SNI + `--resolve` + 残留文件陷阱

## 场景

目标挂高防/CDN（DNS 回一堆高防 IP），要验证真源站、绕过边缘策略。常见真机形态：**不校验 Host，但校验 SNI**。

## 正确姿势

```bash
# 先拿一版基线（走正常解析或代理）
curl -sS 'https://<域名>/api/v1/session' -o /tmp/base.json -w '%{http_code} %{size_download}\n'

# 再直连源站：SNI 必须是域名，不是 IP
curl -sS --proxy socks5h://127.0.0.1:9050 \
  --resolve '<域名>:443:<源站IP>' \
  'https://<域名>/api/v1/session' \
  -o /tmp/direct.json -w '%{http_code} %{size_download}\n'
```

判定：`direct.json` 与 `base.json` 字节级一致（或 md5 相同）⇒ 这台就是源站，且不区分 Host。

为什么不能直接用 requests：

```python
# 错：SNI 发 IP，源站直接 400 / SSL EOF
requests.get('https://<源站IP>/', verify=False)
```

要 Python 也行，但得手动构 `ssl.SSLContext` +
`server_hostname='<域名>'`，不如 curl 一步到位。

## 致命陷阱：`code=000` 但文件有内容

```bash
# ✗ 旧文件残留会被当成成功
curl -sS ... -o /tmp/o.txt
cat /tmp/o.txt   # 看到上次的 JSON → 误判「通了」
```

`curl` 失败时**不会清空** `-o` 目标文件。所以：

- 每次请求前 `rm -f /tmp/o.txt`，或直接 `-o -`；
- 判据只看 `-w '%{http_code} %{size_download}'`，不看文件非空；
- `000` + `size_download=0` = 真没连上，不是「内容与基线一致」。

## 源站管理面清点

同一台机器上，业务 API 与运维面可能共存：

```
/admin  /admin/login  /telescope  /horizon  /_ignition/health-check
/.env  /.git/config  /storage  /server-status  /phpinfo.php
/healthz  /metrics
```

逐个记 status：全 404 就写「源站干净」，别拿「边缘 404」当结论（边缘可能统一摆 404）。

## 内部 vhost 探测

拿到源站后，可用 `--resolve` 把内部域名指到源站，探是否有独立后台：

```
admin.<域名>  manage.<域名>  api.<域名>  agent.<域名>  houtai.<域名>
```

结果常见三种：有内容 / 同一份默认页 / 直接 404。**泛解析陷阱**：`*.域` 全解析到同一对 IP 且全是同一张 nginx 默认页 ⇒ 无后台，停止追加字典。

## 被动 DNS 补充

- `crt.sh` / `hackertarget iphistory` 对高防前置域名常**无记录**（curl exit 6 或空结果），不是证据缺失而是真的没历史 A 记录。
- 证书 SAN 比 DNS 历史更容易出货：`echo | openssl s_client -connect <ip>:443 -servername <域名> 2>/dev/null | openssl x509 -noout -text | grep DNS:`
