import * as React from "react";

import { cn } from "@/lib/utils";

export const fieldBaseClass =
  "w-full min-w-0 rounded-lg border border-input bg-[#0b1220] px-3 text-sm text-foreground shadow-xs transition-[border-color,box-shadow] outline-none placeholder:text-muted-foreground/70 hover:border-border-strong focus-visible:border-highlight/60 focus-visible:ring-2 focus-visible:ring-highlight/25 disabled:cursor-not-allowed disabled:opacity-50 aria-invalid:border-destructive/70 aria-invalid:ring-destructive/20";

function Input({ className, type, ...props }: React.ComponentProps<"input">) {
  return <input type={type} className={cn(fieldBaseClass, "h-10", className)} {...props} />;
}

function Textarea({ className, ...props }: React.ComponentProps<"textarea">) {
  return <textarea className={cn(fieldBaseClass, "min-h-24 py-2", className)} {...props} />;
}

/** Native select styled like the other fields: accessible and dependency-free. */
function NativeSelect({ className, children, ...props }: React.ComponentProps<"select">) {
  return (
    <div className="relative">
      <select
        className={cn(
          fieldBaseClass,
          "h-10 appearance-none pr-9 [&>option]:bg-[#0b1220]",
          className,
        )}
        {...props}
      >
        {children}
      </select>
      <svg
        aria-hidden="true"
        viewBox="0 0 16 16"
        className="text-muted-foreground pointer-events-none absolute top-1/2 right-3 size-4 -translate-y-1/2"
      >
        <path d="M4 6l4 4 4-4" fill="none" stroke="currentColor" strokeWidth="1.5" />
      </svg>
    </div>
  );
}

export { Input, Textarea, NativeSelect };
