"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { Camera, LoaderCircle, RotateCcw, Save, TriangleAlert } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import * as React from "react";
import { useForm, useWatch } from "react-hook-form";

import { Notice } from "@/components/feedback/notice";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { describedBy, FormField } from "@/components/ui/form-field";
import { Input, NativeSelect, Textarea } from "@/components/ui/input";
import { ImageDropzone } from "@/features/inspections/components/image-dropzone";
import {
  ImagePreviewGrid,
  type UploadState,
} from "@/features/inspections/components/image-preview-grid";
import {
  BODY_TYPES,
  MAX_IMAGES_PER_INSPECTION,
  type ViewAngle,
} from "@/features/inspections/constants";
import {
  prepareImages,
  type LocalImage,
  type RejectedFile,
} from "@/features/inspections/local-images";
import { vehicleLabel } from "@/features/inspections/messages";
import {
  emptyVehicleInfo,
  vehicleInfoSchema,
  type VehicleInfoValues,
} from "@/features/inspections/schema";
import { isApiError } from "@/lib/api/client";
import { api } from "@/lib/api/endpoints";
import { useApi } from "@/lib/api/use-api";
import { newClientId } from "@/lib/utils";

const photoTips = [
  "Photograph the whole vehicle side and the damaged area itself.",
  "Use even daylight; avoid strong reflections and deep shadows.",
  "Keep the camera steady and the damage in focus.",
  "Avoid capturing licence plates or people where possible.",
];

type Phase = "editing" | "saving" | "partial";

function uploadErrorMessage(error: unknown): string {
  if (!isApiError(error)) return "Upload failed.";
  if (error.isUnreachable) return "The server could not be reached. Retry when it is back.";
  return error.message;
}

/**
 * Create an inspection, upload its photos and mark it ready.
 *
 * Retries are safe: the inspection id is generated once per form and sent with every create
 * request (the API returns the existing record instead of creating a duplicate), and photos
 * that were already uploaded are skipped.
 */
