import { useState, useEffect } from 'react'
import { Navigate, useNavigate, Link } from 'react-router-dom'
import { Eye, EyeOff } from 'lucide-react'
import { Button } from '../../components/ui/Button'
import { useLogin } from '../../hooks/useAuth'
import { useAuthStore } from '../../stores/authStore'

/* ─────────────────── Logo ─────────────────── */
function PlaceReadyLogo({ white = false }: { white?: boolean }) {
  return (
    <div className="flex items-center gap-2">
      <div
        className={`w-8 h-8 rounded-md flex items-center justify-center ${
          white ? 'bg-white' : 'bg-blue-600'
        }`}
      >
        <span className={`text-sm font-bold ${white ? 'text-blue-700' : 'text-white'}`}>P</span>
      </div>
      <span className={`font-bold text-lg ${white ? 'text-white' : 'text-gray-900'}`}>
        PlaceReady
      </span>
    </div>
  )
}

/* ─────────────────── Constants ─────────────────── */
const TAGLINES = [
  'Get placement ready with AI interviews',
  'Practice. Improve. Get placed.',
  '1000+ interview questions across all domains',
]

interface StatCard {
  emoji: string
  label: string
  delay: string
  duration: string
  style: React.CSSProperties
}

const STAT_CARDS: StatCard[] = [
  {
    emoji: '🎯',
    label: '3,000+ Students Placed',
    delay: '0s',
    duration: '3.6s',
    style: { top: '22%', left: '5%' },
  },
  {
    emoji: '🤖',
    label: 'AI-Powered Interviews',
    delay: '1.2s',
    duration: '4.0s',
    style: { top: '17%', right: '7%' },
  },
  {
    emoji: '📈',
    label: '92% Success Rate',
    delay: '0.6s',
    duration: '3.8s',
    style: { bottom: '25%', left: '6%' },
  },
  {
    emoji: '🏆',
    label: 'Expert-Curated Content',
    delay: '1.8s',
    duration: '4.2s',
    style: { bottom: '21%', right: '6%' },
  },
]

/* ─────────────────── Animated Interview Card ─────────────────── */
type InterviewPhase = 'question' | 'thinking' | 'answering' | 'score'

const PHASE_ORDER: InterviewPhase[] = ['question', 'thinking', 'answering', 'score']
const PHASE_DURATIONS: Record<InterviewPhase, number> = {
  question: 3000,
  thinking: 2200,
  answering: 3500,
  score: 2800,
}

