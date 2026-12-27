// Grana della carta dell'header (S5-03): lo stesso SVG del token --grain di design-tokens.css, letto in build, disegnato
// come <svg> in linea dietro il contenuto dell'header. Come sfondo CSS (background-image) l'header diventava l'elemento
// «LCP» della misura di Lighthouse (immagine dipinta dopo l'idratazione); un <svg> in linea non è un candidato LCP.
// Il token resta l'unica fonte: qui si cambia solo l'id del filtro e la dimensione (tutta l'area invece del riquadro 160×160).
import { readFileSync } from "node:fs";
import path from "node:path";

let svg: string | null | undefined;

/** Markup SVG del token --grain, o null se il token non è nella forma attesa (allora l'header resta senza grana). */
export function svgGrana(css = readFileSync(path.join(process.cwd(), "design-tokens.css"), "utf8")): string | null {
  const m = css.match(/--grain:\s*url\("data:image\/svg\+xml;utf8,(<svg[\s\S]*?<\/svg>)"\)/);
  if (!m) return null;
  return decodeURIComponent(m[1].replace(/%(?![0-9A-Fa-f]{2})/g, "%25"))
    .replace(/width='\d+' height='\d+'/, "width='100%' height='100%' preserveAspectRatio='none'")
    .replace(/id='n'/, "id='grana-header'").replace("url(#n)", "url(#grana-header)");
}

export function GranaCarta() {
  if (svg === undefined) svg = svgGrana();
  if (!svg) return null;
  return <span className="sito-header-grana" aria-hidden="true" dangerouslySetInnerHTML={{ __html: svg }} />;
}
