import { z } from "zod";

import { BODY_TYPES, MIN_MODEL_YEAR } from "@/features/inspections/constants";

const bodyTypeValues = BODY_TYPES.map((b) => b.value) as [string, ...string[]];
const maxYear = new Date().getFullYear() + 1;

/** Inspection details plus optional vehicle context. Vehicle context is optional (PROJECT_UNDERSTANDING.md §5). Plates and VINs are never collected. */
export const vehicleInfoSchema = z.object({
  title: z.string().trim().max(80, "Keep the title under 80 characters."),
  notes: z.string().trim().max(5000, "Keep the notes under 5,000 characters."),
  /** A saved vehicle id, or "" to use the details below (or none). */
  vehicleId: z.string(),
  nickname: z.string().trim().max(120, "Keep the nickname under 120 characters."),
  make: z.string().trim().max(60, "Keep the make under 60 characters."),
  model: z.string().trim().max(60, "Keep the model under 60 characters."),
  year: z
    .string()
    .trim()
    .refine((v) => v === "" || /^\d{4}$/.test(v), "Enter a four-digit year.")
    .refine(
      (v) => v === "" || (Number(v) >= MIN_MODEL_YEAR && Number(v) <= maxYear),
      `Enter a year between ${MIN_MODEL_YEAR} and ${maxYear}.`,
    ),
  bodyType: z.union([z.literal(""), z.enum(bodyTypeValues)]),
});

export type VehicleInfoValues = z.infer<typeof vehicleInfoSchema>;

export const emptyVehicleInfo: VehicleInfoValues = {
  title: "",
  notes: "",
  vehicleId: "",
  nickname: "",
  make: "",
  model: "",
  year: "",
  bodyType: "",
};
