// In-page crypto client skeleton — inject after capturing protocol constants.
// Usage in page: await __HG.post("/api/path", {a:1})  ->  {status, json}
// Requires: SEC (HMAC secret plaintext), PUB (RSA public key, SINGLE-LINE base64, no PEM header).
(function () {
  const SEC = "__HMAC_SECRET__";
  const PUB = "__RSA_PUB_B64_SINGLELINE__";
  const HDR = {}; // extra headers: x-tenant / fp / fpPlus / lang

  const b64 = (b) => btoa(String.fromCharCode(...new Uint8Array(b)));
  const hex = (b) => [...new Uint8Array(b)].map((x) => x.toString(16).padStart(2, "0")).join("");
  const enc = new TextEncoder();

  const cache = {};
  async function hmacKey() {
    cache.hk ||= crypto.subtle.importKey("raw", enc.encode(SEC), { name: "HMAC", hash: "SHA-512" }, false, ["sign"]);
    return cache.hk;
  }
  async function rsaKey() {
    cache.rk ||= (async () => {
      const der = Uint8Array.from(atob(PUB.replace(/\s+/g, "")), (c) => c.charCodeAt(0));
      return crypto.subtle.importKey("spki", der.buffer, { name: "RSA-OAEP", hash: "SHA-256" }, false, ["encrypt"]);
    })();
    return cache.rk;
  }

  // Adapt field names (k/b, enc/data, x-t/x-n/x-s) to the target's protocol.
  async function seal(data) {
    const ts = Math.floor(Date.now() / 1000).toString();
    const nonce = crypto.randomUUID().replace(/-/g, "");
    const hk = await hmacKey();
    let body = null;

    if (data != null) {
      const ak = await crypto.subtle.generateKey({ name: "AES-GCM", length: 256 }, true, ["encrypt"]);
      const iv = crypto.getRandomValues(new Uint8Array(12));
      const ct = await crypto.subtle.encrypt({ name: "AES-GCM", iv, tagLength: 128 }, ak, enc.encode(JSON.stringify(data)));
      const raw = await crypto.subtle.exportKey("raw", ak);
      const rk = await rsaKey();
      const k = b64(await crypto.subtle.encrypt({ name: "RSA-OAEP" }, rk, enc.encode(b64(raw) + ":" + b64(iv))));
      body = { k, b: b64(ct) };
    }

    const sig = await crypto.subtle.sign("HMAC", hk, enc.encode(JSON.stringify(body) + ts + nonce));
    return { body, h: { "x-t": ts, "x-n": nonce, "x-s": hex(sig), "x-e": "TRUE" } };
  }

  async function post(path, data, opt = {}) {
    const retries = opt.retries ?? 2;
    for (let i = 0; i <= retries; i++) {
      try {
        const { body, h } = await seal(data);
        const res = await fetch(path, {
          method: "POST",
          credentials: "include",
          headers: { "content-type": "application/json", ...HDR, ...h },
          body: JSON.stringify(body),
        });
        const text = await res.text();
        let json = null;
        try { json = JSON.parse(text); } catch (e) { }
        // 403/405 = WAF layer, not protocol: stop retrying, surface it.
        if (res.status === 403 || res.status === 405) return { status: res.status, waf: true, json, text };
        return { status: res.status, json, text };
      } catch (e) {
        // page context lost / navigated: rebuild.
        if (i === retries) return { status: 0, error: String(e) };
        await new Promise((r) => setTimeout(r, 1200 * (i + 1)));
      }
    }
  }

  window.__HG = { post, seal };
  return "ok";
})();
