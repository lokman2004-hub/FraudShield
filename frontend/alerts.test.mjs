import { setup } from "./test-session.mjs";
import { chromium } from "playwright";
import assert from "node:assert/strict";
import fs from "node:fs/promises";
const browser = await chromium.launch();
try {
  for (const width of [1440, 390]) {
    const p = await browser.newPage({ viewport: { width, height: 900 } });
    await setup(p);
    p.setDefaultTimeout(6000);
    await p.goto("http://127.0.0.1:5173/alertes");
    const row = p.locator("tbody tr");
    await row.first().waitFor();
    await p
      .getByRole("combobox", { name: "Import", exact: true })
      .selectOption("1");
    await p.getByLabel("Du", { exact: true }).fill("2020-06-21");
    await p.getByLabel("Au", { exact: true }).fill("2020-06-21");
    await p.getByLabel("Trier par").selectOption("montant");
    await p.getByText("Décroissant").press("Enter");
    await p.getByLabel("Lignes par page").selectOption("5");
    await p.getByText("Page 1 sur 2").waitFor();
    await p.screenshot({
      path: "/private/tmp/alerts" + width + ".png",
      fullPage: true,
    });
    assert(
      await p.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    );
    await p.getByLabel("Page suivante").press("Enter");
    await p.getByText("Page 2 sur 2").waitFor();
    assert.equal(await row.count(), 4);
    const url = p.url();
    const download = p.waitForEvent("download");
    await p.getByText("Exporter CSV").click();
    const lines = (await fs.readFile(await (await download).path(), "utf8"))
      .trim()
      .split("\n")
      .slice(1)
      .map((l) => l.split(","));
    assert.equal(lines.length, 9);
    assert(
      lines.every(
        (r, i) =>
          r[1] === "1" &&
          r[2].startsWith("2020-06-21") &&
          (!i || Number(lines[i - 1][4]) <= Number(r[4])),
      ),
    );
    await p.getByText("Examiner").first().click();
    await p.getByText("Retour aux alertes").click();
    await p.getByText("Page 2 sur 2").waitFor();
    assert.equal(p.url(), url);
    await p.getByLabel("Déclencheur").selectOption(lines[0][8]);
    await row.first().waitFor();
    assert.equal(
      await row.count(),
      Math.min(5, lines.filter((l) => l[8] === lines[0][8]).length),
    );
    await p.getByLabel("Au", { exact: true }).fill("2020-01-01");
    await p.getByRole("alert").waitFor();
    await p.getByLabel("Au", { exact: true }).fill("2020-06-28");
    await p.getByLabel("Du", { exact: true }).fill("2020-06-22");
    await p.getByText("Aucune alerte pour ces critères").waitFor();
    await p.getByText("Réinitialiser").click();
    await row.first().waitFor();
    console.log(width, "OK");
  }
} finally {
  await browser.close();
}
