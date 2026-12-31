"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { Car, KeyRound, LoaderCircle, LogOut, ShieldCheck, Trash2, User } from "lucide-react";
import { useRouter } from "next/navigation";
import * as React from "react";
import { useForm } from "react-hook-form";

import { Notice } from "@/components/feedback/notice";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { describedBy, FormField } from "@/components/ui/form-field";
import { Input } from "@/components/ui/input";
import { PasswordInput } from "@/components/ui/password-input";
import {
  changePasswordSchema,
  PASSWORD_HINT,
  type ChangePasswordValues,
} from "@/features/auth/schemas";
import { useCurrentUser, useSession } from "@/features/auth/session-provider";
import { formatDateTime, vehicleLabel } from "@/features/inspections/messages";
import { errorMessage, isApiError } from "@/lib/api/client";
import { api } from "@/lib/api/endpoints";
import type { Vehicle } from "@/lib/api/schemas";
import { useApi } from "@/lib/api/use-api";

function ProfileCard() {
  const user = useCurrentUser();
  const { setUser } = useSession();
  const [name, setName] = React.useState(user.full_name ?? "");
  const [busy, setBusy] = React.useState(false);
  const [message, setMessage] = React.useState<{ ok: boolean; text: string } | null>(null);

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    if (name.trim().length < 2) {
      setMessage({ ok: false, text: "Enter your full name (at least 2 characters)." });
      return;
    }
    setBusy(true);
    setMessage(null);
    try {
      setUser(await api.updateProfile(name.trim()));
      setMessage({ ok: true, text: "Profile updated." });
    } catch (err) {
      setMessage({ ok: false, text: errorMessage(err, "The profile could not be updated.") });
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle as="h2" className="flex items-center gap-2">
          <User aria-hidden="true" className="text-highlight size-4" />
          Profile
        </CardTitle>
        <CardDescription>
          Your name and email address. Member since {formatDateTime(user.created_at)}.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={save} className="flex flex-col gap-4" aria-label="Profile">
          <FormField id="settings-name" label="Full name">
            <Input
              id="settings-name"
              autoComplete="name"
              value={name}
              maxLength={120}
              onChange={(e) => setName(e.target.value)}
            />
          </FormField>
          <FormField
            id="settings-email"
            label="Email"
            hint="Your email address is used to sign in and cannot be changed here."
          >
            <Input
              id="settings-email"
              type="email"
              value={user.email}
              readOnly
              aria-describedby="settings-email-hint"
            />
          </FormField>
          {message ? (
            <p
              role={message.ok ? "status" : "alert"}
              className={message.ok ? "text-sm text-emerald-200" : "text-destructive text-sm"}
            >
              {message.text}
            </p>
          ) : null}
          <Button type="submit" className="self-start" disabled={busy || name === user.full_name}>
            {busy ? <LoaderCircle aria-hidden="true" className="animate-spin" /> : null}
            Save changes
          </Button>
        </form>
      </CardContent>
    </Card>
  );
}

