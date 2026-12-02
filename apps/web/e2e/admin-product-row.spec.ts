import path from "node:path";
import { fileURLToPath } from "node:url";

import { expect, test, type Page } from "@playwright/test";

import { formatPrice, parsePrice } from "../lib/money";

// Precio en la fila y duplicar, en celular y escritorio. Crea su propio producto
// publicado (con una foto de fixture) para no tocar los del seed.
const EMAIL = process.env.SEED_ADMIN_EMAIL ?? "admin@example.com";
const PASSWORD = process.env.SEED_ADMIN_PASSWORD ?? "admin-de-prueba";
const PHOTO = path.join(path.dirname(fileURLToPath(import.meta.url)), "fixtures", "photo-red.jpg");

type ApiStore = { locale: string; currency: string; price_decimals: number };

async function logIn(page: Page) {
  await page.goto("/admin/login?next=%2Fadmin%2Fproductos%2Fnuevo");
  await page.getByLabel("Email").fill(EMAIL);
  await page.getByLabel("Contraseña").fill(PASSWORD);
  await page.getByRole("button", { name: "Entrar" }).click();
  await expect(page).toHaveURL(/\/admin\/productos\/nuevo$/);
}

async function publishedProduct(page: Page, name: string): Promise<string> {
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

test("editar el precio en la fila y verlo en la tienda", async ({ page }, info) => {
  const name = `Precio e2e ${info.project.name} ${Date.now()}`;
  const store = (await (await page.request.get("/api/store")).json()) as ApiStore;
  await logIn(page);
  const code = await publishedProduct(page, name);

  await page.goto(`/admin/productos?q=${encodeURIComponent(name)}`);
  const row = page.locator(`[data-code="${code}"]:visible`);
  const price = row.locator("[data-row-price]");
  await price.fill("61500");
  await price.press("Enter");
  await expect(row.locator('[data-price-state="saved"]')).toBeVisible();

  const minor = parsePrice("61500", store.currency, store.locale, store.price_decimals)!;
  const shown = formatPrice(minor, store.currency, store.locale, store.price_decimals);
  await page.goto(`/p/${code.toLowerCase()}`);
  await expect(page.locator("main")).toContainText(shown);

  // Un precio que no se entiende no se guarda.
  await page.goto(`/admin/productos?q=${encodeURIComponent(name)}`);
  await row.locator("[data-row-price]").fill("abc");
  await row.locator("[data-row-price]").press("Enter");
  await expect(row.locator('[data-price-state="error"]')).toBeVisible();
  const api = await page.request.get(`/api/products/${code.toLowerCase()}`);
  expect(((await api.json()) as { price: number }).price).toBe(minor);
});

test("duplicar desde la fila y desde el editor abre el borrador nuevo", async ({ page }, info) => {
  const name = `Duplicar e2e ${info.project.name} ${Date.now()}`;
  await logIn(page);
  const code = await publishedProduct(page, name);

  // Desde el editor.
  await page.getByRole("button", { name: "Duplicar", exact: true }).click();
  await expect(page.getByLabel("Nombre")).toHaveValue(`${name} (copia)`);
  await expect(page.locator("[data-editor-status]")).toHaveAttribute("data-editor-status", "draft");
  await expect(page.locator("[data-photo-id]")).toHaveCount(0);
  const fromEditor = await page.locator("[data-product-code]").getAttribute("data-product-code");
  expect(fromEditor).not.toBe(code);
  expect(page.url()).toContain(`/admin/productos/${fromEditor!.toLowerCase()}`);

  // Desde la fila.
  await page.goto(`/admin/productos?q=${encodeURIComponent(name)}`);
  await page.locator(`[data-code="${code}"]:visible [data-duplicate]`).click();
  await expect(page.getByLabel("Nombre")).toHaveValue(`${name} (copia)`);
  const fromRow = await page.locator("[data-product-code]").getAttribute("data-product-code");
  expect([code, fromEditor]).not.toContain(fromRow);
});
