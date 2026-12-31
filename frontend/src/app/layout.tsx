import type { Metadata, Viewport } from "next";
import { Inter, JetBrains_Mono, Manrope } from "next/font/google";

import { MotionProvider } from "@/components/motion/reveal";
import { SessionProvider } from "@/features/auth/session-provider";
import { project, siteUrl } from "@/lib/site-config";

import "./globals.css";

const inter = Inter({ variable: "--font-inter", subsets: ["latin"], display: "swap" });
const manrope = Manrope({ variable: "--font-manrope", subsets: ["latin"], display: "swap" });
const jetbrainsMono = JetBrains_Mono({
  variable: "--font-jetbrains-mono",
  subsets: ["latin"],
  display: "swap",
});

export const metadata: Metadata = {
  metadataBase: new URL(siteUrl),
  title: {
    default: `${project.name}: ${project.tagline}`,
    template: `%s · ${project.name}`,
  },
  description: project.description,
  applicationName: project.name,
  authors: project.team.map((m) => ({ name: m.name })),
  keywords: [
    "vehicle damage assessment",
    "computer vision",
    "image segmentation",
    "repair cost estimation",
    "graduation project",
    "Middle East University",
  ],
  openGraph: {
    type: "website",
    siteName: project.name,
    title: `${project.name}: ${project.tagline}`,
    description: project.description,
    url: "/",
  },
  twitter: {
    card: "summary",
    title: `${project.name}: ${project.tagline}`,
    description: project.description,
  },
};

export const viewport: Viewport = {
  themeColor: "#080D18",
  colorScheme: "dark",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      className={`${inter.variable} ${manrope.variable} ${jetbrainsMono.variable} h-full antialiased`}
    >
      <body className="min-h-full">
        <MotionProvider>
          <SessionProvider>{children}</SessionProvider>
        </MotionProvider>
      </body>
    </html>
  );
}
