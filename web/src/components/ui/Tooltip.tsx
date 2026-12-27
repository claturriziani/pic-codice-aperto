"use client";
import * as T from "@radix-ui/react-tooltip";
import type { ReactElement, ReactNode } from "react";

/** Tooltip (Radix): fondo bianco, --shadow-2. `children` deve essere un solo elemento che accetta un ref. */
export function Tooltip({ contenuto, children, lato = "top" }: { contenuto: ReactNode; children: ReactElement; lato?: "top" | "bottom" | "left" | "right" }) {
  return (
    <T.Provider delayDuration={150} skipDelayDuration={0}>
      <T.Root>
        <T.Trigger asChild>{children}</T.Trigger>
        <T.Portal>
          <T.Content className="tooltip" side={lato} sideOffset={6}>{contenuto}</T.Content>
        </T.Portal>
      </T.Root>
    </T.Provider>
  );
}
