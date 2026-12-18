import { useState, useEffect, useRef } from 'react'
import { Link, Navigate } from 'react-router-dom'
import { Menu, X } from 'lucide-react'
import { useAuthStore } from '../stores/authStore'

/* ─────────────────── AnimatedItem ─────────────────── */
interface AnimatedItemProps {
  children: React.ReactNode
  delay?: number
  className?: string
  threshold?: number
  slideFrom?: 'up' | 'left' | 'right'
}

function AnimatedItem({
  children,
  delay = 0,
  className = '',
  threshold = 0.1,
  slideFrom = 'up',
}: AnimatedItemProps) {
  const ref = useRef<HTMLDivElement>(null)
  const [inView, setInView] = useState(false)

  useEffect(() => {
    const el = ref.current
    if (!el) return
    const observer = new IntersectionObserver(
      ([entry]) => {
        if (entry.isIntersecting) {
          setInView(true)
          observer.disconnect()
        }
      },
      { threshold }
    )
    observer.observe(el)
    return () => observer.disconnect()
  }, [threshold])

  const hiddenTransform =
    slideFrom === 'left'
      ? 'translateX(-32px)'
      : slideFrom === 'right'
      ? 'translateX(32px)'
      : 'translateY(28px)'

  return (
    <div
      ref={ref}
      className={className}
      style={{
        opacity: inView ? 1 : 0,
        transform: inView ? 'translate(0,0)' : hiddenTransform,
        transition: `opacity 0.65s ease ${delay}ms, transform 0.65s ease ${delay}ms`,
        willChange: 'opacity, transform',
      }}
    >
      {children}
    </div>
  )
}

