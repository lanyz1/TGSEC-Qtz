#!/usr/bin/env python3
"""Probe a cloud-storage STS credential across endpoint variants.

Tries the region endpoint, the accelerate endpoint and the CNAME endpoint
(the `publicHost` returned by the app's sts/upload-sign API), and for each one
does PUT -> GET -> DELETE so the verdict is closed-loop rather than a guess.

Usage:
  python3 sts_upload_probe.py --bucket idpicc-oss --host speedoss.example.com \
      --ak STS.xxx --sk yyy --token zzz [--region oss-cn-hangzhou] [--prefix pentest-probe/]

Requires: pip install oss2
"""
import argparse
import sys


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bucket", required=True)
    ap.add_argument("--host", required=True, help="publicHost / custom domain from the sts response")
    ap.add_argument("--ak", required=True)
    ap.add_argument("--sk", required=True)
    ap.add_argument("--token", required=True, help="securityToken / stsToken")
    ap.add_argument("--region", default="oss-cn-hangzhou")
    ap.add_argument("--prefix", default="pentest-probe/", help="must stay inside the policy dir")
    args = ap.parse_args()

    try:
        import oss2
    except ImportError:
        sys.exit("pip install oss2")

    auth = oss2.StsAuth(args.ak, args.sk, args.token)
    key = args.prefix + "probe.txt"
    body = b"sts-probe"

    targets = [
        ("region", f"{args.region}.aliyuncs.com", False),
        ("accelerate", "oss-accelerate.aliyuncs.com", False),
        ("cname", args.host, True),
    ]

    for name, endpoint, cname in targets:
        try:
            bucket = oss2.Bucket(auth, endpoint, args.bucket, is_cname=cname)
            bucket.put_object(key, body, headers={"Content-Type": "text/plain"})
            got = bucket.get_object(key).read()
            deleted = "ok"
            try:
                bucket.delete_object(key)
            except Exception:  # noqa: BLE001 - report, do not abort the matrix
                deleted = "fail"
            print(
                f"{name:10} PUT ok  readback={'match' if got == body else 'MISMATCH'}  delete={deleted}"
            )
        except Exception as exc:  # noqa: BLE001 - each endpoint is independent
            print(f"{name:10} FAIL {str(exc)[:200].replace(chr(10), ' ')}")


if __name__ == "__main__":
    main()
