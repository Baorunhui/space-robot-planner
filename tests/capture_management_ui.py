"""Capture the authenticated OpenWebUI management pages on a headless server.

Run from the project directory with the Playwright container documented in
docs/deployment.md.  Credentials are read from UI_TEST_EMAIL/UI_TEST_PASSWORD
and are never written to the screenshots or repository.
"""
from __future__ import annotations

import os
from pathlib import Path

from playwright.sync_api import sync_playwright


BASE_URL = os.getenv("UI_TEST_BASE_URL", "http://127.0.0.1:8080")
EMAIL = os.environ["UI_TEST_EMAIL"]
PASSWORD = os.environ["UI_TEST_PASSWORD"]
OUTPUT = Path(os.getenv("UI_SCREENSHOT_DIR", str(Path(__file__).resolve().parents[1] / "docs" / "ui_screenshots")))


def main() -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        executable = os.getenv("UI_TEST_BROWSER", "/usr/bin/google-chrome")
        browser = playwright.chromium.launch(
            headless=True,
            executable_path=executable if Path(executable).exists() else None,
            args=["--no-sandbox"],
        )
        context = browser.new_context(viewport={"width": 1600, "height": 1000}, device_scale_factor=1)
        page = context.new_page()
        page.goto(BASE_URL, wait_until="networkidle")
        if "/auth" in page.url:
            page.get_by_placeholder("输入您的电子邮箱").fill(EMAIL)
            page.get_by_placeholder("输入您的密码").fill(PASSWORD)
            page.get_by_role("button", name="登录", exact=True).click()
            page.wait_for_url(lambda url: "/auth" not in url, timeout=30000)
        page.locator("#flight-console-rail.fc-visible").wait_for(timeout=30000)

        # The compact rail and its hover card are part of the normal chat UI.
        page.locator('[data-page="status"]').hover()
        page.locator("#flight-console-tip.fc-visible").wait_for()
        page.screenshot(path=str(OUTPUT / "rail_hover.png"), full_page=True)

        for name in ("status", "knowledge", "constraints", "commands", "results"):
            page.locator(f'[data-page="{name}"]').click()
            page.locator("#fc-body .fc-loading").wait_for(state="detached", timeout=90000)
            page.mouse.move(400, 60)
            page.screenshot(path=str(OUTPUT / f"{name}.png"), full_page=True)
            if name == "constraints":
                page.locator("#fc-terrain-grid").scroll_into_view_if_needed()
                page.screenshot(path=str(OUTPUT / "terrain_editor.png"), full_page=True)
            if name == "knowledge":
                page.locator('#fc-search input[name="query"]').fill("月球车机械臂采样前需要检查哪些约束？")
                page.locator("#fc-search button").click()
                page.locator(".fc-result").first.wait_for(timeout=120000)
                page.screenshot(path=str(OUTPUT / "knowledge_search.png"), full_page=True)
            if name == "commands":
                page.locator(".fc-compact-event").first.click()
                page.locator(".fc-dialog").wait_for()
                page.screenshot(path=str(OUTPUT / "command_editor.png"), full_page=True)
                page.locator("[data-cancel]").click()
            page.locator("[data-close]").first.click()

        if os.getenv("UI_CAPTURE_CHAT") == "1":
            task = "月球车在当前位置对岩石 rock_A 完成目标锁定、机械臂采样一份并收入样品仓，最后收拢机械臂。"
            page.locator("#chat-input").fill(task)
            page.locator("#chat-input").press("Enter")
            page.get_by_text("规则引擎校核", exact=True).last.wait_for(timeout=180000)
            page.wait_for_timeout(1500)
            page.screenshot(path=str(OUTPUT / "chat_planning_result.png"), full_page=True)

        browser.close()


if __name__ == "__main__":
    main()
