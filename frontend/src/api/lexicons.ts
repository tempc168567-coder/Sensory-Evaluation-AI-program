import { apiDownload, apiFetch, apiUpload } from "./client";

export interface LexiconPublic {
  id: string;
  name: string;
  domain: string | null;
  description: string | null;
  is_published: boolean;
  attribute_count: number;
  created_at: string;
  updated_at: string;
}

export interface LexiconDetail extends LexiconPublic {
  attributes: AttributePublic[];
}

export interface LexiconCreate {
  name: string;
  domain?: string;
  description?: string;
}

export interface LexiconPatch {
  name?: string;
  domain?: string;
  description?: string;
}

export interface AttributePublic {
  id: string;
  term: string;
  term_localized: Record<string, string>;
  definition: string | null;
  anchors: Record<string, unknown>;
  modality: string | null;
  created_at: string;
}

export interface AttributeCreate {
  term: string;
  term_localized?: Record<string, string>;
  definition?: string;
  anchors?: Record<string, unknown>;
  modality?: string;
}

export interface AttributePatch {
  term?: string;
  term_localized?: Record<string, string>;
  definition?: string;
  anchors?: Record<string, unknown>;
  modality?: string;
}

export interface ImportRowError {
  row: number;
  field: string | null;
  message: string;
}

export interface AttributeImportResult {
  total_rows: number;
  imported_rows: number;
  failed_rows: number;
  errors: ImportRowError[];
}

export const lexiconsApi = {
  list: (params?: { domain?: string; q?: string }) => {
    const qs = new URLSearchParams();
    if (params?.domain) qs.set("domain", params.domain);
    if (params?.q) qs.set("q", params.q);
    const suffix = qs.size ? `?${qs}` : "";
    return apiFetch<LexiconPublic[]>(`/lexicons${suffix}`);
  },
  create: (body: LexiconCreate) =>
    apiFetch<LexiconPublic>("/lexicons", { method: "POST", body: JSON.stringify(body) }),
  get: (id: string) => apiFetch<LexiconDetail>(`/lexicons/${id}`),
  patch: (id: string, body: LexiconPatch) =>
    apiFetch<LexiconPublic>(`/lexicons/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  delete: (id: string) => apiFetch<void>(`/lexicons/${id}`, { method: "DELETE" }),
  publish: (id: string) => apiFetch<LexiconPublic>(`/lexicons/${id}/publish`, { method: "POST" }),
  clone: (id: string) => apiFetch<LexiconPublic>(`/lexicons/${id}/clone`, { method: "POST" }),
  addAttribute: (lexiconId: string, attributeId: string) =>
    apiFetch<void>(`/lexicons/${lexiconId}/attributes/${attributeId}`, { method: "POST" }),
  removeAttribute: (lexiconId: string, attributeId: string) =>
    apiFetch<void>(`/lexicons/${lexiconId}/attributes/${attributeId}`, { method: "DELETE" }),
  importAttributes: (lexiconId: string, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return apiUpload<AttributeImportResult>(`/lexicons/${lexiconId}/attributes/import`, form);
  },
};

export const attributeImportTemplate = {
  download: () => apiDownload("/attributes/import-template", "attribute_import_template.xlsx"),
};

export const attributesApi = {
  list: (params?: { q?: string; modality?: string }) => {
    const qs = new URLSearchParams();
    if (params?.q) qs.set("q", params.q);
    if (params?.modality) qs.set("modality", params.modality);
    const suffix = qs.size ? `?${qs}` : "";
    return apiFetch<AttributePublic[]>(`/attributes${suffix}`);
  },
  create: (body: AttributeCreate) =>
    apiFetch<AttributePublic>("/attributes", { method: "POST", body: JSON.stringify(body) }),
  patch: (id: string, body: AttributePatch) =>
    apiFetch<AttributePublic>(`/attributes/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  delete: (id: string) => apiFetch<void>(`/attributes/${id}`, { method: "DELETE" }),
};
