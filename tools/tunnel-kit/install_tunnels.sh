#!/usr/bin/env bash
# 隧道工具安装/检测（internal-tunnel 卡强制步骤 2）
#   bash install_tunnels.sh --check
#   bash install_tunnels.sh --install chisel frpc ligolo
set -u
BIN="${TUNNEL_BIN:-$HOME/.local/bin}"
ARCH="$(uname -m)"; case "$ARCH" in x86_64) A=amd64;; aarch64) A=arm64;; *) A=amd64;; esac
CHISEL_V="${CHISEL_V:-1.10.1}"
FRP_V="${FRP_V:-0.61.2}"
LIGOLO_V="${LIGOLO_V:-0.8.2}"

check() {
  printf '%-14s ' "ssh";        command -v ssh        >/dev/null && echo OK || echo MISSING
  printf '%-14s ' "chisel";     command -v chisel     >/dev/null && echo OK || echo MISSING
  printf '%-14s ' "frpc";       command -v frpc       >/dev/null && echo OK || echo MISSING
  printf '%-14s ' "ligolo-proxy"; command -v proxy    >/dev/null && echo OK || echo MISSING
  printf '%-14s ' "proxychains4"; command -v proxychains4 >/dev/null && echo OK || echo MISSING
  printf '%-14s ' "socat";      command -v socat      >/dev/null && echo OK || echo MISSING
}

install_chisel() {
  mkdir -p "$BIN"
  local u="https://github.com/jpillora/chisel/releases/download/v${CHISEL_V}/chisel_${CHISEL_V}_linux_${A}.gz"
  echo "[chisel] $u"
  curl -fsSL "$u" -o /tmp/chisel.gz && gunzip -f /tmp/chisel.gz && install -m755 /tmp/chisel "$BIN/chisel" && echo "[chisel] -> $BIN/chisel" || echo "[chisel] FAILED"
}

install_frp() {
  mkdir -p "$BIN"
  local u="https://github.com/fatedier/frp/releases/download/v${FRP_V}/frp_${FRP_V}_linux_${A}.tar.gz"
  echo "[frp] $u"
  curl -fsSL "$u" -o /tmp/frp.tar.gz && tar -xzf /tmp/frp.tar.gz -C /tmp && install -m755 /tmp/frp_${FRP_V}_linux_${A}/frpc "$BIN/frpc" && install -m755 /tmp/frp_${FRP_V}_linux_${A}/frps "$BIN/frps" && echo "[frp] -> $BIN/frpc,$BIN/frps" || echo "[frp] FAILED"
}

install_ligolo() {
  mkdir -p "$BIN"
  local base="https://github.com/nicocha30/ligolo-ng/releases/download/v${LIGOLO_V}"
  echo "[ligolo] $base"
  curl -fsSL "$base/ligolo-ng_proxy_${LIGOLO_V}_linux_${A}.tar.gz" -o /tmp/lp.tar.gz && tar -xzf /tmp/lp.tar.gz -C /tmp && install -m755 /tmp/proxy "$BIN/proxy" && echo "[ligolo] proxy OK" || echo "[ligolo] proxy FAILED"
  curl -fsSL "$base/ligolo-ng_agent_${LIGOLO_V}_linux_${A}.tar.gz" -o /tmp/la.tar.gz && tar -xzf /tmp/la.tar.gz -C /tmp && install -m755 /tmp/agent "$BIN/agent" && echo "[ligolo] agent OK" || echo "[ligolo] agent FAILED"
}

case "${1:-}" in
  --check|-c) check ;;
  --install|-i)
    shift
    for t in "$@"; do
      case "$t" in
        chisel) install_chisel ;;
        frp|frpc) install_frp ;;
        ligolo) install_ligolo ;;
        *) echo "unknown: $t" ;;
      esac
    done
    check ;;
  *) echo "usage: $0 --check | --install chisel frp ligolo"; exit 1 ;;
esac
