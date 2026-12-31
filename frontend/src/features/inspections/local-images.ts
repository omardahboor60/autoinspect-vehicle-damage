import {
  ACCEPTED_IMAGE_TYPES,
  MAX_IMAGE_BYTES,
  MAX_IMAGES_PER_INSPECTION,
  MIN_IMAGE_SIDE_PX,
  type ViewAngle,
} from "@/features/inspections/constants";
import { formatBytes, newClientId } from "@/lib/utils";

/** An image selected in the browser, before (and while) it is uploaded. */
export interface LocalImage {
  id: string;
  file: File;
  /** Object URL: must be revoked when the image is removed or the form unmounts. */
  url: string;
  width: number;
  height: number;
  view: ViewAngle | "";
}

export interface RejectedFile {
  name: string;
  reason: string;
}

function fileKey(f: File) {
  return `${f.name}:${f.size}:${f.lastModified}`;
}

/** Verify a file really decodes as an image (not just by extension/MIME), and read its size. */
function decodeImage(url: string): Promise<{ width: number; height: number }> {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => resolve({ width: img.naturalWidth, height: img.naturalHeight });
    img.onerror = () => reject(new Error("decode"));
    img.src = url;
  });
}

/**
 * Validate newly selected files against the current selection.
 * Returns accepted images (with object URLs) and human-readable rejections.
 */
export async function prepareImages(
  files: File[],
  existing: LocalImage[],
): Promise<{ accepted: LocalImage[]; rejected: RejectedFile[] }> {
  const accepted: LocalImage[] = [];
  const rejected: RejectedFile[] = [];
  const seen = new Set(existing.map((i) => fileKey(i.file)));

  for (const file of files) {
    if (existing.length + accepted.length >= MAX_IMAGES_PER_INSPECTION) {
      rejected.push({
        name: file.name,
        reason: `Limit of ${MAX_IMAGES_PER_INSPECTION} images per inspection reached.`,
      });
      continue;
    }
    if (!(ACCEPTED_IMAGE_TYPES as readonly string[]).includes(file.type)) {
      rejected.push({ name: file.name, reason: "Unsupported format. Use JPEG, PNG or WebP." });
      continue;
    }
    if (file.size > MAX_IMAGE_BYTES) {
      rejected.push({
        name: file.name,
        reason: `File is ${formatBytes(file.size)}; the limit is ${formatBytes(MAX_IMAGE_BYTES)}.`,
      });
      continue;
    }
    if (seen.has(fileKey(file))) {
      rejected.push({ name: file.name, reason: "This image is already selected." });
      continue;
    }

    const url = URL.createObjectURL(file);
    try {
      const { width, height } = await decodeImage(url);
      if (Math.min(width, height) < MIN_IMAGE_SIDE_PX) {
        URL.revokeObjectURL(url);
        rejected.push({
          name: file.name,
          reason: `Image is ${width}×${height}px; the shorter side must be at least ${MIN_IMAGE_SIDE_PX}px.`,
        });
        continue;
      }
      seen.add(fileKey(file));
      accepted.push({ id: newClientId(), file, url, width, height, view: "" });
    } catch {
      URL.revokeObjectURL(url);
      rejected.push({ name: file.name, reason: "The file could not be read as an image." });
    }
  }

  return { accepted, rejected };
}
