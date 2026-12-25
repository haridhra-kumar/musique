import { useState } from "react";
import { Link } from "react-router-dom";

export interface PricingPlan {
  id: "independent" | "teacher-basic" | "student";
  name: string;
  category: "Independent" | "Classes";
  badge: string;
  price: string;
  billingCycle: string;
  summary: string;
  features: string[];
  ctaLabel: string;
  ctaTo: string;
  ctaNote: string;
  featured?: boolean;
  cardTone: "ivory" | "tinted" | "sand";
}

export interface PricingFaqItem {
  id: string;
  question: string;
  answer: string;
}

export const PRICING_PLANS: PricingPlan[] = [
  {
    id: "independent",
    name: "Independent Singer",
    category: "Independent",
    badge: "Free Forever",
    price: "FREE FOREVER",
    billingCycle: "",
    summary: "Solo vocal practice with Soundcheck, instant analysis, and AI coaching.",
    features: [
      "Soundcheck",
      "AI & Audio Engine",
      "Reference-track comparison",
      "Practice history and progress",
      "AI practice recommendations",
    ],
    ctaLabel: "Start Free Soundcheck",
    ctaTo: "/register",
    ctaNote: "No payment or class required",
    cardTone: "ivory",
  },
  {
    id: "teacher-basic",
    name: "Teacher Basic",
    category: "Classes",
    badge: "Planned · Coming Soon",
    price: "₹499",
    billingCycle: "/month",
    summary: "Guided coaching tools for teachers managing classes, references, and reviews.",
    features: [
      "Up to 15 students",
      "Create and manage multiple classes",
      "Upload reference tracks",
      "Create assignments",
      "Review student submissions",
      "Timestamped feedback",
      "Student progress dashboard",
    ],
    ctaLabel: "Create a Class",
    ctaTo: "/register?role=teacher",
    ctaNote: "30-day free trial at launch · No card required",
    featured: true,
    cardTone: "tinted",
  },
  {
    id: "student",
    name: "Student",
    category: "Classes",
    badge: "Planned · Coming Soon",
    price: "₹100",
    billingCycle: "/month",
    summary: "Access enrolled classes, class assignments, and timestamped teacher feedback.",
    features: [
      "Join multiple classes",
      "Access assignments",
      "Submit recordings",
      "Receive teacher feedback",
      "Track progress across classes",
      "One membership covers all enrolled classes, not ₹100 per class",
    ],
    ctaLabel: "Join a Class",
    ctaTo: "/register",
    ctaNote: "30-day free trial at launch · No card required",
    cardTone: "sand",
  },
];

export const PRICING_FAQ: PricingFaqItem[] = [
  {
    id: "independent-free",
    question: "Do independent singers have to pay?",
    answer:
      "No. Independent Singer features — Soundcheck, the AI & Audio Engine, reference-track comparison, practice history and progress, and AI practice recommendations — are free forever.",
  },
  {
    id: "separate-billing",
    question: "Do teachers and students pay separately?",
    answer:
      "Yes. Teacher Basic (₹499/month for up to 15 students) covers teaching and class-management tools, while students pay separately at ₹100/month. One Student membership covers every class a student joins — never ₹100 per class.",
  },
  {
    id: "planned-trial",
    question: "When does paid billing start, and how does the 30-day free trial work?",
    answer:
      "Pricing shown here is planned ahead of monetisation and no payment or card is collected today. When Classes billing launches, everyone receives a 30-day free trial before any paid plan is charged.",
  },
];

interface PricingSectionProps {
  /**
   * Optional callback reserved for future payment/checkout activation.
   * When omitted (pre-launch), CTA buttons navigate directly to existing registration routes.
   */
  onSelectPlan?: (plan: PricingPlan) => void;
  billingEnabled?: boolean;
}

const CARD_TONE_CLASSES: Record<PricingPlan["cardTone"], string> = {
  ivory: "bg-ivory",
  tinted: "bg-[#F6F1E6]",
  sand: "bg-[#F3EDE1]",
};

