import { AppPreview } from "@/features/marketing/app-preview";
import { FinalCta } from "@/features/marketing/final-cta";
import { Hero } from "@/features/marketing/hero";
import { HowItWorks } from "@/features/marketing/how-it-works";
import { Limitations } from "@/features/marketing/limitations";
import { ResearchBackground } from "@/features/marketing/research-background";
import { Technology } from "@/features/marketing/technology";

export default function HomePage() {
  return (
    <>
      <Hero />
      <HowItWorks />
      <Technology />
      <AppPreview />
      <ResearchBackground />
      <Limitations />
      <FinalCta />
    </>
  );
}
