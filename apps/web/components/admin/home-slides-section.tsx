"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { Collapsible } from "@/components/ui/collapsible";
import {
  deleteHomeSlide,
  getHomeBlocks,
  reorderHomeSlides,
  updateHomeSlideAlt,
  uploadHomeSlide,
  type AdminHomeBlock,
  type AdminSlide,
  type PhotoResult,
} from "@/lib/admin-api";
import { ADMIN_LOGIN } from "@/lib/admin-paths";
import { preparePhoto } from "@/lib/photo-prep";
import { homeBlockText, t } from "@/lib/texts";
import { cn } from "@/lib/utils";

/** Lo mismo que valida la API: hasta 4 fotos por bloque. */
const MAX_SLIDES = 4;

function moved<T>(items: T[], from: number, to: number): T[] {
  const next = [...items];
  const [item] = next.splice(from, 1);
  next.splice(to, 0, item);
  return next;
}

/** El texto alternativo de una foto: se guarda al salir del campo. */
function AltField({
  block,
  slide,
  n,
  onSaved,
}: {
  block: string;
  slide: AdminSlide;
  n: number;
  onSaved: (result: PhotoResult<AdminSlide>) => void;
}) {
  const [text, setText] = useState(slide.alt);
  const [saved, setSaved] = useState(false);
  const id = `slide-alt-${slide.id}`;
  return (
    <div className="flex flex-col gap-1 p-2 text-xs font-semibold">
      <label htmlFor={id}>{t("admin.slides.alt", { n: String(n) })}</label>
      <input
        id={id}
        value={text}
        maxLength={300}
        onChange={(event) => {
          setText(event.target.value);
          setSaved(false);
        }}
        onBlur={async () => {
          if (text.trim() === slide.alt) return;
          const result = await updateHomeSlideAlt(block, slide.id, text);
          onSaved(result);
          if (result.status === "ok") setSaved(true);
        }}
        className="h-10 w-full border border-border bg-surface px-2 text-sm font-normal"
      />
      <span role="status" className="min-h-4 text-muted">
        {saved ? t("admin.slides.altSaved") : ""}
      </span>
    </div>
  );
}

