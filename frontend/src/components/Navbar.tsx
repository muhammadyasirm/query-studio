import { useState } from "react";
import { ArrowLeftRight, BookOpen, Braces, Cpu, Database, HelpCircle, Home, Sparkles, X } from "lucide-react";
import { ThemeToggle } from "./ThemeToggle";
import type { Theme } from "../hooks/useTheme";

export type Page = "home" | "optimizer" | "mysql-compiler" | "mongodb-compiler" | "converter" | "docs";

interface Props {
  page: Page;
  onPage: (p: Page) => void;
  theme: Theme;
  onToggleTheme: () => void;
}

const TABS: { id: Page; label: string; short: string; icon: typeof Cpu }[] = [
  { id: "home", label: "Home", short: "Home", icon: Home },
  { id: "optimizer", label: "MySQL Optimizer", short: "Optimizer", icon: Sparkles },
  { id: "mysql-compiler", label: "MySQL Compiler", short: "MySQL", icon: Cpu },
  { id: "mongodb-compiler", label: "MongoDB Compiler", short: "MongoDB", icon: Braces },
  { id: "converter", label: "MySQL ⇄ MongoDB", short: "Convert", icon: ArrowLeftRight },
  { id: "docs", label: "Docs", short: "Docs", icon: BookOpen },
];

export function Navbar({ page, onPage, theme, onToggleTheme }: Props) {
  const [help, setHelp] = useState(false);

  return (
    <header className="sticky top-0 z-40 border-b border-slate-200/90 bg-white/85 backdrop-blur-md dark:border-slate-800 dark:bg-slate-950/85">
      <div className="mx-auto flex max-w-7xl items-center gap-3 px-4 py-2.5">
        <button
          onClick={() => onPage("home")}
          className="flex items-center gap-2.5 rounded-xl pr-2 text-left transition hover:opacity-90 focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-500"
        >
          <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-brand-600 to-indigo-500 text-white shadow-sm">
            <Database className="h-5 w-5" />
          </span>
          <span className="hidden leading-tight sm:block">
            <span className="block text-sm font-bold tracking-tight">QueryStudio</span>
            <span className="block text-[11px] font-medium text-slate-500 dark:text-slate-400">
              MySQL &amp; MongoDB Suite
            </span>
          </span>
        </button>

        <nav className="flex flex-1 items-center gap-1 overflow-x-auto py-0.5" aria-label="Main">
          {TABS.map(({ id, label, short, icon: Icon }) => {
            const active = page === id;
            return (
              <button
                key={id}
                onClick={() => onPage(id)}
                aria-current={active ? "page" : undefined}
                className={`btn shrink-0 !px-3 !py-1.5 text-xs sm:text-sm ${
                  active
                    ? "bg-brand-50 text-brand-700 ring-1 ring-brand-200 dark:bg-brand-600/20 dark:text-brand-200 dark:ring-brand-500/30"
                    : "text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800/80"
                }`}
              >
                <Icon className="h-4 w-4" />
                <span className="hidden lg:inline">{label}</span>
                <span className="lg:hidden">{short}</span>
              </button>
            );
          })}
        </nav>

        <div className="flex items-center gap-1.5">
          <ThemeToggle theme={theme} onToggle={onToggleTheme} />
          <button
            className="btn btn-ghost !p-2"
            onClick={() => setHelp(true)}
            aria-label="Help"
            title="How to use QueryStudio"
          >
            <HelpCircle className="h-4 w-4" />
          </button>
        </div>
      </div>

      {help && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-xs"
          role="dialog"
          aria-modal="true"
          aria-label="Help"
        >
          <div className="card max-h-[85vh] w-full max-w-lg overflow-auto p-6">
            <div className="mb-4 flex items-center justify-between">
              <h2 className="text-lg font-bold">How to use QueryStudio</h2>
              <button
                onClick={() => setHelp(false)}
                aria-label="Close help"
                className="rounded-lg p-1 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <ul className="list-disc space-y-2.5 pl-5 text-sm text-slate-600 dark:text-slate-300">
              <li>
                <b>MySQL Optimizer (SQL Query Doctor)</b>: Diagnoses syntax errors, bad practices (<code>SELECT *</code>, missing <code>WHERE</code>, large <code>IN</code>, leading wildcards, non-SARGable filters), generates index hints, and rewrites an optimized query.
              </li>
              <li>
                <b>MySQL Compiler</b>: Step through Input, Lexical tokens, interactive AST graph, Semantic checks against the schema catalog, and Relational Algebra tree.
              </li>
              <li>
                <b>MongoDB Compiler</b>: Compile MongoDB shell queries (<code>db.collection.find(...)</code>, <code>aggregate([...])</code>, <code>distinct</code>, <code>countDocuments</code>) through MQL lexing, AST parsing, collection/field semantics, and Relational Algebra.
              </li>
              <li>
                <b>MySQL ⇄ MongoDB Converter</b>: Translate queries bidirectionally between MySQL SQL and MongoDB MQL with transformation breakdowns and warnings.
              </li>
              <li>
                Press <kbd className="rounded border px-1.5 py-0.5 text-xs">Ctrl</kbd>+<kbd className="rounded border px-1.5 py-0.5 text-xs">Enter</kbd> in any editor to run immediately, and use the single-click Dark/Light toggle in the top right anytime.
              </li>
            </ul>
          </div>
        </div>
      )}
    </header>
  );
}
