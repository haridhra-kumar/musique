import { Link } from "@tanstack/react-router";
import { motion } from "framer-motion";
import type { ReactNode } from "react";

const rise = { hidden: { opacity: 0, y: 18 }, show: { opacity: 1, y: 0, transition: { duration: 0.5, ease: "easeOut" as const } } };
const group = { hidden: {}, show: { transition: { staggerChildren: 0.08 } } };

const NAV = [
  { href: "#about", label: "About" },
  { href: "#how", label: "How It Works" },
  { href: "#features", label: "Features" },
  { href: "#students", label: "For Students" },
  { href: "#teachers", label: "For Teachers" },
];

function Diamond({ className = "" }: { className?: string }) {
  return <span aria-hidden="true" className={`inline-block w-2.5 h-2.5 rotate-45 bg-ember ${className}`} />;
}

function Arrow() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round">
      <line x1="4" y1="12" x2="20" y2="12" /><polyline points="14 6 20 12 14 18" />
    </svg>
  );
}

function Tile({ children, className = "" }: { children: ReactNode; className?: string }) {
  return (
    <motion.div variants={rise} whileHover={{ y: -4 }}
      className={`rounded-[26px] border border-ink bg-ivory p-5 transition-shadow hover:shadow-[0_14px_30px_-20px_rgba(20,20,20,0.6)] ${className}`}>
      {children}
    </motion.div>
  );
}

function PitchArt() {
  return (
    <svg viewBox="0 0 240 110" className="w-full h-full" aria-hidden="true">
      <polyline fill="none" stroke="#141414" strokeWidth="1" strokeDasharray="3 3" opacity="0.5"
        points="0,60 30,40 60,62 90,30 120,58 150,38 180,64 210,34 240,52" />
      <motion.polyline fill="none" stroke="#D9541E" strokeWidth="2.4" strokeLinecap="round"
        initial={{ pathLength: 0 }} animate={{ pathLength: 1 }} transition={{ duration: 2, ease: "easeInOut" }}
        points="0,64 30,44 60,58 90,36 120,62 150,42 180,60 210,30 240,48" />
      {[90, 180].map((x) => <circle key={x} cx={x} cy={x === 90 ? 36 : 60} r="4" fill="#F4EE9C" stroke="#141414" />)}
    </svg>
  );
}

function Bars() {
  const h = [30, 55, 42, 70, 48, 82, 60, 90, 66, 76, 40, 58, 72, 50];
  return (
    <div className="flex items-end gap-1.5 h-20">
      {h.map((v, i) => (
        <motion.span key={i} className="flex-1 rounded-full bg-ink" style={{ opacity: 0.25 + (i % 4) * 0.2 }}
          initial={{ height: 4 }} whileInView={{ height: `${v}%` }} viewport={{ once: true }}
          transition={{ duration: 0.8, delay: i * 0.04 }} />
      ))}
    </div>
  );
}