/* ─────────────────── LandingPage ─────────────────── */
export default function LandingPage() {
  const user = useAuthStore((s) => s.user)
  const [navOpen, setNavOpen] = useState(false)

  if (user) {
    const to =
      user.role === 'STUDENT' ? '/student/' : user.role === 'TRAINER' ? '/trainer/' : '/admin/'
    return <Navigate to={to} replace />
  }

  return (
    <>
      <style>{`
        @keyframes lp-hero-rise {
          from { opacity: 0; transform: translateY(28px); }
          to   { opacity: 1; transform: translateY(0); }
        }
        @keyframes lp-hero-slide-right {
          from { opacity: 0; transform: translateX(32px); }
          to   { opacity: 1; transform: translateX(0); }
        }
        @keyframes lp-pulse-badge {
          0%, 100% { box-shadow: 0 0 0 0 rgba(37,99,235,0.3); }
          50%       { box-shadow: 0 0 0 6px rgba(37,99,235,0); }
        }
        .lp-hero-rise {
          opacity: 0;
          animation: lp-hero-rise 0.65s ease-out forwards;
        }
        .lp-hero-slide-right {
          opacity: 0;
          animation: lp-hero-slide-right 0.75s ease-out forwards;
        }
        .lp-badge { animation: lp-pulse-badge 3s ease-in-out infinite; }
        .feature-card {
          transition: box-shadow 0.25s ease, transform 0.25s ease;
        }
        .feature-card:hover {
          box-shadow: 0 8px 30px rgba(37,99,235,0.12);
          transform: translateY(-3px);
        }
      `}</style>

      <div className="min-h-screen flex flex-col bg-white">
        {/* ── Navbar ── */}
        <nav className="sticky top-0 z-10 flex items-center justify-between px-4 sm:px-8 py-4 border-b border-gray-100 bg-white/95 backdrop-blur-sm">
          <div className="flex items-center gap-2">
            <div className="w-8 h-8 bg-blue-600 rounded-md flex items-center justify-center">
              <span className="text-white text-sm font-bold">P</span>
            </div>
            <span className="font-bold text-gray-900 text-lg">PlaceReady</span>
          </div>

          <div className="hidden md:flex items-center gap-8 text-sm font-medium text-gray-600">
            <a href="#home" className="hover:text-blue-600 border-b-2 border-blue-600 pb-0.5">Home</a>
            <a href="#about" className="hover:text-blue-600">About</a>
            <a href="#features" className="hover:text-blue-600">Features</a>
            <a href="#contact" className="hover:text-blue-600">Contact</a>
          </div>

          <div className="hidden md:flex items-center gap-3">
            <Link
              to="/login"
              className="px-4 py-2 text-sm font-medium text-blue-600 border border-blue-600 rounded-md hover:bg-blue-50 dark:hover:bg-blue-900/30 transition-colors"
            >
              Sign in
            </Link>
            <Link
              to="/register"
              className="px-4 py-2 text-sm font-medium text-white bg-blue-600 rounded-md hover:bg-blue-700 transition-colors"
            >
              Get Started
            </Link>
          </div>

          <button
            onClick={() => setNavOpen((o) => !o)}
            className="md:hidden p-2 rounded-md text-gray-600 hover:bg-gray-100 transition-colors"
            aria-label={navOpen ? 'Close menu' : 'Open menu'}
          >
            {navOpen ? <X size={22} /> : <Menu size={22} />}
          </button>
        </nav>

        {/* Mobile nav */}
        {navOpen && (
          <div className="md:hidden bg-white border-b border-gray-100 px-4 py-4 flex flex-col gap-3 text-sm font-medium text-gray-700">
            <a href="#home" onClick={() => setNavOpen(false)} className="hover:text-blue-600">Home</a>
            <a href="#about" onClick={() => setNavOpen(false)} className="hover:text-blue-600">About</a>
            <a href="#features" onClick={() => setNavOpen(false)} className="hover:text-blue-600">Features</a>
            <a href="#contact" onClick={() => setNavOpen(false)} className="hover:text-blue-600">Contact</a>
            <div className="flex gap-3 mt-2">
              <Link
                to="/login"
                onClick={() => setNavOpen(false)}
                className="flex-1 text-center px-4 py-2 text-sm font-medium text-blue-600 border border-blue-600 rounded-md hover:bg-blue-50 dark:hover:bg-blue-900/30"
              >
                Sign in
              </Link>
              <Link
                to="/register"
                onClick={() => setNavOpen(false)}
                className="flex-1 text-center px-4 py-2 text-sm font-medium text-white bg-blue-600 rounded-md hover:bg-blue-700"
              >
                Get Started
              </Link>
            </div>
          </div>
        )}

        {/* ── Hero ── */}
        <section
          id="home"
          className="pr-panel relative overflow-hidden"
        >
          {/* Decorative rings */}
          <div className="pr-pulse-ring pointer-events-none absolute -top-20 -right-20 w-80 h-80 rounded-full border border-white/10" />
          <div className="pr-pulse-ring pointer-events-none absolute -bottom-20 -left-20 w-72 h-72 rounded-full border border-white/10" style={{ animationDelay: '1.4s' }} />
          <div className="pr-shimmer pointer-events-none absolute inset-0" />

          <div className="relative z-10 flex flex-col md:flex-row items-center px-4 sm:px-8 py-14 md:py-24 max-w-6xl mx-auto w-full gap-10">
            {/* Text side */}
            <div className="flex-1 text-center md:text-left">
              <p
                className="lp-hero-rise lp-badge inline-flex items-center gap-2 bg-white/15 backdrop-blur-sm border border-white/20 rounded-full px-3 py-1 text-xs font-semibold tracking-widest uppercase text-white/90 mb-5"
                style={{ animationDelay: '0.05s' }}
              >
                <span className="w-1.5 h-1.5 rounded-full bg-blue-300" />
                AI-Powered Placement Preparation
              </p>
              <h1
                className="lp-hero-rise text-3xl sm:text-4xl md:text-5xl font-bold text-white leading-tight mb-2"
                style={{ animationDelay: '0.18s' }}
              >
                Get Placement Ready.
              </h1>
              <p
                className="lp-hero-rise text-3xl sm:text-4xl md:text-5xl font-bold text-blue-200 leading-tight mb-6"
                style={{ animationDelay: '0.3s' }}
              >
                Practise. Improve. Get Hired.
              </p>
              <p
                className="lp-hero-rise text-blue-100/80 text-base sm:text-lg mb-8 max-w-md mx-auto md:mx-0"
                style={{ animationDelay: '0.44s' }}
              >
                AI-powered mock interviews, personalised feedback, and trainer guidance — all in one platform.
              </p>
              <div
                className="lp-hero-rise flex flex-col sm:flex-row gap-4 justify-center md:justify-start"
                style={{ animationDelay: '0.58s' }}
              >
                <Link
                  to="/register"
                  className="px-6 py-3 bg-white text-blue-700 font-semibold rounded-lg hover:bg-blue-50 dark:hover:bg-blue-900/30 text-center transition-all duration-200 hover:shadow-xl hover:-translate-y-0.5"
                >
                  Start Practising
                </Link>
                <a
                  href="#features"
                  className="px-6 py-3 border border-white/30 text-white font-medium rounded-lg hover:bg-white/10 text-center transition-colors duration-200 backdrop-blur-sm"
                >
                  Learn More
                </a>
              </div>
            </div>

            {/* Illustration side */}
            <div
              className="lp-hero-slide-right flex-1 flex justify-center w-full"
              style={{ animationDelay: '0.3s' }}
            >
              <div className="relative w-full max-w-sm h-56 sm:h-72">
                <div className="absolute inset-0 bg-white/5 rounded-2xl border border-white/15 backdrop-blur-sm" />
                <div className="absolute top-4 left-4 right-4 bottom-4 bg-white/10 rounded-xl border border-white/10 flex items-center justify-center">
                  <div className="text-center">
                    <div className="w-16 h-16 bg-white/20 rounded-2xl flex items-center justify-center mx-auto mb-3">
                      <span className="text-2xl font-bold text-white">P</span>
                    </div>
                    <p className="text-white/70 text-sm font-medium">PlaceReady Platform</p>
                    <p className="text-blue-200/60 text-xs mt-1">Interview · Evaluate · Grow</p>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* ── Features ── */}
        <section id="features" className="px-4 sm:px-8 py-12 md:py-16 bg-gray-50">
          <div className="max-w-6xl mx-auto">
            <AnimatedItem>
              <p className="text-xs font-semibold tracking-widest uppercase text-blue-600 mb-2">Features</p>
              <h2 className="text-2xl sm:text-3xl font-bold text-gray-900 mb-8 md:mb-10">What You Get</h2>
            </AnimatedItem>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-6">
              {[
                { title: 'AI Mock Interviews', desc: 'Realistic interview simulations with real-time AI feedback and scoring.' },
                // { title: 'Resume Builder', desc: 'Upload your resume and get instant parsing and improvement suggestions.' },
                // { title: 'Skill Analytics', desc: 'Track technical and communication scores across every session.' },
                { title: 'Learning Path', desc: 'Personalised resources and recommendations based on your performance.' },
              ].map((f, i) => (
                <AnimatedItem key={f.title} delay={i * 90}>
                  <div className="feature-card bg-white rounded-xl border border-gray-100 p-6 h-full">
                    <div className="w-10 h-10 bg-blue-100 rounded-full mb-4" />
                    <h3 className="font-semibold text-gray-900 mb-2">{f.title}</h3>
                    <p className="text-sm text-gray-500 mb-3">{f.desc}</p>
                    <a href="#features" className="text-sm text-blue-600 font-medium hover:underline">
                      Learn more &gt;
                    </a>
                  </div>
                </AnimatedItem>
              ))}
            </div>
          </div>
        </section>

        {/* ── Why PlaceReady ── */}
        <section id="about" className="px-4 sm:px-8 py-12 md:py-16">
          <div className="max-w-6xl mx-auto flex flex-col md:flex-row gap-10 md:gap-12 items-center">
            <AnimatedItem className="flex-1 w-full" slideFrom="left" threshold={0.1}>
              <div className="bg-gray-100 rounded-xl h-48 sm:h-64 flex items-center justify-center">
                <span className="text-gray-400 text-sm">IMAGE</span>
              </div>
            </AnimatedItem>
            <AnimatedItem className="flex-1" slideFrom="right" delay={100} threshold={0.1}>
              <p className="text-xs font-semibold tracking-widest uppercase text-blue-600 mb-2">Why PlaceReady</p>
              <h2 className="text-xl sm:text-2xl font-bold text-gray-900 mb-6">
                Built on practice, driven by insight
              </h2>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                {[
                  'Real interview practice',
                  'Instant AI feedback',
                  'Track your progress',
                  'Trainer guidance',
                ].map((item) => (
                  <div key={item} className="flex items-center gap-3">
                    <div className="w-4 h-4 bg-blue-700 rounded-full flex-shrink-0" />
                    <span className="text-sm text-gray-700 font-medium">{item}</span>
                  </div>
                ))}
              </div>
            </AnimatedItem>
          </div>
        </section>

        {/* ── Stats bar ── */}
        <section className="bg-blue-700 py-10">
          <div className="max-w-6xl mx-auto grid grid-cols-2 md:grid-cols-4 gap-6 md:gap-8 px-4 sm:px-8">
            {[
              { value: '50+', label: 'Institutions' },
              { value: '10K+', label: 'Interviews taken' },
              { value: '35%', label: 'Avg score gain' },
              { value: '24/7', label: 'Practice anytime' },
            ].map((s, i) => (
              <AnimatedItem key={s.label} delay={i * 80} threshold={0.1}>
                <div className="text-center">
                  <p className="text-2xl sm:text-3xl font-bold text-white">{s.value}</p>
                  <p className="text-blue-200 text-sm mt-1">{s.label}</p>
                </div>
              </AnimatedItem>
            ))}
          </div>
        </section>

        {/* ── Testimonials ── */}
        <section className="px-4 sm:px-8 py-12 md:py-16 bg-gray-50">
          <div className="max-w-6xl mx-auto">
            <AnimatedItem>
              <p className="text-xs font-semibold tracking-widest uppercase text-blue-600 mb-2">
                Testimonials
              </p>
            </AnimatedItem>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-6 mt-6">
              {[1, 2, 3].map((i) => (
                <AnimatedItem key={i} delay={(i - 1) * 110} threshold={0.1}>
                  <div className="bg-white rounded-xl border border-gray-100 p-6 h-full hover:shadow-md transition-shadow duration-200">
                    <div className="space-y-2 mb-6">
                      <div className="h-3 bg-gray-200 rounded w-full" />
                      <div className="h-3 bg-gray-200 rounded w-4/5" />
                      <div className="h-3 bg-gray-200 rounded w-3/5" />
                    </div>
                    <div className="flex items-center gap-3">
                      <div className="w-8 h-8 bg-gray-200 rounded-full" />
                      <div>
                        <p className="text-sm font-medium text-gray-700">Student name</p>
                        <p className="text-xs text-gray-400">College</p>
                      </div>
                    </div>
                  </div>
                </AnimatedItem>
              ))}
            </div>
          </div>
        </section>

        {/* ── Footer ── */}
        <footer id="contact" className="bg-blue-900 text-blue-100 px-4 sm:px-8 py-8">
          <div className="max-w-6xl mx-auto flex flex-col md:flex-row items-center justify-between gap-6">
            <div>
              <div className="flex items-center gap-2 mb-1">
                <div className="w-6 h-6 bg-white rounded flex items-center justify-center">
                  <span className="text-blue-700 text-xs font-bold">P</span>
                </div>
                <span className="font-bold text-white">PlaceReady</span>
              </div>
              <p className="text-xs text-blue-300">(c) 2026 PlaceReady. All rights reserved.</p>
            </div>
            <div className="flex flex-wrap justify-center gap-4 sm:gap-6 text-sm">
              <a href="#home" className="hover:text-white transition-colors">Home</a>
              <a href="#about" className="hover:text-white transition-colors">About</a>
              <a href="#features" className="hover:text-white transition-colors">Features</a>
              <a href="#contact" className="hover:text-white transition-colors">Contact</a>
            </div>
          </div>
        </footer>
      </div>
    </>
  )
}
