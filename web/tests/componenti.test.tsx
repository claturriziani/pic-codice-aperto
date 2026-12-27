// @vitest-environment jsdom
import { describe, expect, it, vi, afterEach } from "vitest";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderToStaticMarkup } from "react-dom/server";
import { Hemicycle } from "@/components/data/Hemicycle";
import { SelezioneEmiciclo } from "@/components/data/SelezioneEmiciclo";
import { PositionBar } from "@/components/data/PositionBar";
import { HomeTitle, OCCHIELLO, SOTTOTITOLO, TESTO_TITOLO } from "@/components/ui/HomeTitle";
import { KpiNumber } from "@/components/ui/KpiNumber";
import { Ring } from "@/components/ui/Ring";
import { disponiSeggi } from "@/lib/emiciclo";
import { CAMERA_ESEMPIO, PARTITO_DI_GRUPPO_ESEMPIO, SEGGI_CAMERA_ESEMPIO, SENATO_ESEMPIO, SEGGI_SENATO_ESEMPIO } from "../src/app/styleguide/esempio";

afterEach(cleanup);

describe("HTML statico: valori finali di contatori e anelli", () => {
  it("KpiNumber e Ring hanno il valore finale nel markup", () => {
    const h = renderToStaticMarkup(<><KpiNumber valore={12345} etichetta="x" /><KpiNumber valore={87.5} decimali={1} unita="%" etichetta="y" /><Ring valore={92.3} etichetta="z" /></>);
    expect(h).toContain("12.345");
    expect(h).toContain("87,5");
    expect(h).toContain("92,3%");
    expect(h).not.toMatch(/>0<|>0%</);
  });
  it("valore mancante: Dato non disponibile e motivo, mai 0", () => {
    const h = renderToStaticMarkup(<><KpiNumber valore={null} motivo="motivo di prova" etichetta="x" /><Ring valore={null} motivo="altro motivo" etichetta="y" /></>);
    expect(h.match(/Dato non disponibile/g)).toHaveLength(2);
    expect(h).toContain("motivo di prova");
    expect(h).not.toMatch(/>0</);
  });
});

describe("HomeTitle", () => {
  it("un solo h1 con il testo completo «Parlamento in chiaro.», occhiello e sottotitolo", () => {
    const h = renderToStaticMarkup(<HomeTitle />);
    expect(h.match(/<h1/g)).toHaveLength(1);
    expect(TESTO_TITOLO).toBe("Parlamento in chiaro.");
    const { container } = render(<HomeTitle />);
    const h1 = container.querySelector("h1")!;
    expect(h1.textContent).toBe(TESTO_TITOLO);
    expect(h1.querySelectorAll(".titolo-riga")).toHaveLength(2);
    expect(container.querySelector(".occhiello")!.textContent).toBe(OCCHIELLO);
    expect(container.querySelector(".sottotitolo-home")!.textContent).toBe(SOTTOTITOLO);
  });

});

