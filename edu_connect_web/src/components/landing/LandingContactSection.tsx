import { useState, type FormEvent } from 'react';
import { isAxiosError } from 'axios';
import {
  Building2,
  CheckCircle2,
  Clock,
  Mail,
  MessageSquare,
  Phone,
  Send,
  ShieldAlert,
  User,
} from 'lucide-react';
import { api } from '../../lib/api';
import { useLocale } from '../../lib/i18n';
import { SALES_EMAIL } from '../../lib/salesConfig';

type ContactSubject = 'demo' | 'pricing' | 'partnership' | 'support' | 'other';

const SUBJECT_OPTIONS: Array<{ value: ContactSubject; labelKey: string }> = [
  { value: 'demo', labelKey: 'landing.contact.subjectDemo' },
  { value: 'pricing', labelKey: 'landing.contact.subjectPricing' },
  { value: 'partnership', labelKey: 'landing.contact.subjectPartnership' },
  { value: 'support', labelKey: 'landing.contact.subjectSupport' },
  { value: 'other', labelKey: 'landing.contact.subjectOther' },
];

/** Public contact form section embedded on /accueil ("Découvrir la plateforme"). */
export default function LandingContactSection({ id = 'contact' }: { id?: string }) {
  const { t } = useLocale();
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [phone, setPhone] = useState('');
  const [schoolName, setSchoolName] = useState('');
  const [subject, setSubject] = useState<ContactSubject>('demo');
  const [message, setMessage] = useState('');
  const [website, setWebsite] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');
  const [sent, setSent] = useState(false);

  const resetForm = () => {
    setFullName('');
    setEmail('');
    setPhone('');
    setSchoolName('');
    setSubject('demo');
    setMessage('');
    setWebsite('');
    setError('');
    setSent(false);
  };

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setError('');

    const trimmedName = fullName.trim();
    const trimmedEmail = email.trim();
    const trimmedMessage = message.trim();

    if (trimmedName.length < 2) {
      setError(t('landing.contact.errorName'));
      return;
    }
    if (!trimmedEmail || !trimmedEmail.includes('@')) {
      setError(t('landing.contact.errorEmail'));
      return;
    }
    if (trimmedMessage.length < 10) {
      setError(t('landing.contact.errorMessage'));
      return;
    }

    setSubmitting(true);
    try {
      await api.post('/onboarding/contact', {
        full_name: trimmedName,
        email: trimmedEmail,
        phone: phone.trim() || null,
        school_name: schoolName.trim() || null,
        subject,
        message: trimmedMessage,
        website: website || null,
      });
      setSent(true);
    } catch (err: unknown) {
      if (isAxiosError(err)) {
        if (err.response?.status === 429) {
          setError(t('landing.contact.errorRateLimit'));
        } else {
          const detail = err.response?.data?.detail;
          setError(
            typeof detail === 'string'
              ? detail
              : detail?.message || t('landing.contact.errorGeneric'),
          );
        }
      } else {
        setError(t('landing.contact.errorGeneric'));
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <section id={id} className="landing-section landing-contact-section" aria-labelledby="landing-contact-heading">
      <header className="landing-section-header">
        <span className="dashboard-eyebrow">{t('landing.contact.eyebrow')}</span>
        <h2 id="landing-contact-heading">{t('landing.contact.title')}</h2>
        <p>{t('landing.contact.subtitle')}</p>
      </header>

      <div className="landing-contact-grid">
        <aside className="glass-card landing-contact-aside">
          <h3>{t('landing.contact.asideTitle')}</h3>
          <p className="landing-contact-aside-copy">{t('landing.contact.asideCopy')}</p>

          <ul className="landing-contact-highlights">
            <li>
              <span className="landing-contact-highlight-icon" aria-hidden="true">
                <Clock size={18} />
              </span>
              <div>
                <strong>{t('landing.contact.h1Title')}</strong>
                <span>{t('landing.contact.h1Copy')}</span>
              </div>
            </li>
            <li>
              <span className="landing-contact-highlight-icon" aria-hidden="true">
                <Building2 size={18} />
              </span>
              <div>
                <strong>{t('landing.contact.h2Title')}</strong>
                <span>{t('landing.contact.h2Copy')}</span>
              </div>
            </li>
            <li>
              <span className="landing-contact-highlight-icon" aria-hidden="true">
                <MessageSquare size={18} />
              </span>
              <div>
                <strong>{t('landing.contact.h3Title')}</strong>
                <span>{t('landing.contact.h3Copy')}</span>
              </div>
            </li>
          </ul>

          {SALES_EMAIL && (
            <div className="landing-contact-direct">
              <span>{t('landing.contact.directEmailLabel')}</span>
              <a href={`mailto:${SALES_EMAIL}`}>
                <Mail size={15} aria-hidden="true" />
                {SALES_EMAIL}
              </a>
            </div>
          )}
        </aside>

        <div className="glass-card landing-contact-form-card">
          {sent ? (
            <div className="landing-contact-success" role="status" aria-live="polite">
              <div className="landing-contact-success-icon" aria-hidden="true">
                <CheckCircle2 size={32} />
              </div>
              <h3>{t('landing.contact.successTitle')}</h3>
              <p>{t('landing.contact.successCopy')}</p>
              <button type="button" className="btn btn-secondary" onClick={resetForm}>
                {t('landing.contact.sendAnother')}
              </button>
            </div>
          ) : (
            <form className="landing-contact-form" onSubmit={handleSubmit} noValidate>
              {/* Hidden anti-spam honeypot */}
              <div className="landing-contact-hp" aria-hidden="true">
                <label htmlFor="contact-website">Website</label>
                <input
                  id="contact-website"
                  name="website"
                  type="text"
                  tabIndex={-1}
                  autoComplete="off"
                  value={website}
                  onChange={(e) => setWebsite(e.target.value)}
                />
              </div>

              <div className="landing-contact-row">
                <div className="landing-contact-field">
                  <label htmlFor="contact-full-name">
                    <User size={14} aria-hidden="true" />
                    {t('landing.contact.fullName')} *
                  </label>
                  <input
                    id="contact-full-name"
                    type="text"
                    required
                    maxLength={120}
                    autoComplete="name"
                    placeholder={t('landing.contact.fullNamePlaceholder')}
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                  />
                </div>

                <div className="landing-contact-field">
                  <label htmlFor="contact-email">
                    <Mail size={14} aria-hidden="true" />
                    {t('landing.contact.email')} *
                  </label>
                  <input
                    id="contact-email"
                    type="email"
                    required
                    maxLength={255}
                    autoComplete="email"
                    placeholder={t('landing.contact.emailPlaceholder')}
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                  />
                </div>
              </div>

              <div className="landing-contact-row">
                <div className="landing-contact-field">
                  <label htmlFor="contact-phone">
                    <Phone size={14} aria-hidden="true" />
                    {t('landing.contact.phone')}
                  </label>
                  <input
                    id="contact-phone"
                    type="tel"
                    maxLength={40}
                    autoComplete="tel"
                    placeholder={t('landing.contact.phonePlaceholder')}
                    value={phone}
                    onChange={(e) => setPhone(e.target.value)}
                  />
                </div>

                <div className="landing-contact-field">
                  <label htmlFor="contact-school">
                    <Building2 size={14} aria-hidden="true" />
                    {t('landing.contact.schoolName')}
                  </label>
                  <input
                    id="contact-school"
                    type="text"
                    maxLength={180}
                    autoComplete="organization"
                    placeholder={t('landing.contact.schoolNamePlaceholder')}
                    value={schoolName}
                    onChange={(e) => setSchoolName(e.target.value)}
                  />
                </div>
              </div>

              <div className="landing-contact-field">
                <label htmlFor="contact-subject">{t('landing.contact.subject')}</label>
                <select
                  id="contact-subject"
                  value={subject}
                  onChange={(e) => setSubject(e.target.value as ContactSubject)}
                >
                  {SUBJECT_OPTIONS.map((option) => (
                    <option key={option.value} value={option.value}>
                      {t(option.labelKey)}
                    </option>
                  ))}
                </select>
              </div>

              <div className="landing-contact-field">
                <label htmlFor="contact-message">{t('landing.contact.message')} *</label>
                <textarea
                  id="contact-message"
                  rows={4}
                  required
                  minLength={10}
                  maxLength={3000}
                  placeholder={t('landing.contact.messagePlaceholder')}
                  value={message}
                  onChange={(e) => setMessage(e.target.value)}
                />
              </div>

              {error && (
                <div className="login-error" role="alert">
                  <ShieldAlert size={16} aria-hidden="true" />
                  <span>{error}</span>
                </div>
              )}

              <div className="landing-contact-actions">
                <button
                  type="submit"
                  className="btn btn-primary landing-contact-submit"
                  disabled={submitting}
                  aria-busy={submitting}
                >
                  <Send size={16} aria-hidden="true" />
                  <span>{submitting ? t('landing.contact.sending') : t('landing.contact.submit')}</span>
                </button>
              </div>
            </form>
          )}
        </div>
      </div>
    </section>
  );
}
