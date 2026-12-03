import path from "node:path";
import { fileURLToPath } from "node:url";

import { expect, test, type Page } from "@playwright/test";

// Historia del producto en el editor, en celular y escritorio: cargar un hito y una
// cifra, publicar y verlos en el detalle público. Si la tienda tiene la historia
// apagada, la sección no aparece y el test lo verifica y termina.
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

test("cargar un hito y una cifra y verlos en el detalle público", async ({ page }, info) => {
  const name = `Historia e2e ${info.project.name} ${Date.now()}`;
  await logIn(page);
  const options = await page.request.get("/api/admin/catalog-options");
  const features = ((await options.json()) as { features: { product_story: boolean } }).features;
  const section = page.locator("[data-story]");
  if (!features.product_story) {
    await expect(section).toHaveCount(0);
    return;
  }

  await page.getByLabel("Nombre").fill(name);
  await page.getByLabel("Categoría").selectOption({ index: 1 });
  await page.locator("[data-photo-input]").setInputFiles(PHOTO);
  await expect(page.locator("[data-photo-id]")).toHaveCount(1);

  await section.locator("summary").click();
  await section.getByRole("button", { name: "+ Agregar hito" }).click();
  const milestone = section.locator("[data-milestone]").first();
  // Sin año, la API marca el campo.
  await milestone.getByLabel("Título").fill("El estreno");
  await milestone.getByLabel("Anécdota").fill("Se usó por primera vez en un clásico.");
  await page.getByRole("button", { name: "Guardar borrador" }).click();
  await expect(milestone.getByLabel("Año")).toHaveAttribute("aria-invalid", "true");

  await milestone.getByLabel("Año").fill("1986");
  await section.getByRole("button", { name: "+ Agregar cifra" }).click();
  const stat = section.locator("[data-stat]").first();
  await stat.getByLabel("Valor").fill("7");
  await stat.getByLabel("Texto").fill("goles en la final");
  await page.getByRole("button", { name: "Guardar y publicar" }).click();
  await expect(page.locator("[data-editor-status]")).toHaveAttribute(
    "data-editor-status",
    "published",
  );

  // Al recargar sigue ahí, y la tienda la muestra.
  await page.reload();
  await expect(page.locator("[data-milestone]")).toHaveCount(1);
  await expect(page.locator("[data-milestone]").getByLabel("Año")).toHaveValue("1986");
  const code = await page.locator("[data-product-code]").getAttribute("data-product-code");
  await page.goto(`/p/${code!.toLowerCase()}`);
  const story = page.getByTestId("product-story");
  await expect(story).toContainText("1986");
  await expect(story).toContainText("El estreno");
  await expect(story).toContainText("7");
  await expect(story).toContainText("goles en la final");
});
