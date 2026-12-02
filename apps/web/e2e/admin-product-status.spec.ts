import path from "node:path";
import { fileURLToPath } from "node:url";

import { expect, test, type Page } from "@playwright/test";

// Estado de un producto, en celular y escritorio: crear → subir foto → publicar → verlo
// en la tienda → ocultar → ya no está → archivar → desarchivar (queda oculto). Y un
// borrador se borra. No conoce los datos del cliente: elige la primera categoría.
const EMAIL = process.env.SEED_ADMIN_EMAIL ?? "admin@example.com";
const PASSWORD = process.env.SEED_ADMIN_PASSWORD ?? "admin-de-prueba";
const PHOTO = path.join(path.dirname(fileURLToPath(import.meta.url)), "fixtures", "photo-red.jpg");

async function logIn(page: Page) {
  await page.goto("/admin/login?next=%2Fadmin%2Fproductos%2Fnuevo");
  await page.getByLabel("Email").fill(EMAIL);
  await page.getByLabel("Contraseña").fill(PASSWORD);
  await page.getByRole("button", { name: "Entrar" }).click();
  await expect(page).toHaveURL(/\/admin\/productos\/nuevo$/);
}

async function newDraftWithPhoto(page: Page, name: string): Promise<string> {
  await page.getByLabel("Nombre").fill(name);
  await page.getByLabel("Categoría").selectOption({ index: 1 });
  await page.locator("[data-photo-input]").setInputFiles(PHOTO);
  await expect(page.locator("[data-photo-id]")).toHaveCount(1);
  const code = await page.locator("[data-product-code]").getAttribute("data-product-code");
  expect(code).toBeTruthy();
  return code!;
}

async function inStore(page: Page, code: string): Promise<number> {
  const response = await page.request.get(`/api/products/${code.toLowerCase()}`);
  return response.status();
}

const status = (page: Page) => page.locator("[data-editor-status]");

test("publicar, ocultar, archivar y desarchivar un producto", async ({ page }, info) => {
  const name = `Estado e2e ${info.project.name} ${Date.now()}`;
  await logIn(page);
  const code = await newDraftWithPhoto(page, name);
  await expect(status(page)).toHaveAttribute("data-editor-status", "draft");

  // Publicar: aparece en la tienda.
  await page.getByRole("button", { name: "Guardar y publicar" }).click();
  await expect(status(page)).toHaveAttribute("data-editor-status", "published");
  expect(await inStore(page, code)).toBe(200);
  await page.goto(`/p/${code.toLowerCase()}`);
  await expect(page.getByRole("heading", { name })).toBeVisible();

  // Ocultar desde la fila del listado: ya no está en la tienda.
  await page.goto(`/admin/productos?q=${encodeURIComponent(name)}`);
  const row = page.locator(`[data-code="${code}"]:visible`);
  await row.locator('[data-quick-status="hidden"]').click();
  await expect(row.locator('[data-quick-status="published"]')).toBeVisible();
  expect(await inStore(page, code)).toBe(404);

  // Archivar desde el editor y desarchivar: queda oculto.
  await page.goto(`/admin/productos/${code.toLowerCase()}`);
  await expect(status(page)).toHaveAttribute("data-editor-status", "hidden");
  await page.getByRole("button", { name: "Archivar" }).click();
  await expect(status(page)).toHaveAttribute("data-editor-status", "archived");
  expect(await inStore(page, code)).toBe(404);
  await page.getByRole("button", { name: "Desarchivar" }).click();
  await expect(status(page)).toHaveAttribute("data-editor-status", "hidden");
  expect(await inStore(page, code)).toBe(404);

  // Un producto que se publicó no se borra.
  await expect(page.getByRole("button", { name: "Borrar borrador" })).toHaveCount(0);
});

test("publicar sin fotos avisa, y un borrador se borra", async ({ page }, info) => {
  const name = `Borrador e2e ${info.project.name} ${Date.now()}`;
  await logIn(page);
  await page.getByLabel("Nombre").fill(name);
  await page.getByLabel("Categoría").selectOption({ index: 1 });
  await page.getByRole("button", { name: "Guardar borrador" }).click();
  await expect(page.locator("[data-product-code]")).toBeVisible();

  await page.getByRole("button", { name: "Guardar y publicar" }).click();
  await expect(page.getByText("Para publicar, subí al menos una foto.")).toBeVisible();
  await expect(status(page)).toHaveAttribute("data-editor-status", "draft");

  page.once("dialog", (dialog) => void dialog.accept());
  await page.getByRole("button", { name: "Borrar borrador" }).click();
  await expect(page).toHaveURL(/\/admin\/productos$/);
  await page.goto(`/admin/productos?q=${encodeURIComponent(name)}&filtro=draft`);
  await expect(page.getByText(name)).toHaveCount(0);
});
