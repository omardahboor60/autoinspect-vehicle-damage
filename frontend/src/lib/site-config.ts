import type { LucideIcon } from "lucide-react";
import { FileSearch, FilePlus2, LayoutDashboard, Microscope, Settings } from "lucide-react";

/** Project identity, as stated in the research report. */
export const project = {
  name: "AutoInspect AI",
  academicTitle:
    "Intelligent Vehicle Damage Detection, Assessment, and Repair Cost Estimation System",
  university: "Middle East University",
  universityShort: "MEU",
  faculty: "Faculty of Information Technology",
  country: "Jordan",
  degree: "Bachelor of Science in Data Science / Artificial Intelligence",
  team: [
    { name: "Omar Mohammed Dahboor" },
    { name: "one teammate" },
  ],
  supervisor: "Dr. Duaa Mehiar",
  tagline: "See Beyond the Damage.",
  subTagline: "Inspect with Intelligence.",
  description:
    "AutoInspect AI is an academic research project that aims to transform vehicle photographs into structured, preliminary assessments of visible exterior damage.",
} as const;

export const siteUrl = process.env.NEXT_PUBLIC_SITE_URL ?? "http://localhost:3000";

export interface NavItem {
  label: string;
  href: string;
}

export const publicNav: NavItem[] = [
  { label: "Home", href: "/" },
  { label: "Technology", href: "/#technology" },
  { label: "Research", href: "/research" },
  { label: "Dashboard", href: "/dashboard" },
];

export interface AppNavItem extends NavItem {
  icon: LucideIcon;
  /** Extra path prefixes that should mark this item active. */
  match?: (pathname: string) => boolean;
}

export const appNav: AppNavItem[] = [
  { label: "Dashboard", href: "/dashboard", icon: LayoutDashboard },
  { label: "New inspection", href: "/inspections/new", icon: FilePlus2 },
  {
    label: "Inspections",
    href: "/inspections",
    icon: FileSearch,
    match: (p) => p.startsWith("/inspections") && p !== "/inspections/new",
  },
  { label: "Research", href: "/research", icon: Microscope },
  { label: "Settings", href: "/settings", icon: Settings },
];
