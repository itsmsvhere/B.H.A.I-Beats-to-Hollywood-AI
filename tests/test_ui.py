"""Browser regressions (BUG-01, BUG-04, VULN-02): run in a real Chrome through Playwright.

Skipped unless Playwright is installed (pip install playwright) and a Chrome or Chromium is available:
set BHAI_CHROME to its path, or run `playwright install chromium`.
"""

from __future__ import annotations

import os
import shutil
from dataclasses import replace

import pytest

playwright_api = pytest.importorskip("playwright.sync_api")

from bhai.config import get_settings  # noqa: E402
from bhai.main import create_app  # noqa: E402

from .test_api import Server  # noqa: E402


def _chrome() -> str | None:
    return os.environ.get("BHAI_CHROME") or shutil.which("google-chrome") or shutil.which("chromium") or None


@pytest.fixture(scope="module")
def app_url():
    app = create_app(replace(get_settings(), default_engine="none", ollama_url="http://127.0.0.1:9"))
    with Server(app) as s:
        yield s.url


@pytest.fixture(scope="module")
def browser():
    with playwright_api.sync_playwright() as p:
        try:
            b = p.chromium.launch(executable_path=_chrome(), args=["--no-sandbox"])
        except Exception as exc:  # noqa: BLE001
            pytest.skip(f"no Chrome/Chromium to run browser tests: {exc}")
        yield b
        b.close()


def open_writer(ctx, url):
    page = ctx.new_page()
    problems: list[str] = []
    page.on("pageerror", lambda e: problems.append(str(e)))
    page.on("console", lambda m: m.type == "error" and problems.append(m.text))
    page.goto(url + "/#write")
    page.wait_for_selector(".ed-ta")
    return page, problems


def type_new_line(page, text):
    page.query_selector_all(".ed-ta")[-1].click()
    page.keyboard.press("End")
    page.keyboard.press("Enter")
    page.keyboard.insert_text(text)


def saved_texts(page) -> list[str]:
    return page.evaluate("""() => JSON.parse(localStorage.getItem('bhai.scripts') || '[]')
        .map(m => JSON.parse(localStorage.getItem('bhai.script.' + m.id)).elements.map(e => e.text).join(' | '))""")


def test_bug01_work_from_another_tab_is_never_overwritten(browser, app_url):
    ctx = browser.new_context()
    a, problems = open_writer(ctx, app_url)
    a.query_selector_all(".ed-ta")[0].click()
    a.keyboard.insert_text("INT. HOUSE - DAY")
    a.wait_for_timeout(1200)
    b, _ = open_writer(ctx, app_url)
    type_new_line(b, "An hour of work typed in the second tab.")
    b.wait_for_timeout(1500)
    a.bring_to_front()
    a.query_selector_all(".ed-ta")[-1].click()
    a.keyboard.press("End")
    a.keyboard.insert_text(" More.")
    a.wait_for_timeout(1500)
    assert any("An hour of work typed in the second tab." in t for t in saved_texts(a))
    assert not problems
    ctx.close()


def test_bug01_simultaneous_edits_keep_both_versions(browser, app_url):
    ctx = browser.new_context()
    a, problems = open_writer(ctx, app_url)
    a.query_selector_all(".ed-ta")[0].click()
    a.keyboard.insert_text("INT. HOUSE - DAY")
    a.wait_for_timeout(1200)
    b, _ = open_writer(ctx, app_url)
    b.wait_for_timeout(300)
    type_new_line(a, "Typed in tab A.")
    type_new_line(b, "Typed in tab B.")
    a.wait_for_timeout(2500)
    everything = " ".join(saved_texts(a))
    assert "Typed in tab A." in everything and "Typed in tab B." in everything
    assert not problems
    ctx.close()


def test_bug04_full_storage_still_saves_the_script(browser, app_url):
    ctx = browser.new_context()
    page, problems = open_writer(ctx, app_url)
    page.query_selector_all(".ed-ta")[0].click()
    page.keyboard.insert_text("INT. HOUSE - DAY")
    page.wait_for_timeout(1200)
    filled = page.evaluate("""() => {
        const list = []; let size = 400000;
        while (size >= 1000) {  // old conversions until they no longer fit...
            list.push({id: 'h' + list.length, createdAt: list.length, title: 'old', story: 'x'.repeat(size), elements: []});
            try { localStorage.setItem('bhai.history', JSON.stringify(list)); } catch (e) { list.pop(); size = Math.floor(size / 2); }
        }
        let filler = '', step = 65536;  // ...then fill what is left, to the last character
        while (step >= 1) {
            try { localStorage.setItem('bhai.zz-filler', filler + 'x'.repeat(step)); filler += 'x'.repeat(step); }
            catch (e) { step = Math.floor(step / 2); }
        }
        return list.length;
    }""")
    assert filled > 3
    type_new_line(page, "A new line written when the browser's storage was already full.")
    page.wait_for_timeout(1500)
    assert any("storage was already full" in t for t in saved_texts(page))
    assert page.inner_text(".saved").strip().endswith("Saved")
    left = page.evaluate("JSON.parse(localStorage.getItem('bhai.history') || '[]').length")
    assert left < filled  # old conversions made room for the script
    assert not problems
    ctx.close()


def test_vuln02_app_and_api_docs_run_under_the_content_security_policy(browser, app_url):
    ctx = browser.new_context()
    page, problems = open_writer(ctx, app_url)
    violations = page.evaluate("""() => new Promise(done => {
        const seen = []; document.addEventListener('securitypolicyviolation', e => seen.push(e.violatedDirective));
        setTimeout(() => done(seen), 800); })""")
    assert violations == [] and not problems
    docs = ctx.new_page()
    docs_problems: list[str] = []
    docs.on("console", lambda m: m.type == "error" and docs_problems.append(m.text))
    docs.goto(app_url + "/api/docs")
    docs.wait_for_selector(".opblock", timeout=15000)  # Swagger UI rendered the operations
    assert not docs_problems
    ctx.close()
