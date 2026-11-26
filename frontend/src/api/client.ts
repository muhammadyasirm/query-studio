import type {
  CompileRequest, CompileResponse, ErrorDetail, HealthResponse, LexResponse,
  OptimizeRequest, OptimizeResponse, ParseResponse, RaResult, SchemaDef,
  SemanticResult, TranspileRequest, TranspileResponse,
} from "../types/api";

const rawUrl = (import.meta.env.VITE_API_URL ?? "http://localhost:8000").trim();
export const BASE_URL: string = rawUrl.replace(/\/+$/, "");

/** Error carrying the backend's shared error shape. */
export class ApiError extends Error {
  detail: ErrorDetail;
  constructor(detail: ErrorDetail) {
    super(detail.message);
    this.detail = detail;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${BASE_URL}${path}`, {
      ...init,
      headers: { "Content-Type": "application/json" },
    });
  } catch {
    const isLocal = BASE_URL.includes("localhost") || BASE_URL.includes("127.0.0.1");
    throw new ApiError({
      stage: "network",
      message: `Cannot reach the backend at ${BASE_URL}.`,
      line: null, column: null,
      hint: isLocal
        ? "Start it with: uvicorn app.main:app --reload (from the backend folder)."
        : "Verify that the deployed backend is online and VITE_API_URL / CORS settings match.",
    });
  }
  const body: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const err = (body as { error?: ErrorDetail } | null)?.error;
    throw new ApiError(err ?? {
      stage: "server", message: `Request failed with status ${response.status}.`,
      line: null, column: null, hint: null,
    });
  }
  return body as T;
}

const post = <T>(path: string, payload: unknown) =>
  request<T>(path, { method: "POST", body: JSON.stringify(payload) });

export const api = {
  health: () => request<HealthResponse>("/api/health"),
  defaultSchema: () => request<SchemaDef>("/api/schema/default"),
  compile: (req: CompileRequest) => post<CompileResponse>("/api/compile", req),
  lex: (req: CompileRequest) => post<LexResponse>("/api/lex", req),
  parse: (req: CompileRequest) => post<ParseResponse>("/api/parse", req),
  semantic: (req: CompileRequest) => post<SemanticResult>("/api/semantic", req),
  relationalAlgebra: (req: CompileRequest) => post<RaResult>("/api/relational-algebra", req),
  transpile: (req: TranspileRequest) => post<TranspileResponse>("/api/transpile", req),
  optimize: (req: OptimizeRequest) => post<OptimizeResponse>("/api/optimize", req),
};
