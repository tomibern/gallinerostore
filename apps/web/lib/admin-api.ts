// Acceso a la API del admin desde el navegador. Como el resto, pasa por /api/* (ADR
// 0003), así la cookie de sesión es del mismo sitio. Todas las llamadas llevan el header
// anti-CSRF que exigen las escrituras del admin. Sin imports del servidor.

import {
  createApiClient,
  type AdminFilter,
  type AdminHomeBlock,
  type AdminImage,
  type AdminSlide,
  type FeaturedItem,
  type FeaturedList,
  type AdminOut,
  type AdminProduct,
  type AdminProductCreate,
  type AdminProductPatch,
  type AdminProductList,
  type AdminProductListItem,
  type AdminSettings,
  type AdminSettingsIn,
  type CatalogOptions,
  type HowToBuyContent,
  type LoginIn,
  type MessageCase,
  type MessagePreview,
  type MetricsPeriod,
  type MetricsSummary,
  type ProductRanking,
  type RankingSort,
  type ValidationError,
  type PasswordChangeIn,
  type PasswordResetConfirmIn,
  type SaleMode,
} from "@catalog/api-client";

import { productFieldErrors } from "./admin-product";
import { fieldErrors, type FieldErrors } from "./admin-settings";

export type {
  AdminFilter,
  AdminHomeBlock,
  AdminImage,
  AdminSlide,
  FeaturedItem,
  FeaturedList,
  AdminOut,
  AdminProduct,
  AdminProductCreate,
  AdminProductPatch,
  AdminProductList,
  AdminProductListItem,
  AdminSettings,
  AdminSettingsIn,
  CatalogOptions,
  HowToBuyContent,
  MessageCase,
  MessagePreview,
  MetricsPeriod,
  MetricsSummary,
  ProductRanking,
  RankingSort,
  SaleMode,
};

export const CSRF_HEADERS = { "X-Requested-With": "fetch" };

const api = createApiClient("/api", CSRF_HEADERS);

/** El admin de la sesión actual, o null si no hay sesión vigente. */
export async function getAdminSession(): Promise<AdminOut | null> {
  const { data, response } = await api.GET("/admin/session", { cache: "no-store" });
  if (data) return data;
  if (response.status === 401) return null;
  throw new Error(`GET /admin/session respondió ${response.status}`);
}

export type LoginResult = "ok" | "invalid" | "too_many" | "error";

/** Abre una sesión. No distingue email de contraseña incorrectos: la API tampoco. */
export async function logIn(body: LoginIn): Promise<LoginResult> {
  try {
    const { response } = await api.POST("/admin/session", { body });
    if (response.ok) return "ok";
    if (response.status === 401) return "invalid";
    if (response.status === 429) return "too_many";
    return "error";
  } catch {
    return "error";
  }
}

/** Cierra la sesión (y borra la cookie). */
export async function logOut(): Promise<void> {
  await api.DELETE("/admin/session");
}

/** El resumen de métricas del período, o null si la sesión ya no está vigente. */
export async function getMetricsSummary(period: MetricsPeriod): Promise<MetricsSummary | null> {
  const { data, response } = await api.GET("/admin/metrics/summary", {
    params: { query: { period } },
    cache: "no-store",
  });
  if (data) return data;
  if (response.status === 401) return null;
  throw new Error(`GET /admin/metrics/summary respondió ${response.status}`);
}

/** El ranking de productos del período en ese orden, o null si la sesión ya no está vigente. */
export async function getProductRanking(
  period: MetricsPeriod,
  sort: RankingSort,
): Promise<ProductRanking | null> {
  const { data, response } = await api.GET("/admin/metrics/products", {
    params: { query: { period, sort } },
    cache: "no-store",
  });
  if (data) return data;
  if (response.status === 401) return null;
  throw new Error(`GET /admin/metrics/products respondió ${response.status}`);
}

/** Contacto, mensajes prearmados y aviso de encargue. Sin sesión, null. */
export async function getAdminSettings(): Promise<AdminSettings | null> {
  const { data, response } = await api.GET("/admin/settings", { cache: "no-store" });
  if (data) return data;
  if (response.status === 401) return null;
  throw new Error(`GET /admin/settings respondió ${response.status}`);
}

