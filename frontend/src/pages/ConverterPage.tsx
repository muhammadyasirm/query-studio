import { ConverterView } from "../components/ConverterView";
import type { Dialect } from "../types/api";

export function ConverterPage({ onCompileQuery }: { onCompileQuery?: (d: Dialect, q: string) => void }) {
  return <ConverterView onCompileQuery={onCompileQuery} />;
}
