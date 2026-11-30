/** Colour language of the water town (see docs/v3/visual-design.md). */
import { Color } from "three";

export const PALETTE = {
  plaster: "#EEEAE0",
  plasterShade: "#DAD4C6",
  roof: "#3A3F45",
  roofEdge: "#2A2E33",
  stone: "#9A9C98",
  stoneDark: "#6E726F",
  wood: "#6B4A33",
  woodDark: "#4A3222",
  lacquer: "#9E2B25",
  vermilion: "#C0392B",
  gold: "#D9A441",
  lantern: "#F0A846",
  grass: "#8DAA66",
  soil: "#7A5B3E",
  water: "#7FA7A1",
  waterDeep: "#2F5560",
  ink: "#1F1D1A",
  paper: "#F6F1E7",
  night: "#1C2340",
};

export type Season = "spring" | "summer" | "autumn" | "winter";

export const GRASS: Record<Season, string[]> = {
  spring: ["#9DBD6E", "#8AB063", "#B3C978", "#7FA65E"],
  summer: ["#7FA352", "#6E9447", "#8DAE58", "#5F8A42"],
  autumn: ["#A9A55E", "#B59A56", "#9C9A55", "#C2A862"],
  winter: ["#C9CCC2", "#BFC3B8", "#D4D6CE", "#B3B9AE"],
};

export const TREE_TINT: Record<string, Record<Season, string>> = {
  willow: { spring: "#A8C76A", summer: "#7FA54F", autumn: "#B9AE5C", winter: "#8E8A74" },
  pine: { spring: "#4F7A4E", summer: "#46704A", autumn: "#4A6E48", winter: "#5B7363" },
  maple: { spring: "#8DB35E", summer: "#6E9A48", autumn: "#C9502E", winter: "#7A6A5C" },
  ginkgo: { spring: "#A6C467", summer: "#7FA651", autumn: "#E2B43C", winter: "#8E8470" },
  peach: { spring: "#F1A7B8", summer: "#79A24F", autumn: "#B58F4E", winter: "#86786A" },
  camphor: { spring: "#7FAE5A", summer: "#5E8E45", autumn: "#7E8F48", winter: "#6F7D66" },
  fruit: { spring: "#F4C9D1", summer: "#6F9C4B", autumn: "#7E9145", winter: "#857868" },
};

export function color(hex: string): Color {
  return new Color(hex);
}

/** Linear interpolation between two hex colours. */
export function mix(a: string, b: string, t: number): Color {
  return new Color(a).lerp(new Color(b), Math.max(0, Math.min(1, t)));
}
