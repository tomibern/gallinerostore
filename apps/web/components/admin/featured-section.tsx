"use client";

import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Collapsible } from "@/components/ui/collapsible";
import { getFeatured, saveFeaturedOrder, type FeaturedItem } from "@/lib/admin-api";
import { t } from "@/lib/texts";
import { cn } from "@/lib/utils";

type Status = "idle" | "saving" | "saved" | "changed" | "error";

function moved<T>(items: T[], from: number, to: number): T[] {
  const next = [...items];
  const [item] = next.splice(from, 1);
  next.splice(to, 0, item);
  return next;
}

/**
 * «Orden de destacados» en Contenido y ajustes: los destacados en el orden de la home,
 * que se cambia arrastrando o con flechas y se guarda con su botón. Marcar y desmarcar
 * se hace desde el listado o el editor.
 */
export function FeaturedSection() {
  const [items, setItems] = useState<FeaturedItem[] | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [loadFailed, setLoadFailed] = useState(false);
  const [status, setStatus] = useState<Status>("idle");
  const [dragging, setDragging] = useState<number | null>(null);

  useEffect(() => {
    let active = true;
    getFeatured()
      .then((loaded) => {
        if (!active || !loaded) return;
        setItems(loaded.items);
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
        <p>{t("admin.featured.loadError")}</p>
        <Button onClick={() => setAttempt((n) => n + 1)}>{t("admin.retry")}</Button>
      </section>
    );
  }
  if (!items) return null;

  const move = (from: number, to: number) => {
    setItems(moved(items, from, to));
    setStatus("idle");
  };

  async function save(event: React.FormEvent) {
    event.preventDefault();
    if (!items) return;
    setStatus("saving");
    const result = await saveFeaturedOrder(items.map((item) => item.code));
    if (result.status === "ok") {
      setItems(result.data.items);
      setStatus("saved");
    } else if (result.status === "invalid") {
      // Alguien marcó o desmarcó uno mientras tanto: se recarga la lista.
      setStatus("changed");
      setAttempt((n) => n + 1);
    } else {
      setStatus("error");
    }
  }

  const message =
    status === "saved"
      ? t("admin.settings.saved")
      : status === "changed"
        ? t("admin.featured.changed")
        : status === "error"
          ? t("admin.settings.error")
          : null;

  return (
    <Collapsible
      headingLevel={2}
      title={t("admin.featured.title")}
      summary={t("admin.featured.summary", { count: String(items.length) })}
      className="bg-surface px-4 pt-2 md:px-6"
    >
      <form
        onSubmit={(event) => void save(event)}
        aria-label={t("admin.featured.title")}
        className="flex flex-col gap-5"
        data-featured-order=""
      >
        <div className="flex flex-col gap-1">
          <span className="text-xs leading-snug text-muted">{t("admin.featured.hint")}</span>
        </div>
        {items.length === 0 ? (
          <p className="text-sm text-muted">{t("admin.featured.empty")}</p>
        ) : (
          <ol className="flex flex-col gap-2">
            {items.map((item, index) => (
              <li
                key={item.code}
                data-featured-code={item.code}
                draggable
                onDragStart={() => setDragging(index)}
                onDragEnd={() => setDragging(null)}
                onDragOver={(event) => {
                  if (dragging !== null) event.preventDefault();
                }}
                onDrop={(event) => {
                  event.preventDefault();
                  if (dragging !== null && dragging !== index) move(dragging, index);
                  setDragging(null);
                }}
                className={cn(
                  "flex items-center gap-3 border border-border bg-bg p-2 pr-3",
                  dragging === index && "opacity-50",
                  item.status !== "published" && "opacity-70",
                )}
              >
                <span aria-hidden="true" className="cursor-grab px-1 text-muted">
                  ⋮⋮
                </span>
                <span className="w-6 text-center text-sm font-bold text-accent">{index + 1}</span>
                {item.cover ? (
                  // eslint-disable-next-line @next/next/no-img-element -- miniatura del bucket
                  <img
                    src={item.cover.thumb}
                    alt=""
                    className="size-11 shrink-0 object-cover"
                    draggable={false}
                  />
                ) : (
                  <span className="size-11 shrink-0 bg-border" />
                )}
                <span className="flex min-w-0 flex-1 flex-col">
                  <span className="truncate font-semibold">{item.name}</span>
                  <span className="text-xs text-muted">
                    {item.code}
                    {item.status !== "published" &&
                      ` · ${t(`admin.products.status.${item.status}`)}`}
                  </span>
                </span>
                <span className="flex gap-1.5">
                  <button
                    type="button"
                    disabled={index === 0}
                    aria-label={t("admin.featured.moveUp", { name: item.name })}
                    onClick={() => move(index, index - 1)}
                    className="min-h-10 min-w-10 border border-border bg-surface font-bold text-accent disabled:opacity-30"
                  >
                    ↑
                  </button>
                  <button
                    type="button"
                    disabled={index === items.length - 1}
                    aria-label={t("admin.featured.moveDown", { name: item.name })}
                    onClick={() => move(index, index + 1)}
                    className="min-h-10 min-w-10 border border-border bg-surface font-bold text-accent disabled:opacity-30"
                  >
                    ↓
                  </button>
                </span>
              </li>
            ))}
          </ol>
        )}
        {items.length > 1 && (
          <div className="flex flex-col items-end gap-2">
            <Button
              type="submit"
              disabled={status === "saving"}
              aria-label={status === "saving" ? undefined : t("admin.featured.save")}
            >
              {status === "saving" ? t("admin.settings.saving") : t("admin.settings.save")}
            </Button>
            {message && (
              <p
                role={status === "saved" ? "status" : "alert"}
                className={cn(
                  "text-sm font-semibold",
                  status === "saved" ? "text-ok" : "text-error",
                )}
              >
                {message}
              </p>
            )}
          </div>
        )}
      </form>
    </Collapsible>
  );
}