function AnimatedInterviewCard() {
  const [phaseIndex, setPhaseIndex] = useState(0)
  const [visible, setVisible] = useState(true)

  useEffect(() => {
    const timeouts: ReturnType<typeof setTimeout>[] = []

    const scheduleNext = (idx: number, delay: number) => {
      const t1 = setTimeout(() => {
        setVisible(false)
        const t2 = setTimeout(() => {
          const next = (idx + 1) % PHASE_ORDER.length
          setPhaseIndex(next)
          setVisible(true)
          scheduleNext(next, PHASE_DURATIONS[PHASE_ORDER[next]])
        }, 380)
        timeouts.push(t2)
      }, delay)
      timeouts.push(t1)
    }

    scheduleNext(0, PHASE_DURATIONS[PHASE_ORDER[0]])
    return () => timeouts.forEach(clearTimeout)
  }, [])

  const phase = PHASE_ORDER[phaseIndex]

  return (
    <div
      style={{
        opacity: visible ? 1 : 0,
        transition: 'opacity 0.38s ease',
      }}
      className="relative bg-white/10 backdrop-blur-sm border border-white/25 rounded-2xl p-5 w-72 shadow-2xl"
    >
      {/* Card header */}
      <div className="flex items-center gap-2.5 mb-4">
        <div className="w-7 h-7 rounded-full bg-blue-400/40 flex items-center justify-center flex-shrink-0">
          <svg
            width="13"
            height="13"
            viewBox="0 0 24 24"
            fill="none"
            stroke="white"
            strokeWidth="2.5"
            strokeLinecap="round"
            strokeLinejoin="round"
            aria-hidden="true"
          >
            <path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z" />
            <path d="M19 10v2a7 7 0 0 1-14 0v-2" />
            <line x1="12" y1="19" x2="12" y2="23" />
            <line x1="8" y1="23" x2="16" y2="23" />
          </svg>
        </div>
        <div className="flex-1 min-w-0">
          <p className="text-white text-xs font-semibold leading-tight">
            {phase === 'question' && 'AI Interviewer'}
            {phase === 'thinking' && 'Candidate thinking...'}
            {phase === 'answering' && 'Candidate responding'}
            {phase === 'score' && 'AI Evaluating...'}
          </p>
          <p className="text-blue-200/80 text-[10px] leading-tight">
            {phase === 'score' ? 'Session feedback' : 'Question 2 of 5'}
          </p>
        </div>
        {/* Status indicator */}
        <div className="flex gap-1 items-center flex-shrink-0">
          {phase === 'answering' ? (
            <>
              <div
                className="w-1.5 h-1.5 rounded-full bg-red-400"
                style={{ animation: 'lp-blink 0.8s ease-in-out infinite' }}
              />
              <span className="text-red-300 text-[9px] font-medium">REC</span>
            </>
          ) : phase === 'score' ? (
            <span className="text-green-400 text-[10px] font-semibold">✓ Done</span>
          ) : (
            <>
              <div className="lp-dot w-1.5 h-1.5 rounded-full bg-green-400" style={{ animationDelay: '0s' }} />
              <div className="lp-dot w-1.5 h-1.5 rounded-full bg-green-400" style={{ animationDelay: '0.2s' }} />
              <div className="lp-dot w-1.5 h-1.5 rounded-full bg-green-400" style={{ animationDelay: '0.4s' }} />
            </>
          )}
        </div>
      </div>

      {/* Phase-specific content */}
      {phase === 'question' && (
        <>
          <div className="bg-blue-900/60 rounded-xl rounded-tl-sm px-3.5 py-3 mb-3 border border-blue-400/20">
            <p className="text-white text-xs leading-relaxed">
              &ldquo;Tell me about your experience with React hooks and state management...&rdquo;
            </p>
          </div>
          <div className="flex items-center gap-2 px-1">
            <div className="w-5 h-5 rounded-full bg-blue-300/20 flex items-center justify-center flex-shrink-0">
              <svg width="10" height="10" viewBox="0 0 24 24" fill="white" aria-hidden="true">
                <circle cx="12" cy="12" r="10" />
              </svg>
            </div>
            <span className="text-blue-200/60 text-[10px]">Tap the mic to begin your answer</span>
          </div>
        </>
      )}

      {phase === 'thinking' && (
        <>
          <div className="bg-blue-900/60 rounded-xl rounded-tl-sm px-3.5 py-3 mb-3 border border-blue-400/20">
            <p className="text-white text-xs leading-relaxed">
              &ldquo;Tell me about your experience with React hooks and state management...&rdquo;
            </p>
          </div>
          <div className="bg-white/10 rounded-xl px-3.5 py-3 border border-white/15">
            <div className="flex items-end gap-1 h-5">
              {[0, 0.15, 0.3, 0.45, 0.6].map((d, i) => (
                <div
                  key={i}
                  className="w-1 bg-blue-300 rounded-full"
                  style={{
                    height: '12px',
                    animation: 'lp-wave 1.0s ease-in-out infinite alternate',
                    animationDelay: `${d}s`,
                  }}
                />
              ))}
              <span className="text-blue-200/50 text-[10px] ml-2">Thinking...</span>
            </div>
          </div>
        </>
      )}

      {phase === 'answering' && (
        <>
          <div className="bg-blue-900/60 rounded-xl rounded-tl-sm px-3.5 py-3 mb-3 border border-blue-400/20">
            <p className="text-white text-xs leading-relaxed">
              &ldquo;Tell me about your experience with React hooks...&rdquo;
            </p>
          </div>
          {/* Audio waveform */}
          <div className="bg-white/10 rounded-xl px-3.5 py-3 border border-white/15">
            <div className="flex items-center gap-0.5 h-6">
              {[8, 14, 10, 18, 12, 20, 9, 16, 13, 19, 11, 17, 8, 15, 10].map((h, i) => (
                <div
                  key={i}
                  className="flex-1 bg-blue-300 rounded-full"
                  style={{
                    height: `${h}px`,
                    animation: 'lp-wave 0.5s ease-in-out infinite alternate',
                    animationDelay: `${(i * 0.06).toFixed(2)}s`,
                  }}
                />
              ))}
            </div>
            <p className="text-blue-200/50 text-[10px] mt-1.5">Recording answer...</p>
          </div>
        </>
      )}

      {phase === 'score' && (
        <div className="space-y-2.5">
          {[
            { label: 'Confidence', pct: 87, color: '#60a5fa' },
            { label: 'Clarity', pct: 74, color: '#a78bfa' },
            { label: 'Technical depth', pct: 91, color: '#34d399' },
          ].map(({ label, pct, color }) => (
            <div key={label}>
              <div className="flex justify-between mb-1">
                <span className="text-blue-200 text-[10px]">{label}</span>
                <span className="text-white text-[10px] font-bold">{pct}%</span>
              </div>
              <div className="h-1.5 bg-white/10 rounded-full overflow-hidden">
                <div
                  className="h-full rounded-full"
                  style={{
                    width: `${pct}%`,
                    backgroundColor: color,
                    transition: 'width 0.8s ease',
                  }}
                />
              </div>
            </div>
          ))}
          <div className="pt-2 border-t border-white/10 flex items-center gap-2">
            <span className="text-green-400 text-xs">✓</span>
            <span className="text-green-300 text-xs font-medium">Strong answer — well structured!</span>
          </div>
        </div>
      )}
    </div>
  )
}

