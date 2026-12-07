#!/usr/bin/env python3
"""Probe an Aliyun OSS bucket with a captured STS credential JSON.

Usage:
    python3 probe_sts_bucket.py sts.json

sts.json is the data object returned by the app's oss/sts endpoint, either the
whole response or its .data:
    {"accessKeyId": "...", "accessKeySecret": "...", "stsToken": "...",
     "bucket": "...", "dir": "prefix/YYYYMMDD/", "publicHost": "https://..."}

Checks, in order:
  1. ListObjects on the accelerate endpoint and on the CNAME host. AccessDenied
     under a PutObject-only policy is expected and is itself a finding.
  2. PutObject through publicHost with is_cname=True. The oss-accelerate public
     endpoint answers PublicEndpointForbidden, so the CNAME is mandatory.
  3. Prints the public URL so the object can be read back with curl to prove
     the bucket is public-read.

Requires oss2 (pip install oss2 inside the pentest venv).
"""
import json
import sys
import time

import oss2


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return
    d = json.load(open(sys.argv[1]))
    d = d.get("data", d)
    auth = oss2.StsAuth(d["accessKeyId"], d["accessKeySecret"], d["stsToken"])
    bucket_name = d["bucket"]
    public_host = d["publicHost"]
    prefix = d.get("dir", "")

    for label, endpoint, is_cname in (
        ("accelerate", "https://oss-accelerate.aliyuncs.com", False),
        ("cname", public_host, True),
    ):
        b = oss2.Bucket(auth, endpoint, bucket_name, is_cname=is_cname)
        try:
            r = b.list_objects(prefix=prefix, max_keys=5)
            print(f"[{label}] LIST OK: {len(r.object_list)} objects")
            for o in r.object_list:
                print("   ", o.key, o.size)
        except Exception as e:
            print(f"[{label}] LIST denied: {getattr(e, 'code', type(e).__name__)}")

    b = oss2.Bucket(auth, public_host, bucket_name, is_cname=True)
    key = f"{prefix}probe_{int(time.time())}.txt"
    try:
        b.put_object(key, b"probe")
        print("PUT OK", key)
    except Exception as e:
        print("PUT failed:", getattr(e, "code", str(e))[:200])
        return
    print("public url:", public_host.rstrip("/") + "/" + key)


if __name__ == "__main__":
    main()
