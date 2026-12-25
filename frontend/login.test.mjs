import { setup, credentials } from "./test-session.mjs";
import { chromium } from "playwright";
import assert from "node:assert/strict";
const browser = await chromium.launch();
try {
  for (const width of [390, 1440]) {
    const p = await browser.newPage({ viewport: { width, height: 900 } });
    await setup(p, false);
    p.setDefaultTimeout(4000);
    await p.goto("http://127.0.0.1:5173/connexion");
    await p.locator("#email").waitFor();
    await p.evaluate(() => document.fonts.ready);
    await p.screenshot({
      path: "/private/tmp/login" + width + ".png",
      fullPage: true,
    });
    assert(
      await p.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    );
    const sent = [];
    p.on("request", (r) => sent.push(r.url()));
    const key = (k) => p.keyboard.press(k);
    await key("Tab");
    assert(
      await p.locator("#email").evaluate((el) => el === document.activeElement),
    );
    await key("Enter");
    assert.equal(await p.getByRole("alert").count(), 2);
    await p.keyboard.type("invalid");
    await key("Enter");
    await p.getByText(/Adresse invalide/).waitFor();
    await p.locator("#email").fill("test@example.org");
    await key("Tab");
    await p.keyboard.type("dummy");
    await key("Tab");
    await key("Space");
    assert.equal(await p.locator("#password").getAttribute("type"), "text");
    await key("Space");
    await key("Tab");
    await key("Enter");
    await p.getByText(/mot de passe incorrect/).waitFor();
    assert.equal(await p.locator("#password").inputValue(), "");
    assert.equal(sent.filter((url) => url.endsWith("/auth/login")).length, 1);
    await p.locator("#email").fill(credentials.email);
    await p.locator("#password").fill(credentials.password);
    await p.getByText("Se connecter").click();
    await p.waitForURL("**/tableau-de-bord");
    if (width === 390) await p.getByLabel("Ouvrir le menu").click();
    await p.getByText("Mon compte").click();
    await p.getByText("Se déconnecter").click();
    await p.waitForURL("**/connexion");
    await p.goto("http://127.0.0.1:5173/alertes");
    await p.waitForURL("**/connexion");

    console.log(width, "OK");
  }
} finally {
  await browser.close();
}
