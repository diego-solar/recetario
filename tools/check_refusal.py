"""Checks that a private site refuses every request without a login. Exits with 1 if anything gets through."""

import sys
import urllib.error
import urllib.request

PATHS = [
    "/",
    "/index.html",
    "/data.json",
    "/data.json?x=1",
    "//data.json",
    "/DATA.JSON",
    "/app.js",
    "/icons.js",
    "/nothing",
]
FORGED = "eyJhbGciOiJub25lIn0.eyJhdWQiOiJ4In0."
HEADERS = [{}, {"Cf-Access-Jwt-Assertion": FORGED}, {"Cookie": f"CF_Authorization={FORGED}"}]


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def refused(url: str, headers: dict[str, str]) -> tuple[bool, str]:
    request = urllib.request.Request(url, headers={"User-Agent": "recetario-check", **headers})
    try:
        with urllib.request.build_opener(NoRedirect).open(request, timeout=20) as response:
            return False, str(response.status)
    except urllib.error.HTTPError as error:
        location = error.headers.get("Location", "")
        login = error.code in (302, 303) and ".cloudflareaccess.com/cdn-cgi/access/login/" in location
        return login or error.code in (401, 403), f"{error.code}{' to the login' if login else ''}"


def main() -> int:
    site, open_requests = sys.argv[1].rstrip("/"), 0
    for path in PATHS:
        for headers in HEADERS:
            ok, answer = refused(site + path, headers)
            open_requests += not ok
            print("refused" if ok else "OPEN   ", answer, path, *headers)
    print(f"{open_requests} of {len(PATHS) * len(HEADERS)} requests got through")
    return bool(open_requests)


if __name__ == "__main__":
    sys.exit(main())
