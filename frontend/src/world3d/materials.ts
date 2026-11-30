/** Shared materials and procedurally painted textures (no image files). */
import { CanvasTexture, Color, DoubleSide, MeshStandardMaterial, RepeatWrapping, SRGBColorSpace, Texture } from "three";
import { hash2 } from "./noise";
import { PALETTE } from "./palette";

function canvas(w: number, h: number): [HTMLCanvasElement, CanvasRenderingContext2D] {
  const c = document.createElement("canvas");
  c.width = w;
  c.height = h;
  return [c, c.getContext("2d")!];
}

function texture(c: HTMLCanvasElement, repeat = true): Texture {
  const t = new CanvasTexture(c);
  t.colorSpace = SRGBColorSpace;
  if (repeat) t.wrapS = t.wrapT = RepeatWrapping;
  t.anisotropy = 4;
  return t;
}

/** Grey roof tiles: rows of overlapping arcs, world-scaled UVs repeat this. */
function roofTexture(): Texture {
  const [c, g] = canvas(128, 128);
  g.fillStyle = "#4a5057";
  g.fillRect(0, 0, 128, 128);
  for (let row = 0; row < 8; row++) {
    for (let col = 0; col < 8; col++) {
      const x = col * 16 + (row % 2) * 8;
      const y = row * 16;
      const shade = 60 + Math.floor(hash2(col, row, 3) * 22);
      g.fillStyle = `rgb(${shade},${shade + 4},${shade + 10})`;
      g.beginPath();
      g.ellipse(x + 8, y + 12, 7.5, 9, 0, Math.PI, 0);
      g.fill();
      g.strokeStyle = "rgba(20,22,26,0.55)";
      g.lineWidth = 1.2;
      g.stroke();
    }
  }
  return texture(c);
}

function noiseTexture(base: string, amount: number, size = 128, seed = 1): Texture {
  const [c, g] = canvas(size, size);
  const col = new Color(base);
  const img = g.createImageData(size, size);
  for (let i = 0; i < size * size; i++) {
    const n = (hash2(i % size, Math.floor(i / size), seed) - 0.5) * amount;
    img.data[i * 4] = Math.max(0, Math.min(255, col.r * 255 + n));
    img.data[i * 4 + 1] = Math.max(0, Math.min(255, col.g * 255 + n));
    img.data[i * 4 + 2] = Math.max(0, Math.min(255, col.b * 255 + n));
    img.data[i * 4 + 3] = 255;
  }
  g.putImageData(img, 0, 0);
  return texture(c);
}

function woodTexture(): Texture {
  const [c, g] = canvas(64, 128);
  g.fillStyle = PALETTE.wood;
  g.fillRect(0, 0, 64, 128);
  for (let x = 0; x < 64; x += 2) {
    const s = hash2(x, 0, 9);
    g.fillStyle = `rgba(40,25,15,${0.08 + s * 0.18})`;
    g.fillRect(x, 0, 1, 128);
  }
  return texture(c);
}

export interface Materials {
  [key: string]: MeshStandardMaterial;
}

let shared: Materials | null = null;

export function materials(): Materials {
  if (shared) return shared;
  const std = (opts: ConstructorParameters<typeof MeshStandardMaterial>[0]) =>
    new MeshStandardMaterial({ roughness: 0.9, metalness: 0, ...opts });
  const plasterMap = noiseTexture(PALETTE.plaster, 14, 128, 2);
  const stoneMap = noiseTexture(PALETTE.stone, 30, 128, 4);
  shared = {
    plaster: std({ color: "#ffffff", map: plasterMap, roughness: 0.95 }),
    plasterShade: std({ color: PALETTE.plasterShade, roughness: 0.95 }),
    roof: std({ color: "#ffffff", map: roofTexture(), roughness: 0.75 }),
    roofEdge: std({ color: PALETTE.roofEdge, roughness: 0.7 }),
    stone: std({ color: "#ffffff", map: stoneMap, roughness: 0.92 }),
    stoneDark: std({ color: PALETTE.stoneDark, roughness: 0.92 }),
    wood: std({ color: "#ffffff", map: woodTexture(), roughness: 0.85 }),
    woodDark: std({ color: PALETTE.woodDark, roughness: 0.85 }),
    lacquer: std({ color: PALETTE.lacquer, roughness: 0.55 }),
    gold: std({ color: PALETTE.gold, roughness: 0.4, metalness: 0.3 }),
    window: std({ color: "#3b2f25", emissive: new Color("#ffb45c"), emissiveIntensity: 0, roughness: 0.6 }),
    paperWindow: std({ color: "#e9dcc0", emissive: new Color("#ffc070"), emissiveIntensity: 0, roughness: 0.9 }),
    lantern: std({ color: "#c73a2a", emissive: new Color("#ff6a2a"), emissiveIntensity: 0.15, roughness: 0.5 }),
    clothRed: std({ color: "#b8483a", side: DoubleSide }),
    clothBlue: std({ color: "#3e6a8a", side: DoubleSide }),
    clothIndigo: std({ color: "#2e4a7a", side: DoubleSide }),
    clothOchre: std({ color: "#c99a43", side: DoubleSide }),
    clothGreen: std({ color: "#5f8a5a", side: DoubleSide }),
    clothWhite: std({ color: "#efe9dc", side: DoubleSide }),
    soil: std({ color: PALETTE.soil }),
    crate: std({ color: "#a07a4f" }),
    rock: std({ color: "#7d7a72", roughness: 1 }),
    rockDark: std({ color: "#4a4844", roughness: 1 }),
    bamboo: std({ color: "#b9a565" }),
    straw: std({ color: "#d9bf72" }),
    metal: std({ color: "#5d6266", metalness: 0.6, roughness: 0.4 }),
    goods: std({ color: "#c9893c" }),
    greens: std({ color: "#5f8f45" }),
    ink: std({ color: "#15120f", roughness: 1 }),
    water: std({ color: "#3f6f72", roughness: 0.2, metalness: 0.1 }),
    ember: std({ color: "#ff8a3a", emissive: new Color("#ff6a1a"), emissiveIntensity: 1.2 }),
  };
  return shared;
}