export type ApiResult<T> =
  | { status: "ok"; data: T }
  | { status: "invalid"; errors: FieldErrors }
  | { status: "unauthorized" }
  | { status: "error" };

async function withFieldErrors<T>(
  request: Promise<{ data?: T; error?: unknown; response: Response }>,
  toFieldErrors: (detail: ValidationError[]) => FieldErrors = fieldErrors,
): Promise<ApiResult<T>> {
  try {
    const { data, error, response } = await request;
    if (data) return { status: "ok", data };
    if (response.status === 422) {
      const detail = (error as { detail?: ValidationError[] } | undefined)?.detail ?? [];
      return { status: "invalid", errors: toFieldErrors(detail) };
    }
    if (response.status === 401) return { status: "unauthorized" };
    return { status: "error" };
  } catch {
    return { status: "error" };
  }
}

/** Guarda contacto, plantillas y aviso. Si algo no vale, los errores por campo. */
export function saveAdminSettings(body: AdminSettingsIn): Promise<ApiResult<AdminSettings>> {
  return withFieldErrors(api.PUT("/admin/settings", { body }));
}

/** «Cómo comprar» y las preguntas frecuentes, como listas. Sin sesión, null. */
export async function getHowToBuy(): Promise<HowToBuyContent | null> {
  const { data, response } = await api.GET("/admin/settings/how-to-buy", { cache: "no-store" });
  if (data) return data;
  if (response.status === 401) return null;
  throw new Error(`GET /admin/settings/how-to-buy respondió ${response.status}`);
}

/** Guarda las secciones y las preguntas en su orden. Si algo no vale, los errores por campo. */
export function saveHowToBuy(body: HowToBuyContent): Promise<ApiResult<HowToBuyContent>> {
  return withFieldErrors(api.PUT("/admin/settings/how-to-buy", { body }));
}

/** El mensaje que armaría la API con esa plantilla, con un producto publicado real. */
export function previewMessage(
  messageCase: MessageCase,
  template: string,
): Promise<ApiResult<MessagePreview>> {
  return withFieldErrors(
    api.POST("/admin/settings/message-preview", { body: { case: messageCase, template } }),
  );
}

/** «Olvidé mi contraseña». La API siempre acepta: no dice si el email existe. */
export async function requestPasswordReset(email: string): Promise<"ok" | "error"> {
  try {
    const { response } = await api.POST("/admin/password-reset", { body: { email } });
    return response.ok ? "ok" : "error";
  } catch {
    return "error";
  }
}

export type ChoosePasswordResult = "ok" | "invalid" | "too_short" | "error";

/** Elige la contraseña desde el link del email. Si sale bien, ya hay sesión. */
export async function confirmPasswordReset(
  body: PasswordResetConfirmIn,
): Promise<ChoosePasswordResult> {
  try {
    const { response } = await api.POST("/admin/password-reset/confirm", { body });
    if (response.ok) return "ok";
    if (response.status === 400) return "invalid";
    if (response.status === 422) return "too_short";
    return "error";
  } catch {
    return "error";
  }
}

export type ChangePasswordResult = "ok" | "wrong_current" | "too_short" | "unauthorized" | "error";

/** Cambia la contraseña desde Cuenta, con la actual. */
export async function changePassword(body: PasswordChangeIn): Promise<ChangePasswordResult> {
  try {
    const { response } = await api.PUT("/admin/password", { body });
    if (response.ok) return "ok";
    if (response.status === 400) return "wrong_current";
    if (response.status === 422) return "too_short";
    if (response.status === 401) return "unauthorized";
    return "error";
  } catch {
    return "error";
  }
}

/** Una página del listado del admin, o null si la sesión ya no vale (401). */
export async function getAdminProducts(query: {
  q: string;
  filter: AdminFilter;
  offset: number;
  limit: number;
}): Promise<AdminProductList | null> {
  const { data, response } = await api.GET("/admin/products", {
    params: { query: { ...query, q: query.q || undefined } },
    cache: "no-store",
  });
  if (data) return data;
  if (response.status === 401) return null;
  throw new Error(`GET /admin/products respondió ${response.status}`);
}

