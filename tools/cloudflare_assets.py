"""Prepares a built site for the static assets of a Cloudflare Worker.

manifest <site>          prints the paths, hashes and sizes that open an upload session
upload <site> <file>     sends the files the session asks for and stores the completion token.
                         <file> holds the JSON answer of the session and receives the token.
"""

import argparse
import base64
import hashlib
import json
import mimetypes
import urllib.request
import uuid
from pathlib import Path

from recetario.paths import ROOT

mimetypes.add_type("font/woff2", ".woff2")
mimetypes.add_type("application/manifest+json", ".webmanifest")
mimetypes.add_type("text/javascript", ".js")


def manifest(site: Path) -> dict[str, dict]:
    files = {}
    for path in sorted(p for p in site.rglob("*") if p.is_file()):
        content = path.read_bytes()
        digest = hashlib.sha256(base64.b64encode(content) + path.suffix[1:].encode()).hexdigest()[:32]
        files["/" + path.relative_to(site).as_posix()] = {"hash": digest, "size": len(content)}
    return files


def upload(site: Path, session_file: Path) -> None:
    session = json.loads(session_file.read_text(encoding="utf-8"))
    by_hash = {entry["hash"]: site / name[1:] for name, entry in manifest(site).items()}
    token = session["jwt"]
    for bucket in session["buckets"]:
        boundary, body = uuid.uuid4().hex, b""
        for digest in bucket:
            kind = mimetypes.guess_type(by_hash[digest])[0] or "application/octet-stream"
            head = f'--{boundary}\r\nContent-Disposition: form-data; name="{digest}"; filename="{digest}"\r\n'
            body += f"{head}Content-Type: {kind}\r\n\r\n".encode()
            body += base64.b64encode(by_hash[digest].read_bytes()) + b"\r\n"
        body += f"--{boundary}--\r\n".encode()
        request = urllib.request.Request(
            f"https://api.cloudflare.com/client/v4/accounts/{session['account']}/workers/assets/upload?base64=true",
            data=body,
            headers={
                "Authorization": f"Bearer {session['jwt']}",
                "Content-Type": f"multipart/form-data; boundary={boundary}",
            },
        )
        with urllib.request.urlopen(request) as response:
            token = json.load(response)["result"].get("jwt") or token
    session_file.write_text(json.dumps({"completion": token}), encoding="utf-8")
    print(f"{sum(map(len, session['buckets']))} files sent")


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("action", choices=["manifest", "upload"])
    parser.add_argument("site", choices=["demo", "private"])
    parser.add_argument("file", nargs="?", type=Path)
    args = parser.parse_args()
    site = ROOT / "dist" / args.site
    if args.action == "manifest":
        print(json.dumps(manifest(site), separators=(",", ":")))
    else:
        upload(site, args.file)


if __name__ == "__main__":
    main()
