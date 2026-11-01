---
name: php-cms-cluster-vuln-matrix
description: "Use when 打 PHP CMS 站（Drupal/Joomla/Moodle/Nextcloud/OpenCart）：17 条 SSRF、IDOR、SQLi、属性注入、越权下单。"
---

# Drupal / Joomla / Moodle / Nextcloud / OpenCart 漏洞矩阵（17 条，abraxas 2026-10 批次）

## 一句话
同一批来源（`github.com/abraxas`，2026-10-23 后推送）里的 17 个独立漏洞，按产品聚成一张矩阵。每条都有 PoC + README（Class / Reach / 精确版本 / 源码定位）。

## 清单
| 仓 | 级别 | 可达 | 类型 | 要点 |
|---|---|---|---|---|
| `drupal-ckeditor-fileisimage` | High | Remote | Upload | CKEditor 5 image upload still skips FileIsImage |
| `drupal-htmx-attr` | High | Remote | XSS | AttributeXss still allows HTMX attrs |
| `drupal-move-block-markup` | High | Remote | XSS | Move Block sibling labels skip @label escaping |
| `drupal-oembed-ssrf` | High | Remote | SSRF | oEmbed discovery GETs an unscoped second-hop URL |
| `joomla-articles-catid` | High | Remote | ACL | POST /api/v1/content/articles ignores per-category ACL |
| `joomla-levels-api` | High | Remote | ACL | GET /api/v1/users/levels leaks view levels |
| `joomla-media-override` | High | Remote | Overwrite | media manager overwrite leftover |
| `joomla-menu-items-api` | High | Remote | ACL | menu items API leftover |
| `moodle-blackboard-img` | High | Remote | Path | Blackboard img src copies files outside the import tree |
| `moodle-enrol-database-sqli` | High | Remote | SQLi | enrol_database concatenates course idnumber into SQL |
| `moodle-enrol-database-sqli` | High | Remote | SQLi | enrol_database concatenates course idnumber into SQL |
| `moodle-grades-gradeitems` | High | Remote | IDOR | core_grades_get_gradeitems lists hidden grade items |
| `nextcloud-calendar-sharee-publish` | - | - | - | Nextcloud 35.0.0 — a calendar edit-sharee can publish the owner's calendar to an unauthenticated URL |
| `nextcloud-federated-ocm-token` | - | - | - | Nextcloud 35.0.0 — federated share secret is an unscoped app password for the sharer's whole Files tree |
| `nextcloud-ldap-put-isadmin` | - | - | - | Nextcloud 35.0.0 — delegated Users admin can PUT-edit an LDAP-promoted admin that PATCH correctly refuses |
| `nextcloud-webhook-tokenneeded` | - | - | - | Nextcloud 35.0.0 — delegated Webhooks admin can mint a 1h admin app password via webhook update tokenNeeded |
| `opencart-reward-free-checkout` | OpenCart | High 6.5 | Authenticated POST /index.php?route=extension/opencart/checkout/reward.save | Payment bypass (Free Checkout underpay) |

## 逐条要点（原文摘录）
### `drupal-ckeditor-fileisimage`
  - **Class:** Unrestricted upload / stored XSS
  - **Reach:** Remote
### `drupal-htmx-attr`
  - **Class:** Stored XSS
  - **Reach:** Remote
### `drupal-move-block-markup`
  - **Class:** Stored XSS
  - **Reach:** Remote
### `drupal-oembed-ssrf`
  - **Class:** SSRF
  - **Reach:** Remote
### `joomla-articles-catid`
  - **Class:** Privilege leftover
  - **Reach:** Remote
### `joomla-levels-api`
  - **Class:** Privilege leftover
  - **Reach:** Remote
### `joomla-media-override`
  - **Class:** Privilege leftover
  - **Reach:** Remote
### `joomla-menu-items-api`
  - **Class:** Privilege leftover
  - **Reach:** Remote
### `moodle-blackboard-img`
  - **Class:** File read
  - **Reach:** Remote
### `moodle-enrol-database-sqli`
  - **Class:** SQLi
  - **Reach:** Remote
### `moodle-enrol-database-sqli`
  - **Class:** SQLi
  - **Reach:** Remote
### `moodle-grades-gradeitems`
  - **Class:** IDOR
  - **Reach:** Remote

## 怎么用
1. 先确认组件与版本（这批洞多数绑定精确小版本）。
2. 取原文：`curl -sL https://raw.githubusercontent.com/abraxas/<仓名>/main/README.md`。
3. `Remote` 先打，`Local`/`Authenticated` 留到有 shell 或低权账号之后。
4. 与既有专门卡（`gitlab-*`、`prometheus`/`monitoring-plane-unauth-recon`、`grafana`、`ftp` 相关）重叠时以专门卡流程为主，本卡补 2026-10 新洞。
