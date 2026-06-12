import { motion } from "framer-motion";
import { Link } from "react-router-dom";
import LiveDemo from "@/components/LiveDemo";

const WORDMARK = "Inkling".split("");

export default function Landing() {
  return (
    <main className="relative min-h-screen w-screen overflow-hidden bg-paper text-ink paper-texture">
      <div className="press-scan" />

      <header className="absolute top-0 left-0 right-0 flex items-center justify-between px-12 py-7 z-20">
        <div className="flex items-baseline gap-3">
          <span className="font-mono text-[10px] tracking-[0.24em] uppercase text-brown">
            Inkling
          </span>
          <span className="font-mono text-[10px] tracking-[0.24em] uppercase text-brown-soft">
            · v0.1 · local
          </span>
        </div>
        <div className="flex items-center gap-2 font-mono text-[10px] tracking-[0.24em] uppercase text-brown-soft">
          <span className="inline-block w-1.5 h-1.5 rounded-full bg-stamp live-dot" />
          qwen3:8b · ready
        </div>
      </header>

      <div className="relative z-10 mx-auto max-w-[1240px] grid grid-cols-12 gap-12 px-14 pt-32 pb-20">
        <section className="col-span-5 pt-6">
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ duration: 0.6 }}
            className="font-mono text-[10px] tracking-[0.28em] uppercase text-oxblood mb-7"
          >
            [ a workspace ]
          </motion.div>

          <h1 className="font-serif font-semibold text-[7.4rem] leading-[0.88] tracking-[-0.045em] text-ink flex">
            {WORDMARK.map((c, i) => (
              <motion.span
                key={i}
                initial={{ opacity: 0, y: 18 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.55, delay: 0.15 + i * 0.04, ease: [0.22, 0.61, 0.36, 1] }}
                className="inline-block"
              >
                {c}
              </motion.span>
            ))}
          </h1>

          <motion.div
            initial={{ scaleX: 0 }}
            animate={{ scaleX: 1 }}
            transition={{ delay: 0.6, duration: 0.75, ease: "easeOut" }}
            className="origin-left mt-3 w-32 h-px bg-ink/60"
          />

          <motion.p
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.75, duration: 0.6 }}
            className="mt-7 font-serif italic text-[1.7rem] leading-[1.15] text-brown max-w-[20rem]"
          >
            ask your data a small question.
          </motion.p>

          <motion.p
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ delay: 1.0, duration: 0.6 }}
            className="mt-10 font-sans text-[15px] leading-[1.65] text-ink-soft max-w-[22rem]"
          >
            A local text-to-SQL workspace. Pose a question in plain English; a
            small open model on your laptop writes the SQL, runs it against your
            database, and reads the answer back. Nothing leaves the machine.
          </motion.p>

          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ delay: 1.3, duration: 0.6 }}
            className="mt-12 flex flex-col gap-5"
          >
            <Link
              to="/setup"
              className="group inline-flex items-baseline gap-3 self-start font-mono text-[13px] tracking-[0.22em] uppercase text-ink border-b-2 border-ink pb-1.5 hover:text-oxblood hover:border-oxblood transition-colors"
            >
              <span>Start a session</span>
              <span className="inline-block transition-transform group-hover:translate-x-1.5">→</span>
            </Link>
            <Link
              to="/eval"
              className="self-start inline-flex items-center gap-2 px-3 py-[5px] border border-ink/40 text-ink-soft bg-ink/[0.02] hover:border-ink hover:text-ink hover:bg-ink/[0.05] font-mono text-[10px] tracking-[0.18em] uppercase transition-colors duration-150"
            >
              <span>≡</span>
              <span>or run an evaluation</span>
            </Link>
          </motion.div>

          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ delay: 1.55, duration: 0.6 }}
            className="mt-16 flex items-center gap-4 font-mono text-[9.5px] tracking-[0.24em] uppercase text-brown-soft"
          >
            <span>private by design</span>
            <span className="text-brown-soft/40">·</span>
            <span>open weights</span>
          </motion.div>
        </section>

        <section className="col-span-7 pt-4 relative">
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ delay: 0.85, duration: 0.6 }}
            className="mb-8 flex items-baseline justify-between border-b border-ink/15 pb-3"
          >
            <span className="font-mono text-[10.5px] tracking-[0.24em] uppercase text-oxblood">
              live · session
            </span>
            <span className="font-mono text-[10px] tracking-[0.22em] uppercase text-brown-soft flex items-center gap-2">
              <span className="inline-block w-1.5 h-1.5 rounded-full bg-gold-bright live-dot" />
              recording
            </span>
          </motion.div>

          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ delay: 1.05, duration: 0.7 }}
          >
            <LiveDemo />
          </motion.div>
        </section>
      </div>

      <footer className="absolute bottom-0 left-0 right-0 flex items-center justify-between px-12 py-6 z-20">
        <span className="font-mono text-[9.5px] tracking-[0.24em] uppercase text-brown-soft">
          inkling · text-to-sql, on your machine
        </span>
        <span className="font-mono text-[9.5px] tracking-[0.24em] uppercase text-brown-soft">
          sheet 01 / 01
        </span>
      </footer>
    </main>
  );
}
