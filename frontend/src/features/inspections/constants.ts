/**
 * Client-side upload rules. These are UX limits that mirror the API validation
 * (backend/app/core/config.py); the backend stays authoritative and re-checks every file.
 */
export const ACCEPTED_IMAGE_TYPES = ["image/jpeg", "image/png", "image/webp"] as const;
export const ACCEPTED_EXTENSIONS = ".jpg,.jpeg,.png,.webp";
export const MAX_IMAGE_BYTES = 15 * 1024 * 1024;
export const MAX_IMAGES_PER_INSPECTION = 20;
export const MIN_IMAGE_SIDE_PX = 256;

/** Optional user hint per image; matches `inspection_images.declared_view` in DATABASE_DESIGN.md. */
export const VIEW_ANGLES = [
  { value: "front", label: "Front" },
  { value: "front_left", label: "Front-left" },
  { value: "front_right", label: "Front-right" },
  { value: "left", label: "Left side" },
  { value: "right", label: "Right side" },
  { value: "rear", label: "Rear" },
  { value: "rear_left", label: "Rear-left" },
  { value: "rear_right", label: "Rear-right" },
  { value: "close_up", label: "Close-up" },
] as const;

export type ViewAngle = (typeof VIEW_ANGLES)[number]["value"];

export const BODY_TYPES = [
  { value: "sedan", label: "Sedan" },
  { value: "hatchback", label: "Hatchback" },
  { value: "suv", label: "SUV / Crossover" },
  { value: "coupe", label: "Coupe" },
  { value: "pickup", label: "Pickup" },
  { value: "van", label: "Van / Minivan" },
  { value: "wagon", label: "Station wagon" },
  { value: "convertible", label: "Convertible" },
  { value: "other", label: "Other" },
] as const;

export const MIN_MODEL_YEAR = 1950;
