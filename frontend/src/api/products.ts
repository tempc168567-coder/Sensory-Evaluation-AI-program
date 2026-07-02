import { apiFetch } from "./client";

export interface CatalogSample {
  id: string;
  product_id: string;
  product_name: string;
  lot_code: string | null;
  formulation_version: string | null;
  notes: string | null;
  created_at: string;
}

export interface CatalogSampleCreate {
  product_name: string;
  lot_code?: string;
  notes?: string;
}

export const productsApi = {
  listCatalogSamples: () => apiFetch<CatalogSample[]>("/catalog/samples"),
  createCatalogSample: (data: CatalogSampleCreate) =>
    apiFetch<CatalogSample>("/catalog/samples", {
      method: "POST",
      body: JSON.stringify(data),
    }),
};
