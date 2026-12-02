"use client";

import { useId, useState } from "react";

import { cn } from "@/lib/utils";

/**
 * Desplegable accesible: un botón con `aria-expanded` que abre y cierra su panel. El
 * panel cerrado sigue montado (solo oculto), así cerrarlo no pierde lo que se editó.
 * Controlado con `open` y `onOpenChange`, o solo con `defaultOpen`.
 */
export function Collapsible({
  title,
  summary,
  open: controlledOpen,
  defaultOpen = false,
  onOpenChange,
  headingLevel = 3,
  className,
  panelClassName,
  children,
  ...props
}: {
  title: React.ReactNode;
  /** Un resumen corto del valor actual, visible con el desplegable cerrado. */
  summary?: React.ReactNode;
  open?: boolean;
  defaultOpen?: boolean;
  onOpenChange?: (open: boolean) => void;
  headingLevel?: 2 | 3;
  className?: string;
  panelClassName?: string;
  children: React.ReactNode;
} & Omit<React.ComponentProps<"div">, "title" | "children">) {
  const id = useId();
  const [uncontrolledOpen, setUncontrolledOpen] = useState(defaultOpen);
  const open = controlledOpen ?? uncontrolledOpen;
  const Heading = headingLevel === 2 ? "h2" : "h3";

  function toggle() {
    setUncontrolledOpen(!open);
    onOpenChange?.(!open);
  }

  return (
    <div data-collapsible="" data-open={open} className={cn("flex flex-col", className)} {...props}>
      <Heading className="m-0">
        <button
          type="button"
          id={`${id}-trigger`}
          aria-expanded={open}
          aria-controls={`${id}-panel`}
          onClick={toggle}
          className="flex min-h-14 w-full items-center justify-between gap-3 py-3 text-left focus-visible:outline-2 focus-visible:outline-primary"
        >
          <span className="flex min-w-0 flex-col gap-0.5">
            <span
              className={cn(
                "font-display font-bold text-accent uppercase",
                headingLevel === 2 ? "text-2xl" : "text-lg",
              )}
            >
              {title}
            </span>
            {summary !== undefined && (
              <span data-summary="" className="truncate text-sm font-normal text-muted normal-case">
                {summary}
              </span>
            )}
          </span>
          <span
            aria-hidden="true"
            className={cn(
              "shrink-0 text-xl text-accent transition-transform",
              open && "rotate-180",
            )}
          >
            ▾
          </span>
        </button>
      </Heading>
      <div
        id={`${id}-panel`}
        role="region"
        aria-labelledby={`${id}-trigger`}
        hidden={!open}
        className={cn("pb-5", panelClassName)}
      >
        {children}
      </div>
    </div>
  );
}
