// Preparar una foto antes de subirla (ADR 0007): el panel la achica en el navegador para
// no pasar el límite de los pedidos por /api. No es lógica de negocio: los tamaños
// finales, el formato y las reglas de las fotos son de la API. Sin imports del servidor.

/** Lado mayor de la foto que se sube. La API la vuelve a achicar a 1600 y 400 px. */
export const MAX_SIDE = 2048;
export const JPEG_QUALITY = 0.85;
/** Lo más pesado que se manda tal cual cuando el navegador no puede abrir la foto. */
export const AS_IS_LIMIT = 4 * 1024 * 1024;

/** El tamaño de la foto achicada: entra en `maxSide` sin deformarse y nunca se agranda. */
export function resizedDimensions(
  width: number,
  height: number,
  maxSide: number = MAX_SIDE,
): { width: number; height: number } {
  const longest = Math.max(width, height);
  if (longest <= maxSide) return { width, height };
  const scale = maxSide / longest;
  return {
    width: Math.max(1, Math.round(width * scale)),
    height: Math.max(1, Math.round(height * scale)),
  };
}

export type UploadPlan = "resize" | "as_is" | "too_large";

/**
 * Qué hacer con el archivo: achicarlo si el navegador lo puede abrir; si no (HEIC en
 * Android), mandarlo tal cual mientras pese menos de 4 MB, para que lo abra la API; si
 * pesa más, pedirle al admin una captura o un JPEG.
 */
export function uploadPlan(file: { decodable: boolean; size: number }): UploadPlan {
  if (file.decodable) return "resize";
  return file.size < AS_IS_LIMIT ? "as_is" : "too_large";
}

export type PreparedPhoto = { kind: "ready"; blob: Blob; name: string } | { kind: "too_large" };

async function decode(file: File): Promise<ImageBitmap | null> {
  try {
    return await createImageBitmap(file, { imageOrientation: "from-image" });
  } catch {
    return null;
  }
}

function toJpeg(bitmap: ImageBitmap): Promise<Blob | null> {
  const { width, height } = resizedDimensions(bitmap.width, bitmap.height);
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const context = canvas.getContext("2d");
  if (!context) return Promise.resolve(null);
  context.drawImage(bitmap, 0, 0, width, height);
  return new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", JPEG_QUALITY));
}

/** La foto lista para subir (achicada, o tal cual si el navegador no la abre). */
export async function preparePhoto(file: File): Promise<PreparedPhoto> {
  const bitmap = await decode(file);
  const plan = uploadPlan({ decodable: bitmap !== null, size: file.size });
  if (plan === "too_large") return { kind: "too_large" };
  if (plan === "as_is" || !bitmap) return { kind: "ready", blob: file, name: file.name };
  const jpeg = await toJpeg(bitmap);
  bitmap.close();
  if (!jpeg) return { kind: "ready", blob: file, name: file.name };
  return { kind: "ready", blob: jpeg, name: file.name.replace(/\.[^.]*$/, "") + ".jpg" };
}
