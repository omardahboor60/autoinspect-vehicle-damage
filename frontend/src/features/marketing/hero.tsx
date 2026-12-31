"use client";

import { ArrowRight, Cpu } from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import Link from "next/link";

import { Container } from "@/components/layout/container";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { VehicleWireframe } from "@/features/marketing/vehicle-wireframe";
import { project } from "@/lib/site-config";

const ease = [0.22, 1, 0.36, 1] as const;

function HeroVisual() {
  const reduce = useReducedMotion();
  return (
    <figure className="relative">
      <div className="border-border-strong relative overflow-hidden rounded-2xl border bg-[#0a1120] shadow-[0_40px_80px_-40px_rgb(37_99_235/0.45)]">
        {/* Window chrome */}
        <div className="flex items-center justify-between border-b px-4 py-3">
          <div className="flex items-center gap-2">
            <span className="size-2.5 rounded-full bg-white/10" />
            <span className="size-2.5 rounded-full bg-white/10" />
            <span className="size-2.5 rounded-full bg-white/10" />
            <span className="text-muted-foreground ml-3 font-mono text-[11px]">
              inspection-view / concept
            </span>
          </div>
          <Badge variant="neutral">Interface concept</Badge>
        </div>

        <div className="bg-grid relative px-4 pt-10 pb-6 sm:px-8">
          {/* Corner brackets */}
          <div aria-hidden="true" className="pointer-events-none absolute inset-4 sm:inset-6">
            <span className="border-highlight/60 absolute top-0 left-0 size-5 border-t-2 border-l-2" />
            <span className="border-highlight/60 absolute top-0 right-0 size-5 border-t-2 border-r-2" />
            <span className="border-highlight/60 absolute bottom-0 left-0 size-5 border-b-2 border-l-2" />
            <span className="border-highlight/60 absolute right-0 bottom-0 size-5 border-r-2 border-b-2" />
          </div>

          <VehicleWireframe idPrefix="hero" className="relative" />

          {/* Scan line */}
          {!reduce ? (
            <motion.div
              aria-hidden="true"
              className="via-highlight/15 pointer-events-none absolute inset-y-6 w-24 bg-gradient-to-r from-transparent to-transparent"
              initial={{ left: "-10%" }}
              animate={{ left: ["-10%", "100%"] }}
              transition={{ duration: 4.5, repeat: Infinity, repeatDelay: 1.2, ease: "easeInOut" }}
            >
              <div className="bg-highlight/70 absolute inset-y-0 left-1/2 w-px" />
            </motion.div>
          ) : null}
        </div>

        {/* Pipeline chips */}
        <div className="text-muted-foreground flex flex-wrap items-center gap-2 border-t px-4 py-3 font-mono text-[11px]">
          {["parts", "damage", "association", "damage ratio", "report"].map((s, i, arr) => (
            <span key={s} className="flex items-center gap-2">
              <span className="border-border-strong rounded border bg-white/[0.02] px-1.5 py-0.5">
                {s}
              </span>
              {i < arr.length - 1 ? <span aria-hidden="true">→</span> : null}
            </span>
          ))}
        </div>
      </div>
      <figcaption className="text-muted-foreground mt-3 text-center text-xs">
        Illustration of the planned interface. Not a model output.
      </figcaption>
    </figure>
  );
}

export function Hero() {
  return (
    <section aria-labelledby="hero-title" className="relative overflow-hidden">
      {/* Soft background lighting */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-x-0 -top-40 h-[520px] bg-[radial-gradient(ellipse_at_top,rgb(37_99_235/0.18),transparent_60%)]"
      />
      <Container className="relative grid items-center gap-12 pt-12 pb-16 sm:pt-16 lg:grid-cols-[1.05fr_1fr] lg:gap-16 lg:pt-20 lg:pb-24">
        <motion.div
          initial={{ opacity: 0, y: 16 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.6, ease }}
          className="flex flex-col gap-6"
        >
          <Badge variant="cyan" className="gap-2 px-3 py-1">
            <Cpu aria-hidden="true" />
            Research prototype · AI models in development
          </Badge>

          <div className="flex flex-col gap-3">
            <h1
              id="hero-title"
              className="text-4xl leading-[1.05] font-semibold text-balance sm:text-5xl lg:text-6xl"
            >
              {project.tagline}
            </h1>
            <p className="font-display text-highlight text-xl font-medium sm:text-2xl">
              {project.subTagline}
            </p>
          </div>

          <p className="text-muted-foreground max-w-xl text-base leading-relaxed sm:text-lg">
            AutoInspect AI is a research project that aims to turn ordinary vehicle photographs into
            a structured, preliminary assessment of visible exterior damage: which part is affected,
            what kind of damage it is, how severe it is, and an approximate repair cost.
          </p>

          <div className="flex flex-col gap-3 sm:flex-row">
            <Button asChild size="lg">
              <Link href="/inspections/new">
                Start Inspection
                <ArrowRight aria-hidden="true" />
              </Link>
            </Button>
            <Button asChild size="lg" variant="secondary">
              <Link href="#technology">Explore Technology</Link>
            </Button>
          </div>

          <p className="text-muted-foreground text-sm">
            Automated analysis is not available yet. The models are still being researched and
            trained, so this site shows the planned interface only.
          </p>
        </motion.div>

        <motion.div
          initial={{ opacity: 0, y: 24 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.7, delay: 0.1, ease }}
        >
          <HeroVisual />
        </motion.div>
      </Container>
    </section>
  );
}