export function NewInspectionForm() {
  const router = useRouter();
  const [images, setImages] = React.useState<LocalImage[]>([]);
  const [rejected, setRejected] = React.useState<RejectedFile[]>([]);
  const [busy, setBusy] = React.useState(false);
  const [imageError, setImageError] = React.useState<string | null>(null);
  const [phase, setPhase] = React.useState<Phase>("editing");
  const [uploads, setUploads] = React.useState<Record<string, UploadState>>({});
  const [saveError, setSaveError] = React.useState<string | null>(null);
  // One id per form: every retry re-sends it, so the API never creates a duplicate.
  const [inspectionId, setInspectionId] = React.useState(newClientId);
  const [createdId, setCreatedId] = React.useState<string | null>(null);
  const vehicles = useApi((signal) => api.vehicles(signal), []);

  const {
    register,
    handleSubmit,
    reset,
    control,
    formState: { errors },
  } = useForm<VehicleInfoValues>({
    resolver: zodResolver(vehicleInfoSchema),
    defaultValues: emptyVehicleInfo,
  });
  const selectedVehicleId = useWatch({ control, name: "vehicleId" });
  const saving = phase === "saving";
  const locked = saving || createdId !== null;

  // Revoke every object URL when the form unmounts.
  const imagesRef = React.useRef(images);
  React.useEffect(() => {
    imagesRef.current = images;
  }, [images]);
  React.useEffect(() => () => imagesRef.current.forEach((i) => URL.revokeObjectURL(i.url)), []);

  const addFiles = async (files: File[]) => {
    setBusy(true);
    try {
      const result = await prepareImages(files, images);
      setImages((prev) => [...prev, ...result.accepted]);
      setRejected(result.rejected);
      if (result.accepted.length > 0) setImageError(null);
    } finally {
      setBusy(false);
    }
  };

  const removeImage = (id: string) => {
    setImages((prev) => {
      const target = prev.find((i) => i.id === id);
      if (target) URL.revokeObjectURL(target.url);
      return prev.filter((i) => i.id !== id);
    });
    setUploads((prev) => {
      const next = { ...prev };
      delete next[id];
      return next;
    });
  };

  const setView = (id: string, view: ViewAngle | "") => {
    setImages((prev) => prev.map((i) => (i.id === id ? { ...i, view } : i)));
  };

  const resetAll = () => {
    images.forEach((i) => URL.revokeObjectURL(i.url));
    setImages([]);
    setRejected([]);
    setImageError(null);
    setUploads({});
    setSaveError(null);
    setPhase("editing");
    setCreatedId(null);
    setInspectionId(newClientId());
    reset(emptyVehicleInfo);
  };

  const setUpload = (id: string, state: UploadState) =>
    setUploads((prev) => ({ ...prev, [id]: state }));

  const save = async (values: VehicleInfoValues) => {
    if (images.length === 0) {
      setImageError("Add at least one photo of the vehicle.");
      return;
    }
    setPhase("saving");
    setSaveError(null);

    // 1. Create the inspection (idempotent by client-generated id).
    if (!createdId) {
      const details = {
        make: values.make || null,
        model: values.model || null,
        year: values.year ? Number(values.year) : null,
        body_type: values.bodyType || null,
        nickname: values.nickname || null,
      };
      const hasDetails = Object.values(details).some((v) => v !== null);
      try {
        await api.createInspection({
          id: inspectionId,
          title: values.title || null,
          notes: values.notes || null,
          vehicle_id: values.vehicleId || null,
          vehicle: !values.vehicleId && hasDetails ? details : null,
        });
        setCreatedId(inspectionId);
      } catch (error) {
        setPhase("editing");
        setSaveError(
          isApiError(error) && error.isUnreachable
            ? "The inspection could not be saved because the server is not reachable. Nothing was lost: try again when it is back."
            : `The inspection could not be saved. ${isApiError(error) ? error.message : ""}`,
        );
        return;
      }
    }

    // 2. Upload photos one at a time (skipping those already uploaded).
    let failures = 0;
    for (const img of images) {
      if (uploads[img.id]?.state === "uploaded") continue;
      setUpload(img.id, { state: "uploading", progress: 0 });
      try {
        await api.uploadImage(inspectionId, img.file, img.view || null, (p) =>
          setUpload(img.id, { state: "uploading", progress: p }),
        );
        setUpload(img.id, { state: "uploaded" });
      } catch (error) {
        // A duplicate on retry means an earlier attempt stored it but the reply was lost.
        if (isApiError(error) && error.code === "IMAGE_DUPLICATE") {
          setUpload(img.id, { state: "uploaded" });
          continue;
        }
        failures += 1;
        setUpload(img.id, { state: "failed", error: uploadErrorMessage(error) });
      }
    }

    if (failures > 0) {
      setPhase("partial");
      return;
    }

    // 3. All photos stored: mark the inspection ready and open it.
    try {
      await api.updateInspection(inspectionId, { status: "ready" });
    } catch {
      // Still saved as a draft; the detail page lets the user mark it ready later.
    }
    router.push(`/inspections/${inspectionId}?saved=1`);
  };

  const onInvalid = () => {
    if (images.length === 0) setImageError("Add at least one photo of the vehicle.");
  };

  const fieldProps = (name: keyof VehicleInfoValues) => ({
    id: name,
    "aria-invalid": !!errors[name],
    "aria-describedby": describedBy(name, undefined, errors[name]?.message),
    disabled: locked,
    ...register(name),
  });

  const failedCount = Object.values(uploads).filter((u) => u.state === "failed").length;
  const savedVehicles = vehicles.data?.items ?? [];

  return (
    <div className="flex flex-col gap-6">
      <form
        noValidate
        onSubmit={handleSubmit(save, onInvalid)}
        className="flex flex-col gap-6"
        aria-label="New inspection"
        aria-busy={saving}
      >
        <Card>
          <CardHeader>
            <CardTitle as="h2">Vehicle information</CardTitle>
            <CardDescription>
              Optional context for the inspection. Licence plates and VINs are not collected.
            </CardDescription>
          </CardHeader>
          <CardContent className="grid gap-5 sm:grid-cols-2">
            <FormField
              id="title"
              label="Inspection title"
              optional
              error={errors.title?.message}
              className="sm:col-span-2"
            >
              <Input
                placeholder="e.g. Rear bumper after parking incident"
                {...fieldProps("title")}
              />
            </FormField>
            <FormField
              id="notes"
              label="Notes"
              optional
              error={errors.notes?.message}
              className="sm:col-span-2"
            >
              <Textarea
                placeholder="Anything you want to remember about this inspection"
                {...fieldProps("notes")}
              />
            </FormField>
            {savedVehicles.length > 0 ? (
              <FormField id="vehicleId" label="Vehicle" className="sm:col-span-2">
                <NativeSelect {...fieldProps("vehicleId")}>
                  <option value="">Enter vehicle details below</option>
                  {savedVehicles.map((v) => (
                    <option key={v.id} value={v.id}>
                      {vehicleLabel(v)}
                    </option>
                  ))}
                </NativeSelect>
              </FormField>
            ) : null}
            {selectedVehicleId ? null : (
              <>
                <FormField id="make" label="Make" optional error={errors.make?.message}>
                  <Input autoComplete="off" placeholder="e.g. Toyota" {...fieldProps("make")} />
                </FormField>
                <FormField id="model" label="Model" optional error={errors.model?.message}>
                  <Input autoComplete="off" placeholder="e.g. Corolla" {...fieldProps("model")} />
                </FormField>
                <FormField id="year" label="Model year" optional error={errors.year?.message}>
                  <Input
                    inputMode="numeric"
                    maxLength={4}
                    placeholder="e.g. 2019"
                    {...fieldProps("year")}
                  />
                </FormField>
                <FormField
                  id="bodyType"
                  label="Body type"
                  optional
                  error={errors.bodyType?.message}
                >
                  <NativeSelect {...fieldProps("bodyType")}>
                    <option value="">Not specified</option>
                    {BODY_TYPES.map((b) => (
                      <option key={b.value} value={b.value}>
                        {b.label}
                      </option>
                    ))}
                  </NativeSelect>
                </FormField>
                <FormField
                  id="nickname"
                  label="Nickname"
                  optional
                  error={errors.nickname?.message}
                  className="sm:col-span-2"
                >
                  <Input
                    autoComplete="off"
                    placeholder="e.g. Family car"
                    {...fieldProps("nickname")}
                  />
                </FormField>
              </>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle as="h2">Vehicle photos</CardTitle>
            <CardDescription>
              Add up to {MAX_IMAGES_PER_INSPECTION} exterior photos. Location and camera metadata
              are removed when photos are saved.
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-5">
            <div className="grid gap-5 lg:grid-cols-[1.5fr_1fr]">
              <div className="flex flex-col gap-2">
                <ImageDropzone
                  onFiles={addFiles}
                  busy={busy}
                  disabled={busy || locked}
                  remaining={MAX_IMAGES_PER_INSPECTION - images.length}
                  invalid={!!imageError}
                  describedBy={imageError ? "images-error" : undefined}
                />
                {imageError ? (
                  <p
                    id="images-error"
                    role="alert"
                    className="text-destructive text-xs font-medium"
                  >
                    {imageError}
                  </p>
                ) : null}
              </div>
              <div className="rounded-xl border bg-white/[0.015] p-4">
                <p className="flex items-center gap-2 text-sm font-medium">
                  <Camera aria-hidden="true" className="text-highlight size-4" />
                  Photo tips
                </p>
                <ul className="text-muted-foreground mt-3 list-disc space-y-1.5 pl-5 text-xs leading-relaxed">
                  {photoTips.map((t) => (
                    <li key={t}>{t}</li>
                  ))}
                </ul>
              </div>
            </div>

            {rejected.length > 0 ? (
              <div
                role="alert"
                className="border-warning/30 bg-warning/[0.06] rounded-xl border p-4"
              >
                <p className="flex items-center gap-2 text-sm font-medium">
                  <TriangleAlert aria-hidden="true" className="text-warning size-4" />
                  {rejected.length === 1
                    ? "1 file was not added"
                    : `${rejected.length} files were not added`}
                </p>
                <ul className="text-muted-foreground mt-2 space-y-1 text-xs">
                  {rejected.map((r, i) => (
                    <li key={`${r.name}-${i}`}>
                      <span className="text-foreground font-medium">{r.name}</span>: {r.reason}
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}

            {images.length > 0 ? (
              <ImagePreviewGrid
                images={images}
                onRemove={removeImage}
                onViewChange={setView}
                uploads={uploads}
                locked={saving}
              />
            ) : null}
          </CardContent>
        </Card>

        {saveError ? (
          <div role="alert">
            <Notice tone="warning" title="Not saved">
              {saveError}
            </Notice>
          </div>
        ) : null}

        {phase === "partial" && createdId ? (
          <div role="alert">
            <Notice
              tone="warning"
              title={`${failedCount} photo${failedCount === 1 ? "" : "s"} could not be uploaded`}
            >
              The inspection was saved as a draft and the other photos are stored. Retry the failed
              uploads, remove those photos and save again, or{" "}
              <Link href={`/inspections/${createdId}`} className="text-highlight underline">
                open the draft
              </Link>{" "}
              to continue later.
            </Notice>
          </div>
        ) : null}

        <div className="flex flex-col-reverse gap-3 sm:flex-row sm:items-center sm:justify-between">
          <Button type="button" variant="ghost" onClick={resetAll} disabled={saving}>
            <RotateCcw aria-hidden="true" />
            {createdId ? "Start another inspection" : "Clear form"}
          </Button>
          <Button type="submit" disabled={busy || saving}>
            {saving ? (
              <LoaderCircle aria-hidden="true" className="animate-spin" />
            ) : (
              <Save aria-hidden="true" />
            )}
            {saving ? "Saving…" : phase === "partial" ? "Retry failed uploads" : "Save inspection"}
          </Button>
        </div>
      </form>
    </div>
  );
}