describe("Hemicycle", () => {
  it("la geometria produce esattamente N punti", () => {
    for (const n of [1, 2, 7, 30, 60, 200, 205, 400]) expect(disponiSeggi(n).seggi).toHaveLength(n);
  });
  it("i seggi disegnati corrispondono ai dati, vacanti compresi", () => {
    const { container } = render(<Hemicycle composizione={CAMERA_ESEMPIO} seggiTotali={SEGGI_CAMERA_ESEMPIO} partitoDiGruppo={PARTITO_DI_GRUPPO_ESEMPIO} />);
    const occupati = CAMERA_ESEMPIO.gruppi.reduce((s, g) => s + g.seggi, 0);
    expect(container.querySelectorAll("circle")).toHaveLength(SEGGI_CAMERA_ESEMPIO);
    expect(container.querySelectorAll('circle[data-stato="occupato"]')).toHaveLength(occupati);
    expect(container.querySelectorAll('circle[data-stato="vacante"]')).toHaveLength(SEGGI_CAMERA_ESEMPIO - occupati);
    expect(container.querySelector("[data-vacanti]")!.textContent).toContain("2 seggi vacanti");
  });
  it("i seggi vacanti sono sempre in coda, all'estremità destra, dopo l'ultimo gruppo", () => {
    for (const [comp, tot] of [[CAMERA_ESEMPIO, SEGGI_CAMERA_ESEMPIO], [SENATO_ESEMPIO, SEGGI_SENATO_ESEMPIO], [CAMERA_ESEMPIO, 58], [CAMERA_ESEMPIO, 75]] as const) {
      const { container } = render(<Hemicycle composizione={comp} seggiTotali={tot} partitoDiGruppo={PARTITO_DI_GRUPPO_ESEMPIO} />);
      const cerchi = [...container.querySelectorAll("svg circle")];
      const vacanti = tot - comp.gruppi.reduce((s, g) => s + g.seggi, 0);
      // 1) sono gli ultimi nell'ordine dei seggi
      expect(cerchi.slice(cerchi.length - vacanti).every((c) => c.getAttribute("data-stato") === "vacante")).toBe(true);
      expect(cerchi.slice(0, cerchi.length - vacanti).every((c) => c.getAttribute("data-stato") === "occupato")).toBe(true);
      // 2) nello spazio: nessun seggio occupato sta più a destra (angolo) di un vacante
      const { centro } = disponiSeggi(tot);
      const angolo = (c: Element) => Math.atan2(centro.y - Number(c.getAttribute("cy")), centro.x - Number(c.getAttribute("cx")));
      const maxOccupato = Math.max(...cerchi.filter((c) => c.getAttribute("data-stato") === "occupato").map(angolo));
      for (const v of cerchi.filter((c) => c.getAttribute("data-stato") === "vacante")) expect(angolo(v)).toBeGreaterThanOrEqual(maxOccupato - 1e-3);
      cleanup();
    }
  });
  it("seggi totali inferiori ai gruppi: errore, non un numero inventato", () => {
    expect(() => render(<Hemicycle composizione={CAMERA_ESEMPIO} seggiTotali={10} partitoDiGruppo={PARTITO_DI_GRUPPO_ESEMPIO} />)).toThrow();
  });
  it("legenda da tastiera senza pagina del gruppo: Invio fissa, secondo Invio annulla; stato aria-pressed e colore dei seggi", async () => {
    const u = userEvent.setup();
    const { container } = render(<Hemicycle composizione={CAMERA_ESEMPIO} seggiTotali={SEGGI_CAMERA_ESEMPIO} partitoDiGruppo={PARTITO_DI_GRUPPO_ESEMPIO} hrefGruppo={() => null} />);
    const bottoni = within(container).getAllByRole("button");
    expect(bottoni.every((b) => b.getAttribute("aria-pressed") === "false")).toBe(true);
    await u.tab();
    expect(document.activeElement).toBe(bottoni[0]);
    await u.keyboard("{Enter}");
    expect(bottoni[0].getAttribute("aria-pressed")).toBe("true");
    expect(container.querySelectorAll('circle[data-colorato="true"]').length).toBeGreaterThan(0);
    await u.tab(); // il focus passa a un altro gruppo: anteprima temporanea, selezione fissata invariata
    expect(bottoni[0].getAttribute("aria-pressed")).toBe("true");
    await u.tab({ shift: true });
    await u.keyboard("{Enter}");
    expect(bottoni[0].getAttribute("aria-pressed")).toBe("false");
  });
  it("con la pagina del gruppo (D-114): la legenda è fatta di bottoni con nome e seggi; il clic seleziona e mostra «Pagina del gruppo →» senza aprirla", async () => {
    const u = userEvent.setup();
    const href = (id: string) => `/gruppi/${id}/`;
    const { container } = render(<Hemicycle composizione={CAMERA_ESEMPIO} seggiTotali={SEGGI_CAMERA_ESEMPIO} partitoDiGruppo={PARTITO_DI_GRUPPO_ESEMPIO} hrefGruppo={href} />);
    expect(within(container).queryAllByRole("link")).toHaveLength(0);
    for (const b of container.querySelectorAll(".legenda-voce")) expect(b.querySelector(".legenda-nome")?.textContent).toBeTruthy();
    expect(within(container).queryByRole("link", { name: "Pagina del gruppo →" })).toBeNull();
    const voce = () => container.querySelector<HTMLButtonElement>(".legenda-voce")!;
    await u.click(voce());
    expect(voce().getAttribute("aria-pressed")).toBe("true");
    const pagina = within(container).getByRole("link", { name: "Pagina del gruppo →" });
    expect(pagina.getAttribute("href")).toMatch(/^\/gruppi\//);
    // il nome nell'etichetta è anch'esso un collegamento alla stessa pagina
    expect(container.querySelector(".etichetta-gruppo a.link")?.getAttribute("href")).toBe(pagina.getAttribute("href"));
    // selezionato: segno visibile (non solo colore); con la pagina del gruppo la freccia, il bottone la apre (A2)
    expect(voce().querySelector(".legenda-spunta")?.textContent).toBe("→");
    expect(voce().getAttribute("data-apre-pagina")).toBe("true");
    // «Togli la selezione» annulla la scelta
    await u.click(within(container).getByRole("button", { name: "Togli la selezione" }));
    expect(voce().getAttribute("aria-pressed")).toBe("false");
  });
  it("legenda (A2): sul bottone scuro un nuovo clic apre la pagina del gruppo, con il mouse come con il tocco", async () => {
    const u = userEvent.setup();
    const assign = vi.fn();
    const originale = window.location;
    Object.defineProperty(window, "location", { configurable: true, value: { ...originale, assign } });
    try {
      const { container } = render(<Hemicycle composizione={CAMERA_ESEMPIO} seggiTotali={SEGGI_CAMERA_ESEMPIO} partitoDiGruppo={PARTITO_DI_GRUPPO_ESEMPIO} hrefGruppo={(id) => `/gruppi/${id}/`} />);
      const voce = container.querySelector<HTMLButtonElement>(".legenda-voce")!;
      await u.click(voce);
      expect(assign).not.toHaveBeenCalled();
      await u.click(voce);
      expect(assign).toHaveBeenCalledWith(expect.stringMatching(/^\/gruppi\//));
    } finally {
      Object.defineProperty(window, "location", { configurable: true, value: originale });
    }
  });
  it("passaggio del mouse su un seggio (D-114): si evidenzia anche il bottone del gruppo nella legenda; all'uscita torna neutro", async () => {
    const { container } = render(<Hemicycle composizione={CAMERA_ESEMPIO} seggiTotali={SEGGI_CAMERA_ESEMPIO} partitoDiGruppo={PARTITO_DI_GRUPPO_ESEMPIO} hrefGruppo={() => null} />);
    const seggio = container.querySelector('circle[data-stato="occupato"]')!;
    const chiave = seggio.getAttribute("data-gruppo")!;
    fireEvent.pointerEnter(seggio, { pointerType: "mouse" });
    expect(container.querySelector(`.legenda-voce[data-legenda-gruppo="${chiave}"]`)?.getAttribute("data-evidenziato")).toBe("true");
    expect(container.querySelectorAll('.legenda-voce[data-evidenziato="true"]')).toHaveLength(1);
    fireEvent.pointerLeave(seggio);
    expect(container.querySelectorAll('.legenda-voce[data-evidenziato="true"]')).toHaveLength(0);
  });
  it("testo centrale: nome lungo in al più tre righe dentro lo spazio libero (nessuna sovrapposizione ai seggi)", async () => {
    const u = userEvent.setup();
    const { container } = render(<Hemicycle composizione={SENATO_ESEMPIO} seggiTotali={SEGGI_SENATO_ESEMPIO} partitoDiGruppo={PARTITO_DI_GRUPPO_ESEMPIO} hrefGruppo={() => null} />);
    await u.click(within(container).getAllByRole("button")[0]);
    const d = disponiSeggi(SEGGI_SENATO_ESEMPIO);
    const righe = [...container.querySelectorAll(".emiciclo-testo")];
    expect(righe.length).toBeGreaterThanOrEqual(1);
    expect(righe.length).toBeLessThanOrEqual(3);
    for (const r of righe) {
      const fs = Number(r.getAttribute("font-size"));
      expect(r.textContent!.length * fs * 0.6).toBeLessThanOrEqual(2 * d.raggioInterno);
    }
  });
  it("selezione condivisa: lo stesso partito si evidenzia in entrambi i rami; senza corrispondente il ramo resta neutro e lo dice", async () => {
    const u = userEvent.setup();
    const { container } = render(
      <SelezioneEmiciclo>
        <Hemicycle composizione={CAMERA_ESEMPIO} seggiTotali={SEGGI_CAMERA_ESEMPIO} partitoDiGruppo={PARTITO_DI_GRUPPO_ESEMPIO} />
        <Hemicycle composizione={SENATO_ESEMPIO} seggiTotali={SEGGI_SENATO_ESEMPIO} partitoDiGruppo={PARTITO_DI_GRUPPO_ESEMPIO} />
      </SelezioneEmiciclo>,
    );
    const [cam, sen] = [...container.querySelectorAll("figure")];
    await u.click(within(cam as HTMLElement).getByRole("button", { name: /Gruppo B/ }));
    expect(cam.querySelectorAll('circle[data-colorato="true"]')).toHaveLength(18);
    expect(sen.querySelectorAll('circle[data-colorato="true"]')).toHaveLength(8);
    await u.click(within(sen as HTMLElement).getByRole("button", { name: /Gruppo D/ }));
    expect(sen.querySelectorAll('circle[data-colorato="true"]')).toHaveLength(3);
    expect(cam.querySelectorAll('circle[data-colorato="true"]')).toHaveLength(0);
    expect(cam.textContent).toContain("Nessun gruppo corrispondente");
  });
});

describe("PositionBar", () => {
  it("usa solo gli stati di voto e mostra valori e legenda", () => {
    const h = renderToStaticMarkup(<PositionBar nome="Gruppo A" conteggi={{ favorevoli: 5, astenuti: 3, contrari: 2, assenti: 0 }} />);
    for (const p of ["favorevole", "astenuto", "contrario"]) expect(h).toContain(`data-posizione="${p}"`);
    expect(h).toContain("Favorevole 50,0%");
    expect(h).toContain("Astenuto 30,0%");
    expect(h).not.toMatch(/--party-/);
  });
});

describe("PositionBar completa (T3.3, D-73 punto 4)", () => {
  it("sei categorie: favorevole, astenuto, contrario, diviso, presenti non votanti, assente; legenda con tutte", async () => {
    const { LegendaPosizioni } = await import("@/components/data/PositionBar");
    const h = renderToStaticMarkup(<PositionBar nome="Gruppo A" nomeCompleto="Gruppo A completo" tipo="quote" nota="su 10 votazioni"
      valori={{ favorevoli: 40, astenuti: 10, contrari: 20, divisi: 10, non_votanti: 10, assenti: 10 }} />);
    for (const p of ["favorevole", "astenuto", "contrario", "diviso", "non_votante", "assente"]) expect(h).toContain(`data-categoria="${p}"`);
    expect(h).toContain("Diviso 10,0%");
    expect(h).toContain("Presenti, non hanno votato 10,0%");
    expect(h).toContain('title="Gruppo A completo"');
    expect(h).toContain("su 10 votazioni");
    const l = renderToStaticMarkup(<LegendaPosizioni />);
    expect(l.match(/<li>/g)).toHaveLength(6);
    expect(h + l).not.toMatch(/--party-|#[0-9a-f]{6}/i);
  });
  it("i conteggi di una votazione: presenti non votanti nella barra, valori zero non scritti sotto la barra", () => {
    const h = renderToStaticMarkup(<PositionBar nome="Gruppo B" conteggi={{ favorevoli: 8, astenuti: 0, contrari: 0, assenti: 1, non_votanti: 1 }} />);
    expect(h).toContain("Favorevole 80,0%");
    expect(h).toContain("Presenti, non hanno votato 10,0%");
    expect(h).not.toContain('data-categoria="astenuto"');
  });
});
