import assert from "node:assert/strict";
export const testApi = "http://127.0.0.1:8100";
export const credentials = {
  email: "analyste@example.org",
  password: process.env.ANALYST_PASSWORD,
};
export async function setup(p, login = true) {
  assert(
    credentials.password,
    "Définir ANALYST_PASSWORD pour le compte de test sur le port 8100.",
  );
  await p.route("http://127.0.0.1:8000/**", (r) =>
    r.continue({ url: r.request().url().replace(":8000", ":8100") }),
  );
  if (login) {
    const response = await p.request.post(testApi + "/auth/login", {
      data: credentials,
    });
    assert.equal(response.status(), 200);
  }
}
