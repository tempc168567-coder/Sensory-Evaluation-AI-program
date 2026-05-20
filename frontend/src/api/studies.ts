import { apiFetch } from "./client";

export interface Study {
  id: string;
  code: string;
  title: string;
  method: string;
  description: string | null;
  owner_id: string;
  created_at: string;
}

export interface StudyCreate {
  code: string;
  title: string;
  method: string;
  description?: string;
}

export const METHODS = [
  { value: "discrimination", label: "Discrimination" },
  { value: "descriptive", label: "Descriptive" },
  { value: "consumer", label: "Consumer" },
  { value: "tds", label: "TDS" },
  { value: "ti", label: "TI" },
  { value: "mixed", label: "Mixed" },
] as const;

export const studiesApi = {
  list: () => apiFetch<Study[]>("/studies"),
  get: (studyId: string) => apiFetch<Study>(`/studies/${studyId}`),
  create: (data: StudyCreate) =>
    apiFetch<Study>("/studies", { method: "POST", body: JSON.stringify(data) }),
  clone: (studyId: string, data: { code: string; title: string }) =>
    apiFetch<Study>(`/studies/${studyId}/clone`, { method: "POST", body: JSON.stringify(data) }),
  delete: (studyId: string) =>
    apiFetch<void>(`/studies/${studyId}`, { method: "DELETE" }),
};
