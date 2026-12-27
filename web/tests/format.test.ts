import { describe, expect, it } from "vitest";
import { DATO_NON_DISPONIBILE, data, formatta, numero, percentuale } from "@/lib/format";

describe("format", () => {
  it("numeri in formato italiano", () => {
    expect(numero(1234)).toBe("1.234");
    expect(numero(28377)).toBe("28.377");
    expect(numero(7965329)).toBe("7.965.329");
    expect(numero(3.456, 2)).toBe("3,46");
  });
  it("percentuali con la virgola", () => {
    expect(percentuale(87.4056)).toBe("87,4%");
    expect(percentuale(50, 0)).toBe("50%");
  });
  it("date gg/mm/aaaa", () => {
    expect(data("2026-10-22")).toBe("22/10/2026");
    expect(data("2026-10-22T10:00:00")).toBe("22/10/2026");
  });
  it("valori mancanti: mai 0 né vuoto", () => {
    for (const tipo of ["numero", "data", "percentuale"] as const) {
      expect(formatta(null, { tipo })).toBe(DATO_NON_DISPONIBILE);
      expect(formatta(undefined, { tipo })).toBe(DATO_NON_DISPONIBILE);
      expect(formatta("", { tipo })).toBe(DATO_NON_DISPONIBILE);
    }
    expect(numero(NaN)).toBe(DATO_NON_DISPONIBILE);
    expect(data("non una data")).toBe(DATO_NON_DISPONIBILE);
  });
  it("lo zero vero resta zero", () => {
    expect(numero(0)).toBe("0");
    expect(percentuale(0)).toBe("0,0%");
  });
});
