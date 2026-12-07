# Multi-instance Tor egress fleet

Use when a target rate-limits per source IP and one Tor instance cannot produce enough distinct exits.

## Layout

- `/etc/tor/torrc-iN` ships with `SocksPort 127.0.0.1:9050` (i1), then 9060, 9070, 9080, 9110, 9170, 9180, 9190, 9200, 9210, 9220.
- Each config points `DataDirectory /var/lib/tor-instN`, owned by `debian-tor`.

## Start

```
mkdir -p /var/lib/tor-inst9
chown debian-tor:debian-tor /var/lib/tor-inst9
chmod 700 /var/lib/tor-inst9
su -s /bin/sh debian-tor -c "tor -f /etc/tor/torrc-i9"
```

Running `tor -f` as root fails with "Couldn't create private data directory" because the directory is owned by `debian-tor`. Start as `debian-tor`; do not chown the directory to root.

Verify each listener before use:

```
curl -sS -m 20 --socks5-hostname 127.0.0.1:9190 https://api.ipify.org
```

Bootstrap takes ~15-30s; a port that refuses immediately is not up yet.

## Circuit isolation

`IsolateSOCKSAuth` is on by default: every distinct SOCKS username gets its own circuit and exit. In PySocks:

```
s.set_proxy(socks.SOCKS5, "127.0.0.1", port, username=tag, password="x")
```

Use one tag per 4 attempts (or per discovered budget), then a new tag. Randomize the port per tag to spread load across instances.

## Failure modes

- Port refused / no listener: the torrc's SocksPort differs; check `ss -lntp | grep 90`.
- A circuit that times out is not a target verdict; recreate with a new tag.
- Many parallel circuits make each slower; 2-4 in flight per instance is the practical ceiling for a web login. Scale by adding instances, not by stacking threads on one.
