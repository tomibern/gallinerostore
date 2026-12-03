import path from "node:path";
import { fileURLToPath } from "node:url";

import { expect, test, type Page } from "@playwright/test";

// Fotos de los carruseles de la home desde «Contenido y ajustes»: subir una foto de
// fixture al primer bloque → verla en el carrusel de la home. Si el bloque ya tiene 4,
// borra la última antes. Al final borra la que subió. Sin bloques en la config, la
// sección no aparece.
const EMAIL = process.env.SEED_ADMIN_EMAIL ?? "admin@example.com";
const PASSWORD = process.env.SEED_ADMIN_PASSWORD ?? "admin-de-prueba";
const PHOTO = path.join(path.dirname(fileURLToPath(import.meta.url)), "fixtures", "photo-blue.jpg");

// Toca la home de todos: una corrida a la vez.
test.describe.configure({ mode: "serial" });

type ApiBlock = { key: string; slides: { full: string; alt: string }[] };

async function blocks(page: Page): Promise<ApiBlock[]> {
  const response = await page.request.get("/api/store");
  return ((await response.json()) as { home_blocks: ApiBlock[] }).home_blocks;
}

test("subir una foto a un bloque y verla en la home", async ({ page }) => {
  await page.goto("/admin/login?next=%2Fadmin%2Fcontenido");
  await page.getByLabel("Email").fill(EMAIL);
  await page.getByLabel("Contraseña").fill(PASSWORD);
  await page.getByRole("button", { name: "Entrar" }).click();
  await expect(page).toHaveURL(/\/admin\/contenido$/);

  const [block] = await blocks(page);
  if (!block) {
    await expect(page.getByRole("button", { name: /^Fotos de la home/ })).toHaveCount(0);
    return;
  }
  await page.getByRole("button", { name: /^Fotos de la home/ }).click();
  const section = page.locator(`[data-home-block="${block.key}"]`);
  const slides = section.locator("[data-slide-id]");
  await expect(slides).toHaveCount(block.slides.length);
  page.on("dialog", (dialog) => void dialog.accept());
  if (block.slides.length >= 4) {
    await section.getByRole("button", { name: "Borrar la foto 4" }).click();
    await expect(slides).toHaveCount(3);
  }
  const before = (await blocks(page))[0].slides.map((slide) => slide.full);

  await page.locator(`[data-slide-input="${block.key}"]`).setInputFiles(PHOTO);
  await expect(slides).toHaveCount(before.length + 1);
  const added = (await blocks(page))[0].slides.find((slide) => !before.includes(slide.full));
  expect(added).toBeTruthy();

  // Editar el texto alternativo.
  const alt = slides.last().getByRole("textbox");
  await alt.fill("Foto de prueba e2e");
  await alt.blur();
  await expect(slides.last().getByRole("status")).toHaveText("Guardado");

  await page.goto("/");
  const carousel = page.getByTestId("home-carousel").first();
  await expect(carousel.locator(`img[alt="Foto de prueba e2e"]`)).toHaveCount(1);

  // Limpieza: se borra la foto subida.
  await page.goto("/admin/contenido");
  await page.getByRole("button", { name: /^Fotos de la home/ }).click();
  const count = before.length + 1;
  await expect(slides).toHaveCount(count);
  await section.getByRole("button", { name: `Borrar la foto ${count}` }).click();
  await expect(slides).toHaveCount(count - 1);
});
