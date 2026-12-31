"use client";

import {
  ArrowLeft,
  CircleCheck,
  CircleDashed,
  FileText,
  LoaderCircle,
  Pencil,
  ScanSearch,
  Trash2,
} from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import * as React from "react";

import { useAnalysisAvailable } from "@/components/feedback/analysis-availability";
import { ErrorState } from "@/components/feedback/error-state";
import { Notice } from "@/components/feedback/notice";
import { StatusBadge } from "@/components/feedback/status-badge";
import { PageHeader } from "@/components/layout/page-header";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { FormField } from "@/components/ui/form-field";
import { Input, NativeSelect, Textarea } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { ImageDropzone } from "@/features/inspections/components/image-dropzone";
import { prepareImages, type RejectedFile } from "@/features/inspections/local-images";
import {
  ANALYSIS_UNAVAILABLE_MESSAGE,
  SAVED_MESSAGE,
  runStatusText,
  formatDateTime,
  vehicleLabel,
} from "@/features/inspections/messages";
import { usePrivateImages } from "@/features/inspections/use-private-images";
import { AnalysisResults, isUnfinished } from "@/features/results/components/analysis-results";
import { errorMessage, isApiError } from "@/lib/api/client";
import { api } from "@/lib/api/endpoints";
import type { Inspection, InspectionImage } from "@/lib/api/schemas";
import { useApi } from "@/lib/api/use-api";
import { formatBytes } from "@/lib/utils";

function DetailsEditor({
  inspection,
  onSaved,
  onCancel,
}: {
  inspection: Inspection;
  onSaved: (i: Inspection) => void;
  onCancel: () => void;
}) {
  const vehicles = useApi((signal) => api.vehicles(signal), []);
  const [title, setTitle] = React.useState(inspection.title);
  const [notes, setNotes] = React.useState(inspection.notes ?? "");
  const [vehicleId, setVehicleId] = React.useState(inspection.vehicle_id ?? "");
  const [saving, setSaving] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim()) {
      setError("Enter a title.");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      onSaved(
        await api.updateInspection(inspection.id, {
          title: title.trim(),
          notes: notes.trim() || null,
          vehicle_id: vehicleId || null,
        }),
      );
    } catch (err) {
      setError(errorMessage(err, "The changes could not be saved."));
    } finally {
      setSaving(false);
    }
  };

  return (
    <form onSubmit={save} className="flex flex-col gap-4" aria-label="Edit inspection details">
      <FormField id="edit-title" label="Title">
        <Input
          id="edit-title"
          value={title}
          maxLength={200}
          onChange={(e) => setTitle(e.target.value)}
        />
      </FormField>
      <FormField id="edit-notes" label="Notes" optional>
        <Textarea
          id="edit-notes"
          value={notes}
          maxLength={5000}
          onChange={(e) => setNotes(e.target.value)}
        />
      </FormField>
      <FormField id="edit-vehicle" label="Vehicle" optional>
        <NativeSelect
          id="edit-vehicle"
          value={vehicleId}
          onChange={(e) => setVehicleId(e.target.value)}
          disabled={!vehicles.data}
        >
          <option value="">No vehicle</option>
          {vehicles.data?.items.map((v) => (
            <option key={v.id} value={v.id}>
              {vehicleLabel(v)}
            </option>
          ))}
        </NativeSelect>
      </FormField>
      {error ? (
        <p role="alert" className="text-destructive text-sm font-medium">
          {error}
        </p>
      ) : null}
      <div className="flex gap-3">
        <Button type="submit" disabled={saving}>
          {saving ? <LoaderCircle aria-hidden="true" className="animate-spin" /> : null}
          Save changes
        </Button>
        <Button type="button" variant="ghost" onClick={onCancel} disabled={saving}>
          Cancel
        </Button>
      </div>
    </form>
  );
}

