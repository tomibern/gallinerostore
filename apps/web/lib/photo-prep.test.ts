import { describe, expect, it } from "vitest";

import { AS_IS_LIMIT, resizedDimensions, uploadPlan } from "./photo-prep";

describe("resizedDimensions", () => {
  it("lleva el lado mayor a 2048 px sin deformar la foto", () => {
    expect(resizedDimensions(4032, 3024)).toEqual({ width: 2048, height: 1536 });
    expect(resizedDimensions(3024, 4032)).toEqual({ width: 1536, height: 2048 });
  });

  it("no agranda una foto chica", () => {
    expect(resizedDimensions(800, 600)).toEqual({ width: 800, height: 600 });
    expect(resizedDimensions(2048, 100)).toEqual({ width: 2048, height: 100 });
  });

  it("redondea y nunca deja un lado en cero", () => {
    expect(resizedDimensions(10000, 3, 2048)).toEqual({ width: 2048, height: 1 });
    expect(resizedDimensions(3000, 2001, 1000)).toEqual({ width: 1000, height: 667 });
  });
});

describe("uploadPlan", () => {
  it("achica lo que el navegador puede abrir, pese lo que pese", () => {
    expect(uploadPlan({ decodable: true, size: 20 * 1024 * 1024 })).toBe("resize");
  });

  it("manda tal cual un formato que no abre (HEIC) si pesa menos de 4 MB", () => {
    expect(uploadPlan({ decodable: false, size: 3 * 1024 * 1024 })).toBe("as_is");
    expect(uploadPlan({ decodable: false, size: AS_IS_LIMIT - 1 })).toBe("as_is");
  });

  it("no manda un formato que no abre de 4 MB o más", () => {
    expect(uploadPlan({ decodable: false, size: AS_IS_LIMIT })).toBe("too_large");
    expect(uploadPlan({ decodable: false, size: 12 * 1024 * 1024 })).toBe("too_large");
  });
});
