"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { LoaderCircle, UserPlus } from "lucide-react";
import { useRouter } from "next/navigation";
import * as React from "react";
import { useForm } from "react-hook-form";

import { Notice } from "@/components/feedback/notice";
import { Button } from "@/components/ui/button";
import { describedBy, FormField } from "@/components/ui/form-field";
import { Input } from "@/components/ui/input";
import { PasswordInput } from "@/components/ui/password-input";
import { PASSWORD_HINT, registerSchema, type RegisterValues } from "@/features/auth/schemas";
import { useSession } from "@/features/auth/session-provider";
import { isApiError } from "@/lib/api/client";

export function RegisterForm() {
  const { state, signUp } = useSession();
  const router = useRouter();
  const [serverError, setServerError] = React.useState<string | null>(null);
  const {
    register,
    handleSubmit,
    resetField,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<RegisterValues>({
    resolver: zodResolver(registerSchema),
    defaultValues: {
      fullName: "",
      email: "",
      password: "",
      confirmPassword: "",
      acceptScope: false,
    },
  });

  React.useEffect(() => {
    if (state.status === "authenticated") router.replace("/dashboard");
  }, [state.status, router]);

  const onSubmit = async (values: RegisterValues) => {
    setServerError(null);
    try {
      await signUp({ email: values.email, password: values.password, fullName: values.fullName });
      router.replace("/dashboard");
    } catch (error) {
      resetField("password");
      resetField("confirmPassword");
      if (isApiError(error) && error.code === "EMAIL_TAKEN") {
        setError("email", { message: error.message }, { shouldFocus: true });
      } else if (isApiError(error) && error.code === "WEAK_PASSWORD") {
        setError("password", { message: error.message }, { shouldFocus: true });
      } else if (isApiError(error) && error.isUnreachable) {
        setServerError(
          "The AutoInspect AI backend is not reachable. Check that it is running and try again.",
        );
      } else {
        setServerError(
          isApiError(error) ? error.message : "Registration failed. Please try again.",
        );
      }
    }
  };

  return (
    <form noValidate onSubmit={handleSubmit(onSubmit)} className="flex flex-col gap-5">
      {serverError ? (
        <div role="alert">
          <Notice tone="warning" title="Could not create the account">
            {serverError}
          </Notice>
        </div>
      ) : null}
      <FormField id="fullName" label="Full name" error={errors.fullName?.message}>
        <Input
          id="fullName"
          autoComplete="name"
          aria-invalid={!!errors.fullName}
          aria-describedby={describedBy("fullName", undefined, errors.fullName?.message)}
          {...register("fullName")}
        />
      </FormField>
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
      <FormField
        id="password"
        label="Password"
        hint={PASSWORD_HINT}
        error={errors.password?.message}
      >
        <PasswordInput
          id="password"
          autoComplete="new-password"
          aria-invalid={!!errors.password}
          aria-describedby={describedBy("password", PASSWORD_HINT, errors.password?.message)}
          {...register("password")}
        />
      </FormField>
      <FormField
        id="confirmPassword"
        label="Confirm password"
        error={errors.confirmPassword?.message}
      >
        <PasswordInput
          id="confirmPassword"
          autoComplete="new-password"
          aria-invalid={!!errors.confirmPassword}
          aria-describedby={describedBy(
            "confirmPassword",
            undefined,
            errors.confirmPassword?.message,
          )}
          {...register("confirmPassword")}
        />
      </FormField>

      <div className="flex flex-col gap-2">
        <label className="text-muted-foreground flex cursor-pointer items-start gap-3 text-sm">
          <input
            type="checkbox"
            className="border-input mt-0.5 size-4 shrink-0 cursor-pointer rounded accent-[#2563EB]"
            aria-invalid={!!errors.acceptScope}
            aria-describedby={errors.acceptScope ? "acceptScope-error" : undefined}
            {...register("acceptScope")}
          />
          <span>
            I understand that AutoInspect AI provides preliminary decision support only. It is not a
            professional inspection, a repair quotation or an insurance decision.
          </span>
        </label>
        {errors.acceptScope ? (
          <p id="acceptScope-error" role="alert" className="text-destructive text-xs font-medium">
            {errors.acceptScope.message}
          </p>
        ) : null}
      </div>

      <Button type="submit" className="w-full" disabled={isSubmitting}>
        {isSubmitting ? (
          <LoaderCircle aria-hidden="true" className="animate-spin" />
        ) : (
          <UserPlus aria-hidden="true" />
        )}
        {isSubmitting ? "Creating account…" : "Create account"}
      </Button>
    </form>
  );
}
