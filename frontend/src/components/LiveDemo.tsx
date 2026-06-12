import { useEffect, useMemo, useState } from "react";
import { motion, AnimatePresence } from "framer-motion";

type Example = {
  question: string;
  sql: string;
  result: { columns: string[]; rows: (string | number)[][] };
  answer: string;
  model: string;
  elapsed: string;
};

const EXAMPLES: Example[] = [
  {
    question: "How many schools have an average SAT reading score above 600?",
    sql:
`SELECT COUNT(*) AS n
FROM   schools s
JOIN   satscores ss ON s.CDSCode = ss.cds
WHERE  ss.AvgScrRead > 600;`,
    result: { columns: ["n"], rows: [[127]] },
    answer: "127 schools in California have an average SAT reading score above 600.",
    model: "qwen3:8b",
    elapsed: "0.31s",
  },
  {
    question: "Which district has the most schools with free meal counts over 500?",
    sql:
`SELECT s.District, COUNT(*) AS n
FROM   schools s
JOIN   frpm f ON s.CDSCode = f.CDSCode
WHERE  f."Free Meal Count (K-12)" > 500
GROUP  BY s.District
ORDER  BY n DESC
LIMIT  1;`,
    result: { columns: ["District", "n"], rows: [["Los Angeles Unified", 412]] },
    answer: "Los Angeles Unified — with 412 such schools.",
    model: "qwen3:8b",
    elapsed: "0.48s",
  },
  {
    question: "Top 3 counties by average enrollment.",
    sql:
`SELECT s.County, AVG(f."Enrollment (K-12)") AS avg_enroll
FROM   schools s
JOIN   frpm f ON s.CDSCode = f.CDSCode
GROUP  BY s.County
ORDER  BY avg_enroll DESC
LIMIT  3;`,
    result: {
      columns: ["County", "avg_enroll"],
      rows: [
        ["Los Angeles", 1148.2],
        ["San Diego",   1024.7],
        ["Orange",       988.3],
      ],
    },
    answer: "Los Angeles leads with ~1,148 students per school, followed by San Diego and Orange.",
    model: "qwen3:8b",
    elapsed: "0.42s",
  },
];

type Phase = "typing_q" | "thinking" | "typing_sql" | "executing" | "showing" | "exiting";

const Q_CPS = 38;
const SQL_CPS = 90;

