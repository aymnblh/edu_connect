import {
  Building2,
  Bus,
  ChevronDown,
  HeartHandshake,
  ShieldCheck,
  Sparkles,
  Wallet,
} from 'lucide-react';
import { useLocale } from '../../lib/i18n';

const PILLARS = [
  {
    key: 'director',
    icon: ShieldCheck,
    titleKey: 'pricing.pillar.directorTitle',
    copyKey: 'pricing.pillar.directorCopy',
  },
  {
    key: 'finance',
    icon: Wallet,
    titleKey: 'pricing.pillar.financeTitle',
    copyKey: 'pricing.pillar.financeCopy',
  },
  {
    key: 'services',
    icon: Bus,
    titleKey: 'pricing.pillar.servicesTitle',
    copyKey: 'pricing.pillar.servicesCopy',
  },
  {
    key: 'parents',
    icon: HeartHandshake,
    titleKey: 'pricing.pillar.parentsTitle',
    copyKey: 'pricing.pillar.parentsCopy',
  },
  {
    key: 'campus',
    icon: Sparkles,
    titleKey: 'pricing.pillar.campusTitle',
    copyKey: 'pricing.pillar.campusCopy',
  },
] as const;

const ONBOARDING_STEPS = [
  { key: 'step1', titleKey: 'pricing.step1Title', copyKey: 'pricing.step1Copy' },
  { key: 'step2', titleKey: 'pricing.step2Title', copyKey: 'pricing.step2Copy' },
  { key: 'step3', titleKey: 'pricing.step3Title', copyKey: 'pricing.step3Copy' },
] as const;

const FAQ_ITEMS = [
  { key: 'faq1', qKey: 'pricing.faq.q1', aKey: 'pricing.faq.a1' },
  { key: 'faq2', qKey: 'pricing.faq.q2', aKey: 'pricing.faq.a2' },
  { key: 'faq3', qKey: 'pricing.faq.q3', aKey: 'pricing.faq.a3' },
  { key: 'faq4', qKey: 'pricing.faq.q4', aKey: 'pricing.faq.a4' },
  { key: 'faq5', qKey: 'pricing.faq.q5', aKey: 'pricing.faq.a5' },
] as const;

/** Role-based value pillars for school decision makers. */
export function PricingPillarsGrid({ id }: { id?: string }) {
  const { t } = useLocale();
  return (
    <section id={id} className="pricing-section pricing-pillars-section" aria-labelledby="pricing-pillars-heading">
      <header className="pricing-section-header">
        <h2 id="pricing-pillars-heading">{t('pricing.pillarsTitle')}</h2>
        <p>{t('pricing.pillarsSubtitle')}</p>
      </header>
      <div className="pricing-pillars-grid">
        {PILLARS.map((pillar) => {
          const Icon = pillar.icon;
          return (
            <article key={pillar.key} className="glass-card pricing-pillar-card">
              <div className="pricing-pillar-icon" aria-hidden="true">
                <Icon size={20} />
              </div>
              <h3>{t(pillar.titleKey)}</h3>
              <p>{t(pillar.copyKey)}</p>
            </article>
          );
        })}
      </div>
    </section>
  );
}

/** 24-hour onboarding walkthrough in three steps. */
export function OnboardingStepsSection({ id }: { id?: string }) {
  const { t } = useLocale();
  return (
    <section id={id} className="pricing-section" aria-labelledby="pricing-steps-heading">
      <header className="pricing-section-header">
        <h2 id="pricing-steps-heading">{t('pricing.stepsTitle')}</h2>
      </header>
      <div className="pricing-steps-grid">
        {ONBOARDING_STEPS.map((step) => (
          <article key={step.key} className="glass-card pricing-step-card">
            <Building2 size={18} className="pricing-step-icon" aria-hidden="true" />
            <h3>{t(step.titleKey)}</h3>
            <p>{t(step.copyKey)}</p>
          </article>
        ))}
      </div>
    </section>
  );
}

/** Expandable FAQ list addressing common school director concerns. */
export function DirectorFaqSection({ id }: { id?: string }) {
  const { t } = useLocale();
  return (
    <section id={id} className="pricing-section pricing-faq-section" aria-labelledby="pricing-faq-heading">
      <header className="pricing-section-header">
        <h2 id="pricing-faq-heading">{t('pricing.faqTitle')}</h2>
      </header>
      <div className="pricing-faq-list">
        {FAQ_ITEMS.map((item) => (
          <details key={item.key} className="glass-card pricing-faq-item">
            <summary>
              <span>{t(item.qKey)}</span>
              <ChevronDown size={18} aria-hidden="true" />
            </summary>
            <p>{t(item.aKey)}</p>
          </details>
        ))}
      </div>
    </section>
  );
}