/** Lo que el editor ofrece para elegir, o null si la sesión ya no vale (401). */
export async function getCatalogOptions(): Promise<CatalogOptions | null> {
  const { data, response } = await api.GET("/admin/catalog-options", { cache: "no-store" });
  if (data) return data;
  if (response.status === 401) return null;
  throw new Error(`GET /admin/catalog-options respondió ${response.status}`);
}

/** Un producto para editarlo: "not_found" si no existe, null si la sesión ya no vale. */
export async function getAdminProduct(code: string): Promise<AdminProduct | "not_found" | null> {
  const { data, response } = await api.GET("/admin/products/{code}", {
    params: { path: { code } },
    cache: "no-store",
  });
  if (data) return data;
  if (response.status === 401) return null;
  if (response.status === 404) return "not_found";
  throw new Error(`GET /admin/products/${code} respondió ${response.status}`);
}

/** Crea un borrador; la API le asigna el código. Si algo no vale, los errores por campo. */
export function createAdminProduct(body: AdminProductCreate): Promise<ApiResult<AdminProduct>> {
  return withFieldErrors(api.POST("/admin/products", { body }), productFieldErrors);
}

/** Guarda los cambios de un producto. Si algo no vale, los errores por campo. */
export function updateAdminProduct(
  code: string,
  body: AdminProductPatch,
): Promise<ApiResult<AdminProduct>> {
  return withFieldErrors(
    api.PATCH("/admin/products/{code}", { params: { path: { code } }, body }),
    productFieldErrors,
  );
}

export type PhotoResult<T = AdminImage> =
  | { status: "ok"; images: T[] }
  | { status: "invalid"; reason: "not_an_image" | "too_large" | "too_many_images" | "other" }
  | { status: "not_found" }
  | { status: "unauthorized" }
  | { status: "error" };

function photoResult<T = AdminImage>(status: number, body: unknown): PhotoResult<T> {
  if (status >= 200 && status < 300) return { status: "ok", images: body as T[] };
  if (status === 401) return { status: "unauthorized" };
  if (status === 404) return { status: "not_found" };
  if (status === 422) {
    const type = (body as { detail?: ValidationError[] } | null)?.detail?.[0]?.type;
    const known = ["not_an_image", "too_large", "too_many_images"] as const;
    const reason = known.find((value) => value === type) ?? "other";
    return { status: "invalid", reason };
  }
  return { status: "error" };
}

/**
 * Sube una foto al final de las del producto. Va con XMLHttpRequest porque fetch no
 * informa el avance de la subida; `onProgress` recibe de 0 a 1.
 */
export function uploadProductImage(
  code: string,
  photo: Blob,
  filename: string,
  onProgress: (fraction: number) => void,
): Promise<PhotoResult> {
  return uploadPhoto(
    `/api/admin/products/${encodeURIComponent(code)}/images`,
    photo,
    filename,
    {},
    onProgress,
  );
}

/** Sube una foto al final del carrusel de un bloque de la home, con su texto alternativo. */
export function uploadHomeSlide(
  block: string,
  photo: Blob,
  filename: string,
  alt: string,
  onProgress: (fraction: number) => void,
): Promise<PhotoResult<AdminSlide>> {
  return uploadPhoto(
    `/api/admin/home-blocks/${encodeURIComponent(block)}/slides`,
    photo,
    filename,
    { alt },
    onProgress,
  );
}

function uploadPhoto<T>(
  url: string,
  photo: Blob,
  filename: string,
  fields: Record<string, string>,
  onProgress: (fraction: number) => void,
): Promise<PhotoResult<T>> {
  return new Promise((resolve) => {
    const body = new FormData();
    body.append("file", photo, filename);
    for (const [name, value] of Object.entries(fields)) body.append(name, value);
    const request = new XMLHttpRequest();
    request.open("POST", url);
    for (const [name, value] of Object.entries(CSRF_HEADERS)) request.setRequestHeader(name, value);
    request.responseType = "json";
    request.upload.onprogress = (event) => {
      if (event.lengthComputable) onProgress(event.loaded / event.total);
    };
    request.onload = () => resolve(photoResult<T>(request.status, request.response));
    request.onerror = () => resolve({ status: "error" });
    request.send(body);
  });
}

