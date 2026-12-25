import { setup, testApi } from "./test-session.mjs";
import { chromium } from "playwright";
import assert from "node:assert/strict";
import fs from "node:fs/promises";
import { getDocument } from "pdfjs-dist/legacy/build/pdf.mjs";
const browser = await chromium.launch();
try {
  for (const width of [1440, 390]) {
    const p = await browser.newPage({
      viewport: { width, height: 900 },
      locale: "fr-FR",
    });
    await setup(p);
    p.setDefaultTimeout(10000);
    p.on("pageerror", (e) => console.error(e.message));
    const id = (
      await (await p.request.get(testApi + "/alertes?taille=1")).json()
    ).items[0].id;
    const res = p.waitForResponse(
      (r) =>
        r.request().resourceType() === "fetch" &&
        r.url().endsWith("/alertes/" + id),
    );
    await p.goto("http://127.0.0.1:5173/alertes/" + id);
    const data = await (await res).json();
    await p.locator(".factor-chart .barlayer").last().waitFor();
    assert.equal(await p.locator("ol li").count(), data.historique.length);
    assert.equal(await p.locator("ol li.target").count(), 1);
    assert(
      await p.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    );
    await p
      .locator(".factor-chart .barlayer path")
      .first()
      .scrollIntoViewIfNeeded();
    await p.waitForFunction(
      () =>
        document.querySelectorAll(".factor-chart .point path").length === 12,
    );
    assert(
      await p
        .locator(".factor-chart .main-svg")
        .evaluateAll(
          (nodes) =>
            nodes.length > 0 &&
            nodes.every((el) => el.clientWidth > 200 && el.clientHeight >= 250),
        ),
    );
    await p.screenshot({
      path: "/private/tmp/fiche" + width + ".png",
      fullPage: true,
    });
    const values = await p
      .locator(
        ".identity strong,.comparison strong,.comparison span,.identity span,.alert-file details dl div:first-child dd",
      )
      .allTextContents();
    const [download] = await Promise.all([
      p.waitForEvent("download"),
      p.getByText("Télécharger la fiche PDF").press("Enter"),
    ]);
    assert.equal(
      download.suggestedFilename(),
      "fraudshield-alerte-" + id + ".pdf",
    );
    const bytes = await fs.readFile(await download.path());
    const doc = await getDocument({
      data: new Uint8Array(bytes),
      useSystemFonts: true,
    }).promise;
    assert.equal(doc.numPages, 2);
    let text = "";
    for (let i = 1; i <= doc.numPages; i++) {
      const page = await doc.getPage(i);
      assert(
        Math.abs(page.view[2] - 595) < 1 && Math.abs(page.view[3] - 842) < 1,
      );
      text += (await page.getTextContent()).items.map((t) => t.str).join(" ");
    }
    for (const value of [
      "Alerte #" + id,
      ...values,
      data.carte,
      ...data.historique.map((t) => new Date(t.date).toLocaleString("fr-FR")),
    ])
      assert(
        text
          .replace(/\s/g, "")
          .includes(
            value.replace(/^Seuil |^Déclenchement · /, "").replace(/\s/g, ""),
          ),
        value,
      );
    await p.locator("main summary").first().press("Enter");
    await p.locator("details[open] dd").first().waitFor();
    await p.locator(".alert-file select").selectOption(String(data.id));
    await p.waitForFunction(
      (n) => document.querySelectorAll(".factor-chart")[1].data[0].x[0] === n,
      Object.values(data.historique.at(-1).contributions).sort(
        (a, b) => Math.abs(b) - Math.abs(a),
      )[0],
    );
    console.log(
      width,
      id,
      doc.numPages,
      "A4",
      values.length,
      "valeurs vérifiées",
    );
    await doc.cleanup();
  }
} finally {
  await browser.close();
}