export default function LiveDemo() {
  const [exampleIdx, setExampleIdx] = useState(0);
  const [phase, setPhase] = useState<Phase>("typing_q");
  const [qChars, setQChars] = useState(0);
  const [sqlChars, setSqlChars] = useState(0);
  const ex = EXAMPLES[exampleIdx];

  const qDuration   = useMemo(() => (ex.question.length / Q_CPS) * 1000, [ex.question]);
  const sqlDuration = useMemo(() => (ex.sql.length      / SQL_CPS) * 1000, [ex.sql]);

  useEffect(() => {
    setQChars(0); setSqlChars(0);
    setPhase("typing_q");

    let raf = 0;
    const t0 = performance.now();
    const tick = (now: number) => {
      const e = now - t0;
      setQChars(Math.min(ex.question.length, Math.floor((e / 1000) * Q_CPS)));
      if (e < qDuration) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [exampleIdx, ex.question.length, qDuration]);

  useEffect(() => {
    if (phase !== "typing_q") return;
    const t = setTimeout(() => setPhase("thinking"), qDuration);
    return () => clearTimeout(t);
  }, [phase, qDuration]);

  useEffect(() => {
    if (phase !== "thinking") return;
    const t = setTimeout(() => setPhase("typing_sql"), 650);
    return () => clearTimeout(t);
  }, [phase]);

  useEffect(() => {
    if (phase !== "typing_sql") return;
    let raf = 0;
    const t0 = performance.now();
    const tick = (now: number) => {
      const e = now - t0;
      setSqlChars(Math.min(ex.sql.length, Math.floor((e / 1000) * SQL_CPS)));
      if (e < sqlDuration) raf = requestAnimationFrame(tick);
      else setPhase("executing");
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [phase, ex.sql, sqlDuration]);

  useEffect(() => {
    if (phase !== "executing") return;
    const t = setTimeout(() => setPhase("showing"), 380);
    return () => clearTimeout(t);
  }, [phase]);

  useEffect(() => {
    if (phase !== "showing") return;
    const t = setTimeout(() => setPhase("exiting"), 5200);
    return () => clearTimeout(t);
  }, [phase]);

  useEffect(() => {
    if (phase !== "exiting") return;
    const t = setTimeout(() => setExampleIdx((i) => (i + 1) % EXAMPLES.length), 650);
    return () => clearTimeout(t);
  }, [phase]);

  const shownQ   = ex.question.slice(0, qChars);
  const shownSql = ex.sql.slice(0, sqlChars);
  const showCursorOnQ   = phase === "typing_q";
  const showCursorOnSql = phase === "typing_sql";

  return (
    <div className="relative font-mono text-[15px] leading-[1.65] text-ink-soft">
      <AnimatePresence mode="wait">
        <motion.div
          key={exampleIdx}
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: phase === "exiting" ? 0 : 1, y: phase === "exiting" ? -10 : 0 }}
          transition={{ duration: 0.55, ease: "easeOut" }}
        >
          <div className="flex items-start gap-3">
            <span className="text-oxblood select-none">&gt;</span>
            <div className="flex-1 text-ink">
              {shownQ}
              {showCursorOnQ && <span className="ink-cursor" />}
            </div>
          </div>

          <div className="mt-7 min-h-[150px]">
            {phase === "thinking" && (
              <motion.div
                initial={{ opacity: 0 }} animate={{ opacity: 1 }}
                className="flex items-center gap-2 text-brown-soft text-[12px] tracking-[0.2em] uppercase"
              >
                <span className="inline-block w-1.5 h-1.5 rounded-full bg-gold live-dot" />
                generating sql · qwen3:8b
              </motion.div>
            )}

            {(phase === "typing_sql" || phase === "executing" || phase === "showing") && (
              <pre className="whitespace-pre text-ink m-0 font-mono">
                {shownSql}
                {showCursorOnSql && <span className="ink-cursor" />}
              </pre>
            )}
          </div>

          <AnimatePresence>
            {(phase === "executing" || phase === "showing") && (
              <motion.div
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0 }}
                transition={{ duration: 0.4 }}
                className="mt-8"
              >
                <div className="flex items-center gap-2 text-brown-soft text-[11px] tracking-[0.2em] uppercase mb-3">
                  <span className="h-px w-6 bg-brown-soft/60" />
                  result
                </div>

                <table className="font-mono text-[13.5px] border-collapse">
                  <thead>
                    <tr className="text-brown text-left">
                      {ex.result.columns.map((c) => (
                        <th key={c} className="pr-6 pb-1 font-normal italic">{c}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {ex.result.rows.map((row, i) => (
                      <motion.tr
                        key={i}
                        initial={{ opacity: 0 }}
                        animate={{ opacity: 1 }}
                        transition={{ delay: 0.1 + i * 0.08 }}
                      >
                        {row.map((v, j) => (
                          <td key={j} className="pr-6 pt-1 text-ink">
                            {typeof v === "number" ? v.toLocaleString() : v}
                          </td>
                        ))}
                      </motion.tr>
                    ))}
                  </tbody>
                </table>

                <motion.div
                  initial={{ opacity: 0 }}
                  animate={{ opacity: 1 }}
                  transition={{ delay: 0.4 }}
                  className="mt-5 font-serif italic text-[15.5px] text-ink-soft max-w-[42rem]"
                >
                  {ex.answer}
                </motion.div>

                <motion.div
                  initial={{ opacity: 0 }}
                  animate={{ opacity: 1 }}
                  transition={{ delay: 0.55 }}
                  className="mt-3 font-mono text-[10.5px] tracking-[0.2em] uppercase text-brown-soft"
                >
                  {ex.model} · {ex.elapsed} · local · zero telemetry
                </motion.div>
              </motion.div>
            )}
          </AnimatePresence>
        </motion.div>
      </AnimatePresence>

      <div className="mt-12 flex items-center gap-3 font-mono text-[10px] tracking-[0.22em] uppercase text-brown-soft">
        {EXAMPLES.map((_, i) => (
          <span
            key={i}
            className={`h-px transition-all duration-500 ${
              i === exampleIdx ? "w-10 bg-oxblood" : "w-6 bg-brown-soft/50"
            }`}
          />
        ))}
        <span className="ml-3">fig. {String(exampleIdx + 1).padStart(2, "0")} of {String(EXAMPLES.length).padStart(2, "0")}</span>
      </div>
    </div>
  );
}
