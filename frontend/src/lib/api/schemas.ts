import { z } from "zod";

/**
 * Runtime schemas for backend responses (mirrors backend/app/schemas). Responses are
 * validated before use, so an unexpected payload surfaces as an error instead of being
 * rendered as if it were valid. See docs/API_CONTRACTS.md.
 */

export const problemDetailSchema = z.object({
  type: z.string().optional(),
  title: z.string(),
  status: z.number().int(),
  code: z.string(),
  detail: z.string(),
  instance: z.string().nullish(),
  request_id: z.string().nullish(),
  retry_after: z.number().int().nullish(),
  errors: z
    .array(z.object({ loc: z.array(z.union([z.string(), z.number()])), msg: z.string() }))
    .nullish(),
});
export type ProblemDetail = z.infer<typeof problemDetailSchema>;

export const healthSchema = z.object({
  status: z.literal("ok"),
  service: z.string(),
  version: z.string(),
  time: z.string(),
});
export type HealthResponse = z.infer<typeof healthSchema>;

export const readinessSchema = z.object({
  status: z.enum(["ready", "not_ready"]),
  checks: z.array(
    z.object({
      name: z.enum(["database", "migrations", "storage"]),
      status: z.enum(["ok", "failed"]),
      detail: z.string(),
    }),
  ),
});
export type ReadinessResponse = z.infer<typeof readinessSchema>;

export const stageStatusSchema = z.enum([
  "available",
  "model_unavailable",
  "not_calibrated",
  "not_implemented",
]);
export type StageStatus = z.infer<typeof stageStatusSchema>;

export const pipelineStageSchema = z.object({
  key: z.enum([
    "part_segmentation",
    "damage_segmentation",
    "association",
    "severity",
    "repair_cost",
    "report",
  ]),
  label: z.string(),
  status: stageStatusSchema,
  model_version: z
    .object({ task: z.string(), name: z.string(), version: z.string() })
    .passthrough()
    .nullish(),
  detail: z.string(),
});
export type PipelineStage = z.infer<typeof pipelineStageSchema>;

export const featureStateSchema = z.enum([
  "available",
  "not_implemented",
  "internal_only",
  "unavailable",
]);

export const systemStatusSchema = z.object({
  service: z.string(),
  version: z.string(),
  api_version: z.literal("v1"),
  environment: z.string(),
  time: z.string(),
  database: z.object({
    dialect: z.string(),
    reachable: z.boolean(),
    migration_revision: z.string().nullable(),
    migration_head: z.string().nullable(),
    up_to_date: z.boolean(),
  }),
  storage: z.object({ backend: z.string(), writable: z.boolean() }),
  features: z.array(z.object({ key: z.string(), state: featureStateSchema, detail: z.string() })),
  pipeline: z.array(pipelineStageSchema),
  notice: z.string(),
});
export type SystemStatus = z.infer<typeof systemStatusSchema>;

// ------------------------------------------------------------------ auth
export const userSchema = z.object({
  id: z.string().uuid(),
  email: z.string(),
  full_name: z.string().nullable(),
  role: z.enum(["user", "admin"]),
  created_at: z.string(),
});
export type User = z.infer<typeof userSchema>;

export const sessionSchema = z.object({
  user: userSchema,
  csrf_token: z.string().min(16),
  access_expires_at: z.string(),
  session_expires_at: z.string(),
});
export type SessionInfo = z.infer<typeof sessionSchema>;

// ------------------------------------------------------------------ vehicles
export const vehicleSchema = z.object({
  id: z.string().uuid(),
  make: z.string().nullable(),
  model: z.string().nullable(),
  year: z.number().int().nullable(),
  body_type: z.string().nullable(),
  nickname: z.string().nullable(),
  created_at: z.string(),
  updated_at: z.string(),
  inspection_count: z.number().int(),
});
export type Vehicle = z.infer<typeof vehicleSchema>;

export const vehicleListSchema = z.object({
  items: z.array(vehicleSchema),
  total: z.number().int(),
});

// ------------------------------------------------------------------ inspections
export const inspectionStatusSchema = z.enum(["draft", "ready", "archived"]);
export type InspectionStatus = z.infer<typeof inspectionStatusSchema>;

export const inspectionImageSchema = z.object({
  id: z.string().uuid(),
  original_filename: z.string(),
  content_type: z.string(),
  width: z.number().int(),
  height: z.number().int(),
  size_bytes: z.number().int(),
  sha256: z.string(),
  declared_view: z.string().nullable(),
  status: z.enum(["uploaded", "validated", "rejected"]),
  uploaded_at: z.string(),
  content_url: z.string(),
  thumbnail_url: z.string().nullable(),
});
export type InspectionImage = z.infer<typeof inspectionImageSchema>;

const runStatusSchema = z.enum([
  "queued",
  "processing",
  "completed",
  "partially_completed",
  "failed",
]);
export type RunStatus = z.infer<typeof runStatusSchema>;

