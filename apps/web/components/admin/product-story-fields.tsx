"use client";

import { useState } from "react";

import type { FieldErrors } from "@/lib/admin-settings";
import {
  MAX_STATS,
  nextStoryKey,
  storyIndex,
  type MilestoneForm,
  type StatForm,
  type StoryForm,
} from "@/lib/admin-product";
import { t } from "@/lib/texts";
import { cn } from "@/lib/utils";

const inputClass =
  "h-12 w-full border border-border bg-surface px-3 text-base font-normal text-text focus-visible:border-accent focus-visible:outline-2 focus-visible:outline-primary aria-invalid:border-error md:h-11";
const textareaClass =
  "w-full resize-y border border-border bg-surface px-3 py-2.5 text-base font-normal text-text focus-visible:border-accent focus-visible:outline-2 focus-visible:outline-primary aria-invalid:border-error";
const smallButton =
  "min-h-10 min-w-10 border border-border bg-surface px-2 text-sm font-bold text-accent disabled:opacity-30";

function moved<T>(items: T[], from: number, to: number): T[] {
  const next = [...items];
  const [item] = next.splice(from, 1);
  next.splice(to, 0, item);
  return next;
}

function Input({
  id,
  label,
  error,
  multiline,
  ...props
}: {
  id: string;
  label: string;
  error?: string;
  multiline?: boolean;
  value: string;
  onChange: (value: string) => void;
  inputMode?: "numeric";
  maxLength?: number;
}) {
  const invalid = error ? { "aria-invalid": true, "aria-describedby": `${id}-error` } : {};
  return (
    <div className="flex flex-col gap-1.5 text-sm font-semibold">
      <label htmlFor={id}>{label}</label>
      {multiline ? (
        <textarea
          id={id}
          rows={3}
          value={props.value}
          maxLength={props.maxLength}
          onChange={(event) => props.onChange(event.target.value)}
          className={textareaClass}
          {...invalid}
        />
      ) : (
        <input
          id={id}
          value={props.value}
          inputMode={props.inputMode}
          maxLength={props.maxLength}
          onChange={(event) => props.onChange(event.target.value)}
          className={inputClass}
          {...invalid}
        />
      )}
      {error && (
        <span id={`${id}-error`} className="text-sm font-semibold text-error">
          {error}
        </span>
      )}
    </div>
  );
}

/**
 * La historia del producto en el editor: hitos (se ordenan arrastrando o con flechas),
 * hasta 3 cifras y un dato curioso. Plegable; se guarda con el resto del producto.
 */
