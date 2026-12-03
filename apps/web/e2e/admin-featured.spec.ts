import path from "node:path";
import { fileURLToPath } from "node:url";

import { expect, test, type Page } from "@playwright/test";

// Destacados, en celular y escritorio: destacar desde la fila → aparece al final de la
// home; reordenar en «Contenido y ajustes» → la home cambia de orden. Crea sus propios
// productos publicados y los desmarca al final para no dejar la home cambiada.
const EMAIL = process.env.SEED_ADMIN_EMAIL ?? "admin@example.com";
const PASSWORD = process.env.SEED_ADMIN_PASSWORD ?? "admin-de-prueba";
const PHOTO = path.join(path.dirname(fileURLToPath(import.meta.url)), "fixtures", "photo-red.jpg");

// Cambia la home y la lista de destacados: una corrida a la vez.
test.describe.configure({ mode: "serial" });

async function logIn(page: Page) {
  await page.goto("/admin/login?next=%2Fadmin%2Fproductos%2Fnuevo");
  await page.getByLabel("Email").fill(EMAIL);
  await page.getByLabel("Contraseña").fill(PASSWORD);
  await page.getByRole("button", { name: "Entrar" }).click();
  await expect(page).toHaveURL(/\/admin\/productos\/nuevo$/);
}

async function publishedProduct(page: Page, name: string): Promise<string> {
  await page.goto("/admin/productos/nuevo");
  await page.getByLabel("Nombre").fill(name);
  await page.getByLabel("Categoría").selectOption({ index: 1 });
  await page.locator("[data-photo-input]").setInputFiles(PHOTO);
  await expect(page.locator("[data-photo-id]")).toHaveCount(1);
  await page.getByRole("button", { name: "Guardar y publicar" }).click();
  await expect(page.locator("[data-editor-status]")).toHaveAttribute(
    "data-editor-status",
    "published",
  );
  return (await page.locator("[data-product-code]").getAttribute("data-product-code"))!;
}

async function homeCodes(page: Page): Promise<string[]> {
  const response = await page.request.get("/api/products?featured=true&limit=100");
  const items = ((await response.json()) as { items: { code: string }[] }).items;
  return items.map((item) => item.code);
}

async function star(page: Page, code: string) {
  await page.goto(`/admin/productos?q=${encodeURIComponent(code)}`);
  const button = page.locator(`[data-code="${code}"]:visible button[aria-pressed]`);
  await button.click();
  return button;
}

test("destacar desde la fila y reordenar los destacados", async ({ page }, info) => {
  const stamp = `${info.project.name} ${Date.now()}`;
  await logIn(page);
  const first = await publishedProduct(page, `Destacado A ${stamp}`);
  const second = await publishedProduct(page, `Destacado B ${stamp}`);

  // Destacar desde la fila: va al final de la home.
  for (const code of [first, second]) {
    const button = await star(page, code);
    await expect(button).toHaveAttribute("aria-pressed", "true");
  }
  const home = await homeCodes(page);
  expect(home.slice(-2)).toEqual([first, second]);
  await page.goto("/");
  const cards = page.locator("[data-testid=featured] > li");
  await expect(cards.filter({ hasText: `Destacado A ${stamp}` })).toHaveCount(1);

  // Reordenar: el segundo sube un lugar y queda antes que el primero.
  await page.goto("/admin/contenido");
  await page.getByRole("button", { name: /^Orden de destacados/ }).click();
  const order = page.locator("[data-featured-order]");
  await order.getByRole("button", { name: `Subir Destacado B ${stamp}` }).click();
  await order.getByRole("button", { name: "Guardar orden de destacados" }).click();
  await expect(order.getByRole("status")).toBeVisible();
  const reordered = await homeCodes(page);
  expect(reordered.indexOf(second)).toBe(reordered.indexOf(first) - 1);

  // Limpieza: se desmarcan.
  for (const code of [first, second]) {
    const button = await star(page, code);
    await expect(button).toHaveAttribute("aria-pressed", "false");
  }
  expect(await homeCodes(page)).not.toContain(first);
});
