import Link from "next/link";

import { Container } from "@/components/layout/container";
import { Logo } from "@/components/layout/logo";
import { project } from "@/lib/site-config";

const footerGroups = [
  {
    title: "Product",
    links: [
      { label: "Home", href: "/" },
      { label: "How it works", href: "/#how-it-works" },
      { label: "Technology", href: "/#technology" },
      { label: "Interface preview", href: "/#preview" },
    ],
  },
  {
    title: "Research",
    links: [
      { label: "Research overview", href: "/research" },
      { label: "Datasets", href: "/research#datasets" },
      { label: "Limitations", href: "/research#limitations" },
      { label: "Scope", href: "/#limitations" },
    ],
  },
  {
    title: "Application",
    links: [
      { label: "Dashboard", href: "/dashboard" },
      { label: "Start inspection", href: "/inspections/new" },
      { label: "Sign in", href: "/login" },
    ],
  },
];

export function SiteFooter() {
  return (
    <footer className="border-t bg-[#060a13]">
      <Container className="grid gap-10 py-12 md:grid-cols-[1.4fr_repeat(3,1fr)]">
        <div className="flex flex-col gap-4">
          <Logo />
          <p className="text-muted-foreground max-w-sm text-sm leading-relaxed">
            {project.academicTitle}. A graduation project of the {project.faculty},{" "}
            {project.university}, {project.country}.
          </p>
          <p className="text-muted-foreground/80 text-xs">
            Preliminary decision support only. Not a substitute for professional vehicle inspection,
            and not a repair quotation.
          </p>
        </div>
        {footerGroups.map((group) => (
          <nav key={group.title} aria-label={group.title} className="flex flex-col gap-3">
            <h2 className="font-sans text-sm font-semibold tracking-normal">{group.title}</h2>
            <ul className="flex flex-col gap-2">
              {group.links.map((link) => (
                <li key={link.href}>
                  <Link
                    href={link.href}
                    className="text-muted-foreground hover:text-foreground focus-visible:ring-ring rounded text-sm transition-colors outline-none focus-visible:ring-2"
                  >
                    {link.label}
                  </Link>
                </li>
              ))}
            </ul>
          </nav>
        ))}
      </Container>
      <div className="border-t">
        <Container className="text-muted-foreground flex flex-col gap-2 py-5 text-xs sm:flex-row sm:items-center sm:justify-between">
          <p>
            © {new Date().getFullYear()} {project.name} ·{" "}
            {project.team.map((m) => m.name).join(" & ")}
          </p>
          <p>Supervised by {project.supervisor}</p>
        </Container>
      </div>
    </footer>
  );
}