export default function Landing() {
  return (
    <div className="min-h-screen bg-bg-primary text-ink">
      {/* Nav */}
      <div className="sticky top-0 z-50 px-3 md:px-8 pt-4 bg-bg-primary/85 backdrop-blur-md pb-2">
        <nav className="max-w-[1240px] mx-auto h-14 rounded-full border border-ink bg-ivory flex items-center justify-between pl-5 pr-2 gap-4">
          <a href="#top" className="logo-serif text-xl flex items-center gap-2"><Diamond />musique<span>.</span></a>
          <span className="hidden xl:block h-px w-16 bg-ink" />
          <div className="hidden lg:flex items-center gap-6 text-[13px]">
            {NAV.map((n) => <a key={n.href} href={n.href} className="hover:text-ember transition-colors">{n.label}</a>)}
          </div>
          <span className="hidden xl:block h-px w-16 bg-ink" />
          <div className="flex items-center gap-2">
            <Link to="/login" className="text-[13px] px-3 py-2 hover:text-ember transition-colors">Login</Link>
            <Link to="/register" className="btn-butter">Get Started</Link>
          </div>
        </nav>
      </div>

      {/* Hero */}
      <section id="top" className="max-w-[1240px] mx-auto px-4 md:px-8 pt-8 md:pt-14 pb-20">
        <div className="grid lg:grid-cols-[1.05fr_1fr] gap-10 items-center">
          <motion.div variants={group} initial="hidden" animate="show" className="grid grid-cols-2 gap-4 order-2 lg:order-1">
            <div className="flex flex-col gap-4">
              <Tile className="!p-0 overflow-hidden">
                <div className="p-5 flex items-start justify-between">
                  <div><p className="font-display text-4xl tracking-tight">7</p><p className="text-[12px] mt-1">Scores per take</p></div>
                  <span className="w-10 h-10 rounded-full border border-ink bg-butter grid place-items-center -rotate-45"><Arrow /></span>
                </div>
                <div className="h-28 border-t border-ink bg-[#F3EDE1] px-3 py-2"><PitchArt /></div>
              </Tile>
              <Tile className="bg-sand">
                <div className="flex items-start justify-between">
                  <p className="font-display text-2xl leading-tight">Pitch,<br />rhythm & tempo</p>
                  <span className="text-[10px] px-2 py-0.5 rounded-full border border-ink bg-butter">AI</span>
                </div>
                <p className="text-[12px] text-text-dim mt-3">Every recording is compared note-by-note against the reference.</p>
              </Tile>
            </div>
            <div className="flex flex-col gap-4 pt-8">
              <Tile className="!py-3 flex items-center justify-between">
                <span className="flex gap-1">{[0, 1, 2, 3, 4].map((i) => <Diamond key={i} />)}</span>
                <span className="text-[12px]">Teacher‑reviewed</span>
              </Tile>
              <Tile className="bg-sand">
                <p className="text-[11px] uppercase tracking-wider mb-3">Live feedback</p>
                <Bars />
                <p className="font-display text-2xl mt-4">Timestamped notes</p>
                <p className="text-[12px] text-text-dim mt-1">Teachers comment at the exact second it matters.</p>
              </Tile>
            </div>
          </motion.div>

          <motion.div variants={group} initial="hidden" animate="show" className="order-1 lg:order-2">
            <motion.p variants={rise} className="section-label mb-5 flex items-center gap-2"><Diamond /> AI performance coach for musicians</motion.p>
            <motion.h1 variants={rise} className="font-display text-[44px] md:text-[64px] leading-[1.02] tracking-[-0.04em]">
              Hear what your teacher hears — <span className="inline-flex items-center gap-1 align-middle">
                <span className="w-11 h-11 rounded-full bg-ember border border-ink" />
                <span className="w-11 h-11 -ml-4 rounded-full bg-butter border border-ink" />
              </span> every time you practise
            </motion.h1>
            <motion.p variants={rise} className="mt-6 text-[15px] text-text-soft max-w-[520px] leading-relaxed">
              Record a song, and Musique scores your pitch, rhythm and tempo in seconds. Teachers set assignments, review
              submissions and leave feedback right on the timeline — so every practice session moves you forward.
            </motion.p>
            <motion.div variants={rise} className="mt-8 flex flex-wrap items-center gap-3">
              <Link to="/register" className="inline-flex items-center gap-3 rounded-full bg-ink text-ivory pl-6 pr-5 py-3.5 text-[14px] hover:-translate-y-0.5 transition-transform">
                Start practising <Arrow />
              </Link>
              <a href="#how" className="inline-flex items-center gap-3 rounded-full border border-ink bg-sand pl-6 pr-2 py-2 text-[14px] hover:bg-butter transition-colors">
                See how it works
                <span className="w-8 h-8 rounded-full bg-ink text-ivory grid place-items-center">
                  <svg width="12" height="12" viewBox="0 0 24 24" fill="currentColor"><polygon points="6 4 20 12 6 20" /></svg>
                </span>
              </a>
            </motion.div>
            <motion.div variants={rise} className="mt-10 grid grid-cols-2 gap-0">
              {[
                ["3 roles", "Students, teachers and studio admins in one place."],
                ["< 1 min", "From recording to a full performance report."],
              ].map(([n, t], i) => (
                <div key={n} className={`rounded-[22px] border border-ink bg-ivory p-4 ${i === 1 ? "-ml-px" : ""}`}>
                  <div className="flex items-center gap-2 mb-3"><Diamond /><span className="flex-1 h-px bg-ink" /></div>
                  <p className="font-display text-3xl">{n}</p>
                  <p className="text-[12px] text-text-dim mt-1">{t}</p>
                </div>
              ))}
            </motion.div>
          </motion.div>
        </div>
      </section>

      {/* About */}
      <section id="about" className="border-y border-ink bg-ivory">
        <div className="max-w-[1240px] mx-auto px-4 md:px-8 py-16 grid md:grid-cols-[1fr_1.4fr] gap-10 items-center">
          <h2 className="font-display text-4xl md:text-5xl leading-[1.05]">Practice, measured.<br /><span className="text-ember">Progress, felt.</span></h2>
          <p className="text-[15px] text-text-soft leading-relaxed">
            Musique turns every practice take into clear, objective feedback. Singers and instrumentalists see exactly where
            they drifted off pitch or rushed the beat, teachers spend their time on coaching instead of guesswork, and music
            studios get one tidy place for classes, assignments and progress.
          </p>
        </div>
      </section>

      {/* How it works */}
      <section id="how" className="max-w-[1240px] mx-auto px-4 md:px-8 py-20">
        <p className="section-label mb-3">How Musique works</p>
        <h2 className="font-display text-4xl md:text-5xl mb-10 max-w-[640px]">Four steps from first take to a better performance</h2>
        <motion.div variants={group} initial="hidden" whileInView="show" viewport={{ once: true }} className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {[
            ["01", "Join your class", "Sign up and join with your teacher's class code."],
            ["02", "Record or upload", "Sing or play straight into the browser, or upload audio or video."],
            ["03", "Get your scores", "AI compares your take to the reference for pitch, rhythm and tempo."],
            ["04", "Learn from feedback", "Read timestamped teacher notes and practise the exact spots."],
          ].map(([n, t, d], i) => (
            <Tile key={n} className={i % 2 ? "bg-sand lg:mt-8" : ""}>
              <p className="font-display text-5xl text-ember">{n}</p>
              <p className="font-display text-xl mt-6">{t}</p>
              <p className="text-[13px] text-text-dim mt-2">{d}</p>
            </Tile>
          ))}
        </motion.div>
      </section>

      {/* Features */}
      <section id="features" className="bg-ink text-ivory">
        <div className="max-w-[1240px] mx-auto px-4 md:px-8 py-20">
          <p className="text-[11px] uppercase tracking-[0.12em] text-butter mb-3">AI‑powered vocal assessment</p>
          <h2 className="font-display text-4xl md:text-5xl mb-10 max-w-[700px]">Objective feedback on what matters</h2>
          <div className="grid md:grid-cols-3 gap-4">
            {[
              ["Pitch accuracy", "Note-by-note pitch map against the reference, with every off-key moment marked."],
              ["Rhythm & timing", "See where you rushed or dragged, down to the second."],
              ["Tempo consistency", "Track whether you held a steady pulse from start to finish."],
              ["Vocal stability", "Measure how steady your sustained notes are."],
              ["Mistake timeline", "Jump straight to each mistake and replay it."],
              ["Two feedback modes", "Plain-language tips for beginners, detailed notes for musicians."],
            ].map(([t, d], i) => (
              <motion.div key={t} whileHover={{ y: -4 }}
                className={`rounded-[24px] border border-ivory/30 p-6 ${i === 0 ? "bg-butter text-ink border-ink" : ""}`}>
                <Diamond />
                <p className="font-display text-2xl mt-4">{t}</p>
                <p className={`text-[13px] mt-2 ${i === 0 ? "text-ink/70" : "text-ivory/65"}`}>{d}</p>
              </motion.div>
            ))}
          </div>
        </div>
      </section>

      {/* Students & teachers */}
      <section className="max-w-[1240px] mx-auto px-4 md:px-8 py-20 grid lg:grid-cols-2 gap-5">
        {[
          { id: "students", tag: "For Students", title: "Practise with a coach in your pocket", bg: "bg-ivory",
            items: ["See your assignments and due dates at a glance", "Record directly in the browser", "Instant scores after every take", "Teacher feedback pinned to the timeline", "Your full recording history in one place"] },
          { id: "teachers", tag: "For Teachers", title: "Review a whole class in the time one used to take", bg: "bg-sand",
            items: ["Create classes and invite with a code", "Set assignments with reference recordings", "A review queue of new submissions", "Leave timestamped comments and grades", "Follow every student's progress"] },
        ].map((b) => (
          <motion.div key={b.id} id={b.id} initial={{ opacity: 0, y: 20 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true }}
            className={`rounded-[32px] border border-ink ${b.bg} p-8 md:p-10 scroll-mt-24`}>
            <span className="text-[11px] px-3 py-1 rounded-full border border-ink bg-butter">{b.tag}</span>
            <h3 className="font-display text-3xl md:text-4xl mt-6 mb-6 leading-tight">{b.title}</h3>
            <ul className="space-y-3">
              {b.items.map((it) => (
                <li key={it} className="flex items-center gap-3 text-[14px] border-b border-ink/15 pb-3 last:border-0"><Diamond />{it}</li>
              ))}
            </ul>
          </motion.div>
        ))}
      </section>

      {/* Progress */}
      <section className="max-w-[1240px] mx-auto px-4 md:px-8 pb-20">
        <div className="rounded-[32px] border border-ink bg-ivory p-8 md:p-12 grid md:grid-cols-[1fr_1.2fr] gap-10 items-center">
          <div>
            <p className="section-label mb-3">Progress you can see</p>
            <h2 className="font-display text-4xl leading-tight">Every take adds to your story</h2>
            <p className="text-[14px] text-text-dim mt-4">Scores roll up into progress charts so students and teachers can see improvement week over week.</p>
          </div>
          <div className="rounded-[24px] border border-ink bg-[#F3EDE1] p-6">
            <div className="flex items-end gap-3 h-40">
              {[42, 50, 48, 61, 66, 72, 70, 81, 86].map((v, i) => (
                <motion.div key={i} className={`flex-1 rounded-t-xl border border-ink ${i === 8 ? "bg-ember" : i % 2 ? "bg-butter" : "bg-ivory"}`}
                  initial={{ height: 0 }} whileInView={{ height: `${v}%` }} viewport={{ once: true }} transition={{ duration: 0.7, delay: i * 0.06 }} />
              ))}
            </div>
            <div className="flex justify-between text-[11px] text-text-muted mt-3"><span>Week 1</span><span>Week 9</span></div>
          </div>
        </div>
      </section>

      {/* CTA */}
      <section className="max-w-[1240px] mx-auto px-4 md:px-8 pb-20">
        <div className="rounded-[32px] border border-ink bg-butter p-10 md:p-16 text-center">
          <h2 className="font-display text-4xl md:text-6xl leading-[1.05] max-w-[820px] mx-auto">Ready to hear yourself improve?</h2>
          <div className="mt-8 flex flex-wrap justify-center gap-3">
            <Link to="/register" className="btn-primary !px-7 !py-3.5 !text-[14px]">Get Started</Link>
            <Link to="/login" className="btn-secondary !px-7 !py-3.5 !text-[14px]">Login</Link>
          </div>
        </div>
      </section>

      <footer className="border-t border-ink bg-ivory">
        <div className="max-w-[1240px] mx-auto px-4 md:px-8 py-10 flex flex-col md:flex-row gap-6 md:items-center justify-between">
          <span className="logo-serif text-xl flex items-center gap-2"><Diamond />musique<span>.</span></span>
          <div className="flex flex-wrap gap-5 text-[13px]">
            {NAV.map((n) => <a key={n.href} href={n.href} className="hover:text-ember">{n.label}</a>)}
            <Link to="/login" className="hover:text-ember">Login</Link>
            <Link to="/register" className="hover:text-ember">Get Started</Link>
          </div>
          <p className="text-[12px] text-text-muted">© {new Date().getFullYear()} Musique</p>
        </div>
      </footer>
    </div>
  );
}
