import type { Metadata } from "next";

import { PageHeader } from "@/components/layout/page-header";
import { SettingsContent } from "@/features/settings/settings-content";

export const metadata: Metadata = { title: "Settings" };

export default function SettingsPage() {
  return (
    <div className="flex flex-col gap-8">
      <PageHeader title="Settings" description="Manage your profile, security and data." />
      <SettingsContent />
    </div>
  );
}
