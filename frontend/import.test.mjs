import { setup } from "./test-session.mjs";
import { chromium } from "playwright";
import assert from "node:assert/strict";
const browser = await chromium.launch();
try {
  for (const width of [1440, 390]) {
    const p = await browser.newPage({ viewport: { width, height: 900 } });
    await setup(p);
    p.setDefaultTimeout(6000);
    await p.goto("http://127.0.0.1:5173/imports");
    const choose = p.getByText("Sélectionner un fichier");
    await choose.focus();
    const opening = p.waitForEvent("filechooser");
    await p.keyboard.press("Enter");
    await (
      await opening
    ).setFiles({
      name: "erreur.txt",
      mimeType: "text/plain",
      buffer: Buffer.from("test"),
    });
    await p.getByText(/Format incorrect/).waitFor();
    const transfer = await p.evaluateHandle(() => {
      const dt = new DataTransfer();
      dt.items.add(
        new File(
          [
            "cc_num,amt,category,trans_date_trans_time\n123,abc,home,2020-06-21 12:30:00",
          ],
          "test.csv",
          { type: "text/csv" },
        ),
      );
      return dt;
    });
    await p
      .locator(".csv-zone")
      .dispatchEvent("drop", { dataTransfer: transfer });
    const submit = p.getByRole("button", { name: "Analyser le fichier" });
    await submit.click();
    await p.getByText(/Montant invalide/).waitFor();
    await p.getByLabel("Retirer le fichier").click();
    await p.locator("input").setInputFiles(process.argv[2]);
    await submit.click();
    await p.locator(".csv-report").waitFor();
    assert.deepEqual(await p.locator(".csv-report dd").allTextContents(), [
      "0",
      "100",
      "0",
    ]);
    assert(
      await p.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    );
    await p.screenshot({
      path: "/private/tmp/report" + width + ".png",
      fullPage: true,
    });
    console.log(width, "OK");
  }
} finally {
  await browser.close();
}
