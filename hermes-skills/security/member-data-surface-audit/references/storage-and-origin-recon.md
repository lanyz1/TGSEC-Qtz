# 存储与源站测绘(2026-11 <目标IM>云枢 / <目标> 实测)

## CNAME 直接读出 bucket 名 —— 不用爆破

```
s.<目标>.xin            → huzhu-v3.cn-shenzhen.taihangwkz.cn   (bucket huzhu-v3,太行云)
fenfa/ff/xz.<目标>.cn → lai-1308539386.cos.ap-beijing.myqcloud.com (bucket lai-1308539386,腾讯 COS)
dl.<目标>.cn          → Server: tencent-cos
```

**一条 `dig CNAME` 就够。** 云厂商的 CNAME 格式里直接嵌 bucket 名和 region,拿到名字再判 ACL,不用跑字典。

## bucket 判活顺序

1. 裸 list:`https://<bucket>.<region>.myqcloud.com/` → `AccessDenied` / `HostForbidden`
2. **`HostForbidden` = 必须走绑定域名**,直连 bucket host 一律拒
3. 走绑定域名 list:`?list-type=2&max-keys=100` / `?prefix=&max-keys=100`,被禁则
4. **单对象读**:已知 key 能读(IPA 能下),未知 key 只能猜
   - `NoSuchKey` 是 404 变体,用来确认"桶活着但 key 不存在"
   - 猜什么:`manifest.plist`(iOS OTA 必需)/ `resume/*.ipa` / `index.html` / `config.json` / `app-config.json`
   - <目标IM>结果:`lai-1308539386` 里**只有那一个 IPA**,其余全 NoSuchKey → 分发桶无横向价值

## CDN 边缘 vs 源站判定

- `Server: Edge/1.1.35` + `400 Domain Not Configured` = **CDN 边缘**,不是源站
- 同 /24 段全扫(80/443/3306/6379/8080/9200/27017)仍是边缘 → **源站不在该段**
- 带任意 `Host:` 头打边缘 IP → 400 或网宿错误页,**不泄源站**
- `masscan -p1-65535` 全端口只有 22/80/443 且 80/443 是边缘 → 该机不是源站

**别在"Host 碰撞找源站"上耗时间**:试过主域 / 兄弟域 / 随机不存在域 / `localhost` / 空 Host,全不泄。

## 子域枚举只认 crt.sh 主域

- `crt.sh` 查**主域**(`<目标IM>.xyz`)比查子域全;<目标IM>只回来 4 条(`www`/`server`/`ws`)
- 通配符证书域可能 0 条,但主域常能带出没见过的子域(`fenfa`/`ff`/`xz` 就是这么出来的)
- 废弃 CDN 基建要识别:主站 520、子域过完 guard 回 530 = 整条线是空壳,及时止损