/** Borra una foto (y sus archivos). Devuelve las que quedan. */
export async function deleteProductImage(code: string, imageId: number): Promise<PhotoResult> {
  try {
    const { data, error, response } = await api.DELETE("/admin/products/{code}/images/{image_id}", {
      params: { path: { code, image_id: imageId } },
    });
    return photoResult(response.status, data ?? error);
  } catch {
    return { status: "error" };
  }
}

/** Ordena las fotos: la primera queda de portada. */
export async function reorderProductImages(code: string, ids: number[]): Promise<PhotoResult> {
  try {
    const { data, error, response } = await api.PUT("/admin/products/{code}/images/order", {
      params: { path: { code } },
      body: { ids },
    });
    return photoResult(response.status, data ?? error);
  } catch {
    return { status: "error" };
  }
}

/** Borra un borrador y sus fotos. "not_draft" si ya se publicó alguna vez. */
export async function deleteAdminProduct(
  code: string,
): Promise<"ok" | "not_draft" | "unauthorized" | "error"> {
  try {
    const { response } = await api.DELETE("/admin/products/{code}", {
      params: { path: { code } },
    });
    if (response.ok) return "ok";
    if (response.status === 409) return "not_draft";
    if (response.status === 401) return "unauthorized";
    return "error";
  } catch {
    return "error";
  }
}

/** Crea un borrador copiando el producto (sin fotos ni destacado). */
export function duplicateAdminProduct(code: string): Promise<ApiResult<AdminProduct>> {
  return withFieldErrors(
    api.POST("/admin/products/{code}/duplicate", { params: { path: { code } } }),
  );
}

/** Los destacados en el orden de la home (ocultos incluidos). Sin sesión, null. */
export async function getFeatured(): Promise<FeaturedList | null> {
  const { data, response } = await api.GET("/admin/featured", { cache: "no-store" });
  if (data) return data;
  if (response.status === 401) return null;
  throw new Error(`GET /admin/featured respondió ${response.status}`);
}

/** Guarda el orden de los destacados (todos los códigos, una vez cada uno). */
export function saveFeaturedOrder(codes: string[]): Promise<ApiResult<FeaturedList>> {
  return withFieldErrors(api.PUT("/admin/featured", { body: { codes } }));
}

/** Los bloques de la home con sus fotos. Sin sesión, null. */
export async function getHomeBlocks(): Promise<AdminHomeBlock[] | null> {
  const { data, response } = await api.GET("/admin/home-blocks", { cache: "no-store" });
  if (data) return data;
  if (response.status === 401) return null;
  throw new Error(`GET /admin/home-blocks respondió ${response.status}`);
}

/** Borra una foto del carrusel (y su archivo). Devuelve las que quedan. */
export async function deleteHomeSlide(
  block: string,
  slideId: number,
): Promise<PhotoResult<AdminSlide>> {
  try {
    const { data, error, response } = await api.DELETE(
      "/admin/home-blocks/{block}/slides/{slide_id}",
      { params: { path: { block, slide_id: slideId } } },
    );
    return photoResult<AdminSlide>(response.status, data ?? error);
  } catch {
    return { status: "error" };
  }
}

/** Ordena las fotos del carrusel. */
export async function reorderHomeSlides(
  block: string,
  ids: number[],
): Promise<PhotoResult<AdminSlide>> {
  try {
    const { data, error, response } = await api.PUT("/admin/home-blocks/{block}/slides/order", {
      params: { path: { block } },
      body: { ids },
    });
    return photoResult<AdminSlide>(response.status, data ?? error);
  } catch {
    return { status: "error" };
  }
}

/** Cambia el texto alternativo de una foto del carrusel. */
export async function updateHomeSlideAlt(
  block: string,
  slideId: number,
  alt: string,
): Promise<PhotoResult<AdminSlide>> {
  try {
    const { data, error, response } = await api.PATCH(
      "/admin/home-blocks/{block}/slides/{slide_id}",
      { params: { path: { block, slide_id: slideId } }, body: { alt } },
    );
    return photoResult<AdminSlide>(response.status, data ?? error);
  } catch {
    return { status: "error" };
  }
}
