import re
import time
import urllib.request
from datetime import datetime, timezone
from playwright.sync_api import sync_playwright

URL = "https://ammora.org/waitlist#swap"
NTFY_TOPIC = "ammora-price-check"
LOW_TARGET = 11.50
HIGH_TARGET = 12.00
CHECKS_PER_RUN = 2
GAP_SECONDS = 25

def send_alert(
    title: str,
    message: str,
    priority: str = "high",
    sequence_id: str | None = None,
) -> None:
    endpoint = "https:" + chr(47) * 2 + "ntfy.sh" + chr(47) + NTFY_TOPIC
    headers = {
        "Title": title,
        "Priority": priority,
        "Tags": "chart_with_upwards_trend",
    }
    if sequence_id:
        headers["Sequence-ID"] = sequence_id

    req = urllib.request.Request(
        endpoint,
        data=message.encode("utf-8"),
        headers=headers,
        method="POST",
    )
    urllib.request.urlopen(req, timeout=15)

def extract_tamm_price(page) -> float | None:
    body_text = page.inner_text("body")
    match = re.search(
        r"Token\s+price[^\n]*\n+\s*\$\s*([0-9][0-9,]*(?:\.[0-9]+)?)",
        body_text,
        re.IGNORECASE,
    )
    if not match:
        return None
    value = float(match.group(1).replace(",", ""))
    return value if value > 0 else None

def main() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        try:
            for i in range(CHECKS_PER_RUN):
                if i == 0:
                    page.goto(URL, wait_until="domcontentloaded", timeout=60_000)
                else:
                    time.sleep(GAP_SECONDS)
                    page.reload(wait_until="domcontentloaded", timeout=60_000)

                price = None
                for _ in range(20):
                    price = extract_tamm_price(page)
                    if price is not None:
                        break
                    time.sleep(1)

                if price is None:
                    print("Token price did not load")
                    continue

                now_time = datetime.now(timezone.utc).strftime("%H:%M:%S UTC")
                print(f"[{now_time}] tAMM: ${price:.5f}")
                send_alert(
                    f"tAMM: ${price:.5f}",
                    f"Updated {now_time} | Targets: ${LOW_TARGET:.2f} - ${HIGH_TARGET:.2f}",
                    priority="default",
                    sequence_id="tamm-live-bar",
                )

                if price >= HIGH_TARGET:
                    send_alert(
                        "tAMM High Target Hit",
                        f"Token price reached ${price:.5f} (>= ${HIGH_TARGET:.5f})",
                        priority="high",
                    )
                elif price <= LOW_TARGET:
                    send_alert(
                        "tAMM Low Target Hit",
                        f"Token price dropped to ${price:.5f} (<= ${LOW_TARGET:.5f})",
                        priority="high",
                    )
        finally:
            browser.close()

if __name__ == "__main__":
    main()
