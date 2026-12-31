"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { LoaderCircle, LogIn } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import * as React from "react";
import { useForm } from "react-hook-form";

import { Notice } from "@/components/feedback/notice";
import { Button } from "@/components/ui/button";
import { describedBy, FormField } from "@/components/ui/form-field";
import { Input } from "@/components/ui/input";
import { PasswordInput } from "@/components/ui/password-input";
import { loginSchema, type LoginValues } from "@/features/auth/schemas";
import { safeNextPath, useSession } from "@/features/auth/session-provider";
import { isApiError } from "@/lib/api/client";

function loginErrorMessage(error: unknown): string {
  if (!isApiError(error)) return "Sign-in failed. Please try again.";
  if (error.isUnreachable) {
    return "The AutoInspect AI backend is not reachable. Check that it is running and try again.";
  }
  if (error.code === "TOO_MANY_ATTEMPTS") {
    const minutes = Math.max(1, Math.ceil((error.problem?.retry_after ?? 60) / 60));
    return `Too many failed attempts. Please wait about ${minutes} minute${minutes === 1 ? "" : "s"} and try again.`;
  }
  return error.message;
}

export function LoginForm() {
  const { state, signIn } = useSession();
  const router = useRouter();
  const params = useSearchParams();
  const next = safeNextPath(params.get("next"));
  const expired = params.get("reason") === "expired";
  const [serverError, setServerError] = React.useState<string | null>(null);

  const {
    register,
    handleSubmit,
    resetField,
    setFocus,
    formState: { errors, isSubmitting },
  } = useForm<LoginValues>({
    resolver: zodResolver(loginSchema),
    defaultValues: { email: "", password: "" },
  });

  // Already signed in (e.g. opened /login in a new tab): go straight to the app.
  React.useEffect(() => {
    if (state.status === "authenticated") router.replace(next);
  }, [state.status, next, router]);

  const onSubmit = async (values: LoginValues) => {
    setServerError(null);
    try {
      await signIn(values.email, values.password);
      router.replace(next);
    } catch (error) {
      resetField("password");
      setServerError(loginErrorMessage(error));
      setFocus("password");
    }
  };

  return (
    <form noValidate onSubmit={handleSubmit(onSubmit)} className="flex flex-col gap-5">
      {expired && !serverError ? (
        <Notice tone="warning" role="status" title="Your session has ended">
          For your security you were signed out. Please sign in again to continue.
        </Notice>
      ) : null}
      {serverError ? (
        <div role="alert">
          <Notice tone="warning" title="Could not sign in">
            {serverError}
          </Notice>
        </div>
      ) : null}

      <FormField id="email" label="Email" error={errors.email?.message}>
        <Input
          id="email"
          type="email"
          autoComplete="email"
          aria-invalid={!!errors.email}
          aria-describedby={describedBy("email", undefined, errors.email?.message)}
          {...register("email")}
        />
      </FormField>
      <FormField id="password" label="Password" error={errors.password?.message}>
        <PasswordInput
          id="password"
          autoComplete="current-password"
          aria-invalid={!!errors.password}
          aria-describedby={describedBy("password", undefined, errors.password?.message)}
          {...register("password")}
        />
      </FormField>

      <Button type="submit" className="w-full" disabled={isSubmitting}>
        {isSubmitting ? (
          <LoaderCircle aria-hidden="true" className="animate-spin" />
        ) : (
          <LogIn aria-hidden="true" />
        )}
        {isSubmitting ? "Signing in…" : "Sign in"}
      </Button>
    </form>
  );
}
