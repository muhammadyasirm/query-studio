// Mirrors backend/app/models/schemas.py field for field (snake_case).
export type Dialect = "mysql" | "mongodb";
export type StageState = "success" | "error" | "skipped";
export type StageKey = "sql_input" | "lexical" | "syntax" | "semantic" | "relational_algebra";
export type TokenCategory =
  | "KEYWORD" | "IDENTIFIER" | "OPERATOR" | "LITERAL_STRING"
  | "LITERAL_NUMBER" | "PUNCTUATION" | "FUNCTION";

export interface ColumnDef { name: string; data_type: string; primary_key: boolean; nullable: boolean; foreign_key: string | null }
export interface TableDef { name: string; columns: ColumnDef[] }
export interface SchemaDef { tables: TableDef[] }
export interface SchemaInput { tables?: TableDef[] | null; create_sql?: string | null }

export interface CompileRequest { sql: string; dialect: Dialect; schema?: SchemaInput | null }
export interface TranspileRequest { sql: string; source_dialect: Dialect; target_dialect: Dialect }
export interface OptimizeRequest { query: string; dialect?: "mysql" }

export interface Token { type: string; value: string; line: number; column: number; category: TokenCategory }
export interface AstNode { id: string; node_type: string; label: string; value?: string | null; children: AstNode[] }
export interface SemanticCheck { status: "pass" | "fail" | "warn"; message: string; node_id?: string | null }
export interface ResolvedColumn { column: string; table: string; data_type: string; node_id?: string | null }
export interface SemanticResult {
  valid: boolean; checks: SemanticCheck[]; errors: SemanticCheck[];
  warnings: SemanticCheck[]; resolved_columns: ResolvedColumn[];
}
export interface RaNode { id: string; operator: string; symbol: string; args: string[]; children: RaNode[] }
export interface RaResult { tree: RaNode; expression: string }

export interface ErrorDetail { stage: string; message: string; line: number | null; column: number | null; hint: string | null }
export interface ErrorResponse { error: ErrorDetail }

export interface SqlInputInfo { sql: string; length: number; line_count: number; dialect: Dialect }
export type StageStatus = Record<StageKey, StageState>;
export interface CompileResponse {
  sql_input: SqlInputInfo;
  tokens: Token[] | null;
  ast: AstNode | null;
  semantic: SemanticResult | null;
  relational_algebra: RaResult | null;
  stage_status: StageStatus;
  errors: ErrorDetail[];
}
export interface LexResponse { tokens: Token[] }
export interface ParseResponse { ast: AstNode }
export interface TranspileResponse { original: string; converted: string; changes: string[]; warnings: string[] }

export interface OptimizationIssue {
  rule: string;
  severity: "high" | "medium" | "low";
  title: string;
  description: string;
  impact: string;
}

export interface QueryComplexity {
  tables: number;
  joins: number;
  conditions: number;
  subqueries: number;
  score: "Low" | "Moderate" | "High";
}

export interface OptimizeResponse {
  errors: string[];
  warnings: string[];
  suggestions: OptimizationIssue[];
  optimized_query: string;
  formatted_query: string;
  complexity: QueryComplexity;
  is_optimized: boolean;
  index_recommendations: string[];
}

export interface HealthResponse { status: string }
