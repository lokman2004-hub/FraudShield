import { setup } from "./test-session.mjs";
import { chromium } from "playwright";
import assert from "node:assert/strict";
const browser = await chromium.launch();
try {
  for (const width of [1440, 390]) {
    const p = await browser.newPage({ viewport: { width, height: 900 } });
    await setup(p);
    p.setDefaultTimeout(7000);
    p.on("pageerror", (e) => console.error(e.message));
    let scenario = "live";
    await p.route("**/imports", (r) => {
      if (scenario === "empty") return r.fulfill({ json: { imports: [] } });
      if (scenario === "error")
        return r.fulfill({ status: 503, json: { detail: "Indisponible" } });
      if (scenario === "fixture")
        return r.fulfill({
          json: {
            imports: [
              {
                id: 3,
                date: "2026-02-01T12:00:00Z",
                transactions: 40,
                alertes: 4,
              },
              {
                id: 2,
                date: "2026-01-12T12:00:00Z",
                transactions: 50,
                alertes: 5,
              },
              {
                id: 1,
                date: "2026-01-10T12:00:00Z",
                transactions: 10,
                alertes: 0,
              },
            ],
          },
        });
      return r.continue({ url: r.request().url().replace(":8000", ":8100") });
    });
    await p.goto("http://127.0.0.1:5173/tableau-de-bord");
    const graph = p.locator(".chart .barlayer");
    await graph.waitFor();
    assert.deepEqual(
      await p
        .locator(".metric strong")
        .allTextContents()
        .then((a) => a.map((x) => x.replace(/\s/g, ""))),
      ["100", "9", "9%"],
    );
    assert(
      await p.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    );
    await p.screenshot({
      path: "/private/tmp/db" + width + ".png",
      fullPage: true,
    });
    const recent = p.locator("tbody tr").first();
    const id = (await recent.locator("th").innerText()).slice(1);
    await recent.locator("a").click();
    await p.waitForURL("**/alertes?import_id=" + id);
    scenario = "empty";
    await p.goto("http://127.0.0.1:5173/tableau-de-bord");
    await p.getByText("Aucun import disponible").waitFor();
    scenario = "error";
    await p.reload();
    await p.getByRole("alert").waitFor();
    scenario = "fixture";
    await p.getByText("Réessayer").click();
    await graph.waitFor();
    await p.getByText("Mois", { exact: true }).press("Enter");
    await p.waitForFunction(
      () => document.querySelector(".chart")?.data?.[0].y.length === 2,
    );
    assert.deepEqual(
      await p.locator(".chart").evaluate((el) => el.data.map((t) => t.y)),
      [
        [60, 40],
        [5, 4],
      ],
    );
    await p.locator(".series button").first().press("Space");
    await p.waitForFunction(
      () => document.querySelector(".chart")?.data?.length === 1,
    );
    await p.locator("main summary").press("Enter");
    await p.locator("details li").first().waitFor();
    console.log(width, "OK");
  }
} finally {
  await browser.close();
}
