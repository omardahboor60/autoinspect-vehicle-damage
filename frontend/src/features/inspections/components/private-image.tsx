"use client";

import { ImageOff, ImageIcon } from "lucide-react";

import { Skeleton } from "@/components/ui/skeleton";
import { usePrivateImage } from "@/features/inspections/use-private-image";
import { cn } from "@/lib/utils";

interface PrivateImageProps {
  path: string | null | undefined;
  alt: string;
  className?: string;
  fit?: "cover" | "contain";
}

/** A photo fetched with the user's session (never a public URL). */
export function PrivateImage({ path, alt, className, fit = "cover" }: PrivateImageProps) {
  const { url, failed, loading } = usePrivateImage(path);
  if (!path) {
    return (
      <div
        className={cn(
          "text-muted-foreground flex items-center justify-center bg-white/[0.03]",
          className,
        )}
        aria-hidden="true"
      >
        <ImageIcon className="size-4" />
      </div>
    );
  }
  if (loading) return <Skeleton className={className} />;
  if (failed || !url) {
    return (
      <div
        role="img"
        aria-label={`${alt} (could not be loaded)`}
        className={cn(
          "text-muted-foreground flex items-center justify-center bg-white/[0.03]",
          className,
        )}
      >
        <ImageOff aria-hidden="true" className="size-4" />
      </div>
    );
  }
  return (
    // Object URL from an authenticated fetch; next/image does not apply to blob: URLs.
    // eslint-disable-next-line @next/next/no-img-element
    <img
      src={url}
      alt={alt}
      className={cn(fit === "cover" ? "object-cover" : "object-contain", className)}
    />
  );
}