export const inspectionSchema = z.object({
  id: z.string().uuid(),
  title: z.string(),
  notes: z.string().nullable(),
  status: inspectionStatusSchema,
  vehicle_id: z.string().uuid().nullable(),
  vehicle: vehicleSchema.nullable(),
  created_at: z.string(),
  updated_at: z.string(),
  image_count: z.number().int(),
  images: z.array(inspectionImageSchema),
  latest_run_status: runStatusSchema.nullable(),
  max_images: z.number().int(),
});
export type Inspection = z.infer<typeof inspectionSchema>;

export const analysisRunSchema = z.object({
  id: z.string().uuid(),
  inspection_id: z.string().uuid(),
  status: runStatusSchema,
  created_at: z.string(),
  finished_at: z.string().nullable(),
  error_code: z.string().nullable(),
});

const instanceSchema = z.object({
  class_index: z.number().int(),
  class_label: z.string(),
  confidence: z.number(),
  mask: z.object({
    encoding: z.literal("coco_rle"),
    size: z.tuple([z.number().int(), z.number().int()]),
    counts: z.string(),
  }),
  bbox_xywh: z.tuple([z.number(), z.number(), z.number(), z.number()]),
  area_px: z.number().int(),
});

/** Amounts arrive as decimal strings. */
const amountSchema = z.string().transform(Number);

const findingSchema = z.object({
  damage: instanceSchema,
  association: z.object({
    status: z.enum(["assigned", "ambiguous", "unassigned"]),
    part_ref: z.number().int().nullable(),
    intersection_px: z.number().int().nullable(),
    damage_coverage: z.number().nullable(),
    candidates: z.array(
      z.object({
        part_ref: z.number().int(),
        part_label: z.string(),
        intersection_px: z.number().int(),
        damage_coverage: z.number(),
      }),
    ),
    reason: z.string().nullable(),
  }),
  severity: z.object({
    status: z.enum(["assessed", "uncalibrated", "not_assessable"]),
    damage_ratio: z.number().nullable(),
    severity: z.enum(["minor", "moderate", "severe"]).nullable(),
    reason: z.string().nullable(),
  }),
  cost: z.object({
    status: z.enum(["estimated", "model_unavailable", "not_estimable"]),
    currency: z.string().nullable(),
    point_estimate: amountSchema.nullable(),
    interval: z.tuple([amountSchema, amountSchema]).nullable(),
    reason: z.string().nullable(),
  }),
});

export const analysisResultsSchema = z.object({
  run: analysisRunSchema.nullable(),
  model_versions: z.array(z.object({ task: z.string(), name: z.string(), version: z.string() })),
  images: z.array(
    z.object({
      image: z.object({ image_id: z.string().uuid() }),
      status: z.enum(["pending", "processed", "failed"]),
      error_code: z.string().nullable(),
      parts: z.array(instanceSchema),
      findings: z.array(findingSchema),
    }),
  ),
});
export type AnalysisResults = z.infer<typeof analysisResultsSchema>;

export const reportSchema = z.object({
  id: z.string().uuid(),
  inspection_id: z.string().uuid(),
  version: z.number().int(),
  generated_at: z.string(),
  pdf_url: z.string(),
});
export type Report = z.infer<typeof reportSchema>;

export const reportListSchema = z.object({
  items: z.array(reportSchema),
  total: z.number().int(),
});

export const inspectionSummarySchema = z.object({
  id: z.string().uuid(),
  title: z.string(),
  status: inspectionStatusSchema,
  vehicle: vehicleSchema.nullable(),
  image_count: z.number().int(),
  cover_image_id: z.string().uuid().nullable(),
  cover_thumbnail_url: z.string().nullable(),
  created_at: z.string(),
  updated_at: z.string(),
});
export type InspectionSummary = z.infer<typeof inspectionSummarySchema>;

export const inspectionPageSchema = z.object({
  items: z.array(inspectionSummarySchema),
  total: z.number().int(),
  page: z.number().int(),
  page_size: z.number().int(),
  pages: z.number().int(),
});
export type InspectionPage = z.infer<typeof inspectionPageSchema>;

export const inspectionStatsSchema = z.object({
  total: z.number().int(),
  draft: z.number().int(),
  ready: z.number().int(),
  archived: z.number().int(),
  images: z.number().int(),
  vehicles: z.number().int(),
  analyses_in_progress: z.number().int(),
  analyses_completed: z.number().int(),
  analyses_failed: z.number().int(),
});
export type InspectionStats = z.infer<typeof inspectionStatsSchema>;

export const deletionReportSchema = z.object({
  id: z.string().uuid(),
  removed_files: z.number().int(),
  pending_cleanup_files: z.number().int(),
});
export type DeletionReport = z.infer<typeof deletionReportSchema>;

export const emptySchema = z.unknown();
