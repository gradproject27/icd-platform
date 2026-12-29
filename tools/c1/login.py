"""Sign in and print the session cookie, for scripts and curl. Standard library only.

    export ICD_COOKIE=$(ICD_USER=ann ICD_PASSWORD=... python tools/c1/login.py)
    curl -H "Cookie: $ICD_COOKIE" http://localhost:8080/api/incidents

When the account still has its first password, set ICD_NEW_PASSWORD to the one to change it to.
The password is read from the environment only, never from the command line.
"""

import argparse
import json
import os
import sys
import urllib.error
import urllib.request


def post(url: str, body: dict, cookie: str | None = None):
    headers = {"Content-Type": "application/json"} | ({"Cookie": cookie} if cookie else {})
    request = urllib.request.Request(url, json.dumps(body).encode(), headers, method="POST")
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read()), response.headers.get("Set-Cookie", "").split(";")[0]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base-url", default="http://localhost:8080/api")
    base = parser.parse_args().base_url.rstrip("/")
    name, password = os.environ["ICD_USER"], os.environ["ICD_PASSWORD"]
    try:
        me, cookie = post(f"{base}/auth/login", {"username": name, "password": password})
        if me["must_change_password"]:
            new = os.environ.get("ICD_NEW_PASSWORD")
            if not new:
                print("the first password must be changed: set ICD_NEW_PASSWORD", file=sys.stderr)
                return 1
            change = {"current_password": password, "new_password": new}
            post(f"{base}/auth/password", change, cookie)
    except urllib.error.HTTPError as error:
        print(f"HTTP {error.code}: {error.read().decode()}", file=sys.stderr)
        return 1
    print(cookie)
    return 0


if __name__ == "__main__":
    sys.exit(main())
