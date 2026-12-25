import { Link } from "react-router-dom";
import { motion } from "framer-motion";
import type { ReactNode } from "react";
import SoundcheckPreview from "../components/SoundcheckPreview";
import PricingSection from "../components/PricingSection";

const rise = { hidden: { opacity: 0, y: 18 }, show: { opacity: 1, y: 0, transition: { duration: 0.5, ease: "easeOut" as const } } };
const group = { hidden: {}, show: { transition: { staggerChildren: 0.08 } } };

const NAV = [
  { href: "#top", label: "Soundcheck" },
  { href: "#musique", label: "Explore" },
  { href: "#how", label: "How It Works" },
  { href: "#features", label: "Features" },
  { href: "#students", label: "For Students" },
  { href: "#teachers", label: "For Teachers" },
  { href: "#pricing", label: "Pricing" },
  { href: "#contact", label: "Contact" },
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
    <div className="w-full flex items-end gap-1 h-12">
      {h.map((v, i) => (
        <motion.span key={i} className="flex-1 rounded-full bg-ink" style={{ opacity: 0.25 + (i % 4) * 0.2 }}
          initial={{ height: 4 }} whileInView={{ height: `${v}%` }} viewport={{ once: true }}
          transition={{ duration: 0.6, delay: i * 0.03 }} />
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

      {/* Soundcheck Hero (Independent Vocal Practice) */}
      <section id="top" className="max-w-[1240px] mx-auto px-4 md:px-8 pt-10 md:pt-16 pb-12 md:pb-14">
        <div className="grid lg:grid-cols-[0.95fr_1.05fr] gap-10 lg:gap-12 items-center">
          <motion.div variants={group} initial="hidden" animate="show">
            <motion.p variants={rise} className="section-label mb-5 flex items-center gap-2">
              <Diamond /> Soundcheck
            </motion.p>

            <motion.h1 variants={rise} className="font-display text-[46px] md:text-[64px] leading-[1.01] tracking-[-0.04em]">
              Every voice has{" "}
              <span
                aria-hidden="true"
                className="inline-flex items-center align-middle -translate-y-[0.05em] mx-1"
              >
                <span className="w-8 h-8 md:w-11 md:h-11 rounded-full bg-ember border border-ink shrink-0" />
                <span className="w-8 h-8 md:w-11 md:h-11 -ml-3 md:-ml-4 rounded-full bg-butter border border-ink shrink-0" />
              </span>{" "}
              room to grow.
            </motion.h1>

            <motion.p variants={rise} className="mt-5 font-display text-[19px] md:text-[23px] text-text-soft max-w-[490px] leading-snug tracking-[-0.02em]">
              Record your voice. See how you perform. Discover what to improve.
            </motion.p>

            <motion.div variants={rise} className="mt-8 flex flex-wrap items-center gap-3">
              <Link to="/register" className="inline-flex items-center gap-3 rounded-full bg-ink text-ivory pl-6 pr-5 py-3.5 text-[14px] hover:-translate-y-0.5 transition-transform">
                Start a Soundcheck <Arrow />
              </Link>
              <a href="#musique" className="inline-flex items-center gap-3 rounded-full border border-ink bg-sand pl-6 pr-5 py-3.5 text-[14px] hover:bg-butter transition-colors">
                Explore Musique
              </a>
            </motion.div>
          </motion.div>

          <motion.div variants={rise} initial="hidden" animate="show">
            <SoundcheckPreview />
          </motion.div>
        </div>
      </section>

      {/* Guided Teacher–Student Chapter */}
      <div className="w-full bg-sand border-t border-ink/15 py-16 md:py-24">
        {/* Subtle Transition Prompt */}
        <div className="max-w-[1240px] mx-auto px-4 md:px-8 pb-10 flex flex-col items-center text-center">
          <span
            aria-hidden="true"
            className="inline-block w-2 h-2 rotate-45 bg-ember/70 mb-5"
          />
          <p className="text-[12px] uppercase tracking-[0.14em] font-semibold text-ember mb-2">
            Want to take your practice further?
          </p>
          <h2 className="font-display text-3xl md:text-[42px] leading-[1.08] tracking-[-0.03em] text-ink">
            Better practice, together.
          </h2>
          <p className="mt-2 text-[13px] text-text-dim">
            Joining a class is optional — independent Soundcheck stays open anytime.
          </p>
        </div>

        {/* Simplified Student & Teacher Cards + Compact Product Previews */}
        <section id="musique" className="max-w-[1240px] mx-auto px-4 md:px-8 space-y-6 scroll-mt-20">
          <div className="grid lg:grid-cols-2 gap-5">
            {[
              {
                id: "students",
                tag: "For Students",
                title: "Practise solo or learn with a teacher.",
                bg: "bg-ivory",
                ctaLabel: "Join your class",
                ctaTo: "/register",
                ctaClass: "btn-primary !py-2.5 !px-5 !text-[13px]",
                items: [
                  "Practise independently with Soundcheck.",
                  "Join assignments and receive teacher feedback.",
                ],
              },
              {
                id: "teachers",
                tag: "For Teachers",
                title: "Teach smarter with Soundcheck.",
                bg: "bg-[#F6F1E6]",
                ctaLabel: "Create a class",
                ctaTo: "/register?role=teacher",
                ctaClass: "btn-butter !py-2.5 !px-5 !text-[13px]",
                items: [
                  "Create assignments using reference tracks.",
                  "Review performances and leave timestamped feedback.",
                ],
              },
            ].map((b) => (
              <motion.div
                key={b.id}
                id={b.id}
                initial={{ opacity: 0, y: 16 }}
                whileInView={{ opacity: 1, y: 0 }}
                viewport={{ once: true }}
                className={`rounded-[28px] border border-ink ${b.bg} p-6 md:p-7 flex flex-col justify-between gap-5 scroll-mt-24`}
              >
                <div>
                  <span className="text-[11px] font-medium px-3 py-1 rounded-full border border-ink bg-butter text-ink inline-block">
                    {b.tag}
                  </span>
                  <h3 className="font-display text-2xl md:text-[28px] mt-4 mb-4 leading-tight">{b.title}</h3>
                  <ul className="space-y-2.5">
                    {b.items.map((it) => (
                      <li key={it} className="flex items-center gap-3 text-[13.5px] text-text-secondary border-b border-ink/12 pb-2.5 last:border-0 last:pb-0">
                        <Diamond />
                        <span>{it}</span>
                      </li>
                    ))}
                  </ul>
                </div>
                <div className="pt-1">
                  <Link to={b.ctaTo} className={`inline-flex items-center gap-2 ${b.ctaClass}`}>
                    {b.ctaLabel} <Arrow />
                  </Link>
                </div>
              </motion.div>
            ))}
          </div>

          {/* Compact Soundcheck UI Previews */}
          <div className="grid md:grid-cols-3 gap-4 items-stretch">
            <Tile className="!p-0 overflow-hidden flex flex-col justify-between !rounded-[22px]">
              <div className="p-4 flex items-center justify-between">
                <div>
                  <p className="font-display text-3xl leading-none tracking-tight">7</p>
                  <p className="text-[12px] text-text-dim mt-1">Scores per take</p>
                </div>
                <span className="w-8 h-8 rounded-full border border-ink bg-butter grid place-items-center -rotate-45">
                  <Arrow />
                </span>
              </div>
              <div className="h-24 border-t border-ink bg-[#F3EDE1] px-3 py-2">
                <PitchArt />
              </div>
            </Tile>

            <Tile className="bg-[#F6F1E6] !p-4 flex flex-col justify-between gap-3 !rounded-[22px]">
              <div className="space-y-2">
                <div className="flex items-start justify-between gap-2">
                  <p className="font-display text-xl leading-snug">Pitch, rhythm &amp; tempo</p>
                  <span className="text-[10px] px-2 py-0.5 rounded-full border border-ink bg-butter shrink-0">AI</span>
                </div>
                <p className="text-[12px] text-text-dim leading-relaxed">
                  Every recording is compared note-by-note against the reference.
                </p>
              </div>
              <div className="rounded-full border border-ink bg-ivory px-3.5 py-2 flex items-center justify-between">
                <span className="flex gap-1">{[0, 1, 2, 3, 4].map((i) => <Diamond key={i} />)}</span>
                <span className="text-[11px] font-medium text-ink">Teacher‑reviewed</span>
              </div>
            </Tile>

            <Tile className="!p-4 flex flex-col justify-between gap-3 !rounded-[22px]">
              <div>
                <div className="flex items-center justify-between mb-2">
                  <p className="text-[10px] uppercase tracking-wider font-semibold text-text-muted">Live feedback</p>
                  <span className="text-[10px] font-mono text-ember">Timeline</span>
                </div>
                <div className="rounded-xl border border-border-soft bg-[#F3EDE1] px-3 py-2 h-16 flex items-end">
                  <Bars />
                </div>
              </div>
              <div>
                <p className="font-display text-xl leading-snug">Timestamped notes</p>
                <p className="text-[12px] text-text-dim mt-1">Teachers comment at the exact second it matters.</p>
              </div>
            </Tile>
          </div>
        </section>
      </div>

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

      {/* Pricing */}
      <PricingSection />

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

      {/* Contact Us */}
      <section id="contact" className="max-w-[1240px] mx-auto px-4 md:px-8 pb-20 scroll-mt-24">
        <div className="rounded-[32px] border border-ink bg-ivory p-7 md:p-10 grid lg:grid-cols-[0.9fr_1.1fr] gap-8 items-center">
          <div>
            <p className="section-label mb-3 flex items-center gap-2">
              <Diamond /> Contact Us
            </p>
            <h2 className="font-display text-3xl md:text-4xl leading-[1.08] tracking-[-0.03em]">
              Questions, feedback, or studio inquiries?
            </h2>
            <p className="text-[14px] text-text-dim mt-3 max-w-[420px] leading-relaxed">
              Reach out directly to the Musique team and we&apos;ll get back to you.
            </p>
          </div>

          <div className="grid sm:grid-cols-2 gap-4">
            {[
              { name: "Haridhra", email: "haridhrakumar@gmail.com", initial: "H" },
              { name: "Sanskriti", email: "sanskritisajlal@gmail.com", initial: "S" },
            ].map((person, i) => (
              <a
                key={person.email}
                href={`mailto:${person.email}`}
                className={`group rounded-[22px] border border-ink p-5 flex flex-col justify-between gap-4 transition-all hover:-translate-y-0.5 hover:shadow-[0_12px_24px_-18px_rgba(20,20,20,0.6)] ${
                  i === 0 ? "bg-[#F6F1E6]" : "bg-[#F3EDE1]"
                }`}
              >
                <div className="flex items-center justify-between gap-3">
                  <span className="w-9 h-9 rounded-full border border-ink bg-butter font-display text-sm font-semibold text-ink grid place-items-center shrink-0">
                    {person.initial}
                  </span>
                  <span className="w-8 h-8 rounded-full border border-ink bg-ivory grid place-items-center -rotate-45 group-hover:bg-butter transition-colors">
                    <Arrow />
                  </span>
                </div>
                <div>
                  <p className="font-display text-xl text-ink leading-snug">{person.name}</p>
                  <p className="text-[13px] text-text-soft group-hover:text-ember transition-colors mt-1 break-all">
                    {person.email}
                  </p>
                </div>
              </a>
            ))}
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
