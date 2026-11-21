# pam-mysql NULL 密码认证绕过（CVE-2026-124749）— 微信原文存档

来源: mp.weixin.qq.com/s/AhmYQDhu742Cx5EFQL2Rvg（抓取 2026-11-21，正文 8403 字符）

---

CVE-2026-124749: pam-mysql身份验证绕过漏洞，攻击者可使用任意密码登录Linux系统

id="js_content" style="visibility: hidden; opacity: 0; ">一、漏洞概述
CVE-2026-124749 是一个存在于 Linux/Unix 系统 PAM 组件 pam-mysql 中的严重身份验证绕过漏洞。
该漏洞源于 pam-mysql 在处理 PAM 安全标志时出现布尔逻辑反转错误，导致系统错误地将禁止空密码账户登录的请求解释为允许此类账户通过认证。
攻击者在特定配置条件下，无需事先获取账户密码，也不需要通过身份验证，即可使用任意非空密码登录数据库中密码字段为 SQL NULL 的账户。
在启用了 PAM 身份验证的 OpenSSH 服务中，攻击者可能利用该漏洞直接获得目标账户的 SSH 登录权限。
漏洞核心信息：
项目详细信息
CVE编号CVE-2026-124749
影响组件pam-mysql
漏洞类型身份验证绕过
CVSS 3.19.8 (严重)
攻击条件无需认证、远程可利用
用户交互无需
主要影响未授权登录、账户访问权限被绕过
受影响版本所有已发布版本，包括 0.8.x 和 1.0.0 Beta
主要攻击入口使用 PAM 进行身份验证的 SSH 服务
修复状态Debian trixie、bookworm 已发布修复包
研究人员 Andrey Vasilevsky 于2026年11月19日公开了该漏洞的完整技术分析。漏洞由 Red Hat 分配 CVE 编号。
需要注意，研究人员给出的 CVSS 3.1 评分为 9.8。如果将数据库中存在特定空密码记录这一前置条件计入攻击复杂度，也可以采用 8.1 的评分理解其实际利用条件。
二、受影响组件及应用场景
2.1 什么是 pam-mysql？
pam-mysql 是一个基于 MySQL 数据库实现的 PAM 身份验证模块，主要用于让 Linux、BSD 等系统通过 MySQL 数据库验证用户登录凭据。
PAM 的作用是将身份验证策略与具体认证实现分离。系统服务不需要直接处理密码数据库，而是通过统一的 pam_authenticate() 接口完成身份验证。
在典型部署中：
PAM：负责验证用户提供的密码。
pam-mysql：负责从 MySQL 数据库读取账户密码并进行比对。
nss-mysql：负责从 MySQL 数据库解析用户账户信息。
OpenSSH：通过 PAM 完成 SSH 登录认证。
这种架构通常应用于虚拟主机、邮件服务器以及集中式账户管理环境。
例如，同一套 MySQL 用户数据库可能同时为以下服务提供身份验证：
SSH 远程登录。
FTP 用户登录。
SMTP AUTH 邮件身份验证。
其他集成 PAM 的 Linux 服务。
因此，漏洞影响范围不仅限于 SSH。如果其他服务调用 pam-mysql，并满足相应的 PAM 标志及数据库条件，同样可能受到影响。
2.2 受影响版本
根据研究人员的调查，漏洞覆盖 pam-mysql 的所有已发布版本。
分支受影响版本主要问题
0.8.x所有已发布版本SQL NULL 密码记录可能触发认证绕过
1.0.0 BetaBeta1、Beta2、Beta3 等NULL 和空字符串密码均可能触发漏洞
涉及的发行版及软件生态包括：
Debian 11、12、13、14 及 sid。
Ubuntu 18.04、20.04、22.04。
Fedora 39 至 44。
Nix 部分发行渠道。
Mageia、Rosa、ALT。
Devuan、PureOS、Pardus、Deepin、Kali。
FreeBSD、Gentoo、Liguros。
上述列表是研究人员发行版调查结果，并不意味着所有安装这些系统的主机都必然可以被远程利用。实际风险还取决于 pam-mysql 是否安装、是否被相关服务调用，以及数据库账户记录和 PAM 配置。
三、漏洞技术原理
3.1 PAM 安全标志发生逻辑反转
漏洞的根源位于 pam-mysql 的 pam_sm_authenticate() 身份验证函数。
在 PAM 接口中，存在一个重要的安全标志：
PAM_DISALLOW_NULL_AUTHTOK
该标志的含义是：
当应用程序设置该标志时，如果用户在认证数据库中的密码字段为 SQL NULL，PAM 应当拒绝该账户通过身份验证。
正常情况下：
设置标志：禁止 NULL 密码账户认证。
未设置标志：允许按照 PAM 的空认证令牌规则处理。
但 pam-mysql 在调用内部密码检查函数 pam_mysql_check_passwd() 时，错误地反转了该标志的布尔值。
漏洞代码：
err = pam_mysql_check_passwd(ctx, user, passwd,
!(flags & PAM_DISALLOW_NULL_AUTHTOK));
这里的逻辑取反运算符 ! 导致安全标志的含义发生反转。
当调用方明确要求禁止 NULL 密码账户登录时，传递给内部函数的参数反而变成了 0。
而内部参数 null_inhibited 的定义是：
/* Whether null authentication tokens should be disallowed */
即该参数本应表示是否禁止 NULL 身份验证令牌。
最终，调用方要求拒绝认证，模块却接收到允许通过的逻辑状态。
3.2 SQL NULL 密码导致认证绕过
在 pam-mysql 的密码检查逻辑中，正常的密码比较操作只有在数据库密码字段不为 SQL NULL 时才会执行。
其核心逻辑可以概括为：
if (row[0] != NULL) {
/* 比较用户输入密码与数据库密码 */
} else {
vresult = null_inhibited;
}
if (vresult == 0) {
return PAM_MYSQL_ERR_SUCCESS;
}
当数据库中的密码字段为 NULL 时：
密码比较逻辑被跳过。
程序进入 NULL 密码处理分支。
由于上层传递的参数已经被反转，null_inhibited 的值为 0。
vresult被赋值为 0。
模块将其解释为认证成功。
最关键的问题是：攻击者提交的密码在这条代码路径中完全不会被验证。
无论攻击者输入什么非空密码，都可能获得认证成功的结果。
3.3 OpenSSH 默认配置使漏洞更容易触发
该漏洞最值得关注的地方在于，OpenSSH 的默认安全配置恰好会触发存在缺陷的代码路径。
OpenSSH 在调用 pam_authenticate() 时，会根据 PermitEmptyPasswords 配置生成 PAM 标志：
int r, flags = (options.permit_empty_passwd == 0 ?
PAM_DISALLOW_NULL_AUTHTOK : 0);
OpenSSH 的默认配置通常为：
UsePAM yes
PermitEmptyPasswords no
这意味着：
SSH 服务启用 PAM 身份验证。
PermitEmptyPasswords默认设置为 no。
OpenSSH 设置 PAM_DISALLOW_NULL_AUTHTOK 标志。
pam-mysql 错误地反转该标志。
数据库中的 NULL 密码账户被错误地允许通过认证。
因此，管理员即使没有进行任何不安全的配置修改，也可能受到该漏洞影响。
这也是 CVE-2026-124749 与普通配置错误不同的关键之处：正常的安全加固配置反而进入了存在漏洞的认证分支。
四、漏洞利用流程
核心攻击链：远程连接 → SSH/PAM 身份验证 → pam-mysql 处理数据库账户 → NULL 密码绕过 → 登录成功
攻击者利用该漏洞的核心条件是目标服务通过 pam-mysql 验证账户，并且数据库中存在符合条件的 NULL 密码记录。
具体过程如下：
1. 识别目标服务
攻击者发现目标 Linux 主机开放 SSH 服务，并确认其使用 PAM 进行密码认证。
2. 确定认证组件
目标 SSH 服务通过 pam-mysql 对接 MySQL 用户数据库。
3. 定位符合条件的账户
目标数据库中存在密码字段为 SQL NULL 的账户。
4. 发起 SSH 登录请求
攻击者使用目标账户用户名，并提交任意非空密码。
5. 触发 PAM 标志反转
OpenSSH 设置 PAM_DISALLOW_NULL_AUTHTOK，但 pam-mysql 错误地将其反转。
6. 绕过密码校验
pam-mysql 检测到 SQL NULL 密码后跳过实际密码比较，并错误返回认证成功。
7. 获得账户访问权限
SSH 服务接受 PAM 返回的认证结果，攻击者成功登录目标账户。
核心风险
攻击者不需要知道目标账户的真实密码，密码验证过程在漏洞触发路径中被直接绕过。
五、pam-mysql 1.0 重构版本扩大了漏洞影响
研究人员还发现，pam-mysql 1.0 分支在代码重构过程中保留了原有的逻辑缺陷，并进一步扩大了受影响的数据范围。
在 0.8.x 版本中，程序主要通过以下判断处理密码字段：
if (row[0] != NULL)
这意味着：
SQL NULL：进入存在漏洞的 NULL 密码处理分支。
空字符串：仍然进入正常密码比较逻辑。
因此，在 0.8.x 版本中，如果数据库字段使用 NOT NULL DEFAULT '' ，空字符串密码不会直接触发上述 NULL 密码漏洞。
但在 1.0.0 Beta 分支中，代码变为：
unsigned int row0len = row[0] ? strlen(row[0]) : 0;
if (row[0] && row0len) {
/* 正常密码比较 */
}
这段代码不仅会将 SQL NULL 视为空密码，也会将长度为零的空字符串视为无有效密码。
因此：
数据库密码字段pam-mysql 0.8.xpam-mysql 1.0.0 Beta
正常密码正常比较正常比较
SQL NULL存在绕过风险存在绕过风险
空字符串正常比较可能触发绕过
这意味着 1.0.0 Beta 对某些采用 NOT NULL DEFAULT '' 数据库结构的部署也存在风险。
研究人员特别指出，PostfixAdmin 和 Froxlor 等应用使用的数据库字段结构可能涉及这一问题。
六、漏洞验证与测试结果
研究人员使用真实 OpenSSH 环境，对以下三个版本进行了测试：
Debian 提供的 pam-mysql 0.8.2。
上游 pam-mysql 1.0.0-beta3。
应用逻辑修复补丁后的 1.0.0-beta3。
测试主要覆盖两种数据库密码状态：SQL NULL 和空字符串。
6.1 测试结果
数据库密码输入密码0.8.2（未修复）1.0.0-beta3（未修复）修复版本
NULL错误的非空密码认证成功认证成功拒绝
空字符串错误密码拒绝认证成功拒绝
正常密码正确密码认证成功认证成功认证成功
正常密码错误密码拒绝拒绝拒绝
测试结果表明，漏洞修复只影响原本不应通过认证的无有效密码账户，不会破坏正常账户的密码验证流程。
6.2 关键验证条件
在实际安全评估中，应重点检查：
是否安装了受影响版本的 pam-mysql。
SSH 或其他服务是否通过 PAM 调用 pam-mysql。
MySQL 认证数据库中是否存在 NULL 密码记录。
是否存在空字符串密码记录，尤其是使用 1.0.0 Beta 的环境。
PAM 调用方是否设置了 PAM_DISALLOW_NULL_AUTHTOK。
不能仅凭 SSH 端口开放或软件版本判断目标一定可被利用，必须结合实际认证链路进行确认。
七、修复方案与缓解措施
7.1 升级修复版本
目前，上游已经提交修复代码，Debian 也发布了相应的安全更新。
修复主要包含三个部分：
第一：修正布尔逻辑反转
原始代码：
!(flags & PAM_DISALLOW_NULL_AUTHTOK)
修复后：
!!(flags & PAM_DISALLOW_NULL_AUTHTOK)
通过双重逻辑取反，将位掩码转换为标准布尔值，同时保持与 PAM 安全标志一致的语义。
第二：增加 nullok 配置选项
修复版本增加了 nullok 参数，默认关闭。
其核心逻辑为：
vresult = !ctx->nullok || null_inhibited;
这样，默认情况下，数据库中的 NULL 密码账户会被拒绝认证。
只有管理员明确启用 nullok，并且调用方没有禁止 NULL 认证时，才允许相应的认证行为。
第三：增加回归测试
上游增加了针对 NULL 密码处理的测试，验证不同 PAM 标志组合下的认证结果，避免未来代码重构再次引入相同问题。
7.2 Debian 修复版本
根据文章引用的 Debian 安全公告，截至2026年11月20日，以下版本已经提供修复：
Debian 版本修复软件包版本状态
Debian 13（trixie）0.8.2-2.1+deb13u1已修复
Debian 12（bookworm）0.8.2-2+deb12u1已修复
Debian sid0.8.2-3文章发布时仍受影响
Debian forky需核对安全跟踪器文章发布时仍受影响
建议 Debian 用户执行：
sudo apt update
sudo apt upgrade
检查当前安装版本：
dpkg -l | grep pam-mysql
查看软件包详细信息：
apt-cache policy libpam-mysql
注意：实际软件包名称及发行版仓库中的版本应以本机查询结果为准。
7.3 其他发行版
对于 Fedora、Nix、Mageia、Rosa 和 ALT 等发行版，文章发布时上游尚未发布包含修复代码的正式版本。
建议管理员关注各发行版的安全公告，并确认软件包维护者是否已经回移植修复补丁。
不要仅因为上游仓库已经提交修复代码，就认为发行版的软件包已经完成修复。
7.4 临时缓解措施
如果暂时无法升级，可以采取以下措施：
1. 清理数据库中的无密码账户
首先检查认证数据库：
SELECT username
FROM users
WHERE password IS NULL OR password = '';
删除或禁用不应该存在的无密码账户，并确保认证数据中不存在无有效密码的记录。
2. 收紧数据库字段约束
根据业务实际情况，确保密码字段不允许 SQL NULL，也不要使用空字符串作为默认密码。
例如：
ALTER TABLE users
MODIFY password VARCHAR(255) NOT NULL;
执行前应确认现有数据已经清理，并根据实际表结构调整 SQL。
3. 检查 PAM 配置
排查 SSH、FTP、邮件认证等服务是否调用 pam-mysql，尽可能缩小受影响的认证入口。
特别注意：不要通过将 PermitEmptyPasswords 设置为 yes 来规避漏洞。
虽然这一配置会改变 OpenSSH 传递给 PAM 的标志，从而抑制特定的 NULL 密码利用路径，但它同时关闭了 OpenSSH 自身的空密码防护。
在特定情况下，攻击者可能利用空密码提交触发其他认证问题，反而扩大风险。
因此，应优先修复软件并清理数据库中的无密码记录，而不是修改 SSH 的安全配置来绕过漏洞。
八、攻击检测与日志排查
8.1 SSH 日志无法直接识别漏洞利用
该漏洞还有一个值得关注的问题：正常登录和漏洞绕过登录，在 OpenSSH 日志中可能呈现完全相同的记录。
例如：
Accepted password for nullpw from 127.0.0.1 port 39024 ssh2
Accepted password for normalpw from 127.0.0.1 port 39034 ssh2
其中：
第一条可能是利用 NULL 密码记录绕过认证的登录。
第二条可能是正常密码验证成功的登录。
由于 OpenSSH 只接收到 PAM 返回的认证成功结果，因此日志本身不会标记该登录是否绕过了密码验证。
8.2 检查数据库中的异常账户
首先查询当前数据库中密码为空的账户：
SELECT username
FROM users
WHERE password IS NULL OR password = '';
然后将查询结果与 SSH 认证日志中的成功登录记录进行关联。
重点关注：
密码字段为 NULL 的账户是否出现成功登录。
空字符串密码账户是否出现异常登录。
是否存在来源 IP 异常、时间异常的账户登录行为。
是否出现无法解释的账户访问记录。
如果发现密码为 NULL 或空字符串的账户曾经成功登录，应将其作为潜在认证绕过事件进行调查。
8.3 注意历史数据问题
仅检查当前数据库状态并不足以确定过去是否发生过漏洞利用。
例如，某个账户原本的密码字段为 NULL，但管理员后来为其设置了正常密码，那么当前数据库查询就无法反映该账户在历史登录时的真实状态。
因此，建议结合以下数据进行溯源：
MySQL Binary Log。
数据库历史备份。
SSH /var/log/auth.log 或 /var/log/secure。
PAM 认证日志。
pam-mysql 自身的 SQL 审计记录 (如果此前已经启用)。
另外，pam-mysql 默认不会启用 SQL 审计日志。即使启用了日志，也需要注意 0.8.x 代码中存在一处拼写错误：
AUTHENTICATION FALURE (FIRST_PASS)
其中 FALURE 少了一个 I。
因此，使用 FAILURE 关键字进行日志检索时，可能遗漏部分首次密码验证失败记录。
九、漏洞披露时间线
时间事件
2026年10月23日Andrey Vasilevsky 发现漏洞，并在 Debian trixie 环境中完成验证
2026年10月24日向上游维护者和 Debian 私下报告
2026年10月26日上游维护者确认漏洞并同意修复
2026年11月8日漏洞协调披露流程启动
2026年11月9日Red Hat 分配 CVE-2026-124749
2026年11月17日Debian trixie 修复包进入安全仓库
2026年11月19日漏洞公开披露，上游提交修复代码
2026年11月20日Debian bookworm 修复公告发布
研究人员还说明，此次漏洞分析过程中使用了 AI 辅助，但代码引用及实际测试结果均经过人工核实。
十、安全建议与风险总结
CVE-2026-124749 并不是传统意义上的密码破解漏洞，而是一个发生在身份验证逻辑边界上的安全缺陷。
其危险之处在于，攻击者不需要破解密码哈希，也不需要获取数据库凭据，只要目标环境满足特定条件，就可能通过提交任意非空密码获得账户访问权限。
尤其需要关注以下环境：
使用 pam-mysql 进行集中式用户认证的 Linux 服务器。
使用 PAM 认证的 OpenSSH 服务。
将 SSH、FTP、SMTP AUTH 等服务统一接入 MySQL 用户数据库的服务器。
数据库中存在 SQL NULL 或空字符串密码记录的系统。
仍在使用 pam-mysql 1.0.0 Beta 的部署环境。
建议立即采取以下措施：
检查服务器是否安装受影响版本的 pam-mysql。
排查 SSH、FTP、邮件服务等 PAM 认证链路。
清理数据库中的 NULL 和空字符串密码账户。
优先升级至发行版提供的修复版本。
检查历史认证日志及数据库二进制日志。
对异常成功登录的账户开展安全审计。
总结： CVE-2026-124749 展示了一个非常典型的安全问题：仅仅一个布尔逻辑取反错误，就可能让原本用于阻止空密码登录的安全机制完全失效。对于依赖 PAM 与 MySQL 实现集中式身份认证的服务器，应将该漏洞作为高优先级安全问题处理。

不喜欢
