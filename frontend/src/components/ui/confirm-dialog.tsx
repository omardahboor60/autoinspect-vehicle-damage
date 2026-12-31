"use client";

import * as DialogPrimitive from "@radix-ui/react-dialog";
import { LoaderCircle } from "lucide-react";
import * as React from "react";

import { Button } from "@/components/ui/button";

interface ConfirmDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description: React.ReactNode;
  confirmLabel: string;
  onConfirm: () => void | Promise<void>;
  busy?: boolean;
  error?: string | null;
  /** Extra content (e.g. a password field) rendered above the buttons. */
  children?: React.ReactNode;
  confirmDisabled?: boolean;
}

/** Accessible confirmation dialog for destructive actions (focus trapped, Esc closes). */
export function ConfirmDialog({
  open,
  onOpenChange,
  title,
  description,
  confirmLabel,
  onConfirm,
  busy,
  error,
  children,
  confirmDisabled,
}: ConfirmDialogProps) {
  return (
    <DialogPrimitive.Root open={open} onOpenChange={(o) => !busy && onOpenChange(o)}>
      <DialogPrimitive.Portal>
        <DialogPrimitive.Overlay className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm" />
        <DialogPrimitive.Content
          role="alertdialog"
          className="border-border-strong fixed top-1/2 left-1/2 z-50 flex w-[calc(100vw-2rem)] max-w-md -translate-x-1/2 -translate-y-1/2 flex-col gap-4 rounded-xl border bg-[#0a1020] p-6 shadow-2xl outline-none"
        >
          <DialogPrimitive.Title className="text-lg font-semibold">{title}</DialogPrimitive.Title>
          <DialogPrimitive.Description asChild>
            <div className="text-muted-foreground text-sm leading-relaxed">{description}</div>
          </DialogPrimitive.Description>
          {children}
          {error ? (
            <p role="alert" className="text-destructive text-sm font-medium">
              {error}
            </p>
          ) : null}
          <div className="flex flex-col-reverse gap-3 sm:flex-row sm:justify-end">
            <DialogPrimitive.Close asChild>
              <Button variant="ghost" disabled={busy}>
                Cancel
              </Button>
            </DialogPrimitive.Close>
            <Button
              variant="destructive"
              disabled={busy || confirmDisabled}
              onClick={() => void onConfirm()}
            >
              {busy ? <LoaderCircle aria-hidden="true" className="animate-spin" /> : null}
              {confirmLabel}
            </Button>
          </div>
        </DialogPrimitive.Content>
      </DialogPrimitive.Portal>
    </DialogPrimitive.Root>
  );
}
