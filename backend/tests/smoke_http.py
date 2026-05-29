"""Live HTTP smoke test against the running API on 127.0.0.1:8000.

Mints a token directly (single-user app) so we don't need the login password,
then drives the full path the browser uses: create run -> chat (with the fixed
dropdown context) -> confirm it finalizes -> run -> poll -> results.

    .\.venv\Scripts\python.exe -m backend.tests.smoke_http
"""

import time

import httpx

from backend.security import create_access_token

BASE = "http://127.0.0.1:8000"
CONTEXT = {
    "instrument": "NQ",
    "resolution": "15min",
    "start_date": "2024-01-02",
    "end_date": "2024-01-31",
    "session": "RTH",
}
MSG = (
    "21 MA strategy: long when price closes above the 21-period moving average, "
    "exit when it closes back below. Take your best guess on stop/target and just build it."
)


def main() -> None:
    # get_current_user requires the JWT subject to equal app_username.
    from backend.config import get_settings

    token = create_access_token(get_settings().app_username)
    headers = {"Authorization": f"Bearer {token}"}

    with httpx.Client(base_url=BASE, headers=headers, timeout=120) as c:
        r = c.post("/backtests", json={})
        r.raise_for_status()
        run_id = r.json()["id"]
        print("created run", run_id)

        r = c.post(f"/backtests/{run_id}/chat", json={"message": MSG, "context": CONTEXT})
        r.raise_for_status()
        body = r.json()
        print("ready:", body["ready"], "| reply:", (body["reply"] or "")[:120])
        if not body["ready"]:
            raise SystemExit("FAIL: chat did not finalize in one turn")

        r = c.post(f"/backtests/{run_id}/run")
        r.raise_for_status()
        print("enqueued backtest")

        deadline = time.time() + 180
        status = None
        while time.time() < deadline:
            r = c.get(f"/backtests/{run_id}/status")
            r.raise_for_status()
            status = r.json()["status"]
            if status in ("done", "failed"):
                break
            time.sleep(2)
        print("final status:", status)

        r = c.get(f"/backtests/{run_id}")
        r.raise_for_status()
        run = r.json()
        if status == "done":
            m = (run.get("result") or {}).get("metrics", {})
            print("metrics:", m)
            print("PASS: full chat -> backtest path works")
        else:
            print("error_message:", run.get("error_message"))
            raise SystemExit("FAIL: backtest did not complete")


if __name__ == "__main__":
    main()
