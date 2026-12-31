"use client";

import {
  ChevronLeft,
  ChevronRight,
  Eye,
  FilePlus2,
  FileSearch,
  Search,
  Trash2,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import * as React from "react";

import { EmptyState } from "@/components/feedback/empty-state";
import { ErrorState } from "@/components/feedback/error-state";
import { Notice } from "@/components/feedback/notice";
import { StatusBadge } from "@/components/feedback/status-badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { Input, NativeSelect } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { PrivateImage } from "@/features/inspections/components/private-image";
import { formatDateTime, vehicleLabel } from "@/features/inspections/messages";
import { errorMessage } from "@/lib/api/client";
import { api } from "@/lib/api/endpoints";
import type { InspectionSummary } from "@/lib/api/schemas";
import { useApi } from "@/lib/api/use-api";

const columns = ["Inspection", "Vehicle", "Photos", "Status", "Created", "Actions"];
const PAGE_SIZE = 10;
type StatusFilter = "" | "draft" | "ready";
type Sort = "newest" | "oldest" | "updated";

function readParams(params: URLSearchParams) {
  const page = Math.max(1, Number.parseInt(params.get("page") ?? "1", 10) || 1);
  const status = (
    ["draft", "ready"].includes(params.get("status") ?? "") ? params.get("status") : ""
  ) as StatusFilter;
  const sort = (
    ["oldest", "updated"].includes(params.get("sort") ?? "") ? params.get("sort") : "newest"
  ) as Sort;
  return { page, q: params.get("q") ?? "", status, sort };
}

export function InspectionsList() {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const { page, q, status, sort } = readParams(params);
  const [search, setSearch] = React.useState(q);
  const [toDelete, setToDelete] = React.useState<InspectionSummary | null>(null);
  const [deleting, setDeleting] = React.useState(false);
  const [deleteError, setDeleteError] = React.useState<string | null>(null);
  const [notice, setNotice] = React.useState<string | null>(null);

  const list = useApi(
    (signal) => api.inspections({ page, pageSize: PAGE_SIZE, q, status, sort }, signal),
    [page, q, status, sort],
  );

  const update = (next: Partial<{ page: number; q: string; status: string; sort: string }>) => {
    const merged = { page, q, status, sort, ...next } as Record<string, string | number>;
    const sp = new URLSearchParams();
    if (merged.page !== 1) sp.set("page", String(merged.page));
    if (merged.q) sp.set("q", String(merged.q));
    if (merged.status) sp.set("status", String(merged.status));
    if (merged.sort !== "newest") sp.set("sort", String(merged.sort));
    const qs = sp.toString();
    router.replace(qs ? `${pathname}?${qs}` : pathname, { scroll: false });
  };

  // Debounced search.
  React.useEffect(() => {
    if (search.trim() === q) return;
    const t = window.setTimeout(() => update({ q: search.trim(), page: 1 }), 350);
    return () => window.clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- only react to the typed value
  }, [search]);

  const confirmDelete = async () => {
    if (!toDelete) return;
    setDeleting(true);
    setDeleteError(null);
    try {
      const report = await api.deleteInspection(toDelete.id);
      setNotice(
        report.pending_cleanup_files > 0
          ? `“${toDelete.title}” was deleted. ${report.pending_cleanup_files} stored file(s) could not be removed yet and will be cleaned up by maintenance.`
          : `“${toDelete.title}” and its photos were deleted.`,
      );
      setToDelete(null);
      if (list.data && list.data.items.length === 1 && page > 1) update({ page: page - 1 });
      else list.reload();
    } catch (error) {
      setDeleteError(errorMessage(error, "The inspection could not be deleted."));
    } finally {
      setDeleting(false);
    }
  };

  const data = list.data;
  const filtered = Boolean(q || status);

  return (
    <div className="flex flex-col gap-4">
      <form
        role="search"
        aria-label="Filter inspections"
        className="flex flex-col gap-3 sm:flex-row sm:items-center"
        onSubmit={(e) => {
          e.preventDefault();
          update({ q: search.trim(), page: 1 });
        }}
      >
        <div className="relative flex-1">
          <Search
            aria-hidden="true"
            className="text-muted-foreground pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2"
          />
          <label htmlFor="inspection-search" className="sr-only">
            Search inspections
          </label>
          <Input
            id="inspection-search"
            type="search"
            placeholder="Search by title, notes or vehicle"
            className="pl-9"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <div className="grid grid-cols-2 gap-3 sm:flex">
          <label htmlFor="status-filter" className="sr-only">
            Status
          </label>
          <NativeSelect
            id="status-filter"
            value={status}
            onChange={(e) => update({ status: e.target.value, page: 1 })}
            className="w-full sm:w-40"
          >
            <option value="">All statuses</option>
            <option value="draft">Draft</option>
            <option value="ready">Ready</option>
          </NativeSelect>
          <label htmlFor="sort-order" className="sr-only">
            Sort order
          </label>
          <NativeSelect
            id="sort-order"
            value={sort}
            onChange={(e) => update({ sort: e.target.value, page: 1 })}
            className="w-full sm:w-44"
          >
            <option value="newest">Newest first</option>
            <option value="oldest">Oldest first</option>
            <option value="updated">Recently updated</option>
          </NativeSelect>
        </div>
      </form>

      {notice ? (
        <Notice tone="info" role="status" title="Deleted">
          {notice}
        </Notice>
      ) : null}

      {list.status === "error" && !data ? (
        <ErrorState
          title="Could not load inspections"
          description={list.error.message}
          onRetry={list.reload}
        />
      ) : (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table
              className="w-full min-w-[720px] text-left text-sm"
              aria-busy={list.status === "loading"}
            >
              <caption className="sr-only">Inspection history</caption>
              <thead className="text-muted-foreground border-b bg-white/[0.02]">
                <tr>
                  {columns.map((c) => (
                    <th key={c} scope="col" className="px-5 py-3 font-medium">
                      {c === "Actions" ? <span className="sr-only">{c}</span> : c}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y">
                {!data ? (
                  [0, 1, 2].map((i) => (
                    <tr key={i}>
                      <td colSpan={columns.length} className="px-5 py-3">
                        <Skeleton className="h-10 w-full" />
                      </td>
                    </tr>
                  ))
                ) : data.items.length === 0 ? (
                  <tr>
                    <td colSpan={columns.length} className="p-5">
                      {filtered ? (
                        <EmptyState
                          icon={Search}
                          title="No matching inspections"
                          description="Try a different search term or status filter."
                          action={
                            <Button
                              variant="secondary"
                              onClick={() => {
                                setSearch("");
                                update({ q: "", status: "", page: 1 });
                              }}
                            >
                              Clear filters
                            </Button>
                          }
                        />
                      ) : (
                        <EmptyState
                          icon={FileSearch}
                          title="No inspections yet"
                          description="Inspections you save appear here with their photos and status."
                          action={
                            <Button asChild variant="secondary">
                              <Link href="/inspections/new">
                                <FilePlus2 aria-hidden="true" />
                                Create inspection
                              </Link>
                            </Button>
                          }
                        />
                      )}
                    </td>
                  </tr>
                ) : (
                  data.items.map((item) => (
                    <tr key={item.id} className="hover:bg-white/[0.02]">
                      <td className="px-5 py-3">
                        <div className="flex items-center gap-3">
                          <PrivateImage
                            path={item.cover_thumbnail_url}
                            alt=""
                            className="size-10 shrink-0 rounded-md border"
                          />
                          <Link
                            href={`/inspections/${item.id}`}
                            className="hover:text-highlight max-w-[18rem] truncate font-medium"
                          >
                            {item.title}
                          </Link>
                        </div>
                      </td>
                      <td className="text-muted-foreground px-5 py-3">
                        {vehicleLabel(item.vehicle)}
                      </td>
                      <td className="px-5 py-3 font-mono">{item.image_count}</td>
                      <td className="px-5 py-3">
                        <StatusBadge status={item.status === "ready" ? "ready" : "draft"} />
                      </td>
                      <td className="text-muted-foreground px-5 py-3 whitespace-nowrap">
                        {formatDateTime(item.created_at)}
                      </td>
                      <td className="px-5 py-3">
                        <div className="flex justify-end gap-1">
                          <Button asChild variant="ghost" size="icon-sm">
                            <Link
                              href={`/inspections/${item.id}`}
                              aria-label={`View ${item.title}`}
                            >
                              <Eye />
                            </Link>
                          </Button>
                          <Button
                            variant="ghost"
                            size="icon-sm"
                            className="hover:text-destructive"
                            aria-label={`Delete ${item.title}`}
                            onClick={() => {
                              setDeleteError(null);
                              setToDelete(item);
                            }}
                          >
                            <Trash2 />
                          </Button>
                        </div>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {data && data.total > 0 ? (
        <nav
          aria-label="Pagination"
          className="text-muted-foreground flex items-center justify-between gap-3 text-sm"
        >
          <p aria-live="polite">
            {data.total} inspection{data.total === 1 ? "" : "s"} · page {data.page} of {data.pages}
          </p>
          <div className="flex gap-2">
            <Button
              variant="secondary"
              size="sm"
              disabled={data.page <= 1}
              onClick={() => update({ page: data.page - 1 })}
            >
              <ChevronLeft aria-hidden="true" />
              Previous
            </Button>
            <Button
              variant="secondary"
              size="sm"
              disabled={data.page >= data.pages}
              onClick={() => update({ page: data.page + 1 })}
            >
              Next
              <ChevronRight aria-hidden="true" />
            </Button>
          </div>
        </nav>
      ) : null}

      <ConfirmDialog
        open={toDelete !== null}
        onOpenChange={(o) => !o && setToDelete(null)}
        title="Delete this inspection?"
        description={
          <>
            “{toDelete?.title}” and its {toDelete?.image_count ?? 0} photo
            {toDelete?.image_count === 1 ? "" : "s"} will be permanently deleted. This cannot be
            undone. The vehicle record is kept.
          </>
        }
        confirmLabel="Delete inspection"
        onConfirm={confirmDelete}
        busy={deleting}
        error={deleteError}
      />
    </div>
  );
}