function SecurityCard() {
  const { clear } = useSession();
  const router = useRouter();
  const [done, setDone] = React.useState<string | null>(null);
  const [serverError, setServerError] = React.useState<string | null>(null);
  const [signingOutAll, setSigningOutAll] = React.useState(false);
  const {
    register,
    handleSubmit,
    reset,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<ChangePasswordValues>({
    resolver: zodResolver(changePasswordSchema),
    defaultValues: { currentPassword: "", newPassword: "", confirmPassword: "" },
  });

  const onSubmit = async (v: ChangePasswordValues) => {
    setDone(null);
    setServerError(null);
    try {
      await api.changePassword(v.currentPassword, v.newPassword);
      reset();
      setDone("Password changed. Your other sessions were signed out.");
    } catch (err) {
      if (isApiError(err) && err.code === "INVALID_CREDENTIALS") {
        setError("currentPassword", { message: "The current password is incorrect." });
      } else if (isApiError(err) && err.code === "WEAK_PASSWORD") {
        setError("newPassword", { message: err.message });
      } else {
        setServerError(errorMessage(err, "The password could not be changed."));
      }
    }
  };

  const signOutEverywhere = async () => {
    setSigningOutAll(true);
    try {
      await api.logoutAll();
    } catch {
      // The local session is cleared regardless.
    }
    clear("signed_out");
    router.replace("/login");
  };

  const field = (name: keyof ChangePasswordValues, hint?: string) => ({
    id: name,
    "aria-invalid": !!errors[name],
    "aria-describedby": describedBy(name, hint, errors[name]?.message),
    ...register(name),
  });

  return (
    <Card>
      <CardHeader>
        <CardTitle as="h2" className="flex items-center gap-2">
          <KeyRound aria-hidden="true" className="text-highlight size-4" />
          Security
        </CardTitle>
        <CardDescription>Password and active sessions.</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-5">
        <form
          noValidate
          onSubmit={handleSubmit(onSubmit)}
          className="flex flex-col gap-4"
          aria-label="Change password"
        >
          <FormField
            id="currentPassword"
            label="Current password"
            error={errors.currentPassword?.message}
          >
            <PasswordInput autoComplete="current-password" {...field("currentPassword")} />
          </FormField>
          <FormField
            id="newPassword"
            label="New password"
            hint={PASSWORD_HINT}
            error={errors.newPassword?.message}
          >
            <PasswordInput autoComplete="new-password" {...field("newPassword", PASSWORD_HINT)} />
          </FormField>
          <FormField
            id="confirmPassword"
            label="Confirm new password"
            error={errors.confirmPassword?.message}
          >
            <PasswordInput autoComplete="new-password" {...field("confirmPassword")} />
          </FormField>
          {done ? (
            <p role="status" className="text-sm text-emerald-200">
              {done}
            </p>
          ) : null}
          {serverError ? (
            <p role="alert" className="text-destructive text-sm">
              {serverError}
            </p>
          ) : null}
          <Button type="submit" variant="secondary" className="self-start" disabled={isSubmitting}>
            {isSubmitting ? <LoaderCircle aria-hidden="true" className="animate-spin" /> : null}
            Change password
          </Button>
        </form>
        <div className="flex flex-col gap-3 border-t pt-4 sm:flex-row sm:items-center sm:justify-between">
          <p className="text-muted-foreground text-sm">
            Sign out of AutoInspect AI on every browser and device, including this one.
          </p>
          <Button
            variant="secondary"
            onClick={() => void signOutEverywhere()}
            disabled={signingOutAll}
          >
            <LogOut aria-hidden="true" />
            Sign out everywhere
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}

function VehiclesCard() {
  const vehicles = useApi((signal) => api.vehicles(signal), []);
  const [target, setTarget] = React.useState<Vehicle | null>(null);
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  const remove = async () => {
    if (!target) return;
    setBusy(true);
    setError(null);
    try {
      await api.deleteVehicle(target.id);
      setTarget(null);
      vehicles.reload();
    } catch (err) {
      setError(errorMessage(err, "The vehicle could not be deleted."));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card className="lg:col-span-2">
      <CardHeader>
        <CardTitle as="h2" className="flex items-center gap-2">
          <Car aria-hidden="true" className="text-highlight size-4" />
          Saved vehicles
        </CardTitle>
        <CardDescription>
          Vehicles are created from the inspection form. Deleting a vehicle keeps its inspections.
        </CardDescription>
      </CardHeader>
      <CardContent>
        {vehicles.status === "error" && !vehicles.data ? (
          <p role="alert" className="text-destructive text-sm">
            {vehicles.error.message}
          </p>
        ) : !vehicles.data ? (
          <p className="text-muted-foreground text-sm" role="status">
            Loading vehicles…
          </p>
        ) : vehicles.data.items.length === 0 ? (
          <p className="text-muted-foreground text-sm">No saved vehicles yet.</p>
        ) : (
          <ul className="grid gap-2 sm:grid-cols-2" aria-label="Saved vehicles">
            {vehicles.data.items.map((v) => (
              <li
                key={v.id}
                className="flex items-center justify-between gap-3 rounded-lg border bg-[#0b1220] px-3 py-2 text-sm"
              >
                <div className="min-w-0">
                  <p className="truncate font-medium">{vehicleLabel(v)}</p>
                  <p className="text-muted-foreground text-xs">
                    {v.inspection_count} inspection{v.inspection_count === 1 ? "" : "s"}
                  </p>
                </div>
                <Button
                  variant="ghost"
                  size="icon-sm"
                  className="hover:text-destructive"
                  aria-label={`Delete vehicle ${vehicleLabel(v)}`}
                  onClick={() => {
                    setError(null);
                    setTarget(v);
                  }}
                >
                  <Trash2 />
                </Button>
              </li>
            ))}
          </ul>
        )}
        <ConfirmDialog
          open={target !== null}
          onOpenChange={(o) => !o && setTarget(null)}
          title="Delete this vehicle?"
          description={
            <>
              “{target ? vehicleLabel(target) : ""}” will be removed. Its{" "}
              {target?.inspection_count ?? 0} inspection(s) are kept without a vehicle.
            </>
          }
          confirmLabel="Delete vehicle"
          onConfirm={remove}
          busy={busy}
          error={error}
        />
      </CardContent>
    </Card>
  );
}

function PrivacyCard() {
  const { clear } = useSession();
  const router = useRouter();
  const [open, setOpen] = React.useState(false);
  const [password, setPassword] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  const remove = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.deleteAccount(password);
      clear("signed_out");
      router.replace("/login");
    } catch (err) {
      setError(
        isApiError(err) && err.code === "INVALID_CREDENTIALS"
          ? "The password is incorrect."
          : errorMessage(err, "The account could not be deleted."),
      );
      setBusy(false);
    }
  };

  return (
    <Card className="lg:col-span-2">
      <CardHeader>
        <CardTitle as="h2" className="flex items-center gap-2">
          <ShieldCheck aria-hidden="true" className="text-highlight size-4" />
          Data &amp; privacy
        </CardTitle>
        <CardDescription>How your vehicle images are handled.</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-5">
        <ul className="text-muted-foreground grid gap-3 text-sm md:grid-cols-3">
          <li className="rounded-lg border p-4">
            Location and device metadata (EXIF) is removed from photos when they are saved.
          </li>
          <li className="rounded-lg border p-4">
            Photos are private to your account and served only after an ownership check.
          </li>
          <li className="rounded-lg border p-4">
            Your images are not used for model training without separate, explicit consent.
          </li>
        </ul>
        <div className="border-destructive/25 flex flex-col gap-3 rounded-lg border p-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <p className="text-sm font-medium">Delete account and data</p>
            <p className="text-muted-foreground text-sm">
              Permanently removes your account, inspections, vehicles and photos.
            </p>
          </div>
          <Button
            variant="destructive"
            onClick={() => {
              setPassword("");
              setError(null);
              setOpen(true);
            }}
          >
            <Trash2 aria-hidden="true" />
            Delete account
          </Button>
        </div>
        <ConfirmDialog
          open={open}
          onOpenChange={setOpen}
          title="Delete your account?"
          description="Your account, inspections, vehicles and photos will be permanently deleted. This cannot be undone."
          confirmLabel="Delete account"
          onConfirm={remove}
          busy={busy}
          error={error}
          confirmDisabled={password.length === 0}
        >
          <FormField id="delete-password" label="Confirm with your password">
            <PasswordInput
              id="delete-password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </FormField>
        </ConfirmDialog>
      </CardContent>
    </Card>
  );
}

export function SettingsContent() {
  return (
    <div className="flex flex-col gap-6">
      <Notice tone="scope" title="Your data stays on this AutoInspect AI server">
        Inspections and photos are stored by the backend you are connected to. Nothing is shared
        with third parties.
      </Notice>
      <div className="grid gap-6 lg:grid-cols-2">
        <ProfileCard />
        <SecurityCard />
        <VehiclesCard />
        <PrivacyCard />
      </div>
    </div>
  );
}
