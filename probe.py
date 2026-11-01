from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=False)
    ctx = b.new_context(storage_state="tiktok-session.json", locale="en-US")
    page = ctx.new_page()
    page.goto("https://www.tiktok.com/messages?lang=en", wait_until="domcontentloaded")
    page.wait_for_timeout(20000)
    print("URL:", page.url.split("?")[0])
    page.screenshot(path="probe.png")
    names = page.evaluate(
        "[...new Set([...document.querySelectorAll('[data-e2e]')]"
        ".map(e => e.getAttribute('data-e2e')))]"
    )
    print("data-e2e values:", names)
    b.close()