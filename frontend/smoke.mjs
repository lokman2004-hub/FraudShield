import { setup } from "./test-session.mjs";
import { chromium } from "playwright";
import assert from "node:assert/strict";
import fs from "node:fs/promises";
const browser = await chromium.launch();
try {
  const p = await browser.newPage();
  await setup(p);
  p.setDefaultTimeout(20000);
  for (const width of [1440, 390]) {
    await p.setViewportSize({ width, height: 900 });
    async function check(name) {
      await p.screenshot({ path: "/private/tmp/fs" + width + name + ".png" });
      assert(
        await p.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      );
    }
    await p.goto("http://127.0.0.1:5173/imports");
    await p.locator("input").setInputFiles(process.argv[2]);
    await check("import");
    if (width === 1440 && !process.env.REUSE) {
      await p.getByText("Analyser le fichier").click();
      await p.getByText("Voir les alertes").click();
    } else await p.goto("http://127.0.0.1:5173/alertes?import_id=1");
    await p.locator("tbody").waitFor();
    assert.equal(await p.locator("tbody tr").count(), 9);
    await check("liste");
    await p.getByText("Examiner").first().click();
    await p.getByText("LSTM · Captum").waitFor();
    await p.locator("main summary").first().click();
    await check("detail");
    await p.getByText("Retour aux alertes").click();
    const download = p.waitForEvent("download");
    await p.getByText("Exporter CSV").click();
    const csv = await fs.readFile(await (await download).path(), "utf8");
    assert.equal(csv.trim().split("\n").length, 10);
    if (width === 390)
      await p.getByRole("button", { name: "Ouvrir le menu" }).click();
    await p.getByRole("link", { name: "Vue d’ensemble" }).click();
    await p.locator(".chart .barlayer").waitFor();
    await check("dashboard");
    console.log(width, "OK");
  }
} finally {
  await browser.close();
}
