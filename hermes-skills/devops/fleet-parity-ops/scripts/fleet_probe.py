#!/usr/bin/env python3
"""单机技能库/插件/网关体检。设计目标：零引号嵌套，可 base64 直送远端 python3 -。

用法：
    本地: python3 fleet_probe.py
    远端: B64=$(base64 -w0 fleet_probe.py); ssh root@h "echo '$B64' | base64 -d | python3 -"

输出为 key=value 行，便于跨机 diff 逐列比对。
"""
import subprocess, os, sqlite3, glob


def sh(cmd, timeout=12):
    try:
        r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout)
        return (r.stdout or r.stderr).strip().splitlines()[0] if (r.stdout or r.stderr).strip() else ""
    except Exception:
        return "ERR"


HOME = os.path.expanduser("~")
SKILLS = os.path.join(HOME, ".hermes/skills")
DB = os.path.join(HOME, ".hermes/arsenal/arsenal.db")

print("host=" + sh("hostname"))

# 卡数：SKILL.md 计数（含归档）
try:
    n = sum(1 for _ in glob.glob(os.path.join(SKILLS, "**", "SKILL.md"), recursive=True))
    print(f"cards={n}")
except Exception as e:
    print(f"cards=ERR({e})")

# 索引：schema 可能不带 enabled 列（旧构建）
try:
    con = sqlite3.connect(DB)
    cols = [r[1] for r in con.execute("PRAGMA table_info(skills)")]
    total = con.execute("select count(*) from skills").fetchone()[0]
    print(f"db_total={total}")
    print(f"db_schema={'enabled' if 'enabled' in cols else 'no_enabled_col'}")
    if "enabled" in cols:
        en = con.execute("select count(*) from skills where enabled=1").fetchone()[0]
        print(f"db_enabled={en}")
    con.close()
except Exception as e:
    print(f"db_total=ERR({e})")

# 路由 + 插件
print("route_py=" + str(os.path.exists(os.path.join(HOME, ".hermes/arsenal/route.py"))))
print("routing_json=" + str(os.path.exists(os.path.join(HOME, ".hermes/arsenal/routing.json"))))
print("plugins_dir=" + ",".join(sorted(os.listdir(os.path.join(HOME, ".hermes/plugins")))) if os.path.isdir(os.path.join(HOME, ".hermes/plugins")) else "MISSING")

# config: plugins.enabled / skills.disabled 条数
try:
    import yaml
    cfg = yaml.safe_load(open(os.path.join(HOME, ".hermes/config.yaml")))
    print("cfg_plugins=" + str((cfg.get("plugins") or {}).get("enabled")))
    print("cfg_disabled=" + str(len((cfg.get("skills") or {}).get("disabled") or [])))
except Exception as e:
    print(f"cfg_plugins=ERR({e})")

# 网关：两种 unit 都要查（混布是常态）
print("gw_system=" + sh("systemctl is-active hermes-gateway 2>/dev/null"))
print("gw_user=" + sh("XDG_RUNTIME_DIR=/run/user/0 systemctl --user is-active hermes-gateway 2>/dev/null"))
print("gw_pid=" + sh("pgrep -f 'hermes_cli.main' | head -1"))
