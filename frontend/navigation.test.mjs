import { setup } from "./test-session.mjs";
import { chromium } from "playwright";
import assert from "node:assert/strict";
const browser = await chromium.launch();
try {
  for (const width of [1440, 390]) {
    const p = await browser.newPage({ viewport: { width, height: 900 } });
    await setup(p);
    p.setDefaultTimeout(4000);
    const key = (k) => p.keyboard.press(k);
    await p.goto("http://127.0.0.1:5173/");
    await p.locator("h1").waitFor();
    assert(p.url().endsWith("/tableau-de-bord"));
    assert.equal(
      await p.locator("nav [aria-current]").textContent(),
      "Vue d’ensemble",
    );
    await p.evaluate(() => document.fonts.ready);
    await p.screenshot({ path: "/private/tmp/navbar" + width + ".png" });
    const toggle = p.locator(".menu-toggle");
    if (width === 390) {
      await toggle.focus();
      await key("Enter");
      await key("Tab");
      await key("Escape");
      assert(await toggle.evaluate((el) => el === document.activeElement));
      await key("Space");
      await key("Tab");
      await p.screenshot({ path: "/private/tmp/menu.png" });
    } else await p.locator("nav a").first().focus();
    await key("Tab");
    await key("Enter");
    await p.waitForURL("**/imports");
    await p.getByText("Analyser le fichier").waitFor();
    assert.equal(
      await p.locator("nav [aria-current]").textContent(),
      "Imports",
    );
    await p.goto("http://127.0.0.1:5173/#detail/1?import_id=1");
    await p.waitForURL("**/alertes/1?import_id=1");
    assert.equal(
      await p.locator("nav [aria-current]").textContent(),
      "Alertes",
    );
    await p.getByText("Importer un CSV", { exact: true }).click();
    await p.waitForURL("**/imports");
    await p.goto("http://127.0.0.1:5173/connexion");
    await p.locator("#email").waitFor();
    assert.equal(await p.locator("nav").count(), 0);
    console.log(width, "OK");
  }
} finally {
  await browser.close();
}
