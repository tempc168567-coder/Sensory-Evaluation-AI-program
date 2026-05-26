import { apiFetch } from "./client";

export interface Study {
  id: string;
  code: string;
  title: string;
  method: string;
  description: string | null;
  owner_id: string;
  created_at: string;
  has_active_deployment?: boolean;
  version_status?: string | null;
}

export interface StudyCreate {
  code: string;
  title: string;
  method: string;
  description?: string;
}

export const METHODS = [
  { value: "discrimination", label: "辨別測試 (Discrimination)" },
  { value: "descriptive", label: "描述分析 (Descriptive)" },
  { value: "consumer", label: "消費者測試 (Consumer)" },
  { value: "tds", label: "TDS 時域主導性 (TDS)" },
  { value: "ti", label: "TI 時域強度 (TI)" },
  { value: "mixed", label: "混合 (Mixed)" },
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
