import { apiRequest, apiUpload } from "@/lib/api/client";
import {
  analysisResultsSchema,
  analysisRunSchema,
  deletionReportSchema,
  emptySchema,
  healthSchema,
  inspectionImageSchema,
  inspectionPageSchema,
  inspectionSchema,
  inspectionStatsSchema,
  readinessSchema,
  reportListSchema,
  reportSchema,
  sessionSchema,
  systemStatusSchema,
  userSchema,
  vehicleListSchema,
  vehicleSchema,
  type InspectionStatus,
} from "@/lib/api/schemas";

/** Typed wrappers for every backend endpoint the UI uses (see docs/API_CONTRACTS.md). */

export interface VehicleInput {
  id?: string;
  make?: string | null;
  model?: string | null;
  year?: number | null;
  body_type?: string | null;
  nickname?: string | null;
}

export interface InspectionInput {
  id?: string;
  title?: string | null;
  notes?: string | null;
  vehicle_id?: string | null;
  vehicle?: VehicleInput | null;
}

export interface InspectionPatch {
  title?: string | null;
  notes?: string | null;
  vehicle_id?: string | null;
  status?: "draft" | "ready";
}

export interface InspectionQuery {
  page?: number;
  pageSize?: number;
  q?: string;
  status?: InspectionStatus | "";
  sort?: "newest" | "oldest" | "updated";
}

const enc = encodeURIComponent;

export const api = {
  // ---------------------------------------------------------------- system
  health: (signal?: AbortSignal) => apiRequest("/health", { schema: healthSchema, signal }),
  readiness: (signal?: AbortSignal) =>
    apiRequest("/health/ready", { schema: readinessSchema, signal, acceptStatuses: [503] }),
  systemStatus: (signal?: AbortSignal) =>
    apiRequest("/system/status", { schema: systemStatusSchema, signal, timeoutMs: 8000 }),

  // ---------------------------------------------------------------- auth
  register: (body: { email: string; password: string; full_name: string }) =>
    apiRequest("/auth/register", { method: "POST", body, schema: sessionSchema }),
  login: (body: { email: string; password: string }) =>
    apiRequest("/auth/login", { method: "POST", body, schema: sessionSchema }),
  logout: () => apiRequest("/auth/logout", { method: "POST", schema: emptySchema }),
  logoutAll: () => apiRequest("/auth/logout-all", { method: "POST", schema: emptySchema }),
  me: (signal?: AbortSignal) => apiRequest("/auth/me", { schema: sessionSchema, signal }),
  updateProfile: (full_name: string) =>
    apiRequest("/auth/me", { method: "PATCH", body: { full_name }, schema: userSchema }),
  changePassword: (current_password: string, new_password: string) =>
    apiRequest("/auth/change-password", {
      method: "POST",
      body: { current_password, new_password },
      schema: emptySchema,
    }),
  deleteAccount: (password: string) =>
    apiRequest("/auth/me", { method: "DELETE", body: { password }, schema: deletionReportSchema }),

  // ---------------------------------------------------------------- vehicles
  vehicles: (signal?: AbortSignal) =>
    apiRequest("/vehicles", { schema: vehicleListSchema, signal }),
  createVehicle: (body: VehicleInput) =>
    apiRequest("/vehicles", { method: "POST", body, schema: vehicleSchema }),
  updateVehicle: (id: string, body: VehicleInput) =>
    apiRequest(`/vehicles/${enc(id)}`, { method: "PATCH", body, schema: vehicleSchema }),
  deleteVehicle: (id: string) =>
    apiRequest(`/vehicles/${enc(id)}`, { method: "DELETE", schema: emptySchema }),

  // ---------------------------------------------------------------- inspections
  inspections: (query: InspectionQuery = {}, signal?: AbortSignal) => {
    const params = new URLSearchParams();
    if (query.page) params.set("page", String(query.page));
    if (query.pageSize) params.set("page_size", String(query.pageSize));
    if (query.q?.trim()) params.set("q", query.q.trim());
    if (query.status) params.set("status", query.status);
    if (query.sort) params.set("sort", query.sort);
    const qs = params.toString();
    return apiRequest(`/inspections${qs ? `?${qs}` : ""}`, {
      schema: inspectionPageSchema,
      signal,
    });
  },
  inspectionStats: (signal?: AbortSignal) =>
    apiRequest("/inspections/stats", { schema: inspectionStatsSchema, signal }),
  inspection: (id: string, signal?: AbortSignal) =>
    apiRequest(`/inspections/${enc(id)}`, { schema: inspectionSchema, signal }),
  createInspection: (body: InspectionInput) =>
    apiRequest("/inspections", { method: "POST", body, schema: inspectionSchema }),
  updateInspection: (id: string, body: InspectionPatch) =>
    apiRequest(`/inspections/${enc(id)}`, { method: "PATCH", body, schema: inspectionSchema }),
  deleteInspection: (id: string) =>
    apiRequest(`/inspections/${enc(id)}`, { method: "DELETE", schema: deletionReportSchema }),
  requestAnalysis: (id: string) =>
    apiRequest(`/inspections/${enc(id)}/analysis`, { method: "POST", schema: analysisRunSchema }),
  results: (id: string, signal?: AbortSignal) =>
    apiRequest(`/inspections/${enc(id)}/results`, {
      schema: analysisResultsSchema,
      signal,
      timeoutMs: 60_000,
    }),
  reports: (id: string, signal?: AbortSignal) =>
    apiRequest(`/inspections/${enc(id)}/reports`, { schema: reportListSchema, signal }),
  createReport: (id: string) =>
    apiRequest(`/inspections/${enc(id)}/reports`, { method: "POST", schema: reportSchema }),

  // ---------------------------------------------------------------- images
  uploadImage: (
    inspectionId: string,
    file: File,
    view: string | null,
    onProgress?: (fraction: number) => void,
    signal?: AbortSignal,
  ) => {
    const form = new FormData();
    form.append("file", file, file.name);
    if (view) form.append("declared_view", view);
    return apiUpload(
      `/inspections/${enc(inspectionId)}/images`,
      form,
      inspectionImageSchema,
      onProgress,
      signal,
    );
  },
  deleteImage: (inspectionId: string, imageId: string) =>
    apiRequest(`/inspections/${enc(inspectionId)}/images/${enc(imageId)}`, {
      method: "DELETE",
      schema: deletionReportSchema,
    }),
};
