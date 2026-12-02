"use client";

import { useRef, useState } from "react";

import {
  deleteProductImage,
  reorderProductImages,
  uploadProductImage,
  type AdminImage,
  type PhotoResult,
} from "@/lib/admin-api";
import { preparePhoto } from "@/lib/photo-prep";
import { t } from "@/lib/texts";
import { cn } from "@/lib/utils";

/** Lo mismo que valida la API: un producto tiene hasta 6 fotos. */
export const MAX_PHOTOS = 6;

type Upload = { key: number; name: string; stage: "preparing" | "uploading"; progress: number };

function moved<T>(items: T[], from: number, to: number): T[] {
  const next = [...items];
  const [item] = next.splice(from, 1);
  next.splice(to, 0, item);
  return next;
}

/**
 * Las fotos de un producto en el editor: subir (cámara, galería o arrastrando), ordenar
 * y borrar. Cada foto se achica en el navegador y se sube apenas se elige. Un producto
 * nuevo se guarda como borrador antes de la primera (`ensureProduct`).
 */
export function ProductPhotos({
  code,
  images,
  ensureProduct,
  onImages,
  onUnauthorized,
}: {
  code: string | null;
  images: AdminImage[];
  /** El código del producto; si es nuevo, lo guarda antes. null si no se pudo. */
  ensureProduct: () => Promise<string | null>;
  onImages: (images: AdminImage[]) => void;
  onUnauthorized: () => void;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const nextKey = useRef(0);
  const [uploads, setUploads] = useState<Upload[]>([]);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [dragging, setDragging] = useState<number | null>(null);
  const [dropActive, setDropActive] = useState(false);

  const full = images.length + uploads.length >= MAX_PHOTOS;

  /** Aplica la respuesta de la API. Devuelve false si hubo un problema (ya avisado). */
  function apply(result: PhotoResult, name: string): boolean {
    switch (result.status) {
      case "ok":
        onImages(result.images);
        return true;
      case "unauthorized":
        onUnauthorized();
        return false;
      case "invalid":
        setMessage(
          result.reason === "not_an_image"
            ? t("admin.photos.error.notAnImage", { name })
            : result.reason === "too_many_images"
              ? t("admin.photos.error.tooMany", { max: String(MAX_PHOTOS) })
              : result.reason === "too_large"
                ? t("admin.photos.error.tooLarge", { name })
                : t("admin.photos.error.upload", { name }),
        );
        return false;
      default:
        setMessage(
          name ? t("admin.photos.error.upload", { name }) : t("admin.photos.error.change"),
        );
        return false;
    }
  }

  function setUpload(key: number, changes: Partial<Upload>) {
    setUploads((current) => current.map((u) => (u.key === key ? { ...u, ...changes } : u)));
  }

  async function addFiles(files: File[]) {
    if (files.length === 0 || busy) return;
    setMessage("");
    const room = MAX_PHOTOS - images.length - uploads.length;
    const accepted = files.slice(0, Math.max(room, 0));
    if (accepted.length < files.length) {
      setMessage(t("admin.photos.error.tooMany", { max: String(MAX_PHOTOS) }));
    }
    if (accepted.length === 0) return;

    setBusy(true);
    try {
      const productCode = code ?? (await ensureProduct());
      if (!productCode) {
        setMessage(t("admin.photos.needsBasics"));
        return;
      }
      const queued = accepted.map((file) => ({
        file,
        upload: {
          key: nextKey.current++,
          name: file.name,
          stage: "preparing" as const,
          progress: 0,
        },
      }));
      setUploads((current) => [...current, ...queued.map((q) => q.upload)]);
      // De a una, para que queden en el orden en que se eligieron.
      for (const { file, upload } of queued) {
        const prepared = await preparePhoto(file);
        if (prepared.kind === "too_large") {
          setMessage(t("admin.photos.error.cantOpen", { name: file.name }));
        } else {
          setUpload(upload.key, { stage: "uploading" });
          const result = await uploadProductImage(
            productCode,
            prepared.blob,
            prepared.name,
            (progress) => setUpload(upload.key, { progress }),
          );
          if (!apply(result, file.name) && result.status === "unauthorized") return;
        }
        setUploads((current) => current.filter((u) => u.key !== upload.key));
      }
    } finally {
      setBusy(false);
      setUploads([]);
    }
  }

  async function reorder(next: AdminImage[]) {
    if (!code || busy) return;
    const previous = images;
    onImages(next); // se ve enseguida; si falla, vuelve
    setBusy(true);
    const result = await reorderProductImages(
      code,
      next.map((image) => image.id),
    );
    setBusy(false);
    if (!apply(result, "")) onImages(previous);
  }

  async function remove(image: AdminImage) {
    if (!code || busy || !window.confirm(t("admin.photos.confirmDelete"))) return;
    setMessage("");
    setBusy(true);
    const result = await deleteProductImage(code, image.id);
    setBusy(false);
    apply(result, "");
  }

  return (
    <div className="flex flex-col gap-3">
      <p className="text-xs leading-snug text-muted">
        {t("admin.photos.hint", { max: String(MAX_PHOTOS) })}
      </p>
      <ol
        data-photos=""
        className="grid grid-cols-2 gap-2.5 sm:grid-cols-3"
        onDragOver={(event) => {
          if (dragging === null && event.dataTransfer.types.includes("Files")) {
            event.preventDefault();
            setDropActive(true);
          }
        }}
        onDragLeave={() => setDropActive(false)}
        onDrop={(event) => {
          if (dragging !== null) return;
          event.preventDefault();
          setDropActive(false);
          void addFiles(Array.from(event.dataTransfer.files));
        }}
      >
        {images.map((image, index) => (
          <li
            key={image.id}
            data-photo-id={image.id}
            draggable={!busy}
            onDragStart={(event) => {
              setDragging(index);
              event.dataTransfer.effectAllowed = "move";
            }}
            onDragEnd={() => setDragging(null)}
            onDragOver={(event) => {
              if (dragging !== null) event.preventDefault();
            }}
            onDrop={(event) => {
              if (dragging === null) return;
              event.preventDefault();
              event.stopPropagation();
              const from = dragging;
              setDragging(null);
              if (from !== index) void reorder(moved(images, from, index));
            }}
            className={cn(
              "relative flex flex-col border border-border bg-bg",
              dragging === index && "opacity-50",
              index === 0 && "border-2 border-accent",
            )}
          >
            {/* eslint-disable-next-line @next/next/no-img-element -- miniatura del bucket */}
            <img
              src={image.thumb}
              alt={image.alt}
              width={image.width}
              height={image.height}
              className="aspect-square w-full object-cover"
              draggable={false}
            />
            {index === 0 && (
              <span className="absolute top-1.5 left-1.5 bg-accent px-2 py-0.5 text-xs font-bold text-on-accent">
                {t("admin.photos.cover")}
              </span>
            )}
            <div className="flex items-stretch border-t border-border text-accent">
              <button
                type="button"
                disabled={busy || index === 0}
                aria-label={t("admin.photos.moveBefore", { n: String(index + 1) })}
                onClick={() => void reorder(moved(images, index, index - 1))}
                className="min-h-11 flex-1 font-bold disabled:opacity-30"
              >
                ←
              </button>
              <button
                type="button"
                disabled={busy || index === images.length - 1}
                aria-label={t("admin.photos.moveAfter", { n: String(index + 1) })}
                onClick={() => void reorder(moved(images, index, index + 1))}
                className="min-h-11 flex-1 border-l border-border font-bold disabled:opacity-30"
              >
                →
              </button>
              <button
                type="button"
                disabled={busy}
                aria-label={t("admin.photos.delete", { n: String(index + 1) })}
                onClick={() => void remove(image)}
                className="min-h-11 flex-1 border-l border-border font-bold text-error disabled:opacity-30"
              >
                ✕
              </button>
            </div>
          </li>
        ))}
        {uploads.map((upload) => (
          <li
            key={upload.key}
            data-uploading=""
            className="flex aspect-square flex-col justify-end gap-2 border border-dashed border-border bg-bg p-2.5"
          >
            <span className="line-clamp-3 text-xs break-all text-muted">
              {t(
                upload.stage === "preparing" ? "admin.photos.preparing" : "admin.photos.uploading",
                { name: upload.name },
              )}
            </span>
            <progress
              max={1}
              value={upload.stage === "uploading" ? upload.progress : undefined}
              aria-label={upload.name}
              className="h-2 w-full accent-primary"
            />
          </li>
        ))}
        {!full && (
          <li>
            <button
              type="button"
              disabled={busy}
              onClick={() => inputRef.current?.click()}
              className={cn(
                "flex aspect-square w-full flex-col items-center justify-center gap-1.5 border-2 border-dashed border-accent/60 p-3 text-center text-accent disabled:opacity-50",
                dropActive && "border-primary bg-primary/10",
              )}
            >
              <span aria-hidden="true" className="text-3xl leading-none">
                +
              </span>
              <span className="text-sm font-bold">{t("admin.photos.add")}</span>
              <span className="text-xs text-muted">{t("admin.photos.addHint")}</span>
            </button>
          </li>
        )}
      </ol>
      <input
        ref={inputRef}
        type="file"
        accept="image/*,.heic,.heif"
        multiple
        hidden
        data-photo-input=""
        onChange={(event) => {
          const files = Array.from(event.target.files ?? []);
          event.target.value = "";
          void addFiles(files);
        }}
      />
      {full && uploads.length === 0 && (
        <p className="text-sm font-semibold text-muted">
          {t("admin.photos.full", { max: String(MAX_PHOTOS) })}
        </p>
      )}
      <p role="status" className="min-h-5 text-sm font-semibold text-error">
        {message}
      </p>
    </div>
  );
}
