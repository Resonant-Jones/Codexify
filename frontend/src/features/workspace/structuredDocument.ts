import { buildAuthenticatedFetchInit } from "@/lib/api";
import { resolveApiUrl } from "@/lib/runtimeConfig";

export const STRUCTURED_MIME = "application/vnd.codexify.structured+json";
export type Target = { id: string; title: string };
export type Run = {
  text: string | null;
  marks: string[];
  href: string | null;
  link: boolean;
  target: Target | null;
};
export type Attachment = {
  document_id: string;
  key: string;
  name: string;
  caption: Run[];
  state: "verified" | "outstanding" | "unavailable" | "policy_excluded" | "failed";
  mime: string | null;
};
export type Block = {
  kind: string;
  runs: Run[];
  target: Target | null;
  label: string | null;
  level: number | null;
  checked: boolean | null;
  children: Block[];
  asset: Attachment | null;
  cells: Run[][];
  column_header: boolean;
  row_header: boolean;
};
export type Cell = {
  kind: string;
  value: string | number | boolean | null;
  runs: Run[] | null;
  files: Attachment[] | null;
  links: (Target | null)[] | null;
};
export type DocumentView = Target & {
  kind: string;
  provider: string;
  captured: string;
  complete: boolean;
  preserved: number;
  unsupported: number;
  unavailable: number;
  blocks: Block[] | null;
  page_size: number;
  tables: {
    columns: { name: string; kind: string }[];
    records: { page: Target | null; cells: Cell[] }[];
    total: number | null;
  }[];
};

async function read(id: string, suffix: string, signal?: AbortSignal) {
  const response = await fetch(
    resolveApiUrl(`/api/media/documents/${encodeURIComponent(id)}/structured${suffix}`),
    buildAuthenticatedFetchInit({ signal, cache: "no-store", redirect: "error" })
  );
  if (!response.ok) throw new Error("Document unavailable");
  return response;
}

export async function loadView(id: string, offset: number, signal: AbortSignal) {
  const response = await read(id, `?offset=${offset}`, signal);
  const view: DocumentView = await response.json();
  if (view.id !== id) throw new Error("Unexpected document");
  return view;
}

export async function loadAttachment(file: Attachment, signal?: AbortSignal) {
  const response = await read(
    file.document_id,
    `/attachments/${encodeURIComponent(file.key)}`,
    signal
  );
  const blob = await response.blob();
  if (blob.type !== file.mime || !["image/png", "application/pdf"].includes(blob.type))
    throw new Error("Attachment unavailable");
  return URL.createObjectURL(blob);
}