/* ─────────────────── Main Page ─────────────────── */
export default function LoginPage() {
  const navigate = useNavigate()
  const { mutate: login, isPending, error } = useLogin()
  const user = useAuthStore((s) => s.user)

  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showPw, setShowPw] = useState(false)
  const [emailFocused, setEmailFocused] = useState(false)
  const [passwordFocused, setPasswordFocused] = useState(false)
  const [taglineIndex, setTaglineIndex] = useState(0)
  const [taglineFading, setTaglineFading] = useState(false)

  const emailFloating = emailFocused || email.length > 0
  const passwordFloating = passwordFocused || password.length > 0

  useEffect(() => {
    let pendingT: ReturnType<typeof setTimeout>
    const interval = setInterval(() => {
      setTaglineFading(true)
      pendingT = setTimeout(() => {
        setTaglineIndex((i) => (i + 1) % TAGLINES.length)
        setTaglineFading(false)
      }, 480)
    }, 4000)
    return () => { clearInterval(interval); clearTimeout(pendingT) }
  }, [])

  if (user) {
    const to =
      user.role === 'STUDENT' ? '/student/' : user.role === 'TRAINER' ? '/trainer/' : '/admin/'
    return <Navigate to={to} replace />
  }

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    login(
      { email, password },
      {
        onSuccess: (loggedInUser) => {
          if (loggedInUser.role === 'STUDENT') navigate('/student/')
          else if (loggedInUser.role === 'TRAINER') navigate('/trainer/')
          else navigate('/admin/')
        },
      }
    )
  }

  const errorMessage =
    error instanceof Error ? error.message : error ? 'Login failed' : undefined

  return (
    <>
      <style>{`
        @keyframes lp-float {
          0%   { transform: translateY(0px) rotate(-0.8deg); }
          30%  { transform: translateY(-10px) rotate(0deg); }
          65%  { transform: translateY(-16px) rotate(0.8deg); }
          100% { transform: translateY(0px) rotate(-0.8deg); }
        }
        @keyframes lp-gradient-shift {
          0%   { background-position: 0% 50%; }
          50%  { background-position: 100% 50%; }
          100% { background-position: 0% 50%; }
        }
        @keyframes lp-pulse-ring {
          0%, 100% { transform: scale(1); opacity: 0.55; }
          50%       { transform: scale(1.14); opacity: 0.2; }
        }
        @keyframes lp-fade-in-up {
          from { opacity: 0; transform: translateY(24px); }
          to   { opacity: 1; transform: translateY(0); }
        }
        @keyframes lp-blink {
          0%, 100% { opacity: 1; }
          50%       { opacity: 0.25; }
        }
        @keyframes lp-ping-slow {
          0%        { transform: scale(1); opacity: 0.3; }
          80%, 100% { transform: scale(1.75); opacity: 0; }
        }
        @keyframes lp-wave {
          from { transform: scaleY(0.4); }
          to   { transform: scaleY(1); }
        }
        .lp-panel {
          background: linear-gradient(
            135deg,
            #0f2460 0%,
            #1e3a8a 20%,
            #1d4ed8 45%,
            #3730a3 65%,
            #1e40af 80%,
            #0f2460 100%
          );
          background-size: 400% 400%;
          animation: lp-gradient-shift 12s ease infinite;
        }
        .lp-stat-card {
          animation: lp-float var(--lp-dur, 3.8s) ease-in-out infinite;
          animation-delay: var(--lp-delay, 0s);
          will-change: transform;
        }
        .lp-fade-in-up {
          opacity: 0;
          animation: lp-fade-in-up 0.7s ease-out forwards;
        }
        .lp-tagline {
          transition: opacity 0.48s ease, transform 0.48s ease;
        }
        .lp-tagline-visible  { opacity: 1; transform: translateY(0); }
        .lp-tagline-fading   { opacity: 0; transform: translateY(-8px); }
        .lp-pulse-ring       { animation: lp-pulse-ring 2.8s ease-in-out infinite; }
        .lp-ping-slow        { animation: lp-ping-slow 3.5s ease-out infinite; }
        .lp-dot              { animation: lp-blink 1.1s ease-in-out infinite; }

        /* Floating label styles */
        .fl-input {
          transition: border-color 0.2s, box-shadow 0.2s;
        }
        .fl-input:focus {
          outline: none;
          border-color: #3b82f6;
          box-shadow: 0 0 0 3px rgba(59,130,246,0.18);
        }
        .fl-input:hover:not(:focus) {
          border-color: #9ca3af;
        }
        .fl-label {
          transition: top 0.18s ease, font-size 0.18s ease, color 0.18s ease;
          pointer-events: none;
          position: absolute;
          left: 12px;
          background: transparent;
        }
        .fl-label-up   { top: 6px;   font-size: 10px; color: #3b82f6; font-weight: 600; }
        .fl-label-down { top: 14px;  font-size: 13px; color: #9ca3af; }
      `}</style>

      <div className="min-h-screen flex">
        {/* ══════════ Left panel ══════════ */}
        <div className="hidden md:flex md:w-1/2 lp-panel flex-col p-10 relative overflow-hidden">

          {/* Logo */}
          <div className="lp-fade-in-up relative z-10" style={{ animationDelay: '0.05s' }}>
            <PlaceReadyLogo white />
          </div>

          {/* Floating stat cards */}
          {STAT_CARDS.map((card) => (
            <div
              key={card.label}
              className="lp-stat-card absolute bg-white rounded-xl shadow-xl px-3.5 py-2.5 flex items-center gap-2.5 z-20"
              style={{
                ...card.style,
                animationDuration: card.duration,
                animationDelay: card.delay,
              }}
            >
              <span className="text-base leading-none select-none">{card.emoji}</span>
              <span className="text-xs font-semibold text-blue-900 whitespace-nowrap">{card.label}</span>
            </div>
          ))}

          {/* Central hero */}
          <div className="flex-1 flex flex-col items-center justify-center gap-5 relative z-0">
            <div
              className="lp-fade-in-up relative flex items-center justify-center"
              style={{ animationDelay: '0.3s' }}
            >
              {/* Concentric rings */}
              <div className="lp-ping-slow absolute w-64 h-64 rounded-full border border-blue-300/20" />
              <div
                className="lp-pulse-ring absolute w-48 h-48 rounded-full border border-blue-300/30"
                style={{ animationDelay: '0.7s' }}
              />
              <div
                className="lp-pulse-ring absolute w-36 h-36 rounded-full bg-blue-600/10 border border-blue-400/30"
                style={{ animationDelay: '0s' }}
              />

              <AnimatedInterviewCard />
            </div>

            {/* Cycling tagline */}
            <div
              className="lp-fade-in-up text-center px-8"
              style={{ animationDelay: '0.5s' }}
            >
              <p
                className={`lp-tagline text-white/90 font-semibold text-sm tracking-wide ${
                  taglineFading ? 'lp-tagline-fading' : 'lp-tagline-visible'
                }`}
              >
                {TAGLINES[taglineIndex]}
              </p>
            </div>
          </div>
        </div>

        {/* ══════════ Right panel ══════════ */}
        <div
          className="flex-1 flex items-center justify-center bg-white px-8 py-12"
          role="main"
        >
          <div className="w-full max-w-sm">

            {/* Styled avatar */}
            <div className="relative w-16 h-16 mx-auto mb-6">
              <div
                className="lp-pulse-ring absolute inset-0 rounded-full border-2 border-blue-500/35"
                style={{ animationDelay: '0s' }}
              />
              <div className="w-full h-full rounded-full bg-gradient-to-br from-blue-50 to-blue-100 border-2 border-blue-400/50 flex items-center justify-center shadow-sm">
                {/* Graduation cap */}
                <svg
                  width="30"
                  height="30"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="#2563eb"
                  strokeWidth="1.8"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  aria-hidden="true"
                >
                  <path d="M22 10v6M2 10l10-5 10 5-10 5z" />
                  <path d="M6 12v5c3 3 9 3 12 0v-5" />
                </svg>
              </div>
            </div>

            <h1 className="text-2xl font-bold text-gray-900 text-center mb-1">Welcome back</h1>
            <p className="text-sm text-gray-500 text-center mb-8">Sign in to continue your journey</p>

            <form onSubmit={handleSubmit} className="space-y-5" noValidate aria-label="Sign in form">

              {/* Email field — floating label */}
              <div>
                <div className="relative">
                  <input
                    id="email"
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    onFocus={() => setEmailFocused(true)}
                    onBlur={() => setEmailFocused(false)}
                    required
                    autoComplete="email"
                    aria-label="Email or Institution ID"
                    aria-describedby={errorMessage ? 'login-error' : undefined}
                    aria-invalid={errorMessage ? 'true' : 'false'}
                    placeholder=" "
                    className="fl-input w-full px-3 pt-5 pb-2 border border-gray-300 rounded-md text-sm bg-white text-gray-900"
                  />
                  <label
                    htmlFor="email"
                    className={`fl-label ${emailFloating ? 'fl-label-up' : 'fl-label-down'}`}
                  >
                    Email / Institution ID
                  </label>
                </div>
              </div>

              {/* Password field — floating label */}
              <div>
                <div className="relative">
                  <input
                    id="password"
                    type={showPw ? 'text' : 'password'}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    onFocus={() => setPasswordFocused(true)}
                    onBlur={() => setPasswordFocused(false)}
                    required
                    autoComplete="current-password"
                    aria-label="Password"
                    aria-describedby={errorMessage ? 'login-error' : undefined}
                    aria-invalid={errorMessage ? 'true' : 'false'}
                    placeholder=" "
                    className="fl-input w-full px-3 pt-5 pb-2 pr-10 border border-gray-300 rounded-md text-sm bg-white text-gray-900"
                  />
                  <label
                    htmlFor="password"
                    className={`fl-label ${passwordFloating ? 'fl-label-up' : 'fl-label-down'}`}
                  >
                    Password
                  </label>
                  <button
                    type="button"
                    onClick={() => setShowPw((p) => !p)}
                    className="absolute right-3 top-1/2 -translate-y-1/2 text-gray-400 hover:text-gray-600 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 rounded"
                    aria-label={showPw ? 'Hide password' : 'Show password'}
                  >
                    {showPw ? <EyeOff size={16} /> : <Eye size={16} />}
                  </button>
                </div>
              </div>

              <div className="flex items-center justify-between text-sm">
                {/* <label className="flex items-center gap-2 text-gray-600 cursor-pointer select-none">
                  <input type="checkbox" className="rounded border-gray-300 text-blue-600 focus:ring-blue-500" />
                  Remember me
                </label> */}
                <span />
                <a href="#" className="text-blue-600 hover:underline text-sm">
                  Forgot password?
                </a>
              </div>

              {errorMessage && (
                <p id="login-error" className="text-sm text-red-600" role="alert">
                  {errorMessage}
                </p>
              )}

              <Button type="submit" loading={isPending} className="w-full">
                Sign in
              </Button>
            </form>

            <p className="mt-6 text-sm text-gray-500 text-center">
              Don&apos;t have an account?{' '}
              <Link to="/register" className="text-blue-600 hover:underline font-medium">
                Register
              </Link>
            </p>
          </div>
        </div>
      </div>
    </>
  )
}
