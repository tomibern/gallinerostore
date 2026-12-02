import path from "node:path";
import { fileURLToPath } from "node:url";

import { expect, test, type Page } from "@playwright/test";

// Fotos en el editor de producto, en celular y escritorio: un producto nuevo se guarda
// solo como borrador al subir la primera foto; después se ordenan y se borran. No conoce
// los datos del cliente: elige la primera categoría. Entra con el admin de prueba que
// crea `make seed`. Cada corrida deja su borrador.
const EMAIL = process.env.SEED_ADMIN_EMAIL ?? "admin@example.com";
const PASSWORD = process.env.SEED_ADMIN_PASSWORD ?? "admin-de-prueba";
const FIXTURES = path.join(path.dirname(fileURLToPath(import.meta.url)), "fixtures");

async function logIn(page: Page) {
  await page.goto("/admin/login?next=%2Fadmin%2Fproductos%2Fnuevo");
  await page.getByLabel("Email").fill(EMAIL);
  await page.getByLabel("Contraseña").fill(PASSWORD);
  await page.getByRole("button", { name: "Entrar" }).click();
  await expect(page).toHaveURL(/\/admin\/productos\/nuevo$/);
}

async function photoIds(page: Page): Promise<string[]> {
  return page
    .locator("[data-photo-id]")
    .evaluateAll((items) => items.map((item) => item.getAttribute("data-photo-id") ?? ""));
}

test("subir fotos a un producto nuevo, ordenarlas y borrar una", async ({ page }, info) => {
  const name = `Fotos e2e ${info.project.name} ${Date.now()}`;
  await logIn(page);
  const input = page.locator("[data-photo-input]");
  const photos = page.locator("[data-photo-id]");

  // Sin nombre ni categoría no se puede: el producto todavía no existe.
  await input.setInputFiles(path.join(FIXTURES, "photo-red.jpg"));
  await expect(page.getByText(/Antes de subir fotos poné el nombre y la categoría/)).toBeVisible();
  await expect(photos).toHaveCount(0);

  // Con nombre y categoría, la primera foto guarda el borrador y queda de portada.
  await page.getByLabel("Nombre").fill(name);
  await page.getByLabel("Categoría").selectOption({ index: 1 });
  await input.setInputFiles(path.join(FIXTURES, "photo-red.jpg"));
  await expect(photos).toHaveCount(1);
  await expect(page).toHaveURL(/\/admin\/productos\/[a-z0-9]+-\d+$/);
  await expect(page.locator("[data-product-code]")).toBeVisible();
  await expect(photos.first().getByText("Portada")).toBeVisible();
  await expect(photos.first().getByRole("img")).toHaveAttribute("alt", name);

  await input.setInputFiles(path.join(FIXTURES, "photo-blue.jpg"));
  await expect(photos).toHaveCount(2);
  const [first, second] = await photoIds(page);

  // Ordenar: la segunda pasa a ser la portada, y sigue así al recargar.
  await page.getByRole("button", { name: "Mover la foto 2 antes" }).click();
  await expect.poll(() => photoIds(page)).toEqual([second, first]);
  await page.reload();
  await expect.poll(() => photoIds(page)).toEqual([second, first]);
  await expect(photos.first().getByText("Portada")).toBeVisible();

  // Borrar la portada: queda la otra.
  page.once("dialog", (dialog) => void dialog.accept());
  await page.getByRole("button", { name: "Borrar la foto 1" }).click();
  await expect.poll(() => photoIds(page)).toEqual([first]);
  await page.reload();
  await expect.poll(() => photoIds(page)).toEqual([first]);
});
