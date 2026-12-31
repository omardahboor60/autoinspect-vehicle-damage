"use client";

import { CircleAlert, LoaderCircle, LogOut, Menu } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import * as React from "react";

import { WhenAnalysisUnavailable } from "@/components/feedback/analysis-availability";
import { BackendStatusPill } from "@/components/feedback/backend-status";
import { ErrorState } from "@/components/feedback/error-state";
import { Logo } from "@/components/layout/logo";
import { Button } from "@/components/ui/button";
import { Sheet, SheetClose, SheetContent, SheetTrigger } from "@/components/ui/sheet";
import { Skeleton } from "@/components/ui/skeleton";
import { useSession } from "@/features/auth/session-provider";
import { appNav, type AppNavItem } from "@/lib/site-config";
import { cn } from "@/lib/utils";

function isActive(pathname: string, item: AppNavItem) {
  if (item.match) return item.match(pathname);
  return pathname === item.href || pathname.startsWith(`${item.href}/`);
}

function NavLinks({ pathname, onNavigate }: { pathname: string; onNavigate?: boolean }) {
  return (
    <ul className="flex flex-col gap-1">
      {appNav.map((item) => {
        const active = isActive(pathname, item);
        const Icon = item.icon;
        const link = (
          <Link
            href={item.href}
            aria-current={active ? "page" : undefined}
            className={cn(
              "group focus-visible:ring-ring flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors outline-none focus-visible:ring-2",
              active
                ? "bg-primary/12 text-foreground shadow-[inset_2px_0_0_0_var(--brand-cyan)]"
                : "text-muted-foreground hover:text-foreground hover:bg-white/[0.04]",
            )}
          >
            <Icon
              aria-hidden="true"
              className={cn("size-4", active ? "text-highlight" : "text-muted-foreground")}
            />
            {item.label}
          </Link>
        );
        return (
          <li key={item.href}>{onNavigate ? <SheetClose asChild>{link}</SheetClose> : link}</li>
        );
      })}
    </ul>
  );
}

function PreviewCard() {
  return (
    <WhenAnalysisUnavailable>
      <div className="border-highlight/20 bg-highlight/[0.05] rounded-xl border p-3.5 text-xs leading-relaxed">
        <p className="text-foreground flex items-center gap-1.5 font-medium">
          <CircleAlert aria-hidden="true" className="text-highlight size-3.5" />
          AI analysis not available yet
        </p>
        <p className="text-muted-foreground mt-1">
          Inspections and photos are saved to your account. Automated damage analysis will be
          enabled once trained models are integrated.
        </p>
      </div>
    </WhenAnalysisUnavailable>
  );
}

function UserMenu() {
  const { user, signOut } = useSession();
  const router = useRouter();
  const [busy, setBusy] = React.useState(false);
  if (!user) return null;
  const name = user.full_name ?? user.email;
  return (
    <div className="flex items-center gap-3">
      <span className="hidden min-w-0 flex-col text-right sm:flex">
        <span className="max-w-[16rem] truncate text-sm font-medium" data-testid="current-user">
          {name}
        </span>
        {user.full_name ? (
          <span className="text-muted-foreground max-w-[16rem] truncate text-xs">{user.email}</span>
        ) : null}
      </span>
      <Button
        variant="secondary"
        size="sm"
        disabled={busy}
        onClick={async () => {
          setBusy(true);
          try {
            await signOut();
          } catch {
            // The local session is cleared even if the server could not be reached.
          }
          router.replace("/login");
        }}
      >
        {busy ? (
          <LoaderCircle aria-hidden="true" className="animate-spin" />
        ) : (
          <LogOut aria-hidden="true" />
        )}
        Sign out
      </Button>
    </div>
  );
}

/** Renders the page only for an authenticated session; otherwise loading/redirect/outage UI. */
function ProtectedContent({ children }: { children: React.ReactNode }) {
  const { state, reload } = useSession();
  const pathname = usePathname();
  const router = useRouter();

  React.useEffect(() => {
    if (state.status !== "anonymous") return;
    // A deliberate sign-out goes to a plain sign-in page; otherwise remember where the user was.
    if (state.reason === "signed_out") {
      router.replace("/login");
      return;
    }
    const params = new URLSearchParams({ next: pathname });
    if (state.reason === "expired") params.set("reason", "expired");
    router.replace(`/login?${params.toString()}`);
  }, [state, pathname, router]);

  if (state.status === "authenticated") {
    // Keyed by user: switching accounts remounts every page, discarding the previous user's data.
    return <React.Fragment key={state.user.id}>{children}</React.Fragment>;
  }
  if (state.status === "unavailable") {
    return (
      <ErrorState
        title="The backend is not reachable"
        description="Your session could not be checked because the AutoInspect AI API is not responding. Start the backend and try again."
        onRetry={() => void reload()}
      />
    );
  }
  return (
    <div className="flex flex-col gap-6" role="status" aria-live="polite">
      <span className="sr-only">
        {state.status === "anonymous" ? "Redirecting to sign in…" : "Checking your session…"}
      </span>
      <Skeleton className="h-10 w-64" />
      <Skeleton className="h-28 w-full" />
      <Skeleton className="h-64 w-full" />
    </div>
  );
}
export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();

  return (
    <div className="flex min-h-dvh">
      <a
        href="#main-content"
        className="bg-primary sr-only rounded-md px-3 py-2 text-sm text-white focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50"
      >
        Skip to content
      </a>

      {/* Desktop sidebar */}
      <aside className="sticky top-0 hidden h-dvh w-64 shrink-0 flex-col border-r bg-[#0a101d] lg:flex">
        <div className="flex h-16 items-center border-b px-5">
          <Logo />
        </div>
        <nav aria-label="Application" className="flex-1 overflow-y-auto p-3">
          <NavLinks pathname={pathname} />
        </nav>
        <div className="p-3">
          <PreviewCard />
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="bg-background/85 sticky top-0 z-30 flex h-16 items-center justify-between gap-4 border-b px-4 backdrop-blur-md sm:px-6">
          <div className="flex items-center gap-3">
            <Sheet>
              <SheetTrigger asChild>
                <Button
                  variant="ghost"
                  size="icon"
                  className="lg:hidden"
                  aria-label="Open navigation"
                >
                  <Menu className="size-5" />
                </Button>
              </SheetTrigger>
              <SheetContent side="left" title="Application navigation">
                <div className="flex h-16 items-center border-b px-5">
                  <Logo />
                </div>
                <nav aria-label="Application" className="flex-1 overflow-y-auto p-3">
                  <NavLinks pathname={pathname} onNavigate />
                </nav>
                <div className="p-3">
                  <PreviewCard />
                </div>
              </SheetContent>
            </Sheet>
            <div className="lg:hidden">
              <Logo />
            </div>
            <BackendStatusPill className="hidden lg:inline-flex" />
          </div>

          <UserMenu />
        </header>

        <main id="main-content" className="flex-1 px-4 py-6 sm:px-6 sm:py-8 lg:px-10">
          <div className="mx-auto w-full max-w-6xl">
            <ProtectedContent>{children}</ProtectedContent>
          </div>
        </main>
      </div>
    </div>
  );
}
