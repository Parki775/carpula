import type { Metadata } from "next";
import {
  Bricolage_Grotesque,
  DM_Mono,
  IBM_Plex_Mono,
  Instrument_Sans,
  Instrument_Serif,
  Inter,
  JetBrains_Mono,
  Sora,
} from "next/font/google";
import { BrandBoard } from "@/components/brand/BrandBoard";

// Fonts for the three directions. Only this page loads them; the app keeps its own fonts
// until a direction is chosen.
const sora = Sora({ subsets: ["latin"], variable: "--f-sora" });
const inter = Inter({ subsets: ["latin"], variable: "--f-inter" });
const jbm = JetBrains_Mono({ subsets: ["latin"], variable: "--f-jbm" });
const instrSerif = Instrument_Serif({ subsets: ["latin"], weight: "400", style: ["normal", "italic"], variable: "--f-instr-serif" });
const instrSans = Instrument_Sans({ subsets: ["latin"], variable: "--f-instr-sans" });
const plexMono = IBM_Plex_Mono({ subsets: ["latin"], weight: ["400", "500"], variable: "--f-plex-mono" });
const bricolage = Bricolage_Grotesque({ subsets: ["latin"], variable: "--f-bricolage" });
const dmMono = DM_Mono({ subsets: ["latin"], weight: ["400", "500"], variable: "--f-dm-mono" });

export const metadata: Metadata = { title: "Carpula · brand board" };

export default function BrandPage() {
  const fonts = [sora, inter, jbm, instrSerif, instrSans, plexMono, bricolage, dmMono].map((f) => f.variable).join(" ");
  return (
    <div className={fonts}>
      <BrandBoard />
    </div>
  );
}