function CheckIcon() {
  return (
    <span
      className="w-4 h-4 rounded-full border border-ink bg-butter flex items-center justify-center shrink-0 mt-0.5"
      aria-hidden="true"
    >
      <svg className="w-2.5 h-2.5 text-ink" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="2.4">
        <path d="M3.5 8.5L6.5 11.5L12.5 4.5" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
    </span>
  );
}

export default function PricingSection({
  onSelectPlan,
  billingEnabled = false,
}: PricingSectionProps) {
  const [openFaqId, setOpenFaqId] = useState<string>(PRICING_FAQ[0].id);

  return (
    <section id="pricing" className="max-w-[1120px] mx-auto px-4 md:px-6 pb-16 scroll-mt-24">
      <div className="mb-6 flex flex-col md:flex-row md:items-end justify-between gap-4">
        <div className="max-w-[600px]">
          <div className="flex flex-wrap items-center gap-2">
            <div className="section-label">
              <span className="inline-block w-2 h-2 rotate-45 bg-ember" />
              Pricing
            </div>
            <span className="inline-flex items-center px-2.5 py-0.5 rounded-full bg-butter border border-ink text-[10.5px] font-semibold uppercase tracking-[0.06em] text-ink">
              {billingEnabled ? "Plans" : "Planned Pricing · Coming Soon"}
            </span>
          </div>
          <h2 className="font-display text-2xl md:text-4xl mt-2.5 leading-[1.1] tracking-[-0.02em]">
            Free solo practice. Simple plans for Classes.
          </h2>
          <p className="mt-2 text-[14px] text-text-soft leading-relaxed">
            Use Soundcheck free forever on your own. Teacher and student memberships apply only to guided Classes.
          </p>
        </div>

        <div className="rounded-2xl border border-ink bg-butter px-4 py-3 md:max-w-[320px] shrink-0">
          <div className="flex items-center gap-1.5 text-[10.5px] font-semibold uppercase tracking-[0.08em] text-ink">
            <span className="inline-block w-1.5 h-1.5 rotate-45 bg-ember" />
            Launch Offer · For Everyone
          </div>
          <p className="font-display text-[16px] font-semibold text-ink mt-0.5">
            30-day free trial for everyone
          </p>
          <p className="text-[12px] text-ink/80 mt-0.5 leading-snug">
            No card needed today. Try paid Classes free for 30 days at launch.
          </p>
        </div>
      </div>

      {/* Category separator strip */}
      <div className="mb-3 grid grid-cols-1 md:grid-cols-3 gap-4 text-[10.5px] font-semibold uppercase tracking-[0.08em] text-text-muted">
        <div className="flex items-center gap-2 px-1">
          <span className="w-1.5 h-1.5 rounded-full bg-[#3F7D52]" />
          <span>Independent · Free Forever</span>
        </div>
        <div className="md:col-span-2 flex items-center gap-2 px-1">
          <span className="w-1.5 h-1.5 rounded-full bg-ember" />
          <span>Classes · 30-Day Free Trial · Coming Soon</span>
        </div>
      </div>

      {/* Compact 3-column pricing grid */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4 items-stretch">
        {PRICING_PLANS.map((plan) => (
          <article
            key={plan.id}
            className={`rounded-[22px] border border-ink ${CARD_TONE_CLASSES[plan.cardTone]} p-[22px] md:p-6 flex flex-col ${
              plan.featured ? "shadow-[0_3px_0_0_#141414]" : ""
            }`}
          >
            <div className="flex items-center justify-between gap-2 flex-wrap">
              <span className="text-[10.5px] font-semibold uppercase tracking-[0.08em] text-text-muted">
                {plan.category}
              </span>
              <span
                className={`inline-flex items-center px-2.5 py-0.5 rounded-full border border-ink text-[10.5px] font-semibold ${
                  plan.id === "independent"
                    ? "bg-[#EAF3EC] text-[#285937]"
                    : "bg-butter text-ink"
                }`}
              >
                {plan.badge}
              </span>
            </div>

            <h3 className="font-display text-[19px] md:text-[20px] font-medium mt-3 text-ink leading-tight">
              {plan.name}
            </h3>

            <div className="mt-2 flex items-baseline gap-1.5 flex-wrap">
              <span
                className={`font-display font-semibold tracking-[-0.03em] text-ink leading-none ${
                  plan.id === "independent" ? "text-[24px] md:text-[26px]" : "text-[30px] md:text-[32px]"
                }`}
              >
                {plan.price}
              </span>
              {plan.billingCycle && (
                <span className="text-[13px] font-medium text-text-muted">{plan.billingCycle}</span>
              )}
            </div>

            <p className="mt-2 text-[12.5px] text-text-soft leading-snug">{plan.summary}</p>

            <ul className="mt-4 pt-3.5 border-t border-border-soft space-y-2">
              {plan.features.map((feature) => (
                <li key={feature} className="flex items-start gap-2 text-[12.5px] text-ink leading-[1.35]">
                  <CheckIcon />
                  <span>{feature}</span>
                </li>
              ))}
            </ul>

            <div className="mt-auto pt-4">
              <div className="pt-3.5 border-t border-border-soft">
                {billingEnabled && onSelectPlan ? (
                  <button
                    type="button"
                    onClick={() => onSelectPlan(plan)}
                    className={`w-full !py-2 !px-4 !text-[13px] ${plan.featured ? "btn-primary" : "btn-secondary"}`}
                  >
                    {plan.ctaLabel} →
                  </button>
                ) : (
                  <Link
                    to={plan.ctaTo}
                    className={`w-full !py-2 !px-4 !text-[13px] ${
                      plan.id === "independent"
                        ? "btn-primary"
                        : plan.featured
                          ? "btn-butter"
                          : "btn-secondary"
                    }`}
                  >
                    {plan.ctaLabel} →
                  </Link>
                )}
                <p className="mt-2 text-center text-[11px] text-text-muted">{plan.ctaNote}</p>
              </div>
            </div>
          </article>
        ))}
      </div>

      {/* Compact Pricing FAQ */}
      <div className="mt-6 rounded-[22px] border border-ink bg-ivory p-5 md:p-6">
        <div className="flex flex-col md:flex-row md:items-end justify-between gap-2 mb-4">
          <div>
            <div className="section-label">
              <span className="inline-block w-1.5 h-1.5 rotate-45 bg-ember" />
              Pricing FAQ
            </div>
            <h3 className="font-display text-xl md:text-2xl font-medium mt-1">
              How independent &amp; Classes plans work together
            </h3>
          </div>
          <p className="text-[12px] text-text-muted md:text-right">
            Solo Soundcheck stays free forever. Classes memberships are separate for teachers and students.
          </p>
        </div>

        <div className="space-y-2">
          {PRICING_FAQ.map((item) => {
            const isOpen = openFaqId === item.id;
            return (
              <div
                key={item.id}
                className="rounded-xl border border-border-soft bg-[#F6F1E6] overflow-hidden"
              >
                <button
                  type="button"
                  onClick={() => setOpenFaqId(isOpen ? "" : item.id)}
                  aria-expanded={isOpen}
                  className="w-full px-4 py-3 text-left flex items-center justify-between gap-3 hover:bg-[#EFE7D6] transition-colors"
                >
                  <span className="font-display text-[13.5px] md:text-[14px] font-medium text-ink">
                    {item.question}
                  </span>
                  <span
                    className="w-6 h-6 rounded-full border border-ink bg-ivory flex items-center justify-center shrink-0 text-[13px] font-semibold"
                    aria-hidden="true"
                  >
                    {isOpen ? "−" : "+"}
                  </span>
                </button>
                {isOpen && (
                  <div className="px-4 pb-3 pt-2 text-[12.5px] text-text-soft leading-relaxed border-t border-border-soft/70 bg-ivory/70">
                    {item.answer}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>
    </section>
  );
}
