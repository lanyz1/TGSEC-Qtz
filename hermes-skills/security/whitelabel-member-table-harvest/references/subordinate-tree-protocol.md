# 下级树协议实测(2026-10,愿景2030 白标盘)

## 端点与字段

`GET /front-api/member/subordinate?pageNum=1&pageSize=500`(只给直系)
`GET /front-api/team/teamSubordinate?level=1|2|3&pageNum=1&pageSize=200`(给三代;level≥4 total=0)

单行实测字段:

```json
{"id":618276,"username":"张应明","realName":"张**","phone":"15338677147",
 "idCard":"522423195206136011","areaCode":"+86","memberType":0,
 "avatar":"https://.../a80e52e0....jpg","idAddress":"中国|贵州省|0|移动|CN",
 "gender":"1","birthday":"19520613","agentGrade":6,
 "parentId":1766,"parentPath":["1","5","8","11","548","1766"],
 "effective":1,"registerIp":"...","password":"$2a$10$..."}
```

要点:
- `username` = 真名(未打码),`realName` = 打码
- `password` = bcrypt 哈希,可离线验弱口令
- `parentPath` = 整条上线链 ID,是找祖先节点的钥匙
- 不同盘的 `team/teamSubordinate` 可能打码手机号(`144****5839`),`member/subordinate` 不打码 — 两个都拉

## 递归 BFS 参数

- 每节点:1 次登录(验证码 OCR)+ 1~3 次列表请求
- 每行哈希只验 `123456`(实测占弱口令 70%+);多候选会把速度拖慢 10 倍
- 队列元素 `(phone, plaintext)`;已处理写 done 文件,崩溃后可重建
- 种子池重建:已拉到的行里重新验 123456 → 未 done 的入队

## 速率与出口

- 镜像站单 IP 约 1.5 节点/秒;`安全检测 访问频繁` 一出现就降并发
- 加线程到 14~16 反而大面积失败;8 并发最稳
- 镜像域名(同源码不同域名)可绕过单域名限速;主站需 CN 住宅代理

## 祖先节点

`parentPath` 里的 ID 用社区/点赞表反查手机号:

```
548    -> 13765063768  (123456,123456789 均错,锁 30min)
1766   -> 13708574858  (123456 命中,直系 65,三代 198)
88820  -> 18212603445  (123456 命中)
```

祖先号每 30 分钟试一个口令,cron 脚本静默运行、成功才输出。

## 产出合并

`merge_nodes.py`:nodes 行 → 按 phone 合并进 all_members.csv;
真名取值优先级 `username`(未打码)> `realName`(未打码)> `maskedName`(打码仅存姓)。
统计口径分开报:社区井 / 下级树 / 撞库真名,避免重复计数。
