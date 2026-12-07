# Egress and port verification

## Geo-blocked targets
- If the target times out from your IP but a domestic or regional SOCKS5 egress reaches it (HTTP 200, FTP 220, MySQL handshake), treat it as geo-filtering, not a dead host.
- Test both an IP literal with a `Host:` header and the domain through the proxy. TLS needs SNI, so use the domain (or `--resolve` / `--connect-to`) rather than the bare IP.

## Untrusted proxies fabricate port state
- Many free SOCKS5 proxies accept CONNECT for every port and return an empty stream. A successful connect is not proof of an open port.
- Prove with a protocol banner: MySQL first packet (`J\x00\x00\x00\n8.0.`), FTP `220`, HTTP status line, SSH `SSH-2.0-`.
- Test a random high port (e.g. 12345) against the same target. If it "opens", every "open" result from that proxy is worthless.

## MySQL over a proxy
- Failed authentications (access denied) complete the handshake and do not count toward `max_connect_errors`; timeouts and dropped handshakes do.
- After roughly 100 connect errors the server blocks the source IP: every attempt returns `Lost connection to MySQL server at 'reading initial communication packet'`. Switching exit IP restores service; a blocked exit stays blocked until the operator flushes hosts.
- Pace attempts and avoid long timeouts. A single-threaded loop of real password attempts is safer than parallel fan-out through a flaky proxy.
- A banner check needs no client: a raw socket read of the first packet is enough.

## Choosing an exit
- Validate an exit by fetching an IP-echo endpoint through it, then by hitting the actual target. A proxy can be alive for one destination and dead for another.
- Rotate exits per attempt when the target rate-limits by source IP; keep a list of validated exits and re-test before reuse.