export function ProductStoryFields({
  story,
  errors,
  onChange,
}: {
  story: StoryForm;
  errors: FieldErrors;
  onChange: (story: StoryForm) => void;
}) {
  const [dragging, setDragging] = useState<number | null>(null);
  // Abierta de entrada si el producto ya tiene historia; después la maneja el admin.
  const [open, setOpen] = useState(
    () => story.milestones.length > 0 || story.stats.length > 0 || story.funFact.trim() !== "",
  );
  const index = storyIndex(story);

  const setMilestone = (key: number, changes: Partial<MilestoneForm>) =>
    onChange({
      ...story,
      milestones: story.milestones.map((m) => (m.key === key ? { ...m, ...changes } : m)),
    });
  const setStat = (key: number, changes: Partial<StatForm>) =>
    onChange({
      ...story,
      stats: story.stats.map((s) => (s.key === key ? { ...s, ...changes } : s)),
    });
  const moveMilestone = (from: number, to: number) =>
    onChange({ ...story, milestones: moved(story.milestones, from, to) });
  const error = (position: number | undefined, field: string) =>
    position === undefined ? undefined : errors[`story.${position}.${field}`];

  return (
    <details
      open={open}
      onToggle={(event) => setOpen(event.currentTarget.open)}
      className="group flex flex-col bg-surface"
      data-story=""
    >
      <summary className="flex min-h-14 cursor-pointer list-none items-center justify-between gap-3 px-4 py-4 md:px-6">
        <span className="font-display text-xl font-bold text-accent uppercase md:text-2xl">
          {t("product.story.title")}
        </span>
        <span aria-hidden="true" className="text-accent transition-transform group-open:rotate-180">
          ▾
        </span>
      </summary>
      <div className="flex flex-col gap-6 px-4 pb-5 md:px-6 md:pb-6">
        <p className="text-xs text-muted">{t("admin.story.hint")}</p>
        {errors.story && <p className="text-sm font-semibold text-error">{errors.story}</p>}

        <section className="flex flex-col gap-3">
          <div className="flex flex-col gap-0.5">
            <h3 className="font-bold text-accent">{t("admin.story.milestones")}</h3>
            <p className="text-xs text-muted">{t("admin.story.milestonesHint")}</p>
          </div>
          <ol className="flex flex-col gap-3">
            {story.milestones.map((milestone, position) => {
              const n = String(position + 1);
              const at = index.milestones.get(milestone.key);
              return (
                <li
                  key={milestone.key}
                  data-milestone=""
                  draggable
                  onDragStart={() => setDragging(position)}
                  onDragEnd={() => setDragging(null)}
                  onDragOver={(event) => {
                    if (dragging !== null) event.preventDefault();
                  }}
                  onDrop={(event) => {
                    event.preventDefault();
                    if (dragging !== null && dragging !== position) {
                      moveMilestone(dragging, position);
                    }
                    setDragging(null);
                  }}
                  className={cn(
                    "flex flex-col gap-3 border border-border bg-bg p-3",
                    dragging === position && "opacity-50",
                  )}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="cursor-grab text-sm font-bold text-accent">
                      <span aria-hidden="true">⋮⋮ </span>
                      {t("admin.story.milestone", { n })}
                    </span>
                    <span className="flex gap-1.5">
                      <button
                        type="button"
                        disabled={position === 0}
                        aria-label={t("admin.story.moveUp", { n })}
                        onClick={() => moveMilestone(position, position - 1)}
                        className={smallButton}
                      >
                        ↑
                      </button>
                      <button
                        type="button"
                        disabled={position === story.milestones.length - 1}
                        aria-label={t("admin.story.moveDown", { n })}
                        onClick={() => moveMilestone(position, position + 1)}
                        className={smallButton}
                      >
                        ↓
                      </button>
                      <button
                        type="button"
                        aria-label={t("admin.story.removeMilestone", { n })}
                        onClick={() =>
                          onChange({
                            ...story,
                            milestones: story.milestones.filter((m) => m.key !== milestone.key),
                          })
                        }
                        className={cn(smallButton, "text-error")}
                      >
                        ✕
                      </button>
                    </span>
                  </div>
                  <div className="grid gap-3 md:grid-cols-[120px_1fr]">
                    <Input
                      id={`milestone-${milestone.key}-year`}
                      label={t("admin.story.year")}
                      inputMode="numeric"
                      maxLength={4}
                      value={milestone.year}
                      onChange={(year) => setMilestone(milestone.key, { year })}
                      error={error(at, "year")}
                    />
                    <Input
                      id={`milestone-${milestone.key}-title`}
                      label={t("admin.story.milestoneTitle")}
                      maxLength={200}
                      value={milestone.title}
                      onChange={(title) => setMilestone(milestone.key, { title })}
                      error={error(at, "title")}
                    />
                  </div>
                  <Input
                    id={`milestone-${milestone.key}-body`}
                    label={t("admin.story.milestoneBody")}
                    multiline
                    maxLength={2000}
                    value={milestone.body}
                    onChange={(body) => setMilestone(milestone.key, { body })}
                    error={error(at, "body")}
                  />
                </li>
              );
            })}
          </ol>
          <button
            type="button"
            onClick={() =>
              onChange({
                ...story,
                milestones: [
                  ...story.milestones,
                  { key: nextStoryKey(), year: "", title: "", body: "" },
                ],
              })
            }
            className="min-h-11 self-start border-2 border-dashed border-accent/60 px-4 text-sm font-bold text-accent"
          >
            {t("admin.story.addMilestone")}
          </button>
        </section>

        <section className="flex flex-col gap-3">
          <div className="flex flex-col gap-0.5">
            <h3 className="font-bold text-accent">{t("admin.story.stats")}</h3>
            <p className="text-xs text-muted">
              {t("admin.story.statsHint", { max: String(MAX_STATS) })}
            </p>
          </div>
          <ol className="flex flex-col gap-3">
            {story.stats.map((stat, position) => {
              const n = String(position + 1);
              const at = index.stats.get(stat.key);
              return (
                <li
                  key={stat.key}
                  data-stat=""
                  className="grid grid-cols-[1fr_auto] items-end gap-3 border border-border bg-bg p-3 md:grid-cols-[140px_1fr_auto]"
                >
                  <Input
                    id={`stat-${stat.key}-value`}
                    label={t("admin.story.statValue")}
                    maxLength={200}
                    value={stat.value}
                    onChange={(value) => setStat(stat.key, { value })}
                    error={error(at, "title")}
                  />
                  <div className="col-span-2 row-start-2 md:col-span-1 md:row-start-auto">
                    <Input
                      id={`stat-${stat.key}-text`}
                      label={t("admin.story.statText")}
                      maxLength={2000}
                      value={stat.text}
                      onChange={(text) => setStat(stat.key, { text })}
                      error={error(at, "body")}
                    />
                  </div>
                  <button
                    type="button"
                    aria-label={t("admin.story.removeStat", { n })}
                    onClick={() =>
                      onChange({ ...story, stats: story.stats.filter((s) => s.key !== stat.key) })
                    }
                    className={cn(
                      smallButton,
                      "col-start-2 row-start-1 h-12 text-error md:col-start-auto md:row-start-auto md:h-11",
                    )}
                  >
                    ✕
                  </button>
                </li>
              );
            })}
          </ol>
          {story.stats.length < MAX_STATS && (
            <button
              type="button"
              onClick={() =>
                onChange({
                  ...story,
                  stats: [...story.stats, { key: nextStoryKey(), value: "", text: "" }],
                })
              }
              className="min-h-11 self-start border-2 border-dashed border-accent/60 px-4 text-sm font-bold text-accent"
            >
              {t("admin.story.addStat")}
            </button>
          )}
        </section>

        <section className="flex flex-col gap-1.5">
          <h3 className="font-bold text-accent">{t("admin.story.funFact")}</h3>
          <Input
            id="fun-fact"
            label={t("admin.story.funFactHint")}
            multiline
            maxLength={200}
            value={story.funFact}
            onChange={(funFact) => onChange({ ...story, funFact })}
            error={error(index.funFact, "title")}
          />
        </section>
      </div>
    </details>
  );
}
