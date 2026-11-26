import { useState } from "react";
import { Navbar, type Page } from "./components/Navbar";
import { ToastProvider } from "./components/ToastProvider";
import { CompilerPage } from "./pages/CompilerPage";
import { ConverterPage } from "./pages/ConverterPage";
import { DocsPage } from "./pages/DocsPage";
import { LandingPage } from "./pages/LandingPage";
import { OptimizerPage } from "./pages/OptimizerPage";
import { MONGODB_EXAMPLES, COMPILER_EXAMPLES } from "./constants";
import { useTheme } from "./hooks/useTheme";
import type { Dialect } from "./types/api";

export default function App() {
  const { theme, toggle } = useTheme();
  const [page, setPage] = useState<Page>("home");
  const [compilerDialect, setCompilerDialect] = useState<Dialect>("mysql");
  const [externalQuery, setExternalQuery] = useState<{ sql: string; nonce: number } | null>(null);

  const navigate = (next: Page) => {
    if (next === "mysql-compiler" && compilerDialect !== "mysql") {
      setCompilerDialect("mysql");
      setExternalQuery({ sql: COMPILER_EXAMPLES[0].sql, nonce: Date.now() });
    } else if (next === "mongodb-compiler" && compilerDialect !== "mongodb") {
      setCompilerDialect("mongodb");
      setExternalQuery({ sql: MONGODB_EXAMPLES[0].sql, nonce: Date.now() });
    }
    setPage(next);
  };

  const handleDialectChange = (d: Dialect) => {
    setCompilerDialect(d);
    setPage(d === "mysql" ? "mysql-compiler" : "mongodb-compiler");
  };

  const openInCompiler = (dialect: Dialect, sql: string) => {
    setCompilerDialect(dialect);
    setExternalQuery({ sql, nonce: Date.now() });
    setPage(dialect === "mysql" ? "mysql-compiler" : "mongodb-compiler");
  };

  return (
    <ToastProvider>
      <Navbar page={page} onPage={navigate} theme={theme} onToggleTheme={toggle} />
      <main className="mx-auto max-w-7xl px-4 py-6">
        {page === "home" && (
          <LandingPage onNavigate={navigate} theme={theme} onToggleTheme={toggle} />
        )}
        {page === "optimizer" && (
          <OptimizerPage onCompileMySQL={(sql) => openInCompiler("mysql", sql)} />
        )}
        {(page === "mysql-compiler" || page === "mongodb-compiler") && (
          <CompilerPage
            theme={theme}
            dialect={compilerDialect}
            onDialectChange={handleDialectChange}
            externalQuery={externalQuery}
          />
        )}
        {page === "converter" && (
          <ConverterPage onCompileQuery={openInCompiler} />
        )}
        {page === "docs" && (
          <DocsPage onNavigate={navigate} />
        )}
      </main>
    </ToastProvider>
  );
}
