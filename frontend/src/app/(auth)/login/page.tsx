import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { AuthCard } from "@/features/auth/auth-card";
import { LoginForm } from "@/features/auth/login-form";

export const metadata: Metadata = { title: "Sign in" };

export default function LoginPage() {
  return (
    <AuthCard
      title="Sign in"
      description="Access your inspections and reports."
      footer={
        <>
          New to AutoInspect AI?{" "}
          <Link href="/register" className="text-highlight font-medium hover:underline">
            Create an account
          </Link>
        </>
      }
    >
      {/* The form reads ?next= and ?reason= from the URL, which needs a Suspense boundary. */}
      <Suspense fallback={null}>
        <LoginForm />
      </Suspense>
    </AuthCard>
  );
}
