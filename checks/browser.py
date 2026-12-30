"""Run against the local Docker demo: uv run --with playwright python checks/browser.py"""

import os
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8098"


def exercise(browser, width):
    page = browser.new_page(viewport={"width": width, "height": 870})
    page.set_default_timeout(7000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))

    def check(name):
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), name
        assert not errors, errors
        if directory := os.getenv("SCREENSHOTS"):
            page.screenshot(path=Path(directory) / f"{name}-{width}.png")

    def switch(role):
        if page.locator(".menu-toggle").is_visible():
            page.locator(".menu-toggle").click()
        page.locator(".demo").get_by_role("button", name=role, exact=True).click()
        page.wait_for_load_state()

    def confirm():
        page.locator("dialog").get_by_role("button", name="Confirm", exact=True).click()

    page.goto(BASE)
    check("home")
    page.goto(BASE + "/signup/")
    check("signup")
    page.goto(BASE + "/login/")
    check("login")
    switch("Shopkeeper")
    page.locator("[data-cards]").select_option(index=1)
    page.locator("output").filter(has_text="Active").wait_for()
    page.get_by_text("Snack ₹20", exact=True).click()
    check("checkout")
    pin = page.locator('input[name="pin"]')
    pay = page.get_by_role("button", name="Confirm purchase")
    pin.fill("123123")
    pay.click()
    page.get_by_text("Cancel", exact=True).click()
    assert pin.input_value() == "123123"
    pay.click()
    confirm()
    page.locator(".field-error").wait_for()
    assert pin.input_value() == ""
    assert page.locator('input[name="note"]').input_value() == "Snack"
    pin.fill("654321")
    pay.click()
    confirm()
    page.get_by_text("Payment successful", exact=False).wait_for()
    switch("School admin")
    check("manager")
    page.get_by_role("button", name="Approve", exact=True).click()
    confirm()
    page.get_by_text("Top-up approved.", exact=True).wait_for()
    switch("Parent")
    page.get_by_role("heading", name="₹515.00").wait_for()
    check("parent")
    page.get_by_text("Request top-up", exact=True).click()
    page.get_by_role("button", name="₹250", exact=True).click()
    page.get_by_role("button", name="Generate sample reference").click()
    page.get_by_role("button", name="Submit reference").click()
    confirm()
    page.get_by_text("Reference submitted for school verification.").wait_for()
    switch("School admin")
    page.get_by_role("button", name="Approve", exact=True).click()
    confirm()
    page.get_by_text("Top-up approved.", exact=True).wait_for()
    page.locator("#students").get_by_text("₹765.00", exact=True).wait_for()
    page.get_by_text("Canteen · ₹160.00", exact=True).click()
    page.locator('#shops details[open] input[name="amount"]').fill("100")
    page.locator("#shops").get_by_role(
        "button", name="Generate sample reference"
    ).click()
    page.get_by_role("button", name="Record payout").click()
    confirm()
    page.get_by_text("External settlement recorded.").wait_for()
    page.get_by_text("Canteen · ₹60.00", exact=True).wait_for()
    switch("Superadmin")
    page.get_by_text("Manage access").click()
    page.get_by_role("button", name="Suspend operations").click()
    confirm()
    page.get_by_text("Maple Grove School: Suspended operations.", exact=True).wait_for()
    check("schools")
    page.get_by_text("Manage access").click()
    page.get_by_role("button", name="Resume operations").click()
    confirm()
    page.get_by_text("Maple Grove School: Resumed operations.", exact=True).wait_for()
    page.close()
    print(f"Browser workflow passed at {width}px")


with sync_playwright() as playwright:
    browser = playwright.chromium.launch(channel=os.getenv("BROWSER_CHANNEL", "chrome"))
    for width in (1440, 390, 768):
        exercise(browser, width)
    browser.close()