function BlockSlides({
  block,
  onUnauthorized,
}: {
  block: AdminHomeBlock;
  onUnauthorized: () => void;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [slides, setSlides] = useState(block.slides);
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState<number | null>(null);
  const [message, setMessage] = useState("");
  const [dragging, setDragging] = useState<number | null>(null);
  const title = homeBlockText(block.key, "title") || block.key;

  function apply(result: PhotoResult<AdminSlide>, name = ""): boolean {
    if (result.status === "ok") {
      setSlides(result.images);
      return true;
    }
    if (result.status === "unauthorized") onUnauthorized();
    else if (result.status === "invalid" && result.reason === "not_an_image")
      setMessage(t("admin.photos.error.notAnImage", { name }));
    else if (result.status === "invalid" && result.reason === "too_many_images")
      setMessage(t("admin.slides.error.tooMany", { max: String(MAX_SLIDES) }));
    else
      setMessage(name ? t("admin.photos.error.upload", { name }) : t("admin.photos.error.change"));
    return false;
  }

  async function add(file: File) {
    setMessage("");
    setBusy(true);
    try {
      const prepared = await preparePhoto(file);
      if (prepared.kind === "too_large") {
        setMessage(t("admin.photos.error.cantOpen", { name: file.name }));
        return;
      }
      setProgress(0);
      const result = await uploadHomeSlide(
        block.key,
        prepared.blob,
        prepared.name,
        title,
        setProgress,
      );
      apply(result, file.name);
    } finally {
      setProgress(null);
      setBusy(false);
    }
  }

  async function reorder(next: AdminSlide[]) {
    const previous = slides;
    setSlides(next);
    setBusy(true);
    const result = await reorderHomeSlides(
      block.key,
      next.map((slide) => slide.id),
    );
    setBusy(false);
    if (!apply(result)) setSlides(previous);
  }

  async function remove(slide: AdminSlide) {
    if (!window.confirm(t("admin.slides.confirmDelete"))) return;
    setMessage("");
    setBusy(true);
    apply(await deleteHomeSlide(block.key, slide.id));
    setBusy(false);
  }

  return (
    <section data-home-block={block.key} className="flex flex-col gap-3">
      <h3 className="font-bold text-accent">{title}</h3>
      <ol className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {slides.map((slide, index) => (
          <li
            key={slide.id}
            data-slide-id={slide.id}
            draggable={!busy}
            onDragStart={() => setDragging(index)}
            onDragEnd={() => setDragging(null)}
            onDragOver={(event) => {
              if (dragging !== null) event.preventDefault();
            }}
            onDrop={(event) => {
              event.preventDefault();
              if (dragging !== null && dragging !== index)
                void reorder(moved(slides, dragging, index));
              setDragging(null);
            }}
            className={cn(
              "flex flex-col border border-border bg-bg",
              dragging === index && "opacity-50",
            )}
          >
            {/* eslint-disable-next-line @next/next/no-img-element -- foto del bucket */}
            <img
              src={slide.full}
              alt={slide.alt}
              className="aspect-[4/3] w-full object-cover"
              draggable={false}
            />
            <AltField
              block={block.key}
              slide={slide}
              n={index + 1}
              onSaved={(result) => apply(result)}
            />
            <div className="flex border-t border-border text-accent">
              <button
                type="button"
                disabled={busy || index === 0}
                aria-label={t("admin.slides.moveBefore", { n: String(index + 1) })}
                onClick={() => void reorder(moved(slides, index, index - 1))}
                className="min-h-11 flex-1 font-bold disabled:opacity-30"
              >
                ←
              </button>
              <button
                type="button"
                disabled={busy || index === slides.length - 1}
                aria-label={t("admin.slides.moveAfter", { n: String(index + 1) })}
                onClick={() => void reorder(moved(slides, index, index + 1))}
                className="min-h-11 flex-1 border-l border-border font-bold disabled:opacity-30"
              >
                →
              </button>
              <button
                type="button"
                disabled={busy}
                aria-label={t("admin.slides.delete", { n: String(index + 1) })}
                onClick={() => void remove(slide)}
                className="min-h-11 flex-1 border-l border-border font-bold text-error disabled:opacity-30"
              >
                ✕
              </button>
            </div>
          </li>
        ))}
        {slides.length < MAX_SLIDES && (
          <li>
            <button
              type="button"
              disabled={busy}
              onClick={() => inputRef.current?.click()}
              className="flex aspect-[4/3] w-full flex-col items-center justify-center gap-2 border-2 border-dashed border-accent/60 p-3 text-accent disabled:opacity-50"
            >
              {progress !== null ? (
                <progress max={1} value={progress} className="h-2 w-3/4 accent-primary" />
              ) : (
                <>
                  <span aria-hidden="true" className="text-3xl leading-none">
                    +
                  </span>
                  <span className="text-sm font-bold">{t("admin.slides.add")}</span>
                </>
              )}
            </button>
          </li>
        )}
      </ol>
      <input
        ref={inputRef}
        type="file"
        accept="image/*,.heic,.heif"
        hidden
        data-slide-input={block.key}
        onChange={(event) => {
          const file = event.target.files?.[0];
          event.target.value = "";
          if (file) void add(file);
        }}
      />
      {slides.length >= MAX_SLIDES && (
        <p className="text-sm text-muted">{t("admin.slides.full", { max: String(MAX_SLIDES) })}</p>
      )}
      <p role="alert" className="min-h-5 text-sm font-semibold text-error">
        {message}
      </p>
    </section>
  );
}

/**
 * «Fotos de la home» en Contenido y ajustes: un carrusel por cada bloque que declara la
 * configuración de la tienda. Cada cambio se guarda en el momento.
 */
export function HomeSlidesSection() {
  const router = useRouter();
  const [blocks, setBlocks] = useState<AdminHomeBlock[] | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [loadFailed, setLoadFailed] = useState(false);

  useEffect(() => {
    let active = true;
    getHomeBlocks()
      .then((loaded) => {
        if (!active || !loaded) return;
        setBlocks(loaded);
        setLoadFailed(false);
      })
      .catch(() => {
        if (active) setLoadFailed(true);
      });
    return () => {
      active = false;
    };
  }, [attempt]);

  if (loadFailed) {
    return (
      <section className="flex flex-col items-start gap-3 bg-surface p-6">
        <p>{t("admin.slides.loadError")}</p>
        <Button onClick={() => setAttempt((n) => n + 1)}>{t("admin.retry")}</Button>
      </section>
    );
  }
  if (!blocks || blocks.length === 0) return null;

  const toLogin = () => {
    const next = window.location.pathname + window.location.search;
    router.replace(`${ADMIN_LOGIN}?next=${encodeURIComponent(next)}`);
  };

  return (
    <Collapsible
      headingLevel={2}
      title={t("admin.slides.title")}
      summary={t("admin.slides.summary", {
        count: String(blocks.reduce((total, block) => total + block.slides.length, 0)),
      })}
      className="bg-surface px-4 pt-2 md:px-6"
      panelClassName="flex flex-col gap-6"
    >
      <span className="text-xs leading-snug text-muted">
        {t("admin.slides.hint", { max: String(MAX_SLIDES) })}
      </span>
      {blocks.map((block) => (
        <BlockSlides key={block.key} block={block} onUnauthorized={toLogin} />
      ))}
    </Collapsible>
  );
}