function PhotoList({
  inspection,
  onDeleted,
}: {
  inspection: Inspection;
  onDeleted: (imageId: string) => void;
}) {
  const [target, setTarget] = React.useState<InspectionImage | null>(null);
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const editable = inspection.status === "draft";

  const remove = async () => {
    if (!target) return;
    setBusy(true);
    setError(null);
    try {
      await api.deleteImage(inspection.id, target.id);
      onDeleted(target.id);
      setTarget(null);
    } catch (err) {
      setError(errorMessage(err, "The photo could not be deleted."));
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <ul className="grid gap-2 text-sm" aria-label="Stored photos">
        {inspection.images.map((img, i) => (
          <li
            key={img.id}
            className="flex items-center justify-between gap-3 rounded-lg border bg-[#0b1220] px-3 py-2"
          >
            <div className="min-w-0">
              <p className="truncate font-medium">
                {i + 1}. {img.original_filename}
              </p>
              <p className="text-muted-foreground font-mono text-[11px]">
                {img.width}×{img.height} · {formatBytes(img.size_bytes)}
                {img.declared_view ? ` · ${img.declared_view.replace("_", " ")}` : ""}
              </p>
            </div>
            {editable ? (
              <Button
                variant="ghost"
                size="icon-sm"
                className="hover:text-destructive"
                aria-label={`Delete photo ${img.original_filename}`}
                onClick={() => {
                  setError(null);
                  setTarget(img);
                }}
              >
                <Trash2 />
              </Button>
            ) : null}
          </li>
        ))}
      </ul>
      <ConfirmDialog
        open={target !== null}
        onOpenChange={(o) => !o && setTarget(null)}
        title="Delete this photo?"
        description={<>“{target?.original_filename}” will be permanently deleted.</>}
        confirmLabel="Delete photo"
        onConfirm={remove}
        busy={busy}
        error={error}
      />
    </>
  );
}

function AddPhotos({ inspection, onUploaded }: { inspection: Inspection; onUploaded: () => void }) {
  const [busy, setBusy] = React.useState(false);
  const [progress, setProgress] = React.useState<string | null>(null);
  const [problems, setProblems] = React.useState<RejectedFile[]>([]);

  const add = async (files: File[]) => {
    setBusy(true);
    setProblems([]);
    const { accepted, rejected } = await prepareImages(files, []);
    const issues = [...rejected];
    const room = inspection.max_images - inspection.image_count;
    for (const [n, img] of accepted.entries()) {
      URL.revokeObjectURL(img.url);
      if (n >= room) {
        issues.push({ name: img.file.name, reason: "Photo limit reached for this inspection." });
        continue;
      }
      try {
        await api.uploadImage(inspection.id, img.file, null, (p) =>
          setProgress(`Uploading ${img.file.name}… ${Math.round(p * 100)}%`),
        );
      } catch (err) {
        issues.push({ name: img.file.name, reason: errorMessage(err, "Upload failed.") });
      }
    }
    setProgress(null);
    setProblems(issues);
    setBusy(false);
    onUploaded();
  };

  return (
    <div className="flex flex-col gap-2">
      <ImageDropzone
        onFiles={add}
        busy={busy}
        disabled={busy}
        remaining={inspection.max_images - inspection.image_count}
      />
      {progress ? (
        <p role="status" className="text-muted-foreground text-xs">
          {progress}
        </p>
      ) : null}
      {problems.length > 0 ? (
        <ul role="alert" className="text-destructive space-y-1 text-xs">
          {problems.map((p, i) => (
            <li key={`${p.name}-${i}`}>
              <span className="font-medium">{p.name}</span>: {p.reason}
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}

export function InspectionDetail({ id, justSaved }: { id: string; justSaved: boolean }) {
  const router = useRouter();
  const analysisAvailable = useAnalysisAvailable();
  const resource = useApi((signal) => api.inspection(id, signal), [id]);
  const [editing, setEditing] = React.useState(false);
  const [statusBusy, setStatusBusy] = React.useState(false);
  const [statusError, setStatusError] = React.useState<string | null>(null);
  const [analysisMessage, setAnalysisMessage] = React.useState<string | null>(null);
  const [analysisBusy, setAnalysisBusy] = React.useState(false);
  const [confirmDelete, setConfirmDelete] = React.useState(false);
  const [deleting, setDeleting] = React.useState(false);
  const [deleteError, setDeleteError] = React.useState<string | null>(null);

  const inspection = resource.data;
  const imagePaths = React.useMemo(
    () => inspection?.images.map((i) => i.content_url) ?? [],
    [inspection],
  );
  const { urls } = usePrivateImages(imagePaths);

  if (resource.status === "error" && !inspection) {
    const notFound = resource.error.status === 404 || resource.error.status === 422;
    return (
      <div className="flex flex-col gap-6">
        <Button asChild variant="ghost" size="sm" className="self-start">
          <Link href="/inspections">
            <ArrowLeft aria-hidden="true" />
            All inspections
          </Link>
        </Button>
        <ErrorState
          title={notFound ? "Inspection not found" : "Could not load this inspection"}
          description={
            notFound
              ? "This inspection does not exist or is not available to your account."
              : resource.error.message
          }
          onRetry={notFound ? undefined : resource.reload}
        />
      </div>
    );
  }

  if (!inspection) {
    return (
      <div className="flex flex-col gap-6" role="status" aria-label="Loading inspection">
        <Skeleton className="h-8 w-40" />
        <Skeleton className="h-20 w-full" />
        <Skeleton className="h-96 w-full" />
      </div>
    );
  }

  const setStatus = async (status: "draft" | "ready") => {
    setStatusBusy(true);
    setStatusError(null);
    try {
      resource.setData(await api.updateInspection(inspection.id, { status }));
    } catch (err) {
      setStatusError(errorMessage(err, "The status could not be changed."));
    } finally {
      setStatusBusy(false);
    }
  };

  const requestAnalysis = async () => {
    setAnalysisBusy(true);
    try {
      const run = await api.requestAnalysis(inspection.id);
      setAnalysisMessage(null);
      resource.setData({ ...inspection, latest_run_status: run.status });
    } catch (err) {
      setAnalysisMessage(
        isApiError(err) && err.code === "ANALYSIS_UNAVAILABLE"
          ? ANALYSIS_UNAVAILABLE_MESSAGE
          : errorMessage(err, "Analysis could not be requested."),
      );
    } finally {
      setAnalysisBusy(false);
    }
  };

  const deleteInspection = async () => {
    setDeleting(true);
    setDeleteError(null);
    try {
      await api.deleteInspection(inspection.id);
      router.replace("/inspections");
    } catch (err) {
      setDeleteError(errorMessage(err, "The inspection could not be deleted."));
      setDeleting(false);
    }
  };

  const viewerImages = inspection.images
    .filter((img) => urls[img.content_url])
    .map((img) => ({
      id: img.id,
      src: urls[img.content_url]!,
      name: img.original_filename,
      width: img.width,
      height: img.height,
    }));
  const isDraft = inspection.status === "draft";

  return (
    <div className="flex flex-col gap-6">
      <Button asChild variant="ghost" size="sm" className="self-start">
        <Link href="/inspections">
          <ArrowLeft aria-hidden="true" />
          All inspections
        </Link>
      </Button>

      <PageHeader
        title={inspection.title}
        meta={<StatusBadge status={isDraft ? "draft" : "ready"} />}
        description={
          <>
            Created {formatDateTime(inspection.created_at)} · Updated{" "}
            {formatDateTime(inspection.updated_at)}
          </>
        }
        actions={
          <>
            <Button asChild variant="secondary">
              <Link href={`/inspections/${encodeURIComponent(inspection.id)}/report`}>
                <FileText aria-hidden="true" />
                Report
              </Link>
            </Button>
            <Button
              variant="destructive"
              onClick={() => {
                setDeleteError(null);
                setConfirmDelete(true);
              }}
            >
              <Trash2 aria-hidden="true" />
              Delete
            </Button>
          </>
        }
      />

      {justSaved ? (
        <Notice tone="info" role="status" title="Inspection saved">
          {analysisAvailable ? SAVED_MESSAGE : ANALYSIS_UNAVAILABLE_MESSAGE}
        </Notice>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-[1fr_1.2fr]">
        <Card>
          <CardHeader className="flex-row items-start justify-between gap-4">
            <div className="flex flex-col gap-1.5">
              <CardTitle as="h2">Details</CardTitle>
              <CardDescription>Title, notes and vehicle.</CardDescription>
            </div>
            {!editing ? (
              <Button variant="ghost" size="sm" onClick={() => setEditing(true)}>
                <Pencil aria-hidden="true" />
                Edit
              </Button>
            ) : null}
          </CardHeader>
          <CardContent>
            {editing ? (
              <DetailsEditor
                inspection={inspection}
                onSaved={(updated) => {
                  resource.setData(updated);
                  setEditing(false);
                }}
                onCancel={() => setEditing(false)}
              />
            ) : (
              <dl className="grid gap-3 text-sm">
                <div className="rounded-lg border bg-[#0b1220] p-3">
                  <dt className="text-muted-foreground text-xs">Vehicle</dt>
                  <dd className="mt-1 font-medium" data-testid="inspection-vehicle">
                    {vehicleLabel(inspection.vehicle)}
                    {inspection.vehicle?.body_type ? ` · ${inspection.vehicle.body_type}` : ""}
                  </dd>
                </div>
                <div className="rounded-lg border bg-[#0b1220] p-3">
                  <dt className="text-muted-foreground text-xs">Notes</dt>
                  <dd className="mt-1 whitespace-pre-wrap">
                    {inspection.notes ?? <span className="text-muted-foreground">No notes</span>}
                  </dd>
                </div>
              </dl>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle as="h2">Status</CardTitle>
            <CardDescription>
              Drafts can be edited and receive more photos. Mark an inspection ready once its photos
              are complete.
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-4">
            <div className="flex flex-wrap items-center gap-3">
              {isDraft ? (
                <Button onClick={() => void setStatus("ready")} disabled={statusBusy}>
                  {statusBusy ? (
                    <LoaderCircle aria-hidden="true" className="animate-spin" />
                  ) : (
                    <CircleCheck aria-hidden="true" />
                  )}
                  Mark as ready
                </Button>
              ) : (
                <Button
                  variant="secondary"
                  onClick={() => void setStatus("draft")}
                  disabled={statusBusy}
                >
                  <CircleDashed aria-hidden="true" />
                  Return to draft
                </Button>
              )}
              <Button
                variant="secondary"
                onClick={() => void requestAnalysis()}
                disabled={analysisBusy || isUnfinished(inspection.latest_run_status)}
              >
                {analysisBusy ? (
                  <LoaderCircle aria-hidden="true" className="animate-spin" />
                ) : (
                  <ScanSearch aria-hidden="true" />
                )}
                Request analysis
              </Button>
            </div>
            {statusError ? (
              <p role="alert" className="text-destructive text-sm font-medium">
                {statusError}
              </p>
            ) : null}
            {analysisMessage ? (
              <Notice tone="preview" role="status" title="Analysis unavailable">
                {analysisMessage}
              </Notice>
            ) : null}
            <p className="text-muted-foreground text-xs">
              {inspection.latest_run_status
                ? `Analysis status: ${runStatusText(inspection.latest_run_status)}.`
                : "Analysis status: not run. No detections, severities or costs exist for this inspection."}
            </p>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle as="h2">
            Photos ({inspection.image_count} of {inspection.max_images})
          </CardTitle>
          <CardDescription>
            {isDraft
              ? "Add or remove photos while the inspection is a draft."
              : "Return the inspection to draft to add or remove photos."}
          </CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-5">
          {isDraft && inspection.image_count < inspection.max_images ? (
            <AddPhotos inspection={inspection} onUploaded={resource.reload} />
          ) : null}
          {inspection.images.length > 0 ? (
            <PhotoList
              inspection={inspection}
              onDeleted={(imageId) =>
                resource.setData({
                  ...inspection,
                  images: inspection.images.filter((i) => i.id !== imageId),
                  image_count: inspection.image_count - 1,
                })
              }
            />
          ) : null}
        </CardContent>
      </Card>

      <section aria-labelledby="viewer-title" className="flex flex-col gap-3">
        <h2 id="viewer-title" className="text-lg font-semibold">
          Results viewer
        </h2>
        <AnalysisResults
          inspectionId={inspection.id}
          runStatus={inspection.latest_run_status}
          images={viewerImages}
          onStatus={(status) => resource.setData({ ...inspection, latest_run_status: status })}
        />
      </section>

      <ConfirmDialog
        open={confirmDelete}
        onOpenChange={setConfirmDelete}
        title="Delete this inspection?"
        description={
          <>
            “{inspection.title}” and its {inspection.image_count} photo
            {inspection.image_count === 1 ? "" : "s"} will be permanently deleted. This cannot be
            undone. The vehicle record is kept.
          </>
        }
        confirmLabel="Delete inspection"
        onConfirm={deleteInspection}
        busy={deleting}
        error={deleteError}
      />
    </div>
  );
}
